"""Reconcile the dated 7 December Catanzaro PDFs without exporting records."""
from io import BytesIO
import json

import pdfplumber

from .catanzaro_dec07_source import PINS, REVISION
from .dec03_family_census import _verified, family_census, prior_headers
from .dec03_landing_review import PINS as SOURCE_PRIOR_PINS

AUTHORITY = "catanzaro"
# The 1 December originals are comparators, never approval for 7 December.
PRIOR = {role: (role, digest, size)
         for role, _, digest, size, _ in SOURCE_PRIOR_PINS[AUTHORITY][1]}
COUNT_FIELDS = (
    "pages", "physical_rows", "blank_rows", "matched_header_rows", "unresolved_rows",
    "number_only_rows", "layout_marker_rows", "family_data_rows",
    "section_heading_unresolved_pages", "duplicate_source_keys_or_ordinals",
)
REVIEW_FIELDS = (
    "strict_identifier_rows", "identifier_requires_review_rows",
    "listing_date:calendar", "listing_date:blank", "listing_date:unresolved",
    "expiry_date:calendar", "expiry_date:blank", "expiry_date:unresolved",
    "application_date:calendar", "application_date:blank", "application_date:unresolved",
    "nonempty_other_note_requires_review",
)


def _scan(previous, raw, role, digest):
    with pdfplumber.open(BytesIO(previous)) as pdf:
        headers = prior_headers(pdf.pages, AUTHORITY, role)
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return family_census(pdf.pages, AUTHORITY, role, headers, digest,
                             include_projection_review=False)


def _aggregate(profile):
    counts = {key: int(profile["counts"].get(key, 0)) for key in COUNT_FIELDS}
    review = {key: int(profile["field_review_counts"].get(key, 0)) for key in REVIEW_FIELDS}
    assessments = sum(review[k] for k in ("strict_identifier_rows", "identifier_requires_review_rows"))
    reconciled = bool(profile["structural_reconciliation_complete"] and
                      assessments == counts["family_data_rows"])
    return {
        "counts": counts, "field_review_counts": review,
        "layout_reconciled": reconciled,
        "provisional_family_count": int(profile["provisional_family_count"]) if reconciled else None,
    }


def audit(store, *, pins=PINS, prior=PRIOR, scan=_scan):
    if (len(pins) != 2 or {p[0] for p in pins} != {"listed", "applicant"}
            or len({p[2] for p in pins}) != 2 or set(prior) != {"listed", "applicant"}):
        raise ValueError("Expected distinct listed and applicant originals")
    reports = []
    for role, _, digest, size, _ in pins:
        report = {"population": role, "current_sha256": digest, "prior_sha256": prior[role][1],
                  "exact_current_verified": False, "exact_comparator_verified": False}
        try:
            if digest == prior[role][1]:
                raise ValueError("Current and comparator must differ")
            raw = _verified(store, (role, digest, size))
            report["exact_current_verified"] = True
            previous = _verified(store, prior[role])
            report["exact_comparator_verified"] = True
            report.update(_aggregate(scan(previous, raw, role, digest)))
        except Exception as exc:
            report["error_type"] = type(exc).__name__
        reports.append(report)
    return {
        "scope": "catanzaro_december_07_exact_layout_review",
        "robot_revision": REVISION, "results": reports,
        "logical_population_approved": False, "privacy_approved": False,
        "public_release_eligible": False, "postgresql_writes": 0, "public_promotions": 0,
    }


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    cfg = StoreConfig.from_env()
    report = audit(EvidenceStore(client_for(cfg), cfg))
    print(json.dumps(report, sort_keys=True))
    return int(any("error_type" in item for item in report["results"]))


if __name__ == "__main__":
    raise SystemExit(main())
