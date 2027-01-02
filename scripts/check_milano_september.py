"""Private replay of PR 162's two historical HTML bodies. No selector writes."""
from hashlib import sha256
from pathlib import Path
import json
import sys

from white_list_archive.acquisition import milano_refresh as audit


COMBINED = (971247, "09cdc0bf9a9cb5ee4df661d25972b9d1730f5a2158c052a75e42802960c44f46")
LISTED = (561865, "5c76ede7a994f7717a8f3d4f0cc20e6c3b63a0cdedfb23a84790ef0ab13b5e2d")
EXPECTED = dict(tables=10, sector_rows=4215, observations=2615, distinct_identifiers=2615,
                listed=941, renewal_update_in_progress=523, pending=1151, nonblank_notes=1)


def _require(ok):
    if not ok:
        raise ValueError("Historical Milano proof incomplete")


def _read(path, pin):
    size, digest = pin
    with path.open("rb") as stream:
        raw = stream.read(size + 1)
    _require(len(raw) == size and sha256(raw).hexdigest() == digest)
    reader = audit._Reader()
    reader.feed(raw.decode("cp1252"))
    reader.close()
    _require(all(v is None for v in (reader._table, reader._row, reader._cell)))
    return reader


def _membership(combined, listed):
    """Compare exact numbers within the document pair only, never by name."""
    included = set()
    for table in combined.tables:
        for cells in table[2:]:
            if any(cells):
                _require(len(cells) == 6)
                role, *_ = audit.web._status_and_dates(cells[3], cells[4])
                if role in ("listed", "renewal_update_in_progress"):
                    included.add(cells[2].upper())
                else:
                    _require(role == "pending")
    # Require exact whole cells in the companion. Additional or absent
    # shaped values leave the pair for manual review.
    sibling = {value.upper() for table in listed.tables for row in table for value in row
               if audit.web._STRICT_IDENTIFIER.fullmatch(value)}
    return bool(included) and included == sibling and len(sibling) == EXPECTED["listed"] + EXPECTED["renewal_update_in_progress"]


def verify(combined, listed):
    try:
        full = _read(combined, COMBINED)
        other = _read(listed, LISTED)
        metrics = dict.fromkeys(audit.FIELDS, 0)
        audit._census(full, metrics)
        _require(metrics["census_reconciled"] and not metrics["duplicate_sections"])
        _require(all(metrics[k] == v for k, v in EXPECTED.items()))
        _require(_membership(full, other))
        return True
    except Exception:
        return False


def main(args):
    ok = len(args) == 2 and verify(Path(args[0]), Path(args[1]))
    print(json.dumps(dict(historical_pair_reproduced=ok, edition_approved=False, publications=0)))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
