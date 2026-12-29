"""Synthetic source names and layouts only."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_name_evidence
    return fiscal_name_evidence


def grid(cells):
    boxes = [(i * 50, 20, i * 50 + 50, 35) for i in range(len(cells))]
    values = dict(zip(boxes, cells, strict=True))
    return boxes, SimpleNamespace(get_textbox=values.__getitem__)


@pytest.mark.parametrize("kind", ["literal_agreement", "field_hold", "name_disagreement", "anchor_disagreement",
                                  "blank_both", "missing_boundary", "unequal_boundary"])
def test_only_same_band_and_full_literal(check, kind):
    cells = ["TEST IMPRESA SRL", "A", "B", "C", "CODE", "05/09/2026"]
    if kind == "field_hold":
        cells[0] = "TEST PEC SRL"
    if kind == "blank_both":
        cells[0] = ""
    boxes, page = grid(cells)
    if kind == "name_disagreement":
        cells[0] = "ALTRO SRL"
    if kind == "anchor_disagreement":
        cells[4] = "DIFFERENT"
    if kind == "missing_boundary":
        boxes[0] = None
    if kind == "unequal_boundary":
        boxes[0] = (0, 0, 50, 35)
    assert check._reading(page, boxes, cells, 0, (4, 5)) == kind


def test_repetition_does_not_inflate_evidence(check):
    assert check._summarise({1: ["blank_both"] * 3, 2: ["name_disagreement", "literal_agreement"]}, 2) == {
        "cards": 2, "occurrences": 5, "outcomes": {"blank_both": 1, "repeat_disagreement": 1}}
    for groups in ({}, {1: []}, {1: ["a"], 2: ["b"]}):
        with pytest.raises(ValueError):
            check._summarise(groups, 1)


def test_card_cannot_move_across_rows_or_dates(check, monkeypatch):
    record = dict(source_key=check.MACERATA, reference_date="2026-08-21",
                  source_row_ordinal=22, source_status="listed", observed_listing_date="2026-05-12")
    blank = dict(position="macerata-listed/2026-08-21/22", name="", form="", identifier="", source_codes=[],
                 status="listed", status_text="listed", listed="2026-05-12", expiry="", application="", sections=[])
    digest = check.companies.digest(check.companies.encode(blank))
    monkeypatch.setattr(check.small_positions, "APPROVED", {(check.MACERATA, "2026-08-21", 22): ("", digest)})
    assert check._target(record)
    assert not check._target(dict(record, observed_listing_date="2026-05-13"))
    assert not check._target(dict(record, source_row_ordinal=23))
    assert not check._target(dict(record, reference_date="2026-09-01"))


def test_failures_isolated_and_logs_redacted(check, monkeypatch, capsys):
    def fail(*_):
        print("PRIVATE")
        raise ValueError("PRIVATE")

    monkeypatch.setattr(check, "_cagliari", fail)
    monkeypatch.setattr(check, "_macerata", lambda *_: check._summarise({i: ["blank_both"] for i in range(8)}, 8))
    result = check.run(None, None, [])
    assert result["macerata"]["cards"] == 8
    assert result["cagliari"] == {"unverified": True}
    assert result["approvals"] == result["publications"] == 0
    assert capsys.readouterr() == ("", "") and "PRIVATE" not in json.dumps(result)
    with pytest.raises(ValueError, match="Archive readback"):
        check._pdf(SimpleNamespace(read_digest_verified=fail), "unused")


def test_cagliari_literal_must_match_each_selected_occurrence(check, monkeypatch):
    payload = b"synthetic"
    digest = check.companies.digest(payload)
    day = "2026-12-13"
    key = check.CAGLIARI
    monkeypatch.setitem(check.december_pairs.PINS, key, (day, len(payload), digest, [1913], {}))
    trial = json.loads((check.FOLDER / "archive_trials/cagliari-2026-12-13.json").read_bytes())
    monkeypatch.setattr(check, "records_digest", lambda _: trial["changes"][key]["records_sha256"])
    monkeypatch.setattr(check, "_target", lambda r: bool(r.get("synthetic_target")))
    code = next(f"1234567800{i}" for i in range(10) if check.companies.valid_number(f"1234567800{i}"))
    record = dict(source_key=key, synthetic_target=True, capture_sha256=digest, reference_date=day,
                  registered_office="OFFICE", secondary_office="", name="ESEMPIO SRL", identifiers=[code],
                  identifier_field_raw=code, observed_listing_date="2026-01-01", observed_expiry_date="2027-01-01",
                  requested_activities=["Sezione 1"], outcome_raw="")
    records = [record] + [{"source_key": key}] * 805
    cells = ["1", "Sez. 01", "ESEMPIO SRL", "OFFICE", "", code, "01/01/2026", "01/01/2027", ""]
    boxes, page = grid(cells)
    other = cells.copy()
    other[5] = "OTHER"
    facts = [(1, cells, boxes, page)] + [(1, other, boxes, page)] * 1912
    monkeypatch.setattr(check, "_facts", lambda *_: iter(facts))
    store = SimpleNamespace(read_digest_verified=lambda _: payload)
    assert check._cagliari(store, records)["outcomes"] == {"literal_agreement": 1}
    with pytest.raises(ValueError, match="section coverage"):
        check._cagliari(store, [dict(record, requested_activities=[])] + records[1:])
    cells[2] = "DIFFERENT"
    with pytest.raises(ValueError, match="Ambiguous"):
        check._cagliari(store, records)


def test_macerata_reproduces_sector_multiplicity_and_vacancies(check, tmp_path, monkeypatch):
    import company_index

    pdf = b"X" * 1733039
    sha = check.companies.digest(pdf)
    monkeypatch.setattr(check, "MC_SHA", sha)
    monkeypatch.setattr(check, "_target", lambda r: r["source_row_ordinal"] <= 8)
    records = [dict(source_key=check.MACERATA, name="", source_row_ordinal=i, capture_sha256=sha,
                    registered_office="OFFICE", identifier_field_raw=f"SYNTHETIC{i}",
                    observed_listing_date="2026-01-02", source_fields=dict(physical_locators=["A", "B"]))
               for i in range(1, 1275)]
    path = tmp_path / "synthetic.json"
    path.write_bytes(check.companies.encode(dict(records=records)))
    monkeypatch.setattr(company_index, "REVIEWED_REGISTRY", check.companies.digest(path.read_bytes()))
    source = dict(sha256=sha, reference_date="2026-08-21", presences=1274, source_key=check.MACERATA)
    monkeypatch.setattr(check.presences, "exports", lambda _: {"presenze.json": json.dumps(dict(series=[source]))})

    def facts(*_):
        ordinal = 0
        for page, count in enumerate(check.macerata_tables._EXPECTED_LISTED_PAGE_ROWS, 1):
            for _ in range(count):
                ordinal = ordinal % 1274 + 1
                cells = ["", "OFFICE", "", "", f"SYNTHETIC{ordinal}", "02/01/2026", "", ""]
                boxes, second = grid(cells)
                if ordinal == 1:
                    boxes[0] = None
                yield page, cells, boxes, second

    monkeypatch.setattr(check, "_facts", facts)
    store = SimpleNamespace(read_digest_verified=lambda _: pdf)
    assert check._macerata(store, path) == dict(cards=8, occurrences=16, outcomes={"missing_boundary": 1, "blank_both": 7})
    records[0]["source_fields"]["physical_locators"].pop()
    path.write_bytes(check.companies.encode(dict(records=records)))
    monkeypatch.setattr(company_index, "REVIEWED_REGISTRY", check.companies.digest(path.read_bytes()))
    with pytest.raises(ValueError, match="section coverage"):
        check._macerata(store, path)
