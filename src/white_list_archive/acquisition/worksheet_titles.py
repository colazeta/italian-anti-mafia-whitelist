"""Look for documentary titles where archived links supply only filenames."""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import re
from urllib.parse import urlsplit
from zipfile import ZipFile

from . import rotating_coverage as rotation
from .capture_bindings import _role

# Historical comparison set. Neither ordering nor path establishes a role.
ORIGINALS = {
    "terni": {"4f17418efbfb97d0f962118ecd3178804099d7c88f586bc972c39355dfa1ae2a": 68774},
    "novara": {"15a8f758981156b42202eb5824fffdfb6e52d2948b642a95942eac68326bc358": 37028,
               "252381e2561634ff37d47953b5ffc6c88faff777761bffa8a53bbe3a7b624904": 32499},
    "rieti": {"0e1d6ea01ae0e9d2e5daeaac0d74f870675692a46d05ba7c3ea937e4bf125443": 46469,
              "ac66f4ef718f630bf4467714845d94c32d4f5bdbb39027b64ac6395ad2553105": 50427},
}


def _hint(text):
    if not isinstance(text, str) or len(text) > 1024 or text.startswith("="):
        return None
    normal = " ".join(text.casefold().split())
    if re.search(r"\.(?:xlsx?|pdf|docx?)\b", normal):
        return None
    role = _role(normal)
    if re.search(r"\brichieste da evadere\b|\bhanno (?:chiesto|presentato domanda di) (?:l['’])?iscrizione\b", normal):
        return "applicant" if role in (None, "applicant") else "ambiguous_combined"
    return role


def _settings(member):
    # A print configuration is outside the workbook title vocabulary.
    # Only the standard, numbered OOXML print settings path is recognised.
    return bool(re.fullmatch(r"xl/printerSettings/printerSettings[1-9][0-9]{0,2}\.bin", member.filename))


def _terni_section_hints(book, raw):
    """Text clues in the exact reviewed rectangle only. No grid acceptance."""
    from .replacement_evidence import section_counts
    if sha256(raw).hexdigest() != "968ea88fe9c5f0e0d011fdb14982d703be2f2075ce21bda1162b33b72f58f494":
        return None
    sheet, = book.worksheets
    counts, = coordinate_counts(raw)
    if (sheet.sheet_state != "visible" or counts["greatest_payload_marker_row"] != 794
            or counts["greatest_payload_marker_column"] != 256
            or counts["cell_row_coordinate_conflicts"] or counts["cells_outside_row"]):
        raise ValueError("Worksheet evidence changed")
    rows = sheet.iter_rows(min_row=1, max_row=794, max_col=256, values_only=True)
    # Check individual rows, never concatenate fragments across record boundaries.
    lines = [" ".join(v for v in row if isinstance(v, str) and not v.startswith("=")) for row in rows]
    return section_counts([lines], join_lines=False)


def titles(raw, *, profile=False):
    """Report sheet tab hints separately from captions preceding a recognised column header."""
    from openpyxl import load_workbook
    from .new_authority_archive_probe import header_clues

    if not 0 < len(raw) <= 100_000:
        raise ValueError("Unexpected original size")
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        if (len(members) > 150 or len({m.filename for m in members}) != len(members)
                or sum(m.file_size for m in members) > 8_000_000
                or any(m.flag_bits & 1 or (m.filename.casefold().endswith(".bin") and not _settings(m))
                       for m in members)):
            raise ValueError("Unsupported workbook")
        # Do not let any binary member reach the XML reader. The original, its
        # digest and its catalogue receipt remain unchanged in the archive.
        settings = sum(_settings(m) for m in members)
        stream = BytesIO(raw)
        if settings:
            stream = BytesIO()
            with ZipFile(stream, "w") as xml_parts:
                for m in members:
                    if not _settings(m):
                        xml_parts.writestr(m.filename, archive.read(m))
            stream.seek(0)
    workbook = load_workbook(stream, read_only=True, data_only=False, keep_links=False)
    try:
        if not 1 <= len(workbook.worksheets) <= 12:
            raise ValueError("Unexpected workbook dimensions")
        tab, captions, headers = set(), set(), 0
        for ws in workbook.worksheets:
            if ws.sheet_state != "visible":
                continue
            tab.add(_hint(ws.title))
            pending = set()
            for row in ws.iter_rows(min_row=1, max_row=12, max_col=64, values_only=True):
                if len(header_clues(row)) >= 2:
                    headers += 1
                    captions.update(pending)
                    break
                values = [v for v in row if v is not None and str(v).strip()]
                if len(values) == 1 and isinstance(values[0], str):
                    pending.add(_hint(values[0]))
                elif values:
                    # Do not scan later lines as possible titles after an unknown grid starts.
                    break
        result = dict(sheet_hints=sorted(tab-{None}), caption_hints=sorted(captions-{None}),
                      headers=headers, excluded_printer_settings=settings)
        if profile:
            try:
                hints = _terni_section_hints(workbook, raw)
                if hints is not None:
                    result["sheet_signals"] = hints
            except Exception:
                result["section_check_unverified"] = True
    finally:
        workbook.close()
    if profile:
        # A physical grid is useful even if no caption names the population.
        # Retain only closed counts. A failed geometry check must remain visible.
        from . import new_authority_archive_probe as probe
        data = stream.getvalue()
        try:
            result["grid"] = _grids(probe.workbook_structure(data))
        except Exception as exc:
            result["grid_unverified"] = True
            code = _review_code(exc)
            result["grid_error"] = code
            if code in {"declared_dimensions_out_of_bounds", "empty_sheet",
                        "dimension_row_conflict", "dimension_column_conflict"}:
                _diagnose(data, result)
    return result


