"""Finite Dec 11 Trento / Dec 10 Vicenza archived-source review.

The large Trento listed input is admitted only by its exact frozen identity,
not by relaxing the ordinary rotation or publication parser bounds. No logical
record census, edition, field publication, or parser binding is approved.
"""
from collections import Counter
from io import BytesIO
import re

import pdfplumber

from . import auto_transform as transform
from . import new_authority_archive_probe as workbook
from . import paired_discovery, rotating_coverage
from .dec03_landing_review import HOST, review_html, _date_label, _population_label

MARKER = "Review pinned December Trento and Vicenza originals"
REVISION = "6cb8612c0bf754769e817a0e49f5b5cb0cf358ff"
SCOPE = "trento_vicenza_december_physical_review"
PINS = {
    "trento": (
        (
            (HOST + "/it/prefetture/trento/white-list-elenco-imprese-iscritte",
             "004ed9f42d130108aafa3b5c5a10e17bc82affb0fe9fa02a7bab72e67e981157", 78707),
            (HOST + "/it/prefetture/trento/white-list-elenco-imprese-richiedenti",
             "b647da3298b387474063acf47bde9a94be66b2ac67a2bb8834cbc8aa65f208a8", 78588),
        ),
        (
            ("listed", HOST + "/sites/default/files/86/2026-12/imprese-iscritte-11-dicembre-2026.pdf",
             "d7839536c105bed40c6d7485be5e7c2fe7875ea3bc2fa9f552a7129efcfa30f8", 7703399, "2026-12-11"),
            ("applicant", HOST + "/sites/default/files/86/2026-12/imprese-richiedenti-11-dicembre-2026.pdf",
             "d2b37f3470ac7fd88020e856c1ca4d059382b8ff11bf6662de7fa24519d263a7", 370674, "2026-12-11"),
        ),
    ),
    "vicenza": (
        ((HOST + "/it/prefetture/vicenza/evidenza/white-list",
          "eba1ae8578f82dfd3ddc58def32ad7d354abb22c8590a042d5a73fdde4375205", 117349),),
        (
            ("listed", HOST + "/sites/default/files/85/2026-12/antimafia-white_list-imprese_iscritte_1.xlsx",
             "f1caf73bdce4265d4a26ac007275a5f177a8c1fc6d147cdd9219e62c3df49831", 67564, None),
            ("applicant", HOST + "/sites/default/files/85/2026-12/antimafia-white-list-imprese-richiedenti_2.xlsx",
             "ba2118dbc7412abd2864917ad011576186108e1d6302156845b09d55d512b369", 11123, None),
        ),
    ),
}
MAX_PAGES = 400
MAX_ROWS = 20000
MAX_CELLS = 200000
MAX_PDF_BYTES = 8000000
_IDENTIFIER = re.compile(r"(?<![A-Z0-9])(?:[0-9]{11}|[A-Z0-9]{16})(?![A-Z0-9])")
_DATE = re.compile(r"\b[0-9]{1,2}[./-][0-9]{1,2}[./-]20[0-9]{2}\b")


def _flags():
    return dict(edition_approved=False, population_census_approved=False,
                privacy_approved=False, approvals=0, publications=0, database_writes=0)


