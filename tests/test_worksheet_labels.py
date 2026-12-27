"""Synthetic workbooks only. A complete label is still only a review signal."""
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
from uuid import uuid4
from zipfile import ZipFile

from openpyxl import Workbook
import pytest

from white_list_archive.acquisition import worksheet_labels as labels


def workbook(extra=None):
    book = Workbook()
    sheet = book.active
    sheet.title = "Imprese iscritte"
    sheet.append(["PRIVATE 00000000000", "ISCRITTA", "Rinnovo richiesto", "in aggiornamento"])
    sheet.append(["Date", "Data di presentazione dell'istanza", "Prima", "Iscrizione"])
    sheet.append(["Nessuna domanda di iscrizione", "modulo domanda iscrizione",
                  "richiedente rinnovo", '="DOMANDA ISCRIZIONE"'])
    requests = book.create_sheet("Imprese richiedenti")
    requests.append(["Altra cella 12345678901", "richiedente\niscrizione", "Richiesta di prima iscrizione"])
    requests.append(["in corso istruttoria per iscrizione", "Richiedenti", "in istruttoria"])
    cancelled = book.create_sheet("Domande di iscrizione")
    cancelled.sheet_state = "veryHidden"
    cancelled.append(["Domanda di iscrizione"])
    if extra:
        extra(book)
    payload = BytesIO()
    book.save(payload)
    return payload.getvalue()


@pytest.mark.parametrize("key", ["terni", "mantova"])
def test_tab_and_cell_signals_are_separate_and_closed(key):
    counts = labels.label_counts(workbook(), key)
    assert counts["visible_sheets"] == 2 and counts["hidden_sheets"] == 1
    assert counts["initial_application_tabs"] == 0
    assert counts["initial_application_cells"] == 3
    assert counts["listed_tabs"] == counts["listed_cells"] == 1
    assert counts["applicant_tabs"] == counts["applicant_cells"] == 1
    assert counts["in_review_cells"] == 1
    assert counts["application_date_field_cells"] == counts["formula_cells"] == 1
    assert counts["renewal_cells"] == 2 and counts["update_cells"] == 1
    assert all(type(count) is int and count >= 0 for count in counts.values())
    assert all(s not in json.dumps(counts) for s in ("PRIVATE", "12345678901", "ISCRITTA", "richiedente"))


def test_in_review_is_neither_a_first_application_nor_a_renewal():
    book = Workbook()
    book.active.title = "In istruttoria"
    book.active.append([None] * 4 + ["IN ISTRUTTORIA", "in\nistruttoria", "IN  ISTRUTTORIA"])
    buf = BytesIO()
    book.save(buf)
    counts = labels.label_counts(buf.getvalue(), "terni")
    assert counts["in_review_tabs"] == 1 and counts["in_review_cells"] == 3
    assert not any(n for k, n in counts.items() if k.startswith(("initial_application", "applicant", "renewal")))


def mantova_workbook(*rows, change=None):
    book = Workbook()
    sheet = book.active
    header = ["N O T E", "CODICE FISCALE - PARTITA IVA", "Data di iscrizione",
              "Data di scadenza", "Istruttoria in corso"]
    for i, row in enumerate([header, *rows], start=16):
        for j, value in enumerate(row, start=14):
            sheet.cell(i, j, value)
    if change:
        change(sheet)
    payload = BytesIO()
    book.save(payload)
    return payload.getvalue()


