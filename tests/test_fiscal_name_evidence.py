"""Synthetic source names and layouts only."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from pdfplumber.table import Table
import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_name_evidence
    return fiscal_name_evidence


def grid(cells):
    boxes = [(i * 50, 20, i * 50 + 50, 35) for i in range(len(cells))]
    values = dict(zip(boxes, cells, strict=True))
    page = SimpleNamespace(get_textbox=values.__getitem__, get_drawings=lambda: [],
                           rect=SimpleNamespace(width=500, height=800))
    return boxes, page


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


@pytest.mark.parametrize(("value", "diagnostic"), [
    ("TEST PEC SRL", "mixed_field"), ("TEST VIA ESEMPIO", "address_clue"),
    ("+TEST SRL", "csv_prefix"), ("TEST 12345 SRL", "embedded_value"),
    ("TEST TEL SRL", "whole_form_review"), ("DENOMINAZIONE", "syntax_hold"),
])
def test_whole_field_review_keeps_the_hold(check, value, diagnostic):
    cells = ["1", "Sez. 01", value, "OFFICE", "", "CODE", "05/09/2026", "05/09/2027", ""]
    boxes, page = grid(cells)
    page.get_drawings = lambda: [dict(type="s", items=[("re", boxes[2], 1)])]
    result = check._diagnose(page, boxes, cells, 2, (5, 6, 7), Table(page, boxes))
    assert result == ("field_hold", diagnostic, "four_rules")
    assert value not in json.dumps(result) and cells[2] == value


@pytest.mark.parametrize("kind", ["multiple_bands", "vertical_offset", "no_enclosure", "column_span"])
def test_merged_and_missing_name_rectangles_are_never_read(check, kind):
    cells = ["", "OFFICE", "", "", "CODE", "05/09/2026", "05/09/2027", ""]
    boxes, page = grid(cells)
    top = [(x, 5, u, 20) for x, _, u, _ in boxes]
    lower = boxes[1:]
    if kind == "multiple_bands":
        top[0] = (0, 5, 50, 35)
    if kind == "vertical_offset":
        top[0] = (0, 12, 50, 35)
    if kind == "column_span":
        lower[0] = (0, 20, 100, 35)
    table = Table(page, top + lower)
    original = page.get_textbox

    def anchor_only(box):
        assert box in boxes[4:7]
        return original(box)

    page.get_textbox = anchor_only
    page.get_drawings = lambda: [dict(type="s", items=[("re", (0, 5, 50, 35), 1)])]
    result = check._diagnose(page, table.rows[-1].cells, cells, 0, (4, 5, 6), table)
    assert result.diagnostic == kind and result.perimeter == "top_unproven"
    assert result.outcome == ("unequal_boundary" if kind == "column_span" else "missing_boundary")


def test_unproven_anchor_stops_even_when_name_has_its_own_box(check):
    cells = ["TEST SRL", "", "", "", "CODE", "05/09/2026", "05/09/2027", ""]
    boxes, page = grid(cells)
    table = Table(page, boxes.copy())
    boxes[5] = None
    assert check._diagnose(page, boxes, cells, 0, (4, 5, 6), table).diagnostic == "anchor_open"
    boxes[5] = (250, 19, 300, 35)
    assert check._diagnose(page, boxes, cells, 0, (4, 5, 6), table).diagnostic == "anchor_span"
    boxes[5] = table.cells[5]
    cells[5] = "06/09/2026"
    assert check._diagnose(page, boxes, cells, 0, (4, 5, 6), table).diagnostic == "anchor_unconfirmed"
    page.rect.width = 399
    with pytest.raises(ValueError, match="Column geometry"):
        check._diagnose(page, boxes, cells, 0, (4, 5, 6), table)


def test_perimeter_needs_all_four_drawn_sides_without_large_gaps(check):
    items = [("l", (0, 35), (0, 20)), ("l", (50, 20), (50, 35))]
    paths = [dict(type="s", items=items), dict(type="f", items=[("re", (0, 20, 50, 35), 1)]),
             dict(type="s", stroke_opacity=0, items=[("re", (0, 20, 50, 35), 1)])]
    page = SimpleNamespace(get_drawings=lambda: paths)
    box = (0, 20, 50, 35)
    assert check._perimeter(page, box) == "both_rules_unproven"
    paths.append(dict(type="f", items=[("re", (0, 19.8, 50, 20.2), 1)]))
    items.extend([("l", (0, 35), (20, 35)), ("l", (50, 35), (21, 35))])
    assert check._perimeter(page, box) == "bottom_unproven"
    items.append(("l", (20, 35), (21, 35)))
    assert check._perimeter(page, box) == "four_rules"


@pytest.mark.parametrize(("light", "diagnostic"), [(159, "blank_ink_review"), (160, "blank_no_dark_marks")])
def test_image_signal_only_inside_proven_blank(check, monkeypatch, light, diagnostic):
    class Rect:
        def __init__(self, value):
            assert value == (0, 20, 50, 35)

        def __add__(self, inset):
            assert inset == (2, 2, -2, -2)
            return SimpleNamespace(is_empty=False, width=46, height=11)

    def pixmap(*, clip, dpi, colorspace, alpha):
        assert (clip.width, clip.height, dpi, colorspace, alpha) == (46, 11, 144, "gray", False)
        return SimpleNamespace(samples=bytes([255, light, 255]))

    monkeypatch.setitem(sys.modules, "fitz", SimpleNamespace(Rect=Rect, csGRAY="gray"))
    cells = ["", "OFFICE", "", "", "CODE", "05/09/2026", "05/09/2027", ""]
    boxes, page = grid(cells)
    page.get_drawings = lambda: [dict(type="s", items=[("re", boxes[0], 1)])]
    page.get_pixmap = pixmap
    result = check._diagnose(page, boxes, cells, 0, (4, 5, 6), Table(page, boxes))
    assert result == ("blank_both", diagnostic, "four_rules")


def test_repetition_does_not_inflate_evidence(check):
    readings = {1: [check._Reading("blank_both", "blank_ink_review", "four_rules")] * 3,
                2: [check._Reading("name_disagreement", "name_disagreement", "side_unproven"),
                    check._Reading("literal_agreement", "literal_agreement", "four_rules")]}
    assert check._summarise(readings, 2) == {
        "cards": 2, "occurrences": 5, "outcomes": {"blank_both": 1, "repeat_disagreement": 1},
        "occurrence_checks": {"blank_ink_review": 3, "name_disagreement": 1, "literal_agreement": 1},
        "vector_perimeters": {"four_rules": 4, "side_unproven": 1}}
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
    blank = check._Reading("blank_both", "blank_ink_review", "four_rules")
    monkeypatch.setattr(check, "_macerata", lambda *_: check._summarise({i: [blank] for i in range(8)}, 8))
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
                  requested_activities=["Sezione 1"], outcome_raw="",
                  source_fields=dict(sections=["Sezione 1"], listing_date_raw_variants=["01/01/2026"],
                                     expiry_date_raw_variants=["01/01/2027"]))
    records = [record] + [{"source_key": key}] * 805
    cells = ["1", "Sez. 01", "ESEMPIO SRL", "OFFICE", "", code, "01/01/2026", "01/01/2027", ""]
    boxes, page = grid(cells)
    table = Table(page, boxes)
    facts = [(1, cells, boxes, page, table)]
    for s, n in enumerate(check.december_pairs.SECTORS, 1):
        for i in range(2 if s == 1 else 1, n + 1):
            other = [str(i), f"Sez. {s:02d}", *cells[2:5], "OTHER", *cells[6:]]
            facts.append((1, other, boxes, page, table))
    monkeypatch.setattr(check, "_facts", lambda *_: iter(facts))
    store = SimpleNamespace(read_digest_verified=lambda _: payload)
    assert check._cagliari(store, records)["outcomes"] == {"literal_agreement": 1}
    with pytest.raises(ValueError, match="section coverage"):
        check._cagliari(store, [dict(record, requested_activities=[])] + records[1:])
    facts[1], facts[2] = facts[2], facts[1]
    with pytest.raises(ValueError, match="section coverage"):
        check._cagliari(store, records)
    facts[1], facts[2] = facts[2], facts[1]
    cells[6] = "1/1/2026"
    with pytest.raises(ValueError, match="Ambiguous"):
        check._cagliari(store, records)
    cells[6] = "01/01/2026"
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
                    secondary_office="", outcome_raw="", observed_expiry_date="2027-01-02",
                    observed_listing_date="2026-01-02",
                    source_fields=dict(physical_locators=[], in_aggiornamento="",
                                       listing_date_raw_variants=["02/01/2026"],
                                       expiry_date_raw_variants=["02/01/2027"]))
               for i in range(1, 1275)]
    path = tmp_path / "synthetic.json"
    source = dict(sha256=sha, reference_date="2026-08-21", presences=1274, source_key=check.MACERATA)
    monkeypatch.setattr(check.presences, "exports", lambda _: {"presenze.json": json.dumps(dict(series=[source]))})

    def save():
        path.write_bytes(check.companies.encode(dict(records=records)))
        monkeypatch.setattr(company_index, "REVIEWED_REGISTRY", check.companies.digest(path.read_bytes()))

    facts_list = []
    # Synthetic order with the observed multiplicities 4 + 2 + 2 + 5.
    order = [*range(1, 1275), *range(9, 885)]
    order[1300:1303] = [1, 2, 3]
    order[1550] = order[1800] = 1
    sequence = iter(order)
    for page, count in enumerate(check.macerata_tables._EXPECTED_LISTED_PAGE_ROWS, 1):
        if (page - 1) % 5 == 0:
            section = check.macerata_tables._EXPECTED_SECTIONS[(page - 1) // 5]
            facts_list.append((page, [section] + [""] * 7, None, None, None))
        for _ in range(count):
            ordinal = next(sequence)
            records[ordinal - 1]["source_fields"]["physical_locators"].append(f"page {page}; {section}")
            cells = ["", "OFFICE", "", "", f"SYNTHETIC{ordinal}", "02/01/2026", "02/01/2027", ""]
            boxes, second = grid(cells)
            table = Table(second, boxes.copy())
            if ordinal == 1:
                boxes[0] = None
            facts_list.append((page, cells, boxes, second, table))

    def facts(*_):
        yield from facts_list

    monkeypatch.setattr(check, "_facts", facts)
    store = SimpleNamespace(read_digest_verified=lambda _: pdf)
    save()
    assert check._macerata(store, path) == dict(
        cards=8, occurrences=13, outcomes={"missing_boundary": 1, "blank_both": 7},
        occurrence_checks={"incomplete_box": 4, "blank_both": 9}, vector_perimeters={"side_unproven": 13})
    records[0]["source_fields"]["physical_locators"].reverse()
    save()
    with pytest.raises(ValueError, match="section coverage"):
        check._macerata(store, path)
    records[0]["source_fields"]["physical_locators"].reverse()
    records[-1]["source_fields"]["physical_locators"][0] += " changed"
    save()
    with pytest.raises(ValueError, match="section coverage"):
        check._macerata(store, path)
    records[-1]["source_fields"]["physical_locators"][0] = (
        records[-1]["source_fields"]["physical_locators"][0].removesuffix(" changed"))
    records[1]["source_fields"]["expiry_date_raw_variants"] = ["2/1/2027"]
    save()
    with pytest.raises(ValueError, match="Macerata observation"):
        check._macerata(store, path)
    records[1]["source_fields"]["expiry_date_raw_variants"] = ["02/01/2027"]
    records[0]["source_fields"]["physical_locators"].pop()
    save()
    with pytest.raises(ValueError, match="section coverage"):
        check._macerata(store, path)
