"""Finite archive-only continuation, not a population or publication approval.

Read the December Novara alternatives and November Campobasso pair already
identified in #225. Never emit cell values, exception text or individual rows.
"""
from collections import Counter
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .dec03_landing_review import HOST, MAX_HTML, MAX_ATTACHMENT, _read, review_html
from .dec10_candidate_readback import _flags, selected_from_environment, novara

MARKER = "Verify Dec10 Novara cross-format and Campobasso archive pair"
ROBOT_REVISION = "24c0389cc34b62fa62cc9a5e56fcbf68696a60fe"
CAMP_LANDING = (
    HOST + "/it/prefetture/campobasso/evidenza/white-list",
    "d54e29be71974fed72e6be93b9aebd6e0fe4d1894470d2a603bbbedbf4e05e01", 240951,
)
CAMP_PINS = (
    ("listed", HOST + "/sites/default/files/21/2026-11/23-novembre-2026-elenco-delle-imprese-non-soggette-a-tentativo-di-infilt.xlsx",
     "4af14b167ba007e3b0e80ef9d2a9fb79447659e3a14410a601ba3d7b90bdd161", 379432, "2026-11-23"),
    ("applicant", HOST + "/sites/default/files/21/2026-11/23-novembre-2026-elenco-delle-imprese-richiedenti-l-iscrizione.docx",
     "bef55d1d2a9c71170d9e7c9297d86030313f4955f6592608c3cb6f669280cf67", 33170, "2026-11-23"),
)
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_XML = 8_000_000


def docx_table_profile(raw):
    """Bounded independent physical census. First-row repetition is not a header approval."""
    if not isinstance(raw, bytes) or len(raw) > MAX_ATTACHMENT or not raw.startswith(b"PK"):
        raise ValueError("Invalid bounded DOCX")
    with ZipFile(BytesIO(raw)) as archive:
        infos = archive.infolist()
        if (len(infos) > 200 or sum(i.file_size for i in infos) > 32_000_000
                or len({i.filename for i in infos}) != len(infos)):
            raise ValueError("DOCX archive bounds")
        part = archive.getinfo("word/document.xml")
        if not 0 < part.file_size <= MAX_XML:
            raise ValueError("DOCX XML bounds")
        with archive.open(part) as stream:
            xml = stream.read(MAX_XML + 1)
    if len(xml) > MAX_XML or b"\x00" in xml or b"<!DOCTYPE" in xml.upper() or b"<!ENTITY" in xml.upper():
        raise ValueError("DOCX XML outside review policy")
    root = ET.fromstring(xml)
    body = root.find(W + "body")
    if body is None:
        raise ValueError("No body")
    tables = body.findall(W + "tbl")
    if not 1 <= len(tables) <= 100 or len(list(body.iter(W + "tbl"))) != len(tables):
        raise ValueError("Unsupported table nesting")
    counts, widths = Counter(), Counter()
    for table in tables:
        rows = table.findall(W + "tr")
        if not rows or len(list(table.iter(W + "tr"))) != len(rows):
            raise ValueError("Unresolved table rows")
        first = None
        for row in rows:
            cells = row.findall(W + "tc")
            if not cells or len(list(row.iter(W + "tc"))) != len(cells):
                raise ValueError("Unresolved table cells")
            counts["physical_rows"] += 1
            counts["physical_cells"] += len(cells)
            if counts["physical_rows"] > 20000 or counts["physical_cells"] > 200000:
                raise ValueError("DOCX physical bounds")
            values = tuple(" ".join(" ".join(t.text or "" for t in cell.iter(W + "t")).split())
                           for cell in cells)
            if sum(map(len, values)) > 250000:
                raise ValueError("DOCX row text bounds")
            widths[str(len(cells))] += 1
            if row.find(W + "trPr/" + W + "tblHeader") is not None:
                counts["explicit_header_marker_rows"] += 1
            if first is None:
                first = values
                counts["first_table_rows"] += 1
            elif values == first:
                counts["exact_first_row_repetitions"] += 1
            elif not any(values):
                counts["blank_other_rows"] += 1
            else:
                counts["other_nonblank_rows"] += 1
    roles = ("first_table_rows", "exact_first_row_repetitions", "blank_other_rows", "other_nonblank_rows")
    if sum(counts[k] for k in roles) != counts["physical_rows"]:
        raise ValueError("Unreconciled physical rows")
    return {"tables": len(tables), "counts": dict(counts), "widths": dict(widths),
            "logical_record_census_approved": False}


