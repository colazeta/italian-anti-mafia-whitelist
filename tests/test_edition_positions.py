"""Synthetic source tables only. No person, source URL or original is required."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from white_list_archive.parsers.multi_prefecture_tables import _record
from white_list_archive.semantic import edition_positions as ep
from white_list_archive.semantic.locator_replay import ReplayMismatch, coverage, replay, replay_module


def cfg(key):
    pin = ep.EDITIONS[key]
    return dict(authority_key=pin.authority, register_key=pin.register,
                population_scope=pin.role, source_key=key, reference_date=pin.day,
                parser=pin.parser, expected_source_rows=pin.count, sha256=pin.sha,
                authority_name="TEST", register_name="TEST", source_page_url="", resource_url="")


def test_pins_match_exact_catalogue_editions():
    catalogue = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())
    # A future selection may retire any pin but must not silently reuse the coordinates.
    for source in catalogue["sources"]:
        if source["source_key"] in ep.EDITIONS:
            pin = cfg(source["source_key"])
            if source["sha256"] == pin["sha256"]:
                assert ep.reviewed(source)
            else:
                assert replay_module(source) is None
    assert len(ep.EDITIONS) == 18
    assert len({p.sha for p in ep.EDITIONS.values()}) == 18
    assert sum(p.count for p in ep.EDITIONS.values()) == 9823


@pytest.mark.parametrize("key", list(ep.EDITIONS))
def test_exact_binding_never_crosses_register_role_version_or_day(key):
    c = cfg(key)
    assert replay_module(c) == "edition_positions"
    for field in ("authority_key", "register_key", "population_scope", "parser",
                  "sha256", "reference_date", "expected_source_rows"):
        assert replay_module({**c, field: "another"}) is None


def synthetic(monkeypatch, tmp_path, key, coordinates):
    pin = ep.EDITIONS[key]
    path = tmp_path / "synthetic"
    path.write_bytes(b"synthetic test document")
    monkeypatch.setitem(ep.EDITIONS, key, pin._replace(
        count=2, sha=hashlib.sha256(path.read_bytes()).hexdigest()))
    c = cfg(key)
    rows = [_record(c, i, name="Synthetic", status="listed", office=str(i)) for i in (1, 2)]
    monkeypatch.setattr(ep, "_evidence", lambda *_: (SimpleNamespace(records=rows), coordinates))
    return path, c, [dict(r, parser_name=c["parser"], parser_version="1") for r in rows]


@pytest.mark.parametrize(("key", "positions", "kind"), [
    ("parma-operational", [["p1:t1:r2", "p2:t1:r2"], ["p3:t1:r2"]], "row"),
    ("pisa-renewal-update", [["p1:r2"], ["p1:r3"]], "row"),
    ("bolzano-bozen-listed", [["t1:r3", "t3:r4"], ["t1:r4"]], "row"),
    ("ancona-combined", [["p1"], ["p1"]], "page"),
])
def test_join_by_observation_not_name_or_list_order(monkeypatch, tmp_path, key, positions, kind):
    path, c, selected = synthetic(monkeypatch, tmp_path, key, positions)
    bound = replay(path, c, selected[::-1])
    assert coverage(bound) == {kind: 2}
    assert bound[selected[0]["record_locator"]]["positions"] == positions[0]
    assert "Synthetic" not in repr(bound)
    with pytest.raises(ValueError):
        replay(path, c, selected[:1] * 2)
    for field in ("parser_name", "parser_version", "register_key", "capture_sha256",
                  "registered_office", "requested_activities", "identifier_field_raw",
                  "registration_date", "decision_date", "name", "source_row_ordinal"):
        with pytest.raises(ValueError):
            replay(path, c, [dict(selected[0], **{field: "changed"}), selected[1]])
    with pytest.raises(ReplayMismatch):
        replay(path, dict(c, population_scope="unexpected"), selected)
    path.write_bytes(b"changed")
    with pytest.raises(ReplayMismatch):
        replay(path, c, selected)


@pytest.mark.parametrize("bad", [
    [], [[], ["p1:t1:r4"]], [["p1:t1:r2"], ["p1:t1:r2"]],
    [["p2:t1:r1", "p2:t1:r1"], ["p2:t1:r3"]], [["p2:r2"], ["p2:r3"]],
    [["p2:t0:r4"], ["p2:t1:r3"]], [["p2"], ["p2:t1:r3"]],
])
def test_no_missing_fabricated_or_reused_rows(monkeypatch, tmp_path, bad):
    with pytest.raises(ValueError):
        replay(*synthetic(monkeypatch, tmp_path, "parma-operational", bad))


def test_page_profile_must_reconcile():
    c = cfg("ancona-combined")
    batch = SimpleNamespace(records=[{}, {}, {}], diagnostics=dict(parser=c["parser"], counts=[2, 0, 1]))
    assert ep._pages(batch, c, "counts", 3) == [["p1"], ["p1"], ["p3"]]
    for counts in ([True, 1, 1], [1, 1], [2, -1, 2], [1, 0, 1]):
        batch.diagnostics["counts"] = counts
        with pytest.raises(ValueError):
            ep._pages(batch, c, "counts", 3)


def test_word_membership_vectors_are_lossless():
    fields = dict(listed_sections=[1, 2], listed_source_rows=[3, 5])
    batch = SimpleNamespace(records=[dict(source_fields=fields)], diagnostics=dict(section_rows={1:1, 2:1}))
    assert ep._word_rows(batch, True) == [["t1:r3", "t2:r5"]]
    for rows in ([3], [3, 2], [3, True], []):
        fields["listed_source_rows"] = rows
        with pytest.raises(ValueError):
            ep._word_rows(batch, True)
    applicant = SimpleNamespace(records=[dict(source_fields={"source_row": 3})], diagnostics=dict(source_rows=1))
    assert ep._word_rows(applicant, False) == [["t1:r3"]]
    applicant.records *= 2
    with pytest.raises(ValueError):
        ep._word_rows(applicant, False)


def test_parma_same_name_different_office_and_multiple_sections(monkeypatch):
    c = cfg("parma-operational")
    rows = [(f"p1:t1:r{i}", (section, "TEST", office, "ID", "01/02/2026", "ok"))
            for i, (section, office) in enumerate(
                [("Sezione 1", "A"), ("Sezione 1", "B"), ("Sezione 2", "A")], 1)]
    monkeypatch.setattr(ep, "_tables", lambda _: rows)
    records = [_record(c, i, name="TEST", office=office, identifier_raw="ID", status="listed",
                       application_date="01/02/2026", outcome_raw="ok",
                       source_fields=dict(sections=sections))
               for i, (office, sections) in enumerate([("A", ["Sezione 1", "Sezione 2"]),
                                                       ("B", ["Sezione 1"])], 1)]
    batch = SimpleNamespace(records=records, diagnostics={"sector_rows":3})
    assert ep._sector_rows(None, batch, True) == [["p1:t1:r1", "p1:t1:r3"], ["p1:t1:r2"]]
    batch.records[1]["registered_office"] = "A"
    with pytest.raises(ValueError):
        ep._sector_rows(None, batch, True)


@pytest.mark.parametrize("listed", [True, False])
def test_bologna_date_anchor_and_dropped_rows(monkeypatch, listed):
    day = "2026-01-02"
    cells = ("TEST", "ID", "A") + (("M", day, day, "", "S") if listed else (day, "S"))
    monkeypatch.setattr(ep, "_tables", lambda _: [("p1:t1:r1", ("header",)), ("p1:t1:r2", cells)])
    record = dict(name="TEST", identifier_field_raw="ID", registered_office="A",
                  decision_date=day if listed else "", registration_date="" if listed else day)
    batch = SimpleNamespace(records=[record], diagnostics=dict(date_rows=1, dropped_date_rows=0))
    assert ep._bologna(None, batch, listed) == [["p1:t1:r2"]]
    batch.diagnostics["dropped_date_rows"] = 1
    with pytest.raises(ValueError):
        ep._bologna(None, batch, listed)


@pytest.mark.parametrize("listed", [True, False])
def test_caltanissetta_preserves_notes_and_activity(monkeypatch, listed):
    d1, d2, app = "01/01/2026", "31/12/2026", "01/01/2026 (note)"
    cells = ("TEST", "A", "B", "ID") + ((d1, d2, "S", "N") if listed else ("S", app))
    monkeypatch.setattr(ep, "_tables", lambda _: [("p3:t1:r2", cells)])
    fields = dict(requested_activities_source="S", listing_date_raw_variants=[d1],
                  expiry_date_raw_variants=[d2], application_date_raw_variants=[app])
    record = dict(name="TEST", registered_office="A", secondary_office="B",
                  identifier_field_raw="ID", outcome_raw="N", source_fields=fields)
    batch = SimpleNamespace(records=[record])
    assert ep._caltanissetta(None, batch, listed) == [["p3:t1:r2"]]
    fields["requested_activities_source"] = ""
    with pytest.raises(ValueError):
        ep._caltanissetta(None, batch, listed)
