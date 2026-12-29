"""No external documents or private records. Recheck anchors on synthetic PDFs."""
from contextlib import nullcontext
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
from types import SimpleNamespace as Obj

import pdfplumber
import pytest

from test_fiscal_grid_anchors import FIRST, HEADER, LISTED, _cfg, _review
from test_venezia_intake import _pdf


@pytest.fixture
def worker(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_row_precision
    return fiscal_row_precision


def test_baseline_recovered_in_25_parts(worker):
    assert worker.FIRST.keys() == worker.PINS.keys()
    assert sum(r for r, _, _ in worker.FIRST.values()) == 8465
    assert sum(b for _, b, _ in worker.FIRST.values()) == 4575
    assert len({sha for _, _, sha in worker.FIRST.values() if len(bytes.fromhex(sha)) == 32}) == 25
    residual = {key: worker.PINS[key][1] - n - m for key, (n, m, _) in worker.FIRST.items()}
    assert sum(residual.values()) == 234
    assert sum(residual[k] for k in worker.SUPPLEMENT) == 230
    assert all(x.isascii() and len(x) <= 64 for x in worker.SUPPLEMENT.values())


@pytest.mark.parametrize("defect", ["matching", "extra", "less", "moved", "unknown", "changed",
                                    "same_hash", "wrong_rule", "wrong_count", "unexplained"])
def test_worker_response_preserves_per_source_minima(worker, defect):
    key = "ascoli-piceno-listed"
    rows, geometry, digest = worker.FIRST[key]
    rule = worker.SUPPLEMENT[key]
    report = dict(rows=rows, geometry=geometry, mapping_sha256=digest, rules={"grid-label-anchor-v1": geometry})
    if defect == "matching":
        worker._conserve(key, report)
        return
    report.update(geometry=geometry + 2, mapping_sha256="b" * 64)
    report["rules"][rule] = 2
    if defect == "extra":
        worker._conserve(key, report)
        return
    if defect == "less":
        report["geometry"] = geometry - 1
    elif defect == "moved":
        report["rows"] = rows + 1
    elif defect == "unknown":
        key = "avellino-listed"
    elif defect == "changed":
        report["geometry"] = geometry
        del report["rules"][rule]
    elif defect == "same_hash":
        report["mapping_sha256"] = digest
    elif defect == "wrong_rule":
        report["rules"][worker.SUPPLEMENT[LISTED]] = report["rules"].pop(rule)
    elif defect == "wrong_count":
        report["rules"][rule] = 1
    else:
        del report["rules"][rule]
    with pytest.raises(ValueError):
        worker._conserve(key, report)


def _traced_page(source, defect=None):
    """Trace fixture independent of the raw PDF coordinates parser."""
    chars = []
    for col in (3, 4, 5):
        x = 12 + col * 100
        for c in source[col]:
            chars.append((ord(c), 1, (x, 92), ()))
            # The core Helvetica widths for the exact glyphs in this fixture.
            x += 2.224 if c == "/" else 4.448
    if defect == "missing":
        chars.pop()
    elif defect == "changed":
        chars[0] = (ord("7"), *chars[0][1:])
    elif defect == "repeated":
        chars.append(chars[0])
    elif defect == "shifted":
        chars[-1] = (ord("7"), 1, (500, 94), ())
    span = dict(dir=(1, 0), type=3 if defect == "invisible" else 0,
                opacity=0 if defect == "transparent" else 1, wmode=0, chars=chars)
    return Obj(rect=Obj(width=845 if defect == "page" else 840, height=580), rotation=0,
               rotation_matrix=Obj(a=1, c=0), get_texttrace=lambda: [span])


class _Doc(list):
    page_count = 2
    needs_pass = False
    is_repaired = False


def _second_reader(monkeypatch, defect):
    doc = _Doc([_traced_page(FIRST), _traced_page(FIRST, defect)])
    if defect == "repaired":
        doc.is_repaired = True
    monkeypatch.setitem(sys.modules, "pymupdf", Obj(open=lambda **kwargs: nullcontext(doc)))


def _sectors(worker, monkeypatch, key, *, second=None, repeat=False):
    grid = worker.grid
    reader = grid.brindisi if key == LISTED else grid.bat
    _review(monkeypatch, reader, *([("I", 2)] if repeat else [("I", 1), ("II", 1)]))
    second = second or (FIRST[0], "VARIANTE", *FIRST[2:])
    body = _pdf(dates=("", ""), per_page={1: [FIRST], 2: [second]}, header=HEADER)
    with pdfplumber.open(BytesIO(body)) as pdf:
        pdf.pages[0].extract_text = lambda: "Sezione I"
        pdf.pages[1].extract_text = lambda: "" if repeat else "Sezione II"
        evidence = {}
        [(signature, positions)] = grid._sectors(pdf, key, evidence)
    return body, signature, positions, evidence


@pytest.mark.parametrize("key", [LISTED, "barletta-andria-trani-listed"])
@pytest.mark.parametrize("defect", [None, "missing", "repeated", "changed", "shifted", "invisible",
                                    "transparent", "page", "repaired"])
def test_two_sectors_confirm_every_identifier_and_both_dates(worker, monkeypatch, key, defect):
    body, signature, positions, evidence = _sectors(worker, monkeypatch, key)
    assert positions == [(1, None), (2, None)]  # v1 rejection unchanged
    assert [f.position for f in evidence[signature]] == [
        f"p{i}:t1:x310000-410000:y75000-100000" for i in [1, 2]]
    _second_reader(monkeypatch, defect)
    if defect == "repaired":
        with pytest.raises(worker.grid.ReplayMismatch):
            worker.grid.confirm_pdf(body, 2, evidence)
    else:
        assert worker.grid.confirm_pdf(body, 2, evidence) == (set() if defect else {signature})


@pytest.mark.parametrize("key", [LISTED, "barletta-andria-trani-listed"])
def test_no_credit_for_repeated_section(worker, monkeypatch, key):
    _, _, positions, evidence = _sectors(worker, monkeypatch, key, repeat=True)
    assert positions == [(1, None), (2, None)] and not evidence


@pytest.mark.parametrize("defect", ["adjacent", "continuation", "date", "moved_date", "partial", "administrative"])
def test_bat_refuses_unbound_continuation(worker, defect):
    row = dict(base=FIRST, position="p1:t1:r2", field=True, continuations=[["NOME PARZIALE"]])
    if defect == "adjacent":
        row["continuations"].append(["99999999999"])
    elif defect == "continuation":
        row["continuations"].append(["", "", "P.IVA 99999999999"])
    elif defect == "date":
        row["continuations"].append(["", "", "", "01/01/2025"])
    elif defect == "moved_date":
        row["continuations"].append(["data 01/01/2025"])
    elif defect == "administrative":
        row["position"] = None
    else:
        row["field"] = None
    assert not worker.grid._same_field(row, worker.grid.bat, *FIRST[3:6], "listed")


@pytest.mark.parametrize("defect", ["none", "shifted", "merged", "overlap", "different", "missing", "off_page"])
def test_cannot_infer_sector_token_from_cell_order(worker, defect):
    with pdfplumber.open(BytesIO(_pdf(rows=[FIRST], header=HEADER))) as pdf:
        page = pdf.pages[0]
        table = page.find_tables()[0]
        cells = list(table.rows[1].cells)
        raw = list(FIRST)
        if defect == "shifted":
            cells[3] = cells[2]
        elif defect == "merged":
            cells[3] = (310, 75, 410, 125)
        elif defect == "overlap":
            cells[3] = (310, 75, 425, 100)
        elif defect == "different":
            raw[3] = "99999999999"
        elif defect == "missing":
            cells[4] = None
        elif defect == "off_page":
            cells[5] = (510, 75, 841, 100)
        proof = worker.grid._sector_field(page, 1, 1, cells, raw, worker.grid.brindisi)
        assert bool(proof) is (defect == "none")


def _text_page(text):
    tuples = [(c, dict(text=c, matrix=(1, 0, 0, 1, i, 552), x0=i, x1=i + 1, top=30, bottom=38))
              for i, c in enumerate(text)]
    mapping = pdfplumber.utils.text.TextMap(tuples, "ttb", "ltr")
    return Obj(width=842, height=595, get_textmap=lambda **kw: mapping, close=lambda: None)


@pytest.mark.parametrize("role, block", [
    ("applicants", "Azienda: PROVA Sede legale: LUOGO Codice fiscale: 00000000000 "
     "Data Presentazione Istanza: 01/01/2026 ESITO: Istruttoria ESITO note aggiuntive: Lista attività: SEZ I"),
    ("listed", "Ragione Sociale: PROVA CODICE FISCALE: 00000000000\nIndirizzo: LUOGO "
     "DATA PROVVEDIMENTO - 01/01/2026 - 01/01/2027 STATO: Iscritto\nLista attività: SEZ I"),
])
@pytest.mark.parametrize("split", ["activity", "identifier", "same_page"])
def test_cross_page_ascoli_identity_must_be_wholly_on_initial_page(worker, role, block, split):
    cfg = _cfg("ascoli-piceno-" + role)
    cut = {"activity": -5, "identifier": block.index("00000000000"), "same_page": len(block)}[split]
    pages = [_text_page("Aggiornato al 11/08/2026\n" + block[:cut]), _text_page(block[cut:])]
    evidence = {}
    [(signature, points)] = worker.grid._ascoli(Obj(pages=pages), cfg, evidence)
    if split == "activity":
        [field] = evidence[signature]
        assert field.position.startswith("p1:x") and field.glyphs
    else:
        assert not evidence
    assert bool(points[0][1]) is (split == "same_page")


@pytest.mark.parametrize("defect", ["locked", "page_count", "repaired"])
def test_document_level_veto_is_exact_even_without_fields(worker, monkeypatch, defect):
    doc = _Doc([])
    doc.is_repaired = defect == "repaired"
    doc.needs_pass = defect == "locked"
    doc.page_count = 1 if defect == "page_count" else 2
    monkeypatch.setitem(sys.modules, "pymupdf", Obj(open=lambda **kwargs: nullcontext(doc)))
    with pytest.raises(worker.grid.DocumentGate, match=f"^{defect}$"):
        worker.grid.confirm_pdf(b"source", 2, {})


@pytest.mark.parametrize("key", ["ascoli-piceno-listed", "ascoli-piceno-applicants"])
def test_aggregate_import_requires_the_exact_prior_commitment(worker, monkeypatch, key):
    monkeypatch.syspath_prepend(str(Path("research").resolve()))
    from national_evidence import check_supplement_veto

    n = worker.PINS[key][1]
    pages = worker.grid.SOURCES[key].pages
    _, boxes, digest = worker.FIRST[key]
    veto = dict(reason="pymupdf_repair", added=0, pdfium_xref_valid=False,
                poppler_warnings=False, pages_confirmed=pages)
    row = dict(mapping_sha256=digest, prior_rows=0, rows=0, geometry=boxes, remaining_pages=n-boxes,
               rules={"grid-label-anchor-v1": boxes}, supplement_veto=veto)
    check_supplement_veto(key, row)
    for changed in (dict(mapping_sha256="0"*64), dict(geometry=boxes+1), dict(rules={"other": boxes}),
                    dict(supplement_veto=dict(veto, added=1)), dict(supplement_veto=dict(veto, added=False)),
                    dict(supplement_veto=dict(veto, pages_confirmed=pages-1))):
        with pytest.raises(ValueError):
            check_supplement_veto(key, {**row, **changed})
    with pytest.raises(ValueError):
        check_supplement_veto("asti-listed", row)


@pytest.mark.parametrize("defect", ["none", "broken", "missing", "locked", "different", "other_reader"])
def test_pdfium_and_poppler_measure_the_original_structure(worker, monkeypatch, defect):
    import re
    import subprocess
    body = _pdf(dates=("", ""))
    if defect == "broken":
        body = re.sub(rb"startxref\s+[0-9]+.*", b"startxref\n0\n%%EOF", body, flags=re.S)
    def poppler(args, **kw):
        assert args == ["pdfinfo", "-"] and kw["input"] == body
        assert set(kw["env"]) == {"PATH", "LC_ALL"}
        pages = 3 if defect == "different" else 2
        encrypted = "yes" if defect == "locked" else "no"
        return Obj(returncode=int(defect == "missing"), stderr=b"sensitive" if defect == "broken" else b"",
                   stdout=f"Pages: {pages}\nEncrypted: {encrypted}\n".encode())
    monkeypatch.setattr(subprocess, "run", poppler)
    if defect in ("none", "broken"):
        assert worker.grid.inspect_structure(body, 2) == dict(
            pdfium_xref_valid=defect == "none", poppler_warnings=defect == "broken", pages_confirmed=2)
    else:
        with pytest.raises(worker.grid.DocumentGate):
            worker.grid.inspect_structure(body, 1 if defect == "other_reader" else 2)


@pytest.mark.parametrize("defect", ["none", "document", "digest", "positions", "copied", "unexpected",
                                    "false_zero", "changed_count", "new_credit", "leak"])
def test_repair_veto_cannot_promote_a_coordinate_or_hide_a_baseline_error(
        worker, monkeypatch, tmp_path, defect):
    key = "ascoli-piceno-listed"
    body = _pdf(dates=("", ""))
    path = tmp_path / "source.pdf"
    path.write_bytes(body)
    digest = sha256(body).hexdigest()
    cfg = dict(source_key=key, sha256=digest)
    record = dict(record_locator="A", capture_sha256=digest, parser_name="reader",
                  parser_version="1", identifier_field_raw="00000000000")
    before = {"A": dict(rule="source-replay-v1", precision="page", positions=["p1"],
                        capture_sha256=digest, parser="reader", version="1")}
    evidence = {"signature": [worker.grid.Field(1, 840, 580, "p1:x100-200:y300-400", ())]}
    monkeypatch.setattr(worker, "PINS", {key: (1, 1, len(body))})
    monkeypatch.setitem(worker.grid.SOURCES, key, worker.grid.SOURCES[key]._replace(pages=2))
    monkeypatch.setattr(worker.grid, "_signature", lambda *args: "signature")
    first = worker.balance(cfg, [record], before, before)
    monkeypatch.setattr(worker, "FIRST", {key: (0, 0, first["mapping_sha256"])})
    _second_reader(monkeypatch, "repaired")
    def inspect(raw, n):
        assert raw == body and n == 2
        if defect == "document":
            raise worker.grid.DocumentGate("pdfium_structure")
        return dict(pdfium_xref_valid=False, poppler_warnings=True, pages_confirmed=2)
    monkeypatch.setattr(worker.grid, "inspect_structure", inspect)
    if defect == "digest":
        path.write_bytes(body + b" ")
    if defect == "positions":
        before["A"]["positions"] = ["p2"]
    if defect in ("document", "digest", "positions"):
        with pytest.raises(ValueError):
            worker._after_first(path, cfg, [record], before, before, evidence)
        return
    report = worker._after_first(path, cfg, [record], before, before, evidence)
    assert report["supplement_veto"]["reason"] == "pymupdf_repair"
    assert {k: v for k, v in report.items() if k != "supplement_veto"} == first
    assert worker.validate({key: report})["summary"]["remaining_pages"] == 1
    if defect == "none":
        return
    if defect == "copied":
        report["mapping_sha256"] = "b" * 64
    elif defect == "unexpected":
        report["supplement_veto"]["reason"] = "other"
    elif defect == "false_zero":
        report["supplement_veto"]["added"] = False
    elif defect == "changed_count":
        report["supplement_veto"]["pages_confirmed"] = 3
    elif defect == "new_credit":
        report["supplement_veto"]["added"] = 1
    else:
        report["supplement_veto"]["label"] = "sensitive"
    with pytest.raises(ValueError):
        worker.validate({key: report})


@pytest.mark.parametrize("defect", ["none", "different_id", "changed_date", "unqualified", "columns"])
def test_ancona_never_borrows_a_repaired_identifier(worker, defect):
    with pdfplumber.open(BytesIO(_pdf(rows=[FIRST], header=HEADER))) as pdf:
        page = pdf.pages[0]
        table = page.find_tables()[0]
        before = list(FIRST) + [""]
        cells = ["RETTIFICA", *before[1:]]
        if defect == "different_id":
            cells[3] = "99999999999"
        elif defect == "changed_date":
            cells[5] = "02/01/2027"
        elif defect == "unqualified":
            before[3] = cells[3] = ""
        elif defect == "columns":
            before[3] = cells[3] = "99999999999"
        field = worker.fields._ancona_field(page, 1, 1, table.rows[1], before, cells)
        assert bool(field) is (defect == "none")


@pytest.mark.parametrize("pending", [False, True])
@pytest.mark.parametrize("defect", ["none", "changed", "shifted", "duplicate"])
def test_asti_requires_printed_status_or_date_in_same_grid_row(worker, pending, defect):
    row = FIRST if not pending else (*FIRST[:4], "", "", "In istruttoria", "")
    rows = [row] * (2 if defect == "duplicate" else 1)
    with pdfplumber.open(BytesIO(_pdf(rows=rows, header=HEADER, page_offsets={1: 100}))) as pdf:
        page = pdf.pages[0]
        table = page.find_tables()[0]
        cells = dict(identifier=row[3] if defect != "changed" else "99999999999", listing_date=row[4],
                     update=row[6], source_status="pending" if pending else "listed")
        anchor = dict(top=76 if defect == "shifted" else 75, bottom=100, x0=512, x1=558)
        if not pending and defect == "shifted":
            anchor["x1"] = 615
        field = worker.grid._asti_field(page, 1, 1, table, table.extract(), cells, anchor)
        assert bool(field) is (defect == "none")


def _projection(key, locator, digest):
    return dict(name=FIRST[0], registered_office="VARIANTE", secondary_office="", source_key=key,
                identifier_field_raw=FIRST[3], source_status="listed", outcome_raw="",
                source_fields=dict(sections=["Sezione 1", "Sezione 2"], listing_date_raw_variants=[FIRST[4]],
                                   expiry_date_raw_variants=[FIRST[5]]),
                record_locator=locator, capture_sha256=digest, parser_name="reader", parser_version="1")


@pytest.mark.parametrize("defect", ["none", "different_bytes", "incorrect_map", "missing_page", "date",
                                    "repeated_signature", "rewritten", "altered", "shared_row"])
def test_overlay_requires_original_digest_full_first_map_all_members_and_one_credit(
        worker, monkeypatch, tmp_path, defect):
    key = LISTED
    body, signature, _, evidence = _sectors(worker, monkeypatch, key)
    digest = sha256(body).hexdigest()
    cfg = dict(source_key=key, sha256=digest)
    path = tmp_path / "source.pdf"
    path.write_bytes(body)
    records = [_projection(key, "A", digest), _projection(key, "B", digest)]
    if defect != "repeated_signature":
        records[-1]["name"] = "SECONDA"
    monkeypatch.setattr(worker, "PINS", {key: (2, 2, len(body))})
    monkeypatch.setitem(worker.grid.SOURCES, key, worker.grid.SOURCES[key]._replace(pages=2))
    before = {i: dict(rule="source-replay-v1", precision="page", positions=["p1", "p2"],
                      capture_sha256=digest, parser="reader", version="1") for i in "AB"}
    first = deepcopy(before)
    if defect != "repeated_signature":
        r = 2 if defect == "shared_row" else 4
        first["B"].update(positions=[f"p1:t1:r{r}", f"p2:t1:r{r}"], precision="row", rule="grid-table-row-v1")
    baseline = worker.balance(cfg, records, before, first)
    pin = baseline["rows"], 0, baseline["mapping_sha256"]
    monkeypatch.setattr(worker, "FIRST", {key: pin})
    old = deepcopy(first)
    _second_reader(monkeypatch, "missing" if defect == "date" else None)
    if defect == "different_bytes":
        path.write_bytes(body + b" ")
    elif defect == "incorrect_map":
        first["B"]["positions"][0] = "p1:t1:r3"
    elif defect == "missing_page":
        evidence[signature].pop()
    elif defect in {"rewritten", "altered"}:
        def bad_upgrade(path, cfg, records, result, evidence):
            result["B" if defect == "rewritten" else "A"].update(
                positions=["p1:t1:r3", "p2:t1:r3"], precision="row", rule="grid-table-row-v1")
            return result
        monkeypatch.setattr(worker, "_supplement", bad_upgrade)
    if defect in {"different_bytes", "incorrect_map", "missing_page", "rewritten", "altered", "shared_row"}:
        with pytest.raises(ValueError):
            worker._after_first(path, cfg, records, before, first, evidence)
        return
    result = worker._after_first(path, cfg, records, before, first, evidence)
    assert old == first
    assert result["rows"] == baseline["rows"] and result["geometry"] == int(defect == "none")
    assert result["remaining_pages"] == 2 - result["rows"] - result["geometry"]
    assert worker.validate({key: result})["summary"]["checked"] == 1