def audit_campobasso(store, workbook_scanner, *, landing=CAMP_LANDING, pins=CAMP_PINS,
                     docx_scanner=docx_table_profile):
    if (len(pins) != 2 or {p[0] for p in pins} != {"listed", "applicant"}
            or len({landing[1], *(p[2] for p in pins)}) != 3):
        raise ValueError("Distinct paired pins required")
    report = {**_flags(), "scope": "campobasso_nov23_exact_archive_source_only",
              "robot_revision": ROBOT_REVISION, "landing_sha256": landing[1],
              "landing_bytes": landing[2], "landing_readback_verified": False,
              "landing_diagnostic_completed": False}
    try:
        raw = _read(store, landing[1], landing[2], MAX_HTML)
        report["landing_readback_verified"] = True
        rows = review_html(raw, landing[0], pins)
        report["landing_diagnostic_completed"] = True
    except Exception as exc:
        report["landing_error_type"] = type(exc).__name__
        rows = [{"population": p[0], "attachment_sha256": p[2], "attachment_bytes": p[3]}
                for p in pins]
    for row, pin in zip(rows, pins, strict=True):
        row["attachment_readback_verified"] = False
        try:
            raw = _read(store, pin[2], pin[3], MAX_ATTACHMENT)
            row["attachment_readback_verified"] = True
            scan = workbook_scanner if pin[0] == "listed" else docx_scanner
            row["physical_profile"] = scan(raw)
        except Exception as exc:
            row["attachment_error_type"] = type(exc).__name__
    report["attachment_readbacks_verified"] = sum(row["attachment_readback_verified"] for row in rows)
    report["physical_profiles_completed"] = sum("physical_profile" in row for row in rows)
    report["results"] = rows
    return report


def audit_novara_current(store, compare):
    pdf_pins = tuple((p[0], p[2], p[3]) for p in novara.ATTACHMENTS if p[1].endswith(".pdf"))
    xlsx_pins = tuple((p[0], p[2], p[3]) for p in novara.ATTACHMENTS if p[1].endswith(".xlsx"))
    result = compare(store, pdf_pins=pdf_pins, workbook_pins=xlsx_pins)
    return {**result, **_flags(), "scope": "novara_dec08_exact_cross_format_source_only",
            "robot_revision": novara.ROBOT_REVISION, "format_equivalence_approved": False}


def run_selected(store, compare, workbook_scanner):
    if not selected_from_environment(marker=MARKER):
        return [], False
    reports = []
    failed = False
    for scope, fn, complete in (
        ("novara_dec08_exact_cross_format_source_only",
         lambda: audit_novara_current(store, compare),
         lambda r: r["originals_verified"] == 4 and r["comparisons_completed"] == 2),
        ("campobasso_nov23_exact_archive_source_only",
         lambda: audit_campobasso(store, workbook_scanner),
         lambda r: r["landing_diagnostic_completed"] and r["attachment_readbacks_verified"] == 2
                   and r["physical_profiles_completed"] == 2),
    ):
        try:
            report = fn()
            failed |= not complete(report)
        except Exception as exc:
            report = {**_flags(), "scope": scope, "diagnostic_error_type": type(exc).__name__}
            failed = True
        reports.append(report)
    return reports, bool(failed)


CAMP_XLSX_MARKER = "Diagnose the exact Campobasso listed workbook refusal"
CAMP_XLSX_SCOPE = "campobasso_nov23_exact_listed_workbook_diagnostic"


def audit_campobasso_workbook(store, scanner, coordinates, error_codes, *, pin=CAMP_PINS[0]):
    """Recheck only the listed workbook; never substitute diagnostic shape for approval."""
    population, _, digest, size, _ = pin
    if population != "listed":
        raise ValueError("Only the listed workbook is in scope")
    report = {**_flags(), "scope": CAMP_XLSX_SCOPE, "attachment_sha256": digest,
              "attachment_bytes": size, "archive_readback_verified": False,
              "strict_structure_passed": False, "diagnostic_completed": False}
    try:
        raw = _read(store, digest, size, MAX_ATTACHMENT)
    except Exception as exc:
        report["readback_error_type"] = type(exc).__name__
        return report
    report["archive_readback_verified"] = True
    try:
        report["strict_profile"] = scanner(raw)
        report["strict_structure_passed"] = True
        report["diagnostic_completed"] = True
    except Exception as exc:
        reason = error_codes.get(str(exc), "unclassified_library_failure")
        report["strict_review_code"] = reason
        report["diagnostic_completed"] = reason != "unclassified_library_failure"
        # Only the existing narrow review branch may examine geometry. No
        # strict rejection is cleared; only aggregate shape evidence is emitted.
        if reason in {"declared_dimensions_out_of_bounds", "empty_sheet"}:
            try:
                report["redacted_coordinate_diagnostic"] = coordinates(raw)
            except Exception as geometry_error:
                report["coordinate_review_code"] = error_codes.get(
                    str(geometry_error), "unclassified_geometry_failure")
            else:
                try:
                    report["redacted_sparse_shape_review"] = scanner(raw, _review_sparse=True)
                except Exception as sparse_error:
                    report["sparse_review_code"] = error_codes.get(
                        str(sparse_error), "unclassified_sparse_review_failure")
    return report


def run_selected_campobasso_workbook(store, scanner, coordinates, error_codes):
    if not selected_from_environment(marker=CAMP_XLSX_MARKER):
        return None, False
    report = audit_campobasso_workbook(store, scanner, coordinates, error_codes)
    return report, not (report["archive_readback_verified"] and report["diagnostic_completed"])
