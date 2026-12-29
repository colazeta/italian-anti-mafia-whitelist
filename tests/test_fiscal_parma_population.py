"""Synthetic evidence only. No private originals, credentials or live lookups."""
from contextlib import nullcontext
from hashlib import sha256
import json
import logging
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_parma_population
    return fiscal_parma_population


HEADER = ("Sezione", "Ragione sociale", "Sede legale", "C.F. P.IVA", "Presentazione istanza", "Esito")
LISTED = HEADER[:4] + ("Data iscrizione", "Data scadenza")
ROW = ("Sezione I", "TEST RISERVATO", "SEDE TEST", "VALORE TEST", "04/09/2026", "accolta")


def observe(grid, cells, profile=None, change=None):
    boxes = [(i * 50, 0, (i + 1) * 50, 20) for i in range(len(cells))]
    values = dict(zip(boxes, cells, strict=True))
    if change == "missing":
        boxes[2] = None
    elif change == "merged":
        boxes[2] = (100, 0, 150, 40)
    elif change == "shift":
        boxes[2] = (90, 0, 150, 20)
    elif change == "different":
        values[boxes[1]] = "ALTRO"
    elif change == "spacing":
        values[boxes[1]] = cells[1].replace(" ", "")
    return grid.observe(0, 0, cells, boxes, values.__getitem__, profile)


def sample(audit):
    grid = audit._Grid(text=["TEST RISERVATO"])
    profile = observe(grid, HEADER)
    for row in (ROW, ("Sezione II", *ROW[1:]), ROW, (*ROW[:2], "ALTRA SEDE", *ROW[3:])):
        observe(grid, row, profile)
    return grid


def test_selected_bindings_and_comparison_are_different_scopes(audit):
    before, after = audit._PAIRS
    assert before[0] == "selected" and after[0] == "candidate"
    assert before[1] != after[1] and after[4] == audit.november.PINS
    cfg = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())
    source, = [s for s in cfg["sources"] if s["source_key"] == "parma-operational"]
    assert source["population_scope"] == "operational_mixed"
    assert before[4][0][1:] == (source["resource_url"], source["sha256"], 1476569,
                                source["reference_date"])
    assert audit._SELECTED[:3] == (source["expected_sector_rows"], source["expected_source_rows"], 1886)
    assert len({p[2] for pair in audit._PAIRS for p in pair[4]}) == 4
    assert sum(pair[3] + sum(p[3] for p in pair[4]) for pair in audit._PAIRS) == 5582754


@pytest.mark.parametrize("text,expected", [
    ("Elenco iscritte aggiornato al 13 novembre 2026", True),
    ("Elenco iscritte al 13/11/2026", True),
    ("Elenco iscritte - edizione del 13.11.2026", True),
    ("Elenco imprese richiedenti aggiornato al 13 novembre 2026", False),
    ("Elenco iscritte e richiedenti al 13/11/2026", False),
    ("Elenco iscritte aggiornato al 12/11/2026", False),
    ("Elenco iscritte aggiornato al 13/11/2026 e 14/11/2026", False),
    ("Elenco iscritte prot. del 13 novembre 2026", False),
    ("Elenco iscritte del 13 novembre 2026", False),
    ("Elenco iscritte aggiornato al 13 novembre 2026.pdf", False),
    ("elenco-white-list-iscritte-13-novembre-2026.pdf", False),
])
def test_no_edition_from_filename_protocol_bare_or_conflicting_date(audit, text, expected):
    assert audit._explicit(text, "listed", "2026-11-13") is expected


@pytest.mark.parametrize("change", ["missing", "merged", "shift", "different", "spacing"])
def test_ambiguous_second_reading_cannot_contribute_to_role_overlap(audit, change):
    grid = audit._Grid()
    profile = observe(grid, HEADER)
    assert profile == "application"
    observe(grid, ROW, profile, change)
    assert not grid.composite and grid.counts["sector_reading_holds"] == 1
    assert audit._compare(grid, grid, False)["shared_exact_memberships"] is None
    assert not audit._compare(grid, grid, False)["both_grid_readings_exact"]


