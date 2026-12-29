"""Synthetic-only tests for private PDF position refinement."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace as Obj

import pytest

from test_reviewed_publication_isolation import script
from test_venezia_intake import _pdf


@pytest.fixture
def worker():
    return script("fiscal_grid_anchors")


HEADER = ("Ragione sociale", "Sede", "Altra", "Codice fiscale", "Data iscrizione", "Data scadenza", "Note", "")
FIRST = ("PROVA A", "LUOGO", "", "00000000000", "01/01/2026", "01/01/2027", "", "")
SECOND = ("PROVA B", "LUOGO", "", "99999999999", "02/01/2026", "02/01/2027", "", "")
LISTED = "brindisi-listed"


def _cfg(key):
    path = Path(__file__).resolve().parents[1] / "data/publication/multi_prefecture_pilot.json"
    return next(c for c in json.loads(path.read_bytes())["sources"] if c["source_key"] == key)


def _review(monkeypatch, reader, *markers):
    counts = dict(markers)
    monkeypatch.setattr(reader, "_EXPECTED_SECTION_MARKERS", tuple(
        (i, label) for i, label in enumerate(counts, 1)))
    monkeypatch.setattr(reader, "_EXPECTED_SECTOR_COUNTS", counts)
    monkeypatch.setattr(reader, "_EXPECTED_SECTOR_ROWS", sum(counts.values()))
    monkeypatch.setattr(reader, "_EXPECTED_SECTOR_STATUS_COUNTS", Counter(listed=sum(counts.values())))


@pytest.fixture
def sample(worker, tmp_path, monkeypatch):
    body = _pdf(rows=[FIRST, SECOND], title="Sezione I", header=HEADER)
    path = tmp_path / "synthetic.pdf"
    path.write_bytes(body)
    _review(monkeypatch, worker.brindisi, ("I", 2))
    digest = sha256(body).hexdigest()
    pin = worker.table_positions.EDITIONS[LISTED]._replace(count=2, sha=digest)
    monkeypatch.setitem(worker.table_positions.EDITIONS, LISTED, pin)
    cfg = dict(_cfg(LISTED), expected_source_rows=2, sha256=digest)
    selected, existing = [], {}
    for i, row in enumerate((SECOND, FIRST), 1):
        # Even the record locator order is the reverse of the physical PDF.
        locator = f"synthetic-{i}"
        selected.append(dict(
            source_key=LISTED, authority_key=pin.authority, register_key=pin.register,
            reference_date=pin.day, population_scope=pin.role,
            record_locator=locator, capture_sha256=digest, parser_name=pin.parser,
            parser_version="1", source_row_ordinal=i, name=row[0], registered_office=row[1],
            secondary_office=row[2], identifier_field_raw=row[3],
            source_status="listed", outcome_raw=row[6],
            source_fields=dict(sections=["Sezione 1"], listing_date_raw_variants=[row[4]],
                               expiry_date_raw_variants=[row[5]])))
        existing[locator] = dict(precision="page", positions=["p1"], rule="source-replay-v1",
                                 capture_sha256=digest, parser=pin.parser, version="1")
    monkeypatch.setitem(worker.SOURCES, LISTED, worker.Profile(1, worker._ROW, worker.records_digest(selected)))
    return path, cfg, selected, existing


def test_eight_reviewed_profiles(worker):
    assert set(worker.SOURCES) == worker.table_positions.TABLE_PAGE_ONLY
    assert sum(worker.table_positions.EDITIONS[k].count for k in worker.SOURCES) == 2101
    for key, profile in worker.SOURCES.items():
        pin = worker.table_positions.EDITIONS[key]
        assert pin.matches(_cfg(key))
        assert len(bytes.fromhex(profile.records_sha)) == 32
        assert profile.rule.isascii() and len(profile.rule) <= 64


def test_vector_pdf_uses_literal_content_and_counts_header(worker, sample):
    before = deepcopy(sample)
    result = worker.refine(*sample)
    assert sample == before
    for key, index in (("synthetic-1", 3), ("synthetic-2", 2)):
        assert result[key] == dict(sample[3][key], precision="row", rule=worker._ROW,
                                   positions=[f"p1:t1:r{index}"])
    path, cfg, rows, base = sample
    assert result == worker.refine(path, cfg, list(reversed(rows)), base)


@pytest.mark.parametrize("change", ["bytes", "selection", "role", "parser", "scope", "digest", "position",
                                     "precision", "duplicate-page", "foreign", "row", "page", "rule"])
def test_integrity_blocks_before_return(worker, sample, change, monkeypatch):
    path, cfg, selected, existing = sample
    base = existing["synthetic-1"]
    if change == "bytes":
        path.write_bytes(path.read_bytes() + b" ")
    elif change == "selection":
        selected[0]["name"] = "DIVERSA"
    elif change == "role":
        cfg["population_scope"] = "applicant"
    elif change == "parser":
        base["parser"] = "other"
    elif change == "scope":
        cfg["source_key"] = "brindisi-applicants"
    elif change == "digest":
        base["capture_sha256"] = "0" * 64
    elif change == "position":
        base["positions"] = ["p0"]
    elif change == "precision":
        base["precision"] = "row"
    elif change == "duplicate-page":
        base["positions"] *= 2
    elif change == "foreign":
        existing["foreign"] = base
    elif change == "row":
        selected[0]["name"] = "MISMATCH"
        monkeypatch.setitem(worker.SOURCES, LISTED, worker.Profile(1, worker._ROW, worker.records_digest(selected)))
    elif change == "page":
        monkeypatch.setitem(worker.SOURCES, LISTED, worker.Profile(2, worker._ROW, worker.records_digest(selected)))
    elif change == "rule":
        base["rule"] = "other"
    with pytest.raises(worker.ReplayMismatch):
        worker.refine(*sample)


def test_private_failure_has_no_row_material(worker, sample, monkeypatch, capsys):
    def fail(*args):
        print("PRIVATO")
        raise ValueError("PRIVATO")
    monkeypatch.setattr(worker, "_sector_rows", fail)
    with pytest.raises(worker.ReplayMismatch) as error:
        worker.refine(*sample)
    assert "PRIVATO" not in str(error.value)
    assert capsys.readouterr() == ("", "")


def test_all_sector_memberships_required_including_same_page(worker):
    lookup = {"a": (("unique",), ("p1", "p2"))}
    base = {"a": {"positions": ["p1", "p2"], "precision": "page"}}
    members = [(1, "p1:t1:r2"), (1, "p1:t2:r3"), (2, "p2:t1:r1")]
    def check(points):
        return worker._join(lookup, [(("unique",), points)], base, worker._ROW)
    assert check(members)["a"]["positions"] == [pos for _, pos in members]
    for i, (page, _) in enumerate(members):
        assert check(members[:i] + [(page, None)] + members[i + 1:]) == base
    for invalid in [members[::-1], members[:-1], members + [members[1]], members + [(1, "p3:t1:r1")]]:
        with pytest.raises(worker.ReplayMismatch):
            check(invalid)
    with pytest.raises(worker.ReplayMismatch):
        worker._join(lookup, [], base, worker._ROW)


@pytest.mark.parametrize("p", [1, 2])
def test_identical_contents_never_resolved_by_page_or_ordinal(worker, p):
    lookup = {"a": (("same",), ("p1",)), "b": (("same",), (f"p{p}",))}
    base = {k: {"positions": list(pages), "precision": "page"} for k, (_, pages) in lookup.items()}
    evidence = [(("same",), [(1, "p1:t1:r2")]), (("same",), [(p, f"p{p}:t1:r3")])]
    assert worker._join(lookup, evidence, base, worker._ROW) == base


def _sector_page(label, *rows):
    return Obj(extract_text=lambda: f"Sezione {label}",
               find_tables=lambda: [Obj(extract=lambda: [HEADER, *rows])], close=lambda: None)


@pytest.mark.parametrize("batch", ["brindisi", "bat"])
def test_sector_group_keeps_both_pages_and_full_physical_indices(worker, monkeypatch, batch):
    reader = getattr(worker, batch)
    _review(monkeypatch, reader, ("I", 1), ("II", 1))
    key = LISTED if reader is worker.brindisi else "barletta-andria-trani-listed"
    pdf = Obj(pages=[_sector_page("I", FIRST), _sector_page("II", ("",), FIRST)])
    [(content, positions)] = worker._sectors(pdf, key)
    assert content[6] == ("Sezione 1", "Sezione 2")
    assert positions == [(1, "p1:t1:r2"), (2, "p2:t1:r3")]


def test_bat_continuation_does_not_promote_adjacent_or_corrupt_later_index(worker, monkeypatch):
    _review(monkeypatch, worker.bat, ("I", 2))
    pdf = Obj(pages=[_sector_page("I", FIRST),
                     _sector_page("", ("FRAMMENTO",), SECOND)])
    [(a, points), (b, next_points)] = worker._sectors(pdf, "barletta-andria-trani-listed")
    assert a[0] == "PROVA A FRAMMENTO" and points == [(1, None)]
    assert b[0] == "PROVA B" and next_points == [(2, "p2:t1:r3")]


def test_duplicate_section_blocks_group(worker, monkeypatch):
    _review(monkeypatch, worker.brindisi, ("I", 2))
    [(_, points)] = worker._sectors(Obj(pages=[_sector_page("I", FIRST, FIRST)]), LISTED)
    assert points == [(1, None), (1, None)]


def test_bat_administrative_words_in_candidate_never_promoted(worker, monkeypatch):
    _review(monkeypatch, worker.bat, ("I", 1))
    pdf = Obj(pages=[_sector_page("I", ("Ragione sociale", *FIRST[1:]))])
    [(_, points)] = worker._sectors(pdf, "barletta-andria-trani-listed")
    assert points == [(1, None)]


@pytest.mark.parametrize("label, rows", [("II", [FIRST]), ("I", [FIRST, SECOND]), ("I", [])])
def test_sector_denominators_lock_sections_and_markers(worker, monkeypatch, label, rows):
    _review(monkeypatch, worker.brindisi, ("I", 1))
    with pytest.raises(worker.ReplayMismatch):
        list(worker._sectors(Obj(pages=[_sector_page(label, *rows)]), LISTED))


def test_group_by_name_or_conflicting_offices_cannot_identify_members(worker, monkeypatch):
    _review(monkeypatch, worker.brindisi, ("I", 1), ("II", 1))
    no_id = (*FIRST[:3], "", *FIRST[4:])
    for one, two in [(no_id, no_id), (FIRST, (FIRST[0], "ALTRO", *FIRST[2:]))]:
        [(_, points)] = worker._sectors(Obj(pages=[_sector_page("I", one), _sector_page("II", two)]), LISTED)
        assert points == [(1, None), (2, None)]


def _word(text, x, y, length=20):
    return dict(text=text, x0=x, x1=x + length, top=y, bottom=y + 8)


def test_firenze_blank_office_retained_and_crossing_date_kept_at_page(worker):
    headers = [_word(s, x, 20) for s, x in zip(("Sede", "Codice", "Data", "Esito"), (320, 400, 620, 740))]
    words = headers + [_word("PROVA", 50, 60), _word("00000000000", 430, 60), _word("01/01/2026", 650, 60)]
    page = Obj(width=842, height=595, extract_words=lambda **kw: words)
    [(content, positions)] = worker._firenze(page, 4)
    assert content == ("PROVA", "", "00000000000", "01/01/2026", "")
    assert positions == [(4, "p4:x650000-670000:y60000-68000")]
    words[-1]["x1"] = 745
    assert list(worker._firenze(page, 4))[0][1] == [(4, None)]
    words[-1]["x1"] = 850
    with pytest.raises(worker.ReplayMismatch):
        worker._box(page, "p4", words[-1])


def test_applicant_bands_align_real_rows_after_header_and_empty_row(worker):
    words = [_word("PROVA", 40, 100), _word("LUOGO", 180, 100),
             _word("00000000000", 360, 100), _word("SEZ I", 490, 100)]
    table = Obj(rows=[Obj(bbox=(20, i, 820, i + 30)) for i in [30, 60, 90]],
                extract=lambda: [HEADER, ("",), ("PROVA", "00000000000")])
    page = Obj(width=842, extract_words=lambda **kw: words, find_tables=lambda: [table])
    [(content, positions)] = worker._brindisi_applicants(page, 2)
    assert content == ("PROVA", "LUOGO", "00000000000", "SEZ I", (), "richiedente iscrizione")
    assert positions == [(2, "p2:t1:r3")]
    table.extract = lambda: [HEADER, ("",), ("PROVA", "99999999999")]
    assert list(worker._brindisi_applicants(page, 2)) == [(content, [(2, None)])]
    words.append(_word("AMBIGUO", 260, 100))
    with pytest.raises(worker.ReplayMismatch):
        list(worker._brindisi_applicants(page, 2))


def test_cremona_preserves_header_and_empty_rows_and_case_of_flags(worker):
    grid = [["N.", "Ragione Sociale", "Sede legale", "Codice Fiscale", "Data iscrizione", "", "N O T E"],
            ["", "", "", "Partita IVA", "", "", ""], [None] * 17,
            ["1", "PROVA", "LUOGO", "00000000000", "01/01/2026", "01/01/2027", "", "x", "X"] + [""] * 8]
    page = Obj(extract_tables=lambda: [grid])
    [(content, positions)] = worker._cremona(page, 1)
    assert content[5] == ("I", "II") and content[-1].startswith("1:x 2:X 3:-")
    assert positions == [(1, "p1:t1:r4")]
    grid[-1][7] = "?"
    with pytest.raises(RuntimeError):
        list(worker._cremona(page, 1))


def _text_page(worker, text):
    tuples = [(c, _word(c, i, 30, length=1)) for i, c in enumerate(text)]
    mapping = worker.pdfplumber.utils.text.TextMap(tuples, "ttb", "ltr")
    return Obj(width=842, height=595, get_textmap=lambda **kw: mapping, close=lambda: None)


@pytest.mark.parametrize("role, block", [
    ("applicants", "Azienda: PROVA Sede legale: LUOGO Codice fiscale: 00000000000 "
     "Data Presentazione Istanza: 01/01/2026 ESITO: Istruttoria ESITO note aggiuntive: Lista attività: SEZ I"),
    ("listed", "Ragione Sociale: PROVA CODICE FISCALE: 00000000000\nIndirizzo: LUOGO "
     "DATA PROVVEDIMENTO - 01/01/2026 - 01/01/2027 STATO: Iscritto\nLista attività: SEZ I"),
])
def test_ascoli_label_coordinates_need_complete_block_on_same_page(worker, role, block):
    cfg = _cfg("ascoli-piceno-" + role)
    header = "Aggiornato al 11/08/2026\n"
    page = _text_page(worker, header + block)
    [(content, points)] = worker._ascoli(Obj(pages=[page]), cfg)
    assert content[0] == "PROVA" and content[-1] == "SEZ I"
    start = len(header) * 1000
    end = start + (block.index(":") + 1) * 1000
    assert points == [(1, f"p1:x{start}-{end}:y30000-38000")]
    split = [_text_page(worker, header + block[:-5]), _text_page(worker, block[-5:])]
    assert list(worker._ascoli(Obj(pages=split), cfg)) == [(content, [(1, None)])]


def test_asti_real_date_anchor_and_virtual_pending_never_confused(worker):
    data = [["Sezione I PROVA"], ["Ragione Sociale"], ["01/01/2026"], ["In istruttoria"]]
    table = Obj(bbox=(10, 10, 830, 130), extract=lambda: data,
                rows=[Obj(cells=[(10, i, 830, i + 30)]) for i in (10, 40, 70, 100)])
    words = [_word(s, x, y) for y in (80, 110)
             for s, x in (("PROVA", 30), ("LUOGO", 170), ("00000000000", 405))]
    words.extend([_word("01/01/2026", 515, 80), _word("In istruttoria", 700, 110)])
    tables = [table]
    page = Obj(width=842, height=595, find_tables=lambda: tables, extract_words=lambda **kw: words)
    [(a, first), (b, pending)] = worker._asti_page(page, 7)
    assert a["listing_date"] == "01/01/2026" and first == "p7:t1:x515000-535000:y80000-88000"
    assert b["source_status"] == "pending" and pending is None
    tables.append(table)
    with pytest.raises(worker.ReplayMismatch):
        list(worker._asti_page(page, 7))


def test_asti_group_accounts_for_each_membership_and_pending(worker, monkeypatch):
    def generate(page, p):
        for i in range(521):
            pending = i == 520
            item = dict(name=f"PROVA {max(i, 2)}", office="LUOGO", secondary="", identifier="00000000000",
                        listing_date="" if pending else "01/01/2026", expiry="", update="In istruttoria" if pending else "",
                        source_status="pending" if pending else "listed", section="Sezione I" if i != 1 else "Sezione II",
                        activity="PROVA", source_page="1")
            yield item, None if pending else f"p1:t1:x10-20:y{i * 20}-{i * 20 + 10}"
    monkeypatch.setattr(worker, "_asti_page", generate)
    evidence = list(worker._asti(Obj(pages=[Obj(close=lambda: None)])))
    assert len(evidence) == 519
    assert evidence[0][1] == [(1, None)] * 3
    assert evidence[1][1] == [(1, "p1:t1:x10-20:y60-70")]
    assert evidence[-1][1] == [(1, None)]