def pdf_pages(pages, role):
    """Count physical shapes, not logical rows; do not emit source text."""
    if role not in {"listed", "applicant"} or not 0 < len(pages) <= MAX_PAGES:
        raise ValueError("Invalid bounded PDF scope")
    counts, widths, tables_per_page = Counter(), Counter(), Counter()
    for number, page in enumerate(pages, 1):
        try:
            tables = page.find_tables()
            tables_per_page[str(len(tables))] += 1
            if len(tables) > 20:
                raise ValueError("PDF table bound")
            for table in tables:
                for raw in table.extract() or []:
                    cells = tuple(" ".join(str(c or "").split()) for c in raw)
                    counts["physical_rows"] += 1
                    counts["physical_cells"] += len(cells)
                    if (counts["physical_rows"] > MAX_ROWS or counts["physical_cells"] > MAX_CELLS
                            or len(cells) > 30 or sum(map(len, cells)) > 250000):
                        raise ValueError("PDF physical bound")
                    widths[str(len(cells))] += 1
                    if not any(cells):
                        counts["blank_rows"] += 1
                    elif cells and "ragione" in cells[0].casefold() and "social" in cells[0].casefold():
                        counts["header_shaped_rows"] += 1
                    else:
                        counts["other_nonblank_rows"] += 1
                        if len(cells) >= 4 and _IDENTIFIER.search(cells[3].upper()):
                            counts["identifier_slot_shape_rows"] += 1
                        if any(_DATE.search(c) for c in cells):
                            counts["date_shape_rows"] += 1
                        if cells and cells[-1].casefold() == "aggiornamento in corso":
                            counts["update_marker_rows"] += 1
            # Only first and last text pages; a margin clue is not an edition.
            if number in {1, len(pages)}:
                content = page.extract_text() or ""
                if len(content) > 250000:
                    raise ValueError("PDF margin text bound")
                counts["sampled_text_pages"] += 1
                for line in content.splitlines():
                    label = " ".join(line.casefold().split())
                    if len(label) <= 160 and _population_label(label) == role:
                        counts["population_label_lines"] += 1
                        counts["candidate_date_label_lines"] += int(_date_label(label, "2026-12-11"))
        finally:
            page.close()
    if sum(counts[k] for k in ("blank_rows", "header_shaped_rows", "other_nonblank_rows")) != counts["physical_rows"]:
        raise ValueError("Unreconciled physical rows")
    return {"pages": len(pages), "counts": dict(counts), "widths": dict(widths),
            "tables_per_page": dict(tables_per_page), "logical_record_census_approved": False}


def pdf_profile(raw, role):
    if not isinstance(raw, bytes) or len(raw) > MAX_PDF_BYTES or not raw.startswith(b"%PDF-"):
        raise ValueError("Invalid bounded PDF")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return pdf_pages(pdf.pages, role)


def _sheet_summary(profile):
    return [{"sheet_index": s["sheet_index"], "physical_rows": s["physical_rows"],
             "physical_columns": s["physical_columns"],
             "empty_encoded_part": s.get("empty_encoded_part") is True}
            for s in profile["worksheets"]]


def workbook_profile(raw):
    """Separate strict rejection from bounded geometry evidence."""
    try:
        return {"strict_structure_passed": True, "diagnostic_completed": True,
                "sheets": _sheet_summary(workbook.workbook_structure(raw))}
    except Exception as exc:
        code = workbook.SAFE_STRUCTURE_ERROR_CODES.get(str(exc), "unclassified_failure")
    result = {"strict_structure_passed": False, "strict_review_code": code,
              "diagnostic_completed": False}
    if code not in {"declared_dimensions_out_of_bounds", "empty_sheet"}:
        return result
    try:
        geometry = workbook.workbook_coordinate_diagnostic(raw)
        fields = ("encoded_row_elements", "encoded_cell_elements", "greatest_encoded_row",
                  "greatest_encoded_column", "greatest_payload_marker_row",
                  "out_of_policy_explicit_row_elements", "out_of_policy_cell_elements")
        result["coordinate_parts"] = [
            {k: part[k] for k in fields if type(part.get(k)) is int}
            for part in geometry["xml_parts"]]
        result["diagnostic_completed"] = True
        try:
            result["sparse_diagnostic_sheets"] = _sheet_summary(
                workbook.workbook_structure(raw, _review_sparse=True))
        except Exception as exc:
            result["sparse_review_code"] = workbook.SAFE_STRUCTURE_ERROR_CODES.get(
                str(exc), "unclassified_failure")
    except Exception:
        result["coordinate_diagnostic_failed"] = True
    return result