@pytest.mark.parametrize("change", ["header", "unlabelled", "mixed_date", "blank", "calendar",
                                     "malformed", "short", "no_section", "wrong_expiry"])
def test_uncertain_or_incompatible_rows_are_held(audit, change):
    grid = audit._Grid()
    profile = observe(grid, HEADER)
    row = list(ROW)
    if change == "header":
        profile = observe(grid, HEADER, change="different")
    elif change == "unlabelled":
        profile = observe(grid, (*HEADER[:3], "TEL.", *HEADER[4:]))
    elif change == "mixed_date":
        row[5] = "03/10/2027"
    elif change == "blank":
        row[2] = ""
    elif change == "calendar":
        row[4] = "31/02/2026"
    elif change == "malformed":
        row[4] = "4 settembre"
    elif change == "short":
        row.pop()
    elif change == "no_section":
        row[0] = "Allegato"
    else:
        profile = observe(grid, LISTED)
    observe(grid, tuple(row), profile)
    assert not grid.composite


def test_equal_text_or_overlapping_fields_cannot_substitute_for_exact_memberships(audit, monkeypatch):
    old = sample(audit)
    assert old.projection()[:3] == (4, 2, 3)
    monkeypatch.setattr(audit, "_SELECTED", old.projection())
    other = sample(audit)
    assert audit._compare(old, other, True)["selected_groups_counted_once"] == 2
    other.memberships.reverse()
    assert audit._compare(old, other, True)["selected_groups_counted_once"] is None
    new = audit._Grid(text=old.text)
    profile = observe(new, LISTED)
    for _ in range(3):
        observe(new, ROW[:5] + ("04/09/2027",), profile)
    result = audit._compare(old, new, False)
    assert result["same_page_text"] and not result["same_physical_grid"]
    assert not result["same_ordered_memberships"]
    assert result["shared_exact_sector_tuples"] == 1 and result["shared_exact_memberships"] == 2
    assert "selected_groups_counted_once" not in result


def test_changed_column_contract_cannot_inherit_a_previous_header(audit):
    grid = audit._Grid()
    profile = observe(grid, HEADER)
    profile = observe(grid, ("Diverse colonne",), profile)
    observe(grid, ROW, profile)
    assert not grid.composite and grid.counts["sector_header_holds"] == 1


@pytest.mark.parametrize("change", ["none", "shifted", "rotation", "pages", "other_date", "contradiction"])
def test_both_page_readers_must_agree_on_geometry_and_date(audit, monkeypatch, change):
    title = "Prefettura di Parma Elenco iscritte aggiornato al 13 novembre 2026"
    records = [HEADER, ROW]
    boxes = [[(i * 50, top, i * 50 + 50, top + 20) for i in range(6)] for top in (30, 50)]
    table = SimpleNamespace(bbox=(0, 30, 300, 70), extract=lambda: records,
                            rows=[SimpleNamespace(cells=rects) for rects in boxes])
    first = SimpleNamespace(width=300, height=100, extract_text=lambda: title, close=lambda: None,
                            crop=lambda box: SimpleNamespace(extract_text=lambda: title),
                            find_tables=lambda: [table])
    width = 299 if change == "shifted" else 300
    second = SimpleNamespace(rotation=90 if change == "rotation" else 0,
                             rect=SimpleNamespace(width=width, height=100))
    values = {box: value for rects, row in zip(boxes, records) for box, value in zip(rects, row)}
    values[(0, 0, 300, 30)] = title if change != "contradiction" else "ALTRO"
    monkeypatch.setattr(audit, "_reader", lambda other: values.__getitem__)
    monkeypatch.setitem(sys.modules, "pdfplumber", SimpleNamespace(
        open=lambda stream: nullcontext(SimpleNamespace(pages=[first]))))
    monkeypatch.setitem(sys.modules, "pymupdf", SimpleNamespace(
        open=lambda **kw: nullcontext([second] * (2 if change == "pages" else 1))))
    if change in {"rotation", "shifted", "pages"}:
        with pytest.raises(ValueError):
            audit._inspect(b"fake", "listed", "2026-11-13")
        return
    day = "2026-09-05" if change == "other_date" else "2026-11-13"
    grid = audit._inspect(b"fake", "listed", day)
    assert grid.dated_heading == (change == "none")
    assert grid.counts["agreed_grid_rows"] == 2 and len(grid.composite) == 1


