"""Read-only QA for three exact archived Arezzo source observations.
Never infer a common edition or release from coexistence on an official page.
"""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZipFile

import openpyxl
from docx import Document

from white_list_archive.acquisition.dec03_landing_review import MAX_HTML, review_html
from white_list_archive.parsers.arezzo_openxml import (
    _applicant_activities, _clean, _source_date, _validate_listed_header,
    parse_arezzo_applicants, parse_arezzo_listed,
)
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

SCOPE = "arezzo_december_exact_observations"
ROBOT_REVISION = "f060de76b79d97c80f936dc14d4270c891e162b9"
HOST = "https://prefettura.interno.gov.it"
BASE = HOST + "/sites/default/files/0/2026-12/"
LANDING = (HOST + "/it/prefetture/arezzo/iscrizione-white-list",
           "6ccbb9866934fea4d81186ca5d30fb47d01e02b01e1ead7a438a366201af5e74", 95388)
PINS = (
    ("listed", BASE + "elenco_imprese_iscritte.xlsx", "e498e27a2e43a7e409e4d950ed5b84b2ecfd5940f83a12fcece607587429f274", 76025, "2026-12-01"),
    ("applicant", BASE + "elenco_imprese_richiedenti_iscrizione.docx", "defc0032f9912eb4a6e516c040014e605660f957558b1a25181b48e98023c96e", 160610, "2026-12-01"),
    ("listed", BASE + "elenco_imprese_iscritte_2.xlsx", "ae86a5550c9ce01bd1de5bd0e6bacac2a15943b3fbdab0762201c64d58ea4b39", 76011, "2026-12-02"),
)
MAX_PACKAGE = 2_000_000


def _read(store, digest, size, maximum):
    if not 0 < size <= maximum:
        raise ValueError("Archived size outside bound")
    raw = store.read_digest_verified(digest)
    if not isinstance(raw, bytes) or len(raw) != size or sha256(raw).hexdigest() != digest:
        raise ValueError("Archived source identity mismatch")
    return raw


def _check_zip(raw, role):
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        if len(members) > 160 or sum(m.file_size for m in members) > 8_000_000:
            raise ValueError("OpenXML archive exceeds review bounds")
        member = "xl/workbook.xml" if role == "listed" else "word/document.xml"
        if archive.namelist().count(member) != 1:
            raise ValueError("Wrong or ambiguous OpenXML source type")


def _present(value):
    return value is not None and bool(str(value).strip())


def _listed_row_gate(row):
    values = list(row) + [None] * max(0, 7 - len(row))
    cleaned = [_clean(x) for x in values[:7]]
    if not any(cleaned):
        return "only_outside_parser_width"
    missing = sum(not cleaned[i] for i in (0, 3, 4, 5))
    if missing:
        labels = {0: "name", 3: "identifier", 4: "listing_date", 5: "expiry_date"}
        if missing > 1:
            return "multiple_required_cells_blank"
        return next("blank_" + label for i, label in labels.items() if not cleaned[i])
    return "candidate_shape" if _source_date(values[5]) else "unparsed_expiry_date"


def _applicant_row_gate(row):
    values = list(row) + [""] * max(0, 6 - len(row))
    cleaned = [_clean(x) for x in values[:6]]
    if not any(cleaned):
        return "only_outside_parser_width"
    if not cleaned[0] or not cleaned[3] or not cleaned[5]:
        return "required_cell_blank"
    if not _source_date(cleaned[5]):
        return "unparsed_application_date"
    try:
        _applicant_activities(cleaned[4])
    except ValueError:
        # Never normalize an unknown activity into a legal source category.
        return "unmapped_activity_wording"
    return "candidate_shape"


def _physical_rows(raw, role):
    """Count physical rows and report only bounded, non-identifying gate categories."""
    if role == "listed":
        book = openpyxl.load_workbook(BytesIO(raw), data_only=True, read_only=True)
        try:
            if len(book.worksheets) != 10:
                raise ValueError("Listed section count changed")
            rows = []
            for sheet in book.worksheets:
                if not sheet.max_row or not sheet.max_column or sheet.max_row > 3000 or sheet.max_column > 30:
                    raise ValueError("Worksheet dimensions outside review bounds")
                top = list(sheet.iter_rows(min_row=1, max_row=5, values_only=True))
                _validate_listed_header(top, sheet.title)
                if not _clean(top[3][0]).casefold().startswith("sezione"):
                    raise ValueError("Listed section heading changed")
                rows.extend(sheet.iter_rows(min_row=6, values_only=True))
        finally:
            book.close()
        width, classifier = 7, _listed_row_gate
    else:
        doc = Document(BytesIO(raw))
        if len(doc.tables) != 1 or not 1 <= len(doc.tables[0].rows) <= 3000:
            raise ValueError("Applicant table shape outside review bounds")
        header = " | ".join(_clean(c.text).casefold() for c in doc.tables[0].rows[0].cells)
        if any(x not in header for x in ("ragione sociale", "sede legale", "codice fiscale",
                                          "attività", "data di presentazione")):
            raise ValueError("Applicant header changed")
        rows = [tuple(cell.text for cell in row.cells) for row in doc.tables[0].rows[1:]]
        width, classifier = 6, _applicant_row_gate
    nonempty = [row for row in rows if any(_present(v) for v in row)]
    return (len(nonempty),
            sum(any(_present(v) for v in row[width:]) for row in nonempty),
            dict(sorted(Counter(classifier(row) for row in nonempty).items())))


