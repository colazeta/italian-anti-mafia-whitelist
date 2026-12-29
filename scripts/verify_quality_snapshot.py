"""Read-only handover check of a pinned robot-state against the local selection."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re

from national_quality import FIELDS, attach_certification, time_of
from white_list_archive.publishing import presences, public_snapshot


def check_cycle(folder, report):
    run = report["run"]
    if (report["schema_version"] != 1 or not re.fullmatch(r"[1-9]\d*-[1-9]\d*", run)
            or not re.fullmatch("[a-f0-9]{40}", report["revision"])
            or not time_of(report["checked_at"], datetime.now(timezone.utc))
            or (folder / "qualita-stato.txt").read_text().strip() != f"Verificato nel ciclo {run}"):
        raise ValueError("Unverified quality cycle")
    with (folder / "state.json").open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != report["robot_sha256"]:
            raise ValueError("Robot state mismatch")
    keys = ("run", "checked_at", "revision", "robot_sha256")
    totals = Counter(report["totals"])
    expected = [report[k] for k in keys] + [str(totals[k]) for k in FIELDS]
    with (folder / "indicatori.csv").open(newline="") as stream:
        reader = csv.reader(stream)
        if next(reader, None) != [*keys, *FIELDS]:
            raise ValueError("Indicator schema mismatch")
        rows = list(reader)
    if not rows or rows[-1] != expected or sum(r[:1] == [run] for r in rows) != 1:
        raise ValueError("Missing, stale or duplicate indicator")


def check_series(report, national, roster):
    expected = {s["source_key"]: s for s in national["series"]}
    owners = [r["authority"] for r in report["authorities"]]
    if (len(expected) != len(national["series"]) or len(set(owners)) != len(owners)
            or sorted(owners) != sorted(roster)):
        raise ValueError("Ambiguous series or authority roster")
    fields = ("presences", "cards", "minimal", "missing_names")
    totals = Counter(authorities=len(owners), series=len(expected))
    for row in report["authorities"]:
        amounts = Counter()
        for item in row["series"]:
            s = expected.pop(item["source"], None)
            if (not s or s["authority_key"] != row["authority"]
                    or s.get("coverage", "national") != item["coverage"]
                    or any(s[a] != item[b] for a, b in (
                        ("register_key", "register"), ("population_scope", "role"),
                        ("source_url", "url"), ("sha256", "sha256"), ("digest_basis", "basis"),
                        ("presences", "presences")))
                    or item["edition"] != (s["reference_date"] if s["date_basis"] == "source_reference" else None)
                    or item["observation"] != (s["reference_date"] if s["date_basis"] == "observation" else None)):
                raise ValueError("Series identity mismatch")
            if (any(type(item[k]) is not int or item[k] < 0 for k in fields)
                    or item["cards"] + item["minimal"] != item["presences"]
                    or item["missing_names"] > item["cards"]):
                raise ValueError("Invalid access counts")
            amounts.update({k: item[k] for k in fields})
        if any(type(row[k]) is not int or amounts[k] != row[k] for k in fields):
            raise ValueError("Authority balance mismatch")
        totals.update(amounts)
        totals["with_cards"] += int(amounts["cards"] > 0)
        totals["with_presences"] += int(amounts["presences"] > 0)
    totals["names"] = totals["cards"] - totals["missing_names"]
    if (expected or totals["presences"] != national["total"]
            or any(type(report["totals"][k]) is not int or report["totals"][k] != v
                   for k, v in totals.items())):
        raise ValueError("National balance mismatch")
    return dict(totals)


def check_certification(report):
    if "certification" in report or any("certification" in r for r in report["authorities"]):
        expected = {"authorities": [dict(row) for row in report["authorities"]]}
        attach_certification(expected)
        if expected["authorities"] != report["authorities"] or expected["certification"] != report.get("certification"):
            raise ValueError("Inconsistent certification")


def verify(folder, live=False):
    report = json.loads((folder / "qualita.json").read_bytes())
    check_cycle(folder, report)
    root = Path("data/publication")
    manifest = json.loads((root / "public_snapshot.json").read_bytes())
    public_snapshot.validate_manifest(manifest)
    exports = presences.exports(root)
    with Path("data/source_registry/territorial_authorities.csv").open(newline="") as stream:
        roster = [r["authority_key"] for r in csv.DictReader(stream)]
    totals = check_series(report, json.loads(exports["presenze.json"]), roster)
    check_certification(report)
    pins = {k: v["sha256"] for k, v in manifest["files"].items()}
    pins.update({k: sha256(v).hexdigest() for k, v in exports.items()})
    limits = {k: v["bytes"] for k, v in manifest["files"].items()}
    limits.update({k: len(v) for k, v in exports.items()})
    limits.update({"companies.json": 200_000_000, "minime.json": 2_000_000})
    files = report["files"]
    if (report["selector"] != manifest["release_tag"] or set(files) != set(limits)
            or any(files[k] != v for k, v in pins.items())
            or any(not re.fullmatch("[a-f0-9]{64}", v) for v in files.values())):
        raise ValueError("Quality report and publication selection differ")
    if live:
        for name, limit in limits.items():
            body = public_snapshot.download(public_snapshot.PAGES_URL + "data/" + name, limit)
            if sha256(body).hexdigest() != files[name]:
                raise ValueError(f"Pages mismatch for {name}")
            if name == "minime.json":
                from white_list_archive.publishing.companies import corporate_name
                from white_list_archive.publishing import consultation
                consultation.online(json.loads(exports["presenze.json"]), json.loads(body), files["companies.json"], corporate_name,
                                    lambda path, size: public_snapshot.download(public_snapshot.PAGES_URL + path, size))
            del body
    return dict(run=report["run"], checked_at=report["checked_at"], totals=totals,
                local_pins=len(pins), pages_verified=len(files) if live else None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--live", action="store_true", help="Also compare nine files on Pages")
    args = parser.parse_args()
    print(json.dumps(verify(args.folder, args.live), sort_keys=True))