def test_character_boxes_separate_touching_columns_and_line_breaks(audit):
    def line(top):
        chars = [{"c": c, "bbox": (i, top, i + 1, top + 1)} for i, c in enumerate("ABCD")]
        return {"spans": [{"chars": chars}]}

    raw = {"blocks": [{"type": 1}, {"type": 0, "lines": [line(0), line(1)]}]}
    page = SimpleNamespace(get_textpage=lambda: SimpleNamespace(extractRAWDICT=lambda: raw))
    read = audit._reader(page)
    assert read((0, 0, 2, 1)) == "AB"
    assert read((2, 0, 4, 2)) == "CD\nCD"
    assert read((0, 2, 4, 3)) == ""


@pytest.mark.parametrize("change", ["none", "sha", "length", "not_pdf", "duplicate", "swapped",
                                     "missing", "provider", "parser", "partial", "role_only"])
def test_bounded_private_entrypoint_never_writes_or_leaks(audit, monkeypatch, capsys, change):
    blobs = {}
    calls = []

    def register(raw):
        digest = sha256(raw).hexdigest()
        blobs[digest] = raw
        return digest, len(raw)

    def pair(label):
        roles = ["iscritte", "richiedenti"]
        if change == "swapped":
            roles.reverse()
        pins, anchors = [], []
        for i, role in enumerate(("listed", "applicant")):
            path = "/" + label + role + ".pdf"
            data = (b"%PDF-" + path.encode()) if change != "not_pdf" else path.encode()
            digest, size = register(data)
            pins.append((role, audit.HOST + path, digest, size, "2026-11-13"))
            date = "" if change == "role_only" else " al 13 novembre 2026"
            anchors.append(f'<a href="{path}">Imprese {roles[i]}{date}</a>')
        if change == "duplicate":
            anchors.append(anchors[0])
        elif change == "missing":
            anchors.pop()
        return (label, "a" * 40, *register("".join(anchors).encode()), pins)

    class Store:
        def read_digest_verified(self, key):
            calls.append(key)
            if change == "provider":
                raise OSError("TEST RISERVATO")
            value = blobs[key]
            if change == "sha" or (change == "partial" and len(calls) == 2):
                return value[:-1] + b"!"
            if change == "length":
                return value + b"!"
            return value

    def reader(raw, role, day):
        print("TEST RISERVATO")
        if change == "parser":
            raise SystemExit("TEST RISERVATO")
        return sample(audit)

    monkeypatch.setattr(audit, "_PAIRS", (pair("selected"), pair("candidate")))
    monkeypatch.setattr(audit, "_SELECTED", sample(audit).projection())
    monkeypatch.setattr(audit, "_inspect", reader)
    prior = logging.root.manager.disable
    result = audit.run(Store())
    assert len(calls) == len(set(calls)) == 6 and logging.root.manager.disable == prior
    assert not result["population_complete"] and not result["source_edition_approved"]
    assert result["archive_writes"] == result["postgresql_writes"] == result["publications"] == 0
    assert "TEST RISERVATO" not in json.dumps(result) and capsys.readouterr() == ("", "")
    if change in {"sha", "length", "not_pdf", "provider", "parser", "partial"}:
        assert result["selected"]["comparison"] is None
    if change in {"duplicate", "swapped", "missing"}:
        assert result["selected"]["verified_role_anchors"] < 2
        assert not result["selected"]["comparison"]["selected_pair_crosschecked"]
    if change in {"none", "partial", "role_only"}:
        assert result["candidate"]["verified_role_anchors"] == 2
        assert result["candidate"]["listed"]["explicit_date_on_anchor"] == (change != "role_only")
        assert not result["candidate"]["comparison"]["separate_column_profiles"]
    if change == "none":
        assert result["selected"]["comparison"]["selected_pair_crosschecked"]
