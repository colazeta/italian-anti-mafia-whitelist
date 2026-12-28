"""Document clues only. No human names, entity resolution or inferred dates."""
from datetime import datetime
import io
import json

import pytest

from white_list_archive.acquisition import archive_selection, paired_discovery, replacement_evidence as r
from test_replacement_queue import example, q


@pytest.mark.parametrize('label,expected', [
    ("Elenco iscritte aggiornato al 5 dicembre 2026", "2026-12-05"),
    ("ELENCO RICHIEDENTI AL 05/12/2026", "2026-12-05"),
    ("Ultimo aggiornamento: 2026-12-05", "2026-12-05"),
    ("Edizione del 3.11.2026", "2026-11-03"),
    ("Elenco iscritte 05/12/2026", None),
    ("elenco-aggiornato al 12/12/2026.pdf", None),
    ("Scadenza del 3.11.2026", None),
    ("Ultimo aggiornamento al 31 febbraio 2026", "ambiguous"),
    ("Aggiornato al 05/12/2026, approvato il 3/12/2026", "ambiguous"),
    ("Aggiornato al 05/12/2026 e aggiornato al 05/12/2026", "ambiguous"),
])
def test_one_label_one_adjacent_date(label, expected):
    assert r.labelled(label) == expected


def numbers(start, n=20):
    return [f"{i:011d}" for i in range(start, start+n)]


@pytest.mark.parametrize("old,new,expected", [
    (numbers(1), numbers(2), "different_tokens"),
    (numbers(1), numbers(1)[::-1], "same_tokens"),
    (numbers(1), numbers(1)+numbers(1), "different_frequency"),
    (numbers(1, 9), numbers(2), "insufficient_tokens"),
    (numbers(1), [], "text_unavailable"),
])
def test_only_aggregate_token_changes(old, new, expected):
    result = r._compare(r._scan([old]), r._scan([new]))
    assert result == {"comparison": expected, "margin": None}


def test_dates_on_rows_and_centre_are_excluded_and_conflicts_are_held():
    rows = numbers(1)
    rows[0] += ' aggiornato al 05/12/2026'
    rows[10] = 'aggiornato al 05/12/2026'
    assert r._scan([rows])[1] is None
    assert r._scan([rows+['aggiornato al 03/12/2026'], ['Ultimo aggiornamento 04/12/2026']])[1] == "ambiguous"


@pytest.mark.parametrize("kind", ["xlsx", "docx"])
def test_isolated_worker_does_not_export_text_or_identifiers(kind, capsys):
    def make(first):
        out = io.BytesIO()
        if kind == "xlsx":
            from openpyxl import Workbook
            doc = Workbook()
            doc.active.append(["Aggiornato al 11 dicembre 2026"])
            for token in numbers(first):
                doc.active.append(["private source row", token])
        else:
            from docx import Document
            doc = Document()
            doc.add_paragraph("Aggiornato al 11 dicembre 2026")
            table = doc.add_table(rows=20, cols=2)
            for cell, token in zip(table.column_cells(1), numbers(first), strict=True):
                cell.text = token
        doc.save(out)
        return out.getvalue()
    assert r.compare(make(1), make(2), kind) == {"comparison": "different_tokens", "margin": "2026-12-11"}
    assert not capsys.readouterr().out


@pytest.mark.parametrize("stamp,signal", [
    ("2026-12-02", "concordant"), ("2026-12-03", "review_dates"), (None, "label_only"),
    ("ambiguous", "review_dates")])
def test_same_role_and_previous_proof_are_mandatory(monkeypatch, stamp, signal):
    args, report, reads = example(monkeypatch, listed="Elenco iscritte aggiornato al 02/12/2026")
    sources = args[0]
    for s in sources:
        s["reference_date"] = "2026-09-11"
    def select(snapshot, key, source, reference):
        assert key == source['source_key'] and snapshot == report and reference == source['reference_date']
        return dict(byte_size=15, sha256=source['sha256'])
    monkeypatch.setattr(archive_selection, "_indexed_capture", select)
    monkeypatch.setattr(paired_discovery, "_verify", lambda store, entry: (b"old private row", entry["state"]))
    monkeypatch.setattr(r, "compare", lambda *a: dict(comparison="different_tokens", margin=stamp))
    private, summary = q.replacements(*args)
    assert private["prova"]["previous_listed"]["sha256"] == sources[0]["sha256"]
    clues = summary["results"]["prova"]["document_checks"]
    assert clues["listed"]["date_signal"] == signal
    assert ("candidate_date" in clues["listed"]) == (signal != "review_dates")
    assert clues["applicant"]["date_signal"] in {"margin_only", "no_explicit_date", "review_dates"}
    assert summary["publications"] == summary["approvals"] == 0
    assert all(v not in json.dumps(summary) for v in ("private", "aggiornato", "capture_id"))