def test_mantova_same_row_signals_are_distinct_from_unique_typed_subset(monkeypatch):
    day, note = date(2026, 8, 1), "NUOVA ISCRIZIONE"
    raw = mantova_workbook(
        [note, "01234567890", None, None, day],
        ["Nuova\niscrizione", 12345678901, None, None, day],
        [note, "REQUEST", None, None, day],
        [note, "12345678902", None, None, "01/08/2026"],
        [None, "12345678901", day, day, None],
        [note, None, day, day, day],
        ["RINNOVO", None, None, None, day],
        [note, None, None, None, "31/02/2026"],
        [note, None, None, None, '=TODAY()'],
        [note, None, '=""', None, day],
        [note, None, None, day, day],
        [note, None, None, None, None],
        [None, None, None, None, day],
    )
    monkeypatch.setitem(labels._MANTOVA, sha256(raw).hexdigest(), len(raw))
    out = labels.label_counts(raw, "mantova")
    assert out["mantova_header_matches"] == out["mantova_reviewed_original"] == 1
    assert out["new_registration_note_cells"] == 10
    assert out["review_field_cells"] == out["listing_date_field_cells"] == out["expiry_date_field_cells"] == 1
    assert out["mantova_date_pair_rows"] == out["mantova_date_pair_with_review_rows"] == 1
    assert out["mantova_review_only_rows"] == 6
    assert out["mantova_new_review_only_rows"] == 4
    assert out["mantova_new_review_typed_rows"] == 3
    assert out["mantova_new_review_unique_id_rows"] == 1
    assert out["formula_cells"] == out["mantova_formula_rows"] == 2
    assert out["initial_application_cells"] == 0
    assert all(type(count) is int and count >= 0 for count in out.values())
    assert all(value not in json.dumps(out) for value in ("01234567890", "12345678901", "REQUEST", note, "2026"))


@pytest.mark.parametrize("case", ["digest", "size", "header", "shift", "hidden", "territory"])
def test_mantova_layout_requires_exact_reviewed_bytes_visible_sheet_and_header(monkeypatch, case):
    def change(sheet):
        if case == "header":
            sheet["R16"] = "Istruttoria conclusa"
        elif case == "shift":
            sheet.insert_cols(14)
        elif case == "hidden":
            sheet.parent.create_sheet("Other")
            sheet.sheet_state = "hidden"

    raw = mantova_workbook(["NUOVA ISCRIZIONE", "01234567890", None, None, date(2026, 8, 1)], change=change)
    if case != "digest":
        monkeypatch.setitem(labels._MANTOVA, sha256(raw).hexdigest(), len(raw) + (case == "size"))
    out = labels.label_counts(raw, "terni" if case == "territory" else "mantova")
    assert "mantova_new_review_only_rows" not in out
    assert not out.get("mantova_header_matches")
    assert out["new_registration_note_cells"] == int(case != "hidden")


@pytest.mark.parametrize("value", ["non iscritta", "nessuna impresa richiedente", "in attesa", "prima", "prima iscrizione",
                                   "richiesta di rinnovo o di iscrizione", "iscritta e richiedente",
                                   "istruttoria", "dal 2026 iscritta", "modulistica per domanda di iscrizione",
                                   "   =ISCRITTA", "ISCRITTA 12345678900", "ELENCO.XLSX"])
def test_ambiguous_values_do_not_signal_a_role(value):
    assert labels._label(value) is None


def test_print_settings_are_not_passed_to_the_reader(monkeypatch):
    import openpyxl
    reader = openpyxl.load_workbook
    payload = BytesIO(workbook())
    with ZipFile(payload, "a") as archive:
        archive.writestr("xl/printerSettings/printerSettings1.bin", b"IN ISTRUTTORIA")

    def checked(stream, **kwargs):
        with ZipFile(stream) as archive:
            assert not any(name.endswith(".bin") for name in archive.namelist())
        stream.seek(0)
        return reader(stream, **kwargs)

    monkeypatch.setattr(openpyxl, "load_workbook", checked)
    assert labels.label_counts(payload.getvalue(), "mantova")["in_review_cells"] == 1


def test_reject_unsupported_archive_and_unpinned_oversized_tail():
    payload = BytesIO(workbook())
    with ZipFile(payload, "a") as archive:
        archive.writestr("xl/vbaProject.bin", b"unrecognised binary")
    with pytest.raises(ValueError):
        labels.label_counts(payload.getvalue(), "mantova")
    out = workbook(lambda book: book.active.cell(1048576, 1, "Domanda di iscrizione"))
    with pytest.raises(ValueError):
        labels.label_counts(out, "terni")


def test_only_the_known_terni_geometry_may_exclude_formatting_tail(monkeypatch):
    book = Workbook()
    sheet = book.active
    sheet.cell(794, 256, "richiedente iscrizione")
    sheet.cell(1048576, 1).number_format = "0.00"
    buf = BytesIO()
    book.save(buf)
    raw = buf.getvalue()
    monkeypatch.setattr(labels, "_TERNI", sha256(raw).hexdigest())
    assert labels.label_counts(raw, "terni")["initial_application_cells"] == 1
    with pytest.raises(ValueError):
        labels.label_counts(raw, "mantova")
    wrong = workbook()
    monkeypatch.setattr(labels, "_TERNI", sha256(wrong).hexdigest())
    with pytest.raises(ValueError):
        labels.label_counts(wrong, "terni")


