"""The gap table is an aggregate completeness ledger, not a release decision."""
import csv
import json
from collections import Counter
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
gap = runpy.run_path(str(ROOT / "scripts/authority_gap_table.py"))
COLUMNS = gap["COLUMNS"]
OUTPUT = gap["OUTPUT"]
SNAPSHOT = gap["SNAPSHOT"]
build_rows = gap["build_rows"]


def _rows():
    with OUTPUT.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_committed_gap_table_matches_rebuild():
    rebuilt = build_rows()
    committed = _rows()
    assert [row["authority_key"] for row in rebuilt] == [row["authority_key"] for row in committed]
    assert rebuilt == committed
    assert list(committed[0]) == list(COLUMNS)


def test_gap_table_covers_every_authority_once():
    rows = _rows()
    authorities = list(csv.DictReader((ROOT / "data/source_registry/territorial_authorities.csv").open()))
    assert len(rows) == 106
    assert [row["authority_key"] for row in rows] == [row["authority_key"] for row in authorities]
    snapshot = json.loads(SNAPSHOT.read_bytes())
    assert snapshot["national_total"] == 85088
    assert snapshot["corporate"] == 80141
    assert snapshot["minimal"] == 4947
    assert sum(int(row["presences"]) for row in rows) == 85088
    assert sum(int(row["consultable"]) for row in rows) == 80141
    assert sum(int(row["minimized"]) for row in rows) == 4947


def test_completeness_never_treats_partial_or_unmapped_as_complete():
    rows = {row["authority_key"]: row for row in _rows()}
    counts = Counter(row["completeness"] for row in rows.values())
    assert counts["missing"] == 0
    assert counts["published_complete_records"] == 72
    assert counts["partial"] == 34
    assert sum(row["scouting_verified_listed"] == "yes" for row in rows.values()) == 106
    assert sum(row["scouting_verified_applicant"] == "yes" for row in rows.values()) == 102
    assert all(row["scouting_verification_status"] == "verified_bytes_not_approved" for row in rows.values())
    for key in ("isernia", "nuoro", "rimini", "vercelli"):
        assert rows[key]["inventory_applicant"] == "unmapped"
        assert rows[key]["scouting_verified_listed"] == "yes"
        assert rows[key]["scouting_verified_applicant"] == "unresolved_search"
        assert rows[key]["primary_blocker"] == "MAPPING_APPLICANT_UNRESOLVED"
        assert "unresolved" in rows[key]["blocker_detail"]
        assert "not published" not in rows[key]["blocker_detail"].lower()
        assert rows[key]["completeness"] == "partial"
    assert rows["parma"]["published_listed"] == "mixed"
    assert rows["parma"]["primary_blocker"] == "MIXED_SCOPE_ROLES"
    assert rows["ferrara"]["completeness"] == "partial"
    assert rows["venezia"]["minimized"] == "1088"
    assert rows["salerno"]["consultable"] == rows["salerno"]["presences"] == "1048"
    assert rows["salerno"]["completeness"] == "partial"
    assert rows["brescia"]["primary_blocker"] == "EDITION_OR_SCOPE_HOLD"
    assert all(row["completeness"] != "certified" for row in rows.values())
    snapshot = json.loads(SNAPSHOT.read_bytes())
    assert set(snapshot["authorities"]["agrigento"]) == {
        "consultable", "consultation_cards", "coverage", "index_cards",
        "minimized", "presences", "registers", "roles", "series",
    }
