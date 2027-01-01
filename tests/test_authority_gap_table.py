"""The gap table is an aggregate completeness ledger, not a release decision."""
import csv
import json
from collections import Counter
from pathlib import Path
import runpy
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
gap = runpy.run_path(str(ROOT / "scripts/authority_gap_table.py"))
COLUMNS = gap["COLUMNS"]
SNAPSHOT = gap["SNAPSHOT"]
OUTPUT = gap["ledger_path"](json.loads(SNAPSHOT.read_bytes()))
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
    assert sum(int(row["presences"]) for row in rows) == snapshot["national_total"]
    assert sum(int(row["consultable"]) for row in rows) == snapshot["corporate"]
    assert sum(int(row["minimized"]) for row in rows) == snapshot["minimal"]
    catalog = gap["_csv"](ROOT / "data/catalog.csv")
    assert [r["path"] for r in catalog if r["dataset_id"] == "authority-gap-ledger"] == [
        OUTPUT.relative_to(ROOT).as_posix()
    ]


def test_first_ledger_retains_verified_balances():
    path = ROOT / "data/monitoring/authority_gap_2027_01_01.csv"
    rows = gap["_csv"](path)
    if OUTPUT == path:
        snapshot = json.loads(SNAPSHOT.read_bytes())
        assert snapshot["national_total"] == 85088
        assert snapshot["corporate"] == 80141
        assert snapshot["minimal"] == 4947
    assert sum(int(row["presences"]) for row in rows) == 85088
    assert sum(int(row["consultable"]) for row in rows) == 80141
    assert sum(int(row["minimized"]) for row in rows) == 4947


def test_completeness_never_treats_partial_or_unmapped_as_complete():
    for row in _rows():
        if row["completeness"] == "published_complete_records":
            assert row["published_listed"] == row["published_applicant"] == "yes"
            assert row["register_coverage"] == "national"
            assert row["minimized"] == "0"
        assert row["completeness"] != "certified"
    baseline = ROOT / "data/monitoring/authority_gap_2027_01_01.csv"
    rows = {row["authority_key"]: row for row in gap["_csv"](baseline)}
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


def _sandbox(tmp_path, monkeypatch):
    namespace = gap["main"].__globals__
    snap = tmp_path / SNAPSHOT.relative_to(ROOT)
    snap.parent.mkdir(parents=True)
    catalog = tmp_path / "data/catalog.csv"
    catalog.write_bytes((ROOT / "data/catalog.csv").read_bytes().replace(
        OUTPUT.relative_to(ROOT).as_posix().encode(), b"data/monitoring/authority_gap_2026_12_18.csv"
    ))
    previous = dict(json.loads(SNAPSHOT.read_bytes()), captured_on="2026-12-18")
    snap.write_text(json.dumps(previous))
    monkeypatch.setitem(namespace, "ROOT", tmp_path)
    monkeypatch.setitem(namespace, "CATALOG", catalog)
    monkeypatch.setitem(namespace, "SNAPSHOT", snap)
    old = gap["ledger_path"](previous)
    old.write_bytes(OUTPUT.read_bytes())
    return previous, snap, old, catalog


def test_next_capture_retains_old_file_and_updates_the_current_reference(tmp_path, monkeypatch):
    previous, snap, old, catalog = _sandbox(tmp_path, monkeypatch)
    original = old.read_bytes()
    candidate = dict(previous, captured_on="2026-12-19")
    save = gap["_save_capture"]
    assert save(previous, candidate, original) == old  # no date-only refresh
    assert json.loads(snap.read_bytes()) == previous
    candidate["presenze_sha256"] = "a" * 64
    updated = save(previous, candidate, original)
    assert updated.name == "authority_gap_2026_12_19.csv"
    assert old.read_bytes() == original == updated.read_bytes()
    assert json.loads(snap.read_bytes()) == candidate
    entries = {row["dataset_id"]: row for row in gap["_csv"](catalog)}
    assert entries["authority-gap-ledger"]["path"] == updated.relative_to(tmp_path).as_posix()
    archived = entries["authority-gap-ledger-2026-12-18"]
    assert archived["path"] == old.relative_to(tmp_path).as_posix()
    assert archived["status"] == "archived"
    with pytest.raises(ValueError, match="older"):
        save(candidate, previous, original)
    assert json.loads(snap.read_bytes()) == candidate