def captured(monkeypatch, key):
    body = workbook()
    stamp = "2026-12-26T00:09:25Z"
    page = f"{labels._HOST}/it/prefetture/{key}/evidenza/white-list"
    url = labels._FILES + ("53/2026-11/wl-mn_agg-30-ottobre-2026.xlsx" if key == "mantova"
                           else "0/2026-12/white-list-iscritti_0.xlsx")
    robot = dict(authority_key=key, landing_pages=[page], allowed_hosts=["prefettura.interno.gov.it"])
    digest = sha256(body).hexdigest()
    receipt = dict(capture_id=str(uuid4()), sha256=digest, byte_size=len(body))
    evidence = dict(receipt, captured_at=stamp, source_key=key+"-robot-discovery", reference_date="2026-12-26",
                    http_status=200, content_type=labels._MIME)
    resource = dict(sha256=digest, archived_sha256=digest, byte_size=len(body), last_checked_at=stamp,
                    content_type=labels._MIME, role="candidate", resolved_url=url,
                    capture_history=[evidence], capture_ids=[receipt["capture_id"]])
    report = dict(authority_key=key, status="changed", checked_at=stamp, last_successful_check_at=stamp,
                  resources={url: resource}, captured_urls=[url], discovered_documents=[url])
    monkeypatch.setattr(labels.rotation.transform, "_verified_capture",
                        lambda *args: (dict(evidence), dict(receipt, catalogue_record_sha256="b"*64), body))
    return robot, report, None, {}, {page: [url]}


@pytest.mark.parametrize("key", ["mantova", "terni"])
def test_original_receipt_stays_private_and_never_approves(monkeypatch, key):
    args = captured(monkeypatch, key)
    result = labels.inspect_labels(*args)
    assert result["status"] == "diagnostic_only"
    assert result["signals"]["listed_cells"] == 1
    assert set(result) == {"status", "signals"}
    assert "capture_id" in args[3]["worksheet_labels"]
    assert all(word not in json.dumps(result) for word in ("PRIVATE", "https:", "capture_id", "sha256", ".xlsx"))


@pytest.mark.parametrize("condition", ["page", "link", "ambiguity", "mismatch", "stale", "partial", "role",
                                       "redirect", "digest", "not_captured", "not_discovered", "mime",
                                       "missing_capture", "other_authority", "receipt_bytes"])
def test_incomplete_or_unbound_archive_cannot_yield_counts(monkeypatch, condition):
    args = captured(monkeypatch, "mantova")
    robot, report, _, proofs, pages = args
    page, = pages
    url, = report["resources"]
    resource = report["resources"][url]
    if condition == "page":
        pages.clear()
    elif condition == "link":
        pages[page].clear()
    elif condition == "ambiguity":
        pages[page].append(url.replace("30", "28"))
    elif condition == "mismatch":
        report["last_successful_check_at"] = None
    elif condition == "stale":
        resource["capture_history"][0]["captured_at"] = "2026-11-15T00:00:00Z"
    elif condition == "partial":
        report["status"] = "partial"
    elif condition == "role":
        resource["role"] = "landing"
    elif condition == "redirect":
        resource["resolved_url"] = page
    elif condition == "digest":
        resource["archived_sha256"] = "d"*64
    elif condition == "not_captured":
        report["captured_urls"].clear()
    elif condition == "not_discovered":
        report["discovered_documents"].clear()
    elif condition == "mime":
        resource["content_type"] = "text/html"
    elif condition == "missing_capture":
        resource["capture_ids"].clear()
    elif condition == "other_authority":
        robot["authority_key"] = "terni"
    elif condition == "receipt_bytes":
        monkeypatch.setattr(labels.rotation, "_verify", lambda *a: (b"tampered", {}))
    assert set(labels.inspect_labels(*args)) == {"status"}
    assert not proofs
