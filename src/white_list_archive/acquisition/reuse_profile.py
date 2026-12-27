"""Private field inventory for an exact, reviewed set of source editions.

All counts are observations, never people or businesses. A row is counted once
per measure and measures can overlap. Shape and contact clues are purely lexical.
Zero clues cannot establish anonymity, necessity or authority to distribute.
"""

from __future__ import annotations

from collections import Counter
import re

from white_list_archive.publishing.public_contract import validate_registry
from white_list_archive.publishing.publication_handoff import _groups, records_digest


_FLAGS = (
    "raw_only_rows", "identifier_shape_rows", "other_field_shape_rows",
    "contact_clue_rows", "notes_rows", "status_review_rows", "malformed_date_rows",
)
COUNTERS = (
    "name_rows", "office_rows", "identifier_rows", *_FLAGS, "additional_review_rows",
    "unique_status_dates_rows", "unique_status_dates_activities_rows",
)
_ROUTINE = {"listed", "renewal_requested", "renewal_update_in_progress", "pending"}
_SHAPE = re.compile(r"(?<![A-Z0-9])[A-Z0-9]{16}(?![A-Z0-9])", re.I | re.ASCII)
_CONTACT = re.compile(
    r"@|https?://|www\.|\b(?:tel(?:efono)?|cell(?:ulare)?|fax|pec|e-?mail)\s*[:.]"
    r"|\b(?:tel(?:efono)?|cell(?:ulare)?|fax)\s*\+?\d", re.I,
)
# These are provenance or classifications rather than source cells. In
# particular a mandatory official URL is not a contact clue in every row.
_TECHNICAL = {
    "record_locator", "source_key", "authority_key", "authority_name", "register_key",
    "register_name", "population_scope", "reference_date", "source_page_url", "resource_url",
    "capture_sha256", "parser_name", "parser_version", "source_row_ordinal", "source_status",
    "primary_date_label", "source_fields", "identifier_field_raw", "identifiers",
}


def _texts(value):
    """Scan only values, including arrays and nested outcome dates, in memory."""
    if isinstance(value, str):
        if value.strip():
            yield value
    elif isinstance(value, list):
        for item in value:
            yield from _texts(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _texts(item)


def _row_flags(row):
    fields = row.get("source_fields", {})
    raw = row.get("identifier_field_raw", "").strip()
    tokens = [item if isinstance(item, str) else item.get("raw_value")
              for item in row.get("identifiers", [])]
    structured = list(_texts(tokens))
    # Do not concatenate fields or try to correct identifiers.
    others = list(_texts([v for k, v in row.items() if k not in _TECHNICAL]))
    others.extend(_texts([v for k, v in fields.items() if k not in {"physical_locator", "physical_locators"}]))
    identifiers = [raw, *structured]
    flags = {
        "name_rows": bool(row.get("name", "").strip()),
        "office_rows": any(_texts([row.get("registered_office"), row.get("secondary_office"),
                                    fields.get("registered_office_variants"), fields.get("secondary_office_variants")])),
        "identifier_rows": bool(raw or structured),
        "raw_only_rows": bool(raw and not structured),
        "identifier_shape_rows": any(_SHAPE.search(s) for s in identifiers),
        "other_field_shape_rows": any(_SHAPE.search(s) for s in others),
        "contact_clue_rows": any(_CONTACT.search(s) for s in identifiers + others),
        "notes_rows": any(_texts([fields.get("notes"), fields.get("provvedimento"), row.get("outcome_raw")])),
        "status_review_rows": row["source_status"] not in _ROUTINE,
        "malformed_date_rows": any(_texts(fields.get("malformed_date_pairs"))),
    }
    flags["additional_review_rows"] = any(flags[k] for k in _FLAGS)
    return flags


def _count_observations(rows, counts):
    # Exact projected JSON fields, within one edition at a time. Preserve
    # ordering and multiplicity of activities. Missing dates stay blank.
    # A singleton combination is a signal of distinguishability only.
    dates = Counter()
    activities = Counter()
    for row in rows:
        counts.update(_row_flags(row))
        key = (row["source_status"], row.get("observed_listing_date", ""),
               row.get("observed_expiry_date", ""), row.get("application_date", ""))
        dates[key] += 1
        activities[key, tuple(row.get("requested_activities", []))] += 1
    counts["unique_status_dates_rows"] += sum(n == 1 for n in dates.values())
    counts["unique_status_dates_activities_rows"] += sum(n == 1 for n in activities.values())


def validate_profile(profile, changes):
    """Validate shape and bounds. Only recomputation can verify the exact counts."""
    try:
        if (type(profile) is not dict or set(profile) != {
                "schema_version", "series", "rows", "counts", "review_required", "publication_approved"}
                or type(changes) is not dict or not changes
                or type(profile["schema_version"]) is not int or profile["schema_version"] != 1
                or type(profile["series"]) is not int or profile["series"] != len(changes)
                or profile["review_required"] is not True or profile["publication_approved"] is not False):
            raise ValueError
        total = status_review = 0
        for spec in changes.values():
            statuses = spec["statuses"]
            if (type(spec["count"]) is not int or spec["count"] < 1 or type(statuses) is not dict
                    or any(type(n) is not int or n < 1 for n in statuses.values())
                    or sum(statuses.values()) != spec["count"]):
                raise ValueError
            total += spec["count"]
            status_review += sum(n for k, n in statuses.items() if k not in _ROUTINE)
        counts = profile["counts"]
        if (type(profile["rows"]) is not int or profile["rows"] != total
                or type(counts) is not dict or set(counts) != set(COUNTERS)
                or any(type(n) is not int or not 0 <= n <= total for n in counts.values())
                or counts["status_review_rows"] != status_review
                or counts["unique_status_dates_rows"] > counts["unique_status_dates_activities_rows"]
                or max(counts["identifier_shape_rows"], counts["raw_only_rows"]) > counts["identifier_rows"]
                or not max(counts[k] for k in _FLAGS) <= counts["additional_review_rows"] <= sum(counts[k] for k in _FLAGS)):
            raise ValueError
    except Exception:
        raise ValueError("Invalid closed reuse profile") from None


def profile_reuse(registry, changes):
    """Inventory only the pinned populations, even when given a national candidate."""
    try:
        validate_registry(registry)
        groups, reports = _groups(registry)
        counts = Counter()
        total = 0
        for key, spec in changes.items():
            rows, report = groups[key], reports[key]
            # The dispatcher name can differ from a physical parser name
            # (Cosenza). Bind both through the report and the complete row digest.
            if (len(rows) != spec["count"] or records_digest(rows) != spec["records_sha256"]
                    or dict(Counter(r["source_status"] for r in rows)) != spec["statuses"]
                    or any(report[k] != spec[k] for k in ("sha256", "parser", "reference_date"))
                    or any(r[k] != report[k] for r in rows
                           for k in ("authority_key", "register_key", "population_scope"))):
                raise ValueError
            total += len(rows)
            _count_observations(rows, counts)
        profile = dict(schema_version=1, series=len(changes), rows=total,
                       counts={k: int(counts[k]) for k in COUNTERS},
                       review_required=True, publication_approved=False)
        validate_profile(profile, changes)
        return profile
    except Exception:
        # Even a validator's field name or exception message can contain source text.
        raise ValueError("Cannot verify the exact source editions for reuse review") from None
