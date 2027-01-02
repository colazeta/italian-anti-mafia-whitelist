"""Read-only private work queue. Never infer permission from a count."""
import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

SNAPSHOT = Path(__file__).resolve().parents[1] / "data/monitoring/authority_gap_publication_snapshot.json"


def priorities(snapshot):
    rows = snapshot["authorities"]
    if len(rows) != snapshot["national_authorities"]:
        raise ValueError("Incomplete roster")
    for row in rows.values():
        counts = [row[k] for k in ("presences", "consultable", "minimized")]
        if any(type(n) is not int or n < 0 for n in counts) or counts[0] != sum(counts[1:]):
            raise ValueError("Invalid local partition")
    for field, total in (("minimized", "minimal"), ("presences", "national_total")):
        if sum(r[field] for r in rows.values()) != snapshot[total]:
            raise ValueError("Invalid national partition")
    return sorted((int(bool(r["consultable"])), -r["minimized"], key)
                  for key, r in rows.items() if r["minimized"])


def series_queue(snapshot, national_bytes, minimal_bytes):
    for kind, raw in (("presenze", national_bytes), ("minime", minimal_bytes)):
        if sha256(raw).hexdigest() != snapshot[kind + "_sha256"]:
            raise ValueError("Selection changed")
    sources = json.loads(national_bytes)["series"]
    lookup = {s["source_key"]: s for s in sources}
    if len(lookup) != len(sources) or len(sources) != snapshot["national_series"]:
        raise ValueError("Invalid series roster")
    order = priorities(snapshot)
    rank = {key: i for i, (_, _, key) in enumerate(order)}
    totals = Counter()
    result = []
    for key, entry in json.loads(minimal_bytes)["series"].items():
        source = lookup[key]
        authority = source["authority_key"]
        cells = entry.get("cells") or {}
        values = [cells["withheld"]] if "withheld" in cells else list(cells.values())
        if any(type(v) is not int or v < 0 for v in values):
            raise ValueError("Invalid cell")
        n = sum(values)
        if n > int(source["presences"]):
            raise ValueError("Overfull series")
        if n:
            totals[authority] += n
            result.append((authority, key, n))
    if totals != {key: -neg for _, neg, key in order}:
        raise ValueError("Residuals differ by authority")
    return sorted(result, key=lambda r: (rank[r[0]], -r[2], r[1]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("presenze", type=Path)
    parser.add_argument("minime", type=Path)
    args = parser.parse_args()
    print(json.dumps(series_queue(json.loads(SNAPSHOT.read_bytes()),
                                  args.presenze.read_bytes(), args.minime.read_bytes())))