def _entry(report, key, role, pin, start):
    url, digest, size = pin
    resource = report["resources"][url]
    expected_role = "landing" if role == "landing" else "candidate"
    if (resource.get("role") != expected_role or resource.get("sha256") != digest
            or resource.get("archived_sha256") != digest or resource.get("byte_size") != size
            or resource.get("last_checked_at") != report["checked_at"]):
        raise ValueError("Pinned current resource mismatch")
    if role == "landing":
        entry = rotating_coverage._entry(report, url, "landing", start)
    else:
        # Exact finite pin, including the 7.7 MB listed PDF. The generic
        # rotation's size bound is unchanged; no arbitrary URLs or sizes.
        if (key not in PINS or (role, url, digest, size) not in
                {p[:4] for p in PINS[key][1]} or not 0 < size <= MAX_PDF_BYTES):
            raise ValueError("Outside finite attachment scope")
        entry = paired_discovery._entry(report["resources"], key, role, pin, start)
    if (not entry or resource.get("capture_ids") != [entry["state"].get("capture_id")]
            or entry["state"].get("sha256") != digest or entry["state"].get("byte_size") != size):
        raise ValueError("Capture identity mismatch")
    return entry


def audit(state, store):
    if state.get("schema_version") != 1:
        raise ValueError("Invalid frozen index")
    results, private = [], {}
    for key, (landings, pins) in PINS.items():
        group = {"authority": key, "landings_verified": 0, "landing_profiles_completed": 0,
                 "landings_expected": len(landings), "results": []}
        results.append(group)
        proofs = private[key] = {}
        try:
            report = state["robots"][key]
            start = transform._capture_timestamp_utc(report.get("checked_at"))
            if (start is None or report.get("authority_key") != key
                    or report.get("status") not in {"baseline", "changed", "unchanged"}
                    or report.get("checked_at") != report.get("last_successful_check_at")):
                raise ValueError("Incomplete robot check")
        except Exception:
            continue
        anchors = {p[0]: [] for p in pins}
        for index, pin in enumerate(landings):
            try:
                entry = _entry(report, key, "landing", pin, start)
                raw, proof = paired_discovery._verify(store, entry)
                proofs[f"landing_{index}"] = proof
                group["landings_verified"] += 1
                for row in review_html(raw, pin[0], pins):
                    anchors[row["population"]].append(row)
                group["landing_profiles_completed"] += 1
            except Exception:
                continue
        for role, url, digest, size, _ in pins:
            row = {"population": role, "sha256": digest, "bytes": size,
                   "original_verified": False, "profile_completed": False}
            group["results"].append(row)
            if group["landing_profiles_completed"] == len(landings):
                for field in ("matched_exact_attachment_anchors", "population_label_matches",
                              "conflicting_population_labels", "explicit_candidate_date_label_matches"):
                    row[field] = sum(a[field] for a in anchors[role])
            try:
                entry = _entry(report, key, role, (url, digest, size), start)
                raw, proof = paired_discovery._verify(store, entry)
                proofs[role] = proof
                row["original_verified"] = True
                profile = pdf_profile(raw, role) if key == "trento" else workbook_profile(raw)
                row["physical_profile"] = profile
                row["profile_completed"] = key == "trento" or profile["diagnostic_completed"]
            except Exception:
                continue
    return private, {"scope": SCOPE, **_flags(), "results": results,
                     "originals_expected": 4,
                     "originals_verified": sum(r["original_verified"] for g in results for r in g["results"]),
                     "profiles_completed": sum(r["profile_completed"] for g in results for r in g["results"])}


def complete(report):
    return (report.get("report_verified") is True
            and report.get("originals_verified") == report.get("profiles_completed") == 4
            and len(report.get("results", [])) == 2
            and all(g["landings_verified"] == g["landing_profiles_completed"] == g["landings_expected"]
                    for g in report["results"]))


def run_if_selected(state, store, revision, event, selected_push):
    import os
    if (os.environ.get("GITHUB_JOB") != "transform" or event != "push"
            or not selected_push(marker=MARKER)):
        return None
    if revision != REVISION:
        return {"scope": SCOPE, "report_verified": False, "status": "frozen_revision_mismatch", **_flags()}
    try:
        proofs, result = audit(state, store)
        result["robot_revision"] = revision
        transform.persist_operational_report(store, {"summary": result, "proofs": proofs})
        return {**result, "report_verified": True}
    except Exception:
        return {"scope": SCOPE, "report_verified": False, "status": "review_or_readback_failed", **_flags()}
