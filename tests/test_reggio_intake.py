"""Synthetic Reggio grids, including paginated headers and sensitive-looking cells."""
from hashlib import sha256
import json

import pytest

from white_list_archive.acquisition import reggio_intake as intake


def _pdf(pages, role):
    """Minimal two-page ruled PDF. Exercise actual geometry without another dependency."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>",
            "<< /Type /Pages /Kids [4 0 R 6 0 R] /Count 2 >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for pno, rows in enumerate(pages, 1):
        objs.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 920 360] "
                    "/Resources << /Font << /F1 3 0 R >> >> /Contents %s 0 R >>" % (2*pno+3))
        ops = ["0.4 w"]
        def line(x1, y1, x2, y2):
            ops.append(f"{x1} {y1} m {x2} {y2} l S")
        def text(x, y, value):
            if value:
                ops.append(f"BT /F1 7 Tf {x} {y} Td ({value}) Tj ET")
        text(20, 340, "Prefettura di Reggio Calabria")
        text(20, 320, "Elenco ditte iscritte" if role == "listed" else "Elenco richiedenti")
        text(20, 35, ("02-dic-26 " if role == "listed" else "") + f"Pag. {pno} di 2")
        for i in range(len(rows[0])+1):
            line(10+100*i, 290, 10+100*i, 290-30*len(rows))
        for i in range(len(rows)+1):
            line(10, 290-30*i, 10+100*len(rows[0]), 290-30*i)
        for i, row in enumerate(rows):
            for col, cell in enumerate(row):
                text(14+100*col, 270-30*i, cell)
        stream = "\n".join(ops)+"\n"
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}endstream")
    out = "%PDF-1.4\n"
    offsets = []
    for num, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{num} 0 obj\n{obj}\nendobj\n"
    start = len(out)
    out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n"
    out += "".join(f"{n:010d} 00000 n \n" for n in offsets)
    out += f"trailer << /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n"
    return out.encode("ascii")


def _rows(role):
    heading = ["N.", "Ragione Sociale", "Sede legale", "Sede secondaria", "Codice fiscale"]
    data = ["1", "PRIVATE", "Address", "", "01234567890"]
    if role == "listed":
        heading += ["Data iscrizione", "Scadenza", "Attivita", "Esito"]
        first = data + ["02/12/2026", "01/12/2026", "A", ""]
        second = ["3", "PRIVATE TWO", "", "", "bad-id", "28-nov-26", "bad-date", "", "unknown"]
        return [[heading, first], [["2"]+[""]*8, second]]
    heading += ["Attivita", "Presentazione", "Esito"]
    first = data + ["A", "02-dic-26", "Istruttoria"]
    second = ["2", "PRIVATE THREE", "", "", "A"*16, "", "03/12/2026", "unknown"]
    return [[heading, first], [heading, second]]


@pytest.fixture
def originals(monkeypatch):
    cfg = intake.projection._configuration
    originals, replacements, pins = {}, {}, []
    for role in intake.ROLES:
        pages = _rows(role)
        source = _pdf(pages,role)
        originals[role] = source
        key = intake.AUTHORITY, role
        digest = sha256(source).hexdigest()
        pins.append((role,"unused",digest,len(source),"2026-12-02"))
        fingerprint = sha256(json.dumps([*key,digest]).encode())
        rows = []
        for pno, table in enumerate(pages,1):
            for rno, cells in enumerate(table,1):
                fingerprint.update(json.dumps([pno,rno,cells],separators=(",",":")).encode()+b"\n")
                if cells[0].isdigit() and cells[1]:
                    rows.append((pno,rno,None,tuple(cells)))
        replacements[key] = dict(cfg(*key),sha256=digest)
        records,_,_ = intake.projection._project_rows(replacements[key],rows)
        monkeypatch.setitem(intake.family.CURRENT_PHYSICAL_COUNTS,key,(2,4))
        monkeypatch.setitem(intake.projection.REVIEW_PINS,key,(digest,fingerprint.hexdigest(),2,2))
        monkeypatch.setitem(intake.comparison._DIGESTS,role,("old",intake.records_digest(records)))
    monkeypatch.setitem(intake.projection.PINS,intake.AUTHORITY,(None,tuple(pins)))
    monkeypatch.setattr(intake.projection,"_configuration",lambda *key: replacements[key])
    return originals


def test_private_replay_and_strict_population_specific_evidence(originals):
    pair = intake.reconcile_pair(originals)
    listed = pair["listed"]
    assert [r["source_row_ordinal"] for r in listed.records] == [1,3]
    assert listed.records[1]["source_fields"]["physical_locator"] == "page 2 row 2"
    assert listed.records[1]["source_fields"]["expiry_date_raw_variants"] == ["bad-date"]
    assert not listed.records[1]["observed_expiry_date"]
    assert not any(row["reference_date"] for b in pair.values() for row in b.records)
    assert "PRIVATE" not in repr(pair)
    check = intake.inspect_pair(originals)
    assert check["listed"]["date_page_counts"]["dec02_with_pagination"] == 2
    assert check["listed"]["date_page_counts"]["below_dec02_short_year"] == 2
    assert check["listed"]["number_only_rows"] == check["listed"]["expiry_before_listing"] == 1
    assert check["listed"]["date_cells"]["expiry_date_needs_review"] == 1
    assert check["listed"]["status_counts"] == {"listed":1,"other_or_unknown":1}
    app = check["applicant"]
    assert app["header_rows"] == app["observations"] == 2
    assert app["primary_after_dec02"] == 1
    assert app["status_counts"] == {"pending":1,"other_or_unknown":1}
    assert not any("dec02" in key for key in app["date_page_counts"])
    for row in check.values():
        assert row["physical_rows"] == row["observations"]+row["header_rows"]+row["number_only_rows"]
        assert not row["privacy_approved"] and not row["edition_date_approved"] and not row["public_release_eligible"]
    for raw in ("PRIVATE","Address","01234567890","bad-id","bad-date","page 2 row 2","https://"):
        assert raw not in json.dumps(check)


@pytest.mark.parametrize("value",["2 dicembre 2026","02-dic-26","2 dic. 26","02/12/2026","2026-12-02"])
def test_accept_date_clues_only_in_the_correct_context(value):
    cues = intake._signals("Elenco imprese richiedenti aggiornato al "+value,"applicant")
    assert {"dec02","dec02_population_title","dec02_update_label"} <= cues
    assert "dec02_population_title" not in intake._signals("Elenco iscritte "+value,"applicant")
    assert "dec02_update_label" in intake._signals("Data aggiornamento:\n"+value,"listed")
    assert "dec02_update_label" not in intake._signals("Data domanda "+value,"applicant")


def test_printed_conflict_and_filename():
    assert not intake._signals("link-02-dic-2026.pdf https://example.invalid/02-12-26","applicant")
    flags = intake._signals("Elenco domande al 2 dicembre 2026\nAggiornamento: 3 dicembre 2026","applicant")
    assert {"dec02","conflicting_title_or_update"} <= flags
    assert intake._signals("Aggiornato al 31 novembre 2026","listed") == {"invalid_date"}


@pytest.mark.parametrize("case",["missing","extra","swap","drift","physical","projection","failure"])
def test_no_partial_output_or_unredacted_parser_errors(monkeypatch, originals, case):
    if case=="missing":
        del originals["listed"]
    elif case=="extra":
        originals["extra"] = b"PRIVATE"
    elif case=="swap":
        originals["listed"], originals["applicant"] = originals["applicant"], originals["listed"]
    elif case=="drift":
        originals["listed"] += b"PRIVATE"
    elif case=="physical":
        key = (intake.AUTHORITY,"applicant")
        old = intake.projection.REVIEW_PINS[key]
        monkeypatch.setitem(intake.projection.REVIEW_PINS,key,(old[0],"0"*64,2,2))
    elif case=="projection":
        monkeypatch.setitem(intake.comparison._DIGESTS,"applicant",("","0"*64))
    elif case=="failure":
        def failure(*args):
            raise ValueError("PRIVATE")
        monkeypatch.setattr(intake,"_scan",failure)
    with pytest.raises(ValueError,match="^Reggio pair could not be reconciled$") as exc:
        intake.inspect_pair(originals)
    assert exc.value.__context__ is None
