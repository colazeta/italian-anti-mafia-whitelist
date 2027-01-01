"""The 1 January review leaves every unapproved pair unchanged."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUTHORITIES = (
    "la-spezia",
    "latina",
    "oristano",
    "reggio-calabria",
    "rovigo",
    "savona",
    "teramo",
    "treviso",
    "venezia",
    "vicenza",
)
CURRENT = {
    "latina",
    "oristano",
    "savona",
    "treviso",
}
STALE = {
    "la-spezia",
    "reggio-calabria",
    "rovigo",
    "teramo",
    "venezia",
    "vicenza",
}


def _bindings():
    payload = json.loads((ROOT / "data/source_registry/reviewed_capture_bindings.json").read_bytes())
    return [row for row in payload["bindings"] if row["authority_key"] in AUTHORITIES]


def _current():
    with (ROOT / "data/source_registry/verified_current_documents.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_reviewed_pairs_are_not_approved_and_stale_pairs_are_not_current():
    robots = {
        row["authority_key"]: row
        for row in json.loads((ROOT / "data/source_registry/prefecture_robots.json").read_bytes())["robots"]
    }
    evidence = {}
    with (ROOT / "data/monitoring/source_population_evidence.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            evidence[row["authority_key"]] = row
    current = _current()
    bindings = _bindings()
    assert {row["authority_key"] for row in bindings} == set(AUTHORITIES)
    assert CURRENT.isdisjoint(STALE)
    assert CURRENT | STALE == set(AUTHORITIES)
    for authority in AUTHORITIES:
        robot = robots[authority]
        assert robot["population_mapping_reviewed"] is False
        assert robot.get("sources") == []
        assert evidence[authority]["evidence_status"] == "REVIEWED_CAPTURE_PAIR_NOT_APPROVED"
        pair = [row for row in bindings if row["authority_key"] == authority]
        assert {row["population_scope"] for row in pair} == {"listed", "applicant"}
        matches = []
        for binding in pair:
            observed = [
                row for row in current
                if row["authority_key"] == authority and row["population_scope"] == binding["population_scope"]
            ]
            matches.append(any(row["sha256"] == binding["sha256"] for row in observed))
        if authority in CURRENT:
            assert matches == [True, True]
        else:
            assert matches != [True, True]
