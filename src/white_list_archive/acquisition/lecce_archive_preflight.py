"""Read-only source review of the latest archived Lecce PDF pair.

No row-level output, source edition approval, or publication. September's
strict parser is not modified or used to approve a November edition.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from io import BytesIO
import argparse
import json
import re

import pdfplumber

from white_list_archive.acquisition.dec03_landing_review import MAX_HTML, _Anchors, _read
from white_list_archive.parsers.lecce_tables import (
    _ADMIN_PREFIXES, _REVIEWED_MALFORMED_DATES, _iso_if_valid, _status, _strict_identifiers,
)
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

ROBOT_REVISION = "d59c67677586b0b6cb373d69bcdcb1713fc0d1bd"
PINS = (
    ("listed", "a33d02c78e5ca35a4aaae3427845267be83eb2f0e0160434943d2673755d5b6f", 1645131),
    ("applicant", "956a646a31a16745b5c97f1db7d266a6c7d6d33511720122863ac418b2bb91b5", 284598),
)
MAX_BYTES = 5_000_000
MAX_PAGES = 150
MAX_ROWS = 20_000
MARKER = "19/11/2026"
NEWER_PINS = (
    ("listed", "30171690a3431cb8aea0d16d477004e4fdd6d5c96640659dcf39a281f4f751b7", 1633693),
    ("applicant", "f30127220a9e5b6faed9d48a98ccf8913311c8f49c3bd415f8d2c1df8a6e9e0e", 284516),
)
# The date labels are discovery clues only, not approved reference dates.
EDITION_PROFILES = {
    "2026-11-19": (PINS, ROBOT_REVISION, MARKER, "lecce_2026_11_19_archived_pair_source_only"),
    "2026-11-25": (NEWER_PINS, "f0bfd25aaa98e8aba43e1a452601cb33942149db", "25/11/2026",
                   "lecce_2026_11_25_archived_pair_source_only"),
}
NOV25_LANDING = ("https://prefettura.interno.gov.it/it/prefetture/lecce/evidenza/white-list",
                 "85270a05ae4fc3de1bbcada483f53caf7ad61a53614e333f2a2726fdec3cc3bc", 136542)
_NOV25_ROOT = "https://prefettura.interno.gov.it/sites/default/files/49/2026-11/"
NOV25_ANCHORS = (
    ("listed", _NOV25_ROOT + "elenco-white-list-per-categoria-aggiornato-25-novembre-2026_0.pdf",
     "elenco white list per categoria aggiornato 25 novembre 2026"),
    ("applicant", _NOV25_ROOT + "elenco-richiedenti-iscrizione-aggiornato-25-novembre-2026_1.pdf",
     "elenco richiedenti iscrizione aggiornato 25 novembre 2026"),
)
APPLICANT_HEADER = [
    "RAGIONE SOCIALE", "SEDE LEGALE", "CODICE FISCALE",
    "DATA DI PRESENTAZIONE DELL'ISTANZA",
]
SECTION = re.compile(r"^SEZIONE\s+([IVX]+)\b", re.I)
SECTIONS = frozenset(("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"))
NOV25_DATE_GATE = (80, 2208, 1819, 877, 5)
_PRIOR_DATE_LITERALS = frozenset(
    (name, role, raw) for _page, _row, name, role, raw in _REVIEWED_MALFORMED_DATES
)


def _date_treatment(groups, counts, *, expected, baseline):
    missing = {row: tuple((role, raw) for role, raw in zip(("listing", "expiry"), row[4:6])
                          if raw and not _iso_if_valid(raw)) for row in groups}
    exceptions = {row: fields for row, fields in missing.items() if fields}
    envelope = (counts["pages"], counts["physical_rows"], counts["candidate_data_shaped_rows"],
                len(groups), len(exceptions))
    if envelope != expected or counts["unclassified_rows"]:
        return {"finding": "listed_date_envelope_unreconciled", "treatment_ready_for_review": False}
    prior_groups = sum(all((row[0], role, raw) in baseline for role, raw in fields)
                       for row, fields in exceptions.items())
    counts_by_role = Counter(role for fields in exceptions.values() for role, _raw in fields)
    # Comparison supports preserving the same unresolved field, never identity,
    # date correction, or approval of a candidate/older edition by inheritance.
    return {
        "finding": "retain_invalid_date_fields_unset",
        "treatment_ready_for_review": True,
        "groups_matching_prior_documented_null_date_literals": prior_groups,
        "groups_requiring_new_editorial_review": len(exceptions) - prior_groups,
        "listing_fields_to_keep_unset": counts_by_role["listing"],
        "expiry_fields_to_keep_unset": counts_by_role["expiry"],
        "groups_with_already_empty_date_field": sum(not row[4] or not row[5] for row in groups),
        "repaired_dates": 0,
    }


def labelled_marker_clue(text, marker):
    # A matching date in a source row is not a labelled edition header.
    # Keep this finite and do not log the text or other dates.
    label = r"\b(?:aggiornat[oaie]|aggiornamento|situazione)\s+(?:al|del|alla data del)\s*:?\s*"
    return bool(re.search(label + re.escape(marker) + r"(?!\d)", text, re.I))


def profile_pages(pages, population, *, marker=MARKER, date_gate=None):
    """Census every physical row; report only bounded, aggregate review clues."""
    if population not in {"listed", "applicant"}:
        raise ValueError("Unknown population")
    counts, widths, sections, statuses = Counter(), Counter(), Counter(), Counter()
    grouped = set()
    group_sections = {}
    group_statuses = {}
    group_exception_flags = {}
    residual_shapes, unresolved_status_shapes, unresolved_date_shapes = Counter(), Counter(), Counter()

    def residual(cells, reason):
        counts["unclassified_rows"] += 1
        nonblank = sum(bool(v) for v in cells)
        residual_shapes[f"{reason}:width_{len(cells)}:nonblank_{nonblank}"] += 1
    section = None
    expected_width = 7 if population == "listed" else 4
    for page in pages:
        counts["pages"] += 1
        if counts["pages"] > MAX_PAGES:
            raise ValueError("Page limit exceeded")
        counts["filename_date_marker_pages"] += marker in (page.extract_text() or "")
        tables = page.find_tables()
        counts["tables"] += len(tables)
        counts["pages_not_one_table"] += len(tables) != 1
        # Inspect only positively bounded space before the first table. Do
        # not assume a header when geometry is absent or a table starts at 0.
        page_labelled = False
        tops = [getattr(table, "bbox", None) for table in tables]
        width, height = getattr(page, "width", 0), getattr(page, "height", 0)
        if (tops and all(box is not None and len(box) == 4 for box in tops)
                and 0 < width <= 5000 and 0 < height <= 5000):
            top = min(box[1] for box in tops)
            if 0 < top <= height:
                header = page.crop((0, 0, width, top)).extract_text() or ""
                page_labelled = labelled_marker_clue(header, marker)
                counts["pages_with_bounded_header_geometry"] += 1
        for table in tables:
            for raw in table.extract():
                counts["physical_rows"] += 1
                if counts["physical_rows"] > MAX_ROWS:
                    raise ValueError("Row limit exceeded")
                cells = [_clean(v) for v in raw]
                widths[str(len(cells))] += 1
                if not any(cells):
                    counts["blank_rows"] += 1
                    continue
                if len(cells) != expected_width:
                    residual(cells, "unexpected_width")
                    continue
                first = cells[0]
                if population == "listed":
                    match = SECTION.match(first)
                    if first.startswith("SEZIONE"):
                        section = match.group(1).upper() if match else None
                        if section not in SECTIONS:
                            section = None
                            residual(cells, "unknown_section")
                        else:
                            counts["section_heading_rows"] += 1
                        continue
                    if any(first.startswith(prefix) for prefix in _ADMIN_PREFIXES):
                        counts["administrative_header_rows"] += 1
                        page_labelled |= labelled_marker_clue(" ".join(cells), marker)
                        continue
                    if not first or section is None:
                        residual(cells, "missing_name_or_section")
                        continue
                    identifier, dates = cells[3], cells[4:6]
                    try:
                        status = _status(cells[6])
                    except RuntimeError:
                        status = "unreviewed"
                        note = cells[6].casefold()
                        for key, pattern in (("renewal", r"\brinnov\w*"),
                                             ("pending", r"\b(?:istruttoria|attesa|corso)\b"),
                                             ("expiry", r"\bscad\w*"),
                                             ("adverse", r"\b(?:revoc\w*|dinieg\w*|cancell\w*|interditt\w*)")):
                            if re.search(pattern, note):
                                unresolved_status_shapes[key] += 1
                        unresolved_status_shapes["unreviewed_total"] += 1
                    statuses[status] += 1
                    sections[section] += 1
                    group_key = tuple(cells)
                    grouped.add(group_key)
                    group_statuses[group_key] = status
                    group_sections.setdefault(group_key, Counter())[section] += 1
                    group_exception_flags[group_key] = (
                        status == "unreviewed",
                        any(value and not _iso_if_valid(value) for value in dates),
                        not bool(_strict_identifiers(identifier)),
                    )
                else:
                    if cells == APPLICANT_HEADER:
                        counts["administrative_header_rows"] += 1
                        continue
                    if not first or not cells[2]:
                        residual(cells, "missing_name_or_identifier")
                        continue
                    identifier, dates = cells[2], cells[3:4]
                counts["candidate_data_shaped_rows"] += 1
                counts["rows_with_identifier_syntax"] += bool(_strict_identifiers(identifier))
                counts["rows_with_blank_identifier_field"] += not identifier
                counts["rows_with_unparseable_nonblank_date"] += any(
                    value and not _iso_if_valid(value) for value in dates)
                counts["rows_with_blank_date"] += any(not value for value in dates)
                for value in dates:
                    if value and not _iso_if_valid(value):
                        kind = ("numeric_date_shape" if re.fullmatch(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}", value)
                                else "other_nonblank")
                        unresolved_date_shapes[kind] += 1
        counts["labelled_edition_marker_clue_pages"] += page_labelled
    if not counts["pages"] or not counts["physical_rows"]:
        raise ValueError("No physical census")
    categories = ("blank_rows", "unclassified_rows", "section_heading_rows",
                  "administrative_header_rows", "candidate_data_shaped_rows")
    if sum(counts[k] for k in categories) != counts["physical_rows"]:
        raise ValueError("Unreconciled physical census")
    group_review = Counter()
    if population == "listed":
        for key, flags in group_exception_flags.items():
            for label, flag in zip(("unreviewed_status", "unparseable_nonblank_date", "identifier_syntax_missing"), flags):
                group_review[label] += bool(flag)
            group_review["groups_with_any_review_flag"] += any(flags)
            group_review["groups_with_repeated_same_section"] += any(n > 1 for n in group_sections[key].values())
        if len(group_statuses) != len(grouped) or sum(sum(v.values()) for v in group_sections.values()) != counts["candidate_data_shaped_rows"]:
            raise ValueError("Unreconciled exact tuple groups")
    result = {
        "counts": {k: counts[k] for k in (
            "pages", "filename_date_marker_pages", "tables", "pages_not_one_table",
            "pages_with_bounded_header_geometry", "labelled_edition_marker_clue_pages",
            "physical_rows", *categories, "rows_with_identifier_syntax",
            "rows_with_blank_identifier_field", "rows_with_unparseable_nonblank_date",
            "rows_with_blank_date")},
        "widths": dict(sorted(widths.items())),
        "candidate_sector_rows": dict(sorted(sections.items())),
        "listed_status_clues": dict(sorted(statuses.items())),
        "unclassified_row_shape_counts": dict(sorted(residual_shapes.items())),
        "unreviewed_status_shape_counts_not_status_mapping": dict(sorted(unresolved_status_shapes.items())),
        "unparseable_date_field_shapes": dict(sorted(unresolved_date_shapes.items())),
        "listed_exact_cell_tuple_groups_not_entities": len(grouped) if population == "listed" else None,
        "listed_group_status_clues_not_approved": dict(sorted(Counter(group_statuses.values()).items())),
        "listed_group_review_flags_not_approved": dict(sorted(group_review.items())),
        "source_edition_approved": False,
        "privacy_approved": False,
        "logical_record_census_approved": False,
    }
    if population == "listed" and date_gate is not None:
        result["listed_invalid_date_treatment"] = _date_treatment(
            grouped, counts, expected=date_gate, baseline=_PRIOR_DATE_LITERALS,
        )
    return result


def profile_pdf(raw, population, *, marker=MARKER, date_gate=None):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES or not raw.startswith(b"%PDF-"):
        raise ValueError("Invalid bounded PDF")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return profile_pages(pdf.pages, population, marker=marker, date_gate=date_gate)


def audit_pair(store, *, pins=PINS, scanner=None, marker=MARKER,
               scope=EDITION_PROFILES['2026-11-19'][3], robot_revision=ROBOT_REVISION):
    if scanner is None:
        scanner = lambda raw, population: profile_pdf(raw, population, marker=marker)
    if len(pins) != 2 or {p[0] for p in pins} != {"listed", "applicant"}:
        raise ValueError("Both population pins required")
    results = []
    for population, digest, size in pins:
        item = {"population": population, "original_sha256": digest,
                "expected_bytes": size, "source_bytes_verified": False}
        try:
            raw = store.read_digest_verified(digest)
            if len(raw) != size or sha256(raw).hexdigest() != digest:
                raise ValueError("Original identity mismatch")
            item["source_bytes_verified"] = True
            item["physical_profile"] = scanner(raw, population)
        except Exception as exc:
            # Exception text can contain source values; never log it.
            item["error_type"] = type(exc).__name__
            item["review_code"] = "source_review_incomplete"
        results.append(item)
    return {
        "scope": scope,
        "robot_revision": robot_revision,
        "originals_expected": 2,
        "originals_sha_verified": sum(x["source_bytes_verified"] for x in results),
        "physical_profiles_completed": sum("physical_profile" in x for x in results),
        "source_edition_approved": False, "privacy_approved": False,
        "official_edition_date_approved": False, "public_release_eligible": False,
        "postgresql_writes": 0, "public_promotions": 0,
        "results": results,
    }


def review_nov25_landing(raw):
    """Exact link and visible label must agree; don't treat URL names as evidence."""
    if len(raw) > MAX_HTML:
        raise ValueError("HTML size bound")
    p = _Anchors(NOV25_LANDING[0], [url for _, url, _ in NOV25_ANCHORS])
    p.feed(raw.decode("utf-8", errors="strict"))
    p.close()
    if p.current is not None:
        raise ValueError("Unclosed target anchor")
    return {
        pop: {"exact_anchors": len(p.labels[url]),
              "explicit_role_and_update_labels": p.labels[url].count(label)}
        for pop, url, label in NOV25_ANCHORS
    }