def profile(raw, candidate):
    role, url, digest, _, _ = candidate
    _check_zip(raw, role)
    physical, extra, gates = _physical_rows(raw, role)
    parser_name, parser = (("arezzo_listed", parse_arezzo_listed) if role == "listed"
                           else ("arezzo_applicants", parse_arezzo_applicants))
    cfg = {"parser": parser_name, "source_key": "arezzo-qa-" + role,
           "authority_key": "arezzo", "authority_name": "Prefettura di Arezzo",
           "register_key": "arezzo-ordinary", "register_name": "White List ordinaria",
           "source_page_url": LANDING[0], "resource_url": url, "sha256": digest,
           "population_scope": role, "reference_date": "2026-12-05"}
    counts = {"physical_nonempty_data_rows": physical,
              "rows_with_extra_populated_columns": extra, "row_gate_counts": gates}
    try:
        batch = parser(BytesIO(raw), cfg)
    except ValueError:
        return {**counts, "parser_completed": False, "parser_error_type": "ValueError",
                "no_detected_row_gap": False}
    d = batch.diagnostics
    accepted = d["date_rows"] - (d["dropped_date_rows"] if role == "applicant" else 0)
    return {
        **counts,
        "parser_completed": True,
        "parser_candidate_rows_before_grouping": accepted,
        "parser_dropped_rows": d["dropped_date_rows"],
        "parser_candidate_observations": len(batch.records),
        "raw_identifier_only": d["raw_identifier_only"],
        "source_date_conflicts": d.get("date_conflict_identity_groups", 0),
        "malformed_listing_dates_preserved": d.get("malformed_date_rows_preserved", 0),
        "no_detected_row_gap": physical > 0 and not extra and not d["dropped_date_rows"] and accepted == physical,
    }


def audit(store, *, landing=LANDING, pins=PINS, scanner=profile):
    receipt = {"scope": SCOPE, "review_only": True, "robot_revision": ROBOT_REVISION,
               "landing_verified": False, "observations": [], "source_edition_approved": False,
               "common_edition_approved": False, "privacy_approved": False,
               "public_promotions": 0, "postgresql_writes": 0}
    try:
        html = _read(store, landing[1], landing[2], MAX_HTML)
        link_rows = review_html(html, landing[0], pins)
        receipt["landing_verified"] = True
    except Exception as exc:
        receipt["landing_error_type"] = type(exc).__name__
        return receipt
    for pin, link in zip(pins, link_rows, strict=True):
        role, _, digest, size, _ = pin
        item = {"population": role, "original_sha256": digest, "source_bytes_verified": False,
                "anchors": link["matched_exact_attachment_anchors"],
                "role_labels": link["population_label_matches"],
                "role_conflicts": link["conflicting_population_labels"],
                "exact_anchor_candidate_date_matches": link["explicit_candidate_date_label_matches"]}
        receipt["observations"].append(item)
        try:
            raw = _read(store, digest, size, MAX_PACKAGE)
            item["source_bytes_verified"] = True
            if (item["anchors"], item["role_labels"], item["role_conflicts"]) == (1, 1, 0):
                item["aggregate_profile"] = scanner(raw, pin)
        except Exception as exc:
            item["error_type"] = type(exc).__name__
    return receipt


def main():
    try:
        config = StoreConfig.from_env()
        result = audit(EvidenceStore(client_for(config), config))
    except Exception as exc:
        result = {"scope": SCOPE, "review_only": True, "error_type": type(exc).__name__,
                  "source_edition_approved": False, "public_promotions": 0, "postgresql_writes": 0}
    print(json.dumps(result, sort_keys=True))
    return int(not result.get("landing_verified", False))


if __name__ == "__main__":
    raise SystemExit(main())