def _review_code(exc):
    from .new_authority_archive_probe import SAFE_STRUCTURE_ERROR_CODES
    return SAFE_STRUCTURE_ERROR_CODES.get(str(exc), "unclassified_structure_failure")


def _grids(report):
    """Closed counts, including the empty parts of a sparse diagnostic."""
    fields = ("physical_rows", "physical_columns", "row_shapes", "recognised_header_role_counts",
              "ambiguous_header_rows", "partial_header_role_combinations",
              "aligned_rows_not_record_census", "repeated_header_subtype_columns_unbound",
              "ambiguous_header_role_column_occurrences", "header_subtype_column_clues")
    return [({k: sheet[k] for k in ("physical_rows", "physical_columns", "empty_encoded_part")}
             if sheet.get("empty_encoded_part") is True else {k: sheet[k] for k in fields})
            for sheet in report["worksheets"]]


def coordinate_counts(data):
    from .new_authority_archive_probe import workbook_coordinate_diagnostic
    fields = ("encoded_row_elements", "encoded_cell_elements", "greatest_encoded_row",
              "greatest_encoded_column", "greatest_payload_marker_row", "greatest_payload_marker_column",
              "explicit_tail_rows_format_only", "out_of_policy_cell_elements",
              "cell_row_coordinate_conflicts", "cells_outside_row")
    parts = workbook_coordinate_diagnostic(data)["xml_parts"]
    return [{k: p[k] for k in fields} for p in parts]


def _diagnose(data, result):
    """An XML check can explain a failed grid, never reverse it."""
    from .new_authority_archive_probe import workbook_structure
    try:
        parts = coordinate_counts(data)
        result["coordinate_counts"] = parts
        if any(p["cell_row_coordinate_conflicts"] or p["cells_outside_row"] for p in parts):
            return
        review = workbook_structure(data, _review_sparse=True)
        if review.get("diagnostic_only") is True and review.get("record_census") is False:
            result["sparse_grids"] = _grids(review)
    except Exception as exc:
        result["diagnostic_error"] = _review_code(exc)


def _linked_entries(robot, report, start, documents):
    """Re-establish each input from this sweep. Never transfer an old binding."""
    urls = {url for url in documents if urlsplit(url).path.lower().endswith(".xlsx")}
    if len(urls) != len(ORIGINALS[robot["authority_key"]]):
        raise ValueError("Changed workbook count")
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    found = {}
    for url in sorted(urls):
        resource = report["resources"][url]
        if (not rotation.robots.allowed(url, robot["allowed_hosts"])
                or resource.get("resolved_url") != url or url not in report["captured_urls"]
                or url not in report["discovered_documents"]):
            raise ValueError("Unbound workbook")
        entry = rotation._entry(report, url, "candidate", start)
        if (not entry or entry["state"]["byte_size"] > 100_000
                or any(str(r.get("content_type", "")).split(";")[0].strip().lower() != mime
                       for r in (entry["state"], resource))
                or entry["state"]["sha256"] in found):
            raise ValueError("Unverified or duplicate workbook")
        found[entry["state"]["sha256"]] = entry
    return found


def inspect_titles(robot, report, store, proofs, *, linked_documents=None):
    key = robot["authority_key"]
    if key not in ORIGINALS:
        return None
    stage = "check"
    try:
        if (report.get("authority_key") != key or report.get("status") not in {"baseline", "changed", "unchanged"}
                or report.get("checked_at") != report.get("last_successful_check_at")):
            raise ValueError("Incomplete territorial check")
        start = rotation.transform._capture_timestamp_utc(report["checked_at"])
        if start is None:
            raise ValueError("Missing check time")
        results = {}
        stage = "index"
        if linked_documents is not None:
            results = _linked_entries(robot, report, start, linked_documents)
        else:
            # Standalone replay of the exact historical inputs only.
            for url, resource in report["resources"].items():
                digest = resource.get("sha256")
                if digest not in ORIGINALS[key] or resource.get("last_checked_at") != report["checked_at"]:
                    continue
                if (not rotation.robots.allowed(url, robot["allowed_hosts"]) or resource.get("resolved_url") != url
                        or digest in results or resource["byte_size"] != ORIGINALS[key][digest]):
                    raise ValueError("Ambiguous input")
                entry = rotation._entry(report, url, "candidate", start)
                if not entry:
                    raise ValueError("Missing discovery receipt")
                results[digest] = entry
            if set(results) != set(ORIGINALS[key]):
                raise ValueError("Incomplete comparison")
    except Exception:
        return {"status": "unverified", "stage": stage}

    # Keep one unreadable workbook from hiding independent checks. The keys
    # are the pinned file digests, never cells or workbook-supplied values.
    outputs = {}
    failed = False
    for digest, entry in results.items():
        stage = "receipt"
        try:
            raw, proofs["workbook_"+digest] = rotation._verify(store, entry)
            stage = "workbook"
            outputs[digest] = titles(raw, profile=linked_documents is not None)
            if outputs[digest].get("grid_unverified"):
                failed = True
        except Exception:
            failed = True
            outputs[digest] = {"unverified": stage}
    result = {"status": "unverified" if failed else "diagnostic_only", "originals": outputs}
    if linked_documents is not None:
        result["changed_since_reference"] = len(results.keys() - ORIGINALS[key].keys())
    return result