def _nov25_landing_evidence(store, paired_receipt):
    _, digest, size = NOV25_LANDING
    result = {"landing_sha256": digest, "landing_bytes": size,
              "landing_readback_verified": False, "both_exact_dated_anchors_verified": False}
    try:
        labels = review_nov25_landing(_read(store, digest, size, MAX_HTML))
    except Exception as exc:
        return {**result, "landing_error_type": type(exc).__name__}
    return {**result, "landing_readback_verified": True, "roles": labels,
            "both_exact_dated_anchors_verified": (
                paired_receipt["originals_sha_verified"] == 2 and
                all(x == {"exact_anchors": 1, "explicit_role_and_update_labels": 1}
                    for x in labels.values()))}


def audit_edition(store, edition, *, scanner=None, date_treatment=False):
    # Closed profile lookup: no unreviewed digest/date overrides from CLI.
    pins, revision, marker, scope = EDITION_PROFILES[edition]
    if date_treatment:
        if edition != "2026-11-25" or scanner is not None:
            raise ValueError("Date treatment is restricted to the pinned 25 November edition")
        scanner = lambda raw, population: profile_pdf(
            raw, population, marker=marker, date_gate=NOV25_DATE_GATE,
        )
    result = audit_pair(store, pins=pins, scanner=scanner, marker=marker,
                        scope=scope, robot_revision=revision)
    if edition == "2026-11-25":
        result["dated_landing_evidence"] = _nov25_landing_evidence(store, result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=tuple(EDITION_PROFILES), default="2026-11-19")
    parser.add_argument("--date-treatment", action="store_true")
    args = parser.parse_args(argv)
    edition = args.edition
    if args.date_treatment and edition != "2026-11-25":
        parser.error("--date-treatment requires the exact 2026-11-25 edition")
    _, revision, _, scope = EDITION_PROFILES[edition]
    try:
        cfg = StoreConfig.from_env()
        report = audit_edition(EvidenceStore(client_for(cfg), cfg), edition, date_treatment=args.date_treatment)
    except Exception:
        report = {"scope": scope, "robot_revision": revision,
                  "review_code": "protected_source_read_unavailable",
                  "originals_expected": 2, "originals_sha_verified": 0,
                  "physical_profiles_completed": 0, "public_release_eligible": False,
                  "source_edition_approved": False, "privacy_approved": False,
                  "postgresql_writes": 0, "public_promotions": 0}
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