@pytest.mark.parametrize("day,signal", [
    ("10/09/2026", "out_of_range"), ("11/09/2026", "out_of_range"), ("12/12/2026", "out_of_range"),
    ("10/12/2026", "label_only")])
def test_missing_old_original_cannot_masquerade_as_a_verified_comparison(day,signal):
    proof, result = r.inspect(None, {}, {"reference_date":"2026-09-11"}, "new.pdf", b"private",
                              "Aggiornamento al " + day, datetime.fromisoformat("2026-12-11"))
    assert proof is None and result["comparison"] == "unverified"
    assert result["date_signal"] == signal
    assert ("candidate_date" in result) == (signal == "label_only")


def test_real_pdf_reader_compares_both_text_layers_without_exporting_them():
    def pdf(first):
        tokens = numbers(first)
        commands = ("BT /F1 10 Tf 40 780 Td (Aggiornato al 08/12/2026) Tj " +
                    " ".join(f"0 -15 Td ({n}) Tj" for n in tokens) + " ET").encode()
        objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
                   b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
                   b"/Resources << /Font << /F1 5 0 R >> >> >>",
                   b"<< /Length %d >>\nstream\n" % len(commands) + commands + b"\nendstream",
                   b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
        body = b"%PDF-1.4\n"
        xref = b"xref\n0 6\n0000000000 65535 f \n"
        for n, obj in enumerate(objects, 1):
            xref += b"%010d 00000 n \n" % len(body)
            body += b"%d 0 obj\n" % n + obj + b"\nendobj\n"
        return body + xref + b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % len(body)
    assert r.compare(pdf(2), pdf(1), "pdf") == {"comparison":"different_tokens", "margin":"2026-12-08"}
    assert r.section_profile(pdf(1))["with_text"] == 1
    with pytest.raises(ValueError):
        r.compare(pdf(1), b"x"*(r.MAX_BYTES+1), "pdf")


def test_xlsx_quoted_constants_restore_content_comparison_without_evaluating_formulas():
    from openpyxl import Workbook

    def file(start, values):
        out = io.BytesIO()
        workbook = Workbook()
        tab = workbook.active
        tab.append(['="Aggiornamento al 16 ottobre 2026"'])
        for code in numbers(start, 10):
            tab.append([None, values(code), '="123456789"+1'])
        hidden = workbook.create_sheet()
        hidden.sheet_state = "hidden"
        for code in numbers(start+20):
            hidden.append([code])
        workbook.save(out)
        return out.getvalue()

    old = file(1, lambda s: f'="{s}"')
    new = file(2, lambda s: f'="{s}"')
    assert r.compare(old, new, "xlsx") == dict(comparison="different_tokens", margin=None)
    assert r.compare(old, file(1, str), "xlsx") == dict(comparison="same_tokens", margin=None)
    # No dates from formulas, concatenation, ranges, padded guesses, or formula-like text.
    for pattern in ('=A1&"{}"', '="{}"&""', '=INT("{}")', '="{}0"'):
        blob = file(2, lambda s: pattern.format(s))
        assert not r._scan(r._pages(blob, "xlsx"))[0]


def test_xlsx_constants_require_an_exact_formula_cell():
    from types import SimpleNamespace
    def cell(text, kind="f"):
        return SimpleNamespace(value=text, data_type=kind)
    assert r._sheet_line([cell('="01234567897"', 's'), cell('="123456789"'), cell('="１２３４５６７８９０１"'),
                          cell('="01234567897"'), cell('="01/11/2026"')]) == "01234567897"