def test_capture_failure_restores_previous_ledger_and_catalog(tmp_path, monkeypatch):
    previous, snap, old, catalog = _sandbox(tmp_path, monkeypatch)
    before = [p.read_bytes() for p in (snap, old, catalog)]
    candidate = dict(previous, captured_on="2026-12-19", companies_sha256="b" * 64)
    replace = Path.replace

    def fail_snapshot(path, target):
        if target == snap:
            raise OSError("snapshot unavailable")
        return replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_snapshot)
    with pytest.raises(OSError, match="snapshot unavailable"):
        gap["_save_capture"](previous, candidate, old.read_bytes())
    assert [p.read_bytes() for p in (snap, old, catalog)] == before
    assert not gap["ledger_path"](candidate).exists()


@pytest.mark.parametrize("value", ["20261228", "2026-02-29", "9999-12-31"])
def test_invalid_capture_day(value):
    with pytest.raises(ValueError):
        gap["_capture_date"](value)


def test_failed_reconciliation_leaves_committed_outputs_intact(tmp_path, monkeypatch):
    previous, snap, old, catalog = _sandbox(tmp_path, monkeypatch)
    before = [p.read_bytes() for p in (snap, old, catalog)]
    monkeypatch.setattr(sys, "argv", ["gap", "--write-snapshot"])
    with pytest.raises(SystemExit):
        gap["main"]()
    monkeypatch.setattr(sys, "argv", ["gap", "--output", str(old)])
    with pytest.raises(SystemExit):
        gap["main"]()
    monkeypatch.setattr(sys, "argv", [
        "gap", "--presenze", "p", "--minime", "m", "--companies", "c",
        "--captured-on", "2026-12-19", "--write-snapshot",
    ])
    broken = dict(previous, captured_on="2026-12-19", national_series=0)
    monkeypatch.setitem(gap["main"].__globals__, "publication_snapshot", lambda *a, **k: broken)
    with pytest.raises(ValueError, match="reconcile"):
        gap["main"]()
    assert [p.read_bytes() for p in (snap, old, catalog)] == before


def test_cli_refresh_from_three_files_and_rebuild(tmp_path, monkeypatch):
    previous, snap, old, catalog = _sandbox(tmp_path, monkeypatch)
    keys = list(previous["authorities"])
    national = dict(total=212, authorities=106, partial_authorities=0, series=[
        dict(source_key=k, authority_key=k, register_key=k, presences=2,
             population_scope="listed_and_applicant") for k in keys
    ])
    minimal = dict(corporate=106, minimal=106,
                   series={k: {"cells": {"withheld": 1}} for k in keys})
    index = dict(series=[dict(authority=k, rows=[{"synthetic": "not for export"}]) for k in keys])
    args = ["gap", "--captured-on", "2026-12-19"]
    for flag, value in (("presenze", national), ("minime", minimal), ("companies", index)):
        path = tmp_path / (flag + ".json")
        path.write_text(json.dumps(value))
        args.extend(["--" + flag, str(path)])
    monkeypatch.setattr(sys, "argv", args + ["--output", str(path)])
    with pytest.raises(SystemExit):
        gap["main"]()
    monkeypatch.setattr(sys, "argv", args + ["--write-snapshot"])
    gap["main"]()
    snapshot = json.loads(snap.read_bytes())
    assert snapshot["captured_on"] == "2026-12-19"
    assert "not for export" not in snap.read_text()
    assert old.read_bytes() == OUTPUT.read_bytes()
    current = gap["ledger_path"](snapshot)
    assert gap["_csv"](current) == build_rows()
    assert all(r["presences"] == "2" and r["consultable"] == r["minimized"] == "1"
               for r in gap["_csv"](current))
    first = [p.read_bytes() for p in (current, catalog, snap)]
    gap["main"]()
    assert [p.read_bytes() for p in (current, catalog, snap)] == first
