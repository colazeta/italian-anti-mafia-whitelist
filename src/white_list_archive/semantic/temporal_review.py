"""Temporal review of projected dates without changing the observation or status."""

import re
from collections import Counter
from datetime import date


def _iso(value):
    try:
        dt = date.fromisoformat(value)
        return dt if dt.isoformat() == value else None
    except (ValueError, TypeError):
        return None


def projected_date(row, key):
    text = row.get(key)
    if (
        row.get("source_key") == "cosenza-combined"
        and isinstance(text, str)
        and re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", text)
    ):
        day, month, year = text.split("/")
        return _iso(f"{year}-{month}-{day}")
    return _iso(text)


def targets(row):
    """Issue 217 checks application and expiry years and pending chronology."""
    result = {}
    for key in ("application_date", "observed_expiry_date"):
        value = row.get(key)
        if not value:
            continue
        observed = projected_date(row, key)
        if observed is None:
            continue
        extreme = not 1900 <= observed.year <= 2100
        future = (
            key == "application_date"
            and row["source_status"] == "pending"
            and observed > date.fromisoformat(row["reference_date"])
        )
        if extreme or future:
            result[key] = (extreme, future)
    return result


def census(records):
    counts = Counter()
    for row in records:
        checks = targets(row)
        counts["unparsed_rows"] += int(
            any(
                row.get(k) and projected_date(row, k) is None
                for k in ("application_date", "observed_expiry_date")
            )
        )
        extreme = any(pair[0] for pair in checks.values())
        later = any(pair[1] for pair in checks.values())
        counts.update(
            extreme=int(extreme),
            later=int(later),
            both=int(extreme and later),
            unique=int(bool(checks)),
        )
    if counts["unique"] != counts["extreme"] + counts["later"] - counts["both"]:
        raise ValueError("Temporal denominator mismatch")
    return dict(counts)


def literal_on_page(page, iso):
    """Independent textual support at page level, not proof of an administrative event."""
    dt = date.fromisoformat(iso)
    pattern = rf"(?<!\d)0?{dt.day}\s*([./-])\s*0?{dt.month}\s*\1\s*{dt.year:04d}(?!\d)"
    return bool(re.search(pattern, page))


def evidence(raw, selected, page, field):
    if any(
        raw.get(k) != selected.get(k)
        for k in (
            "record_locator",
            "source_key",
            "capture_sha256",
            "reference_date",
            "name",
            "identifier_field_raw",
            "source_status",
            field,
        )
    ):
        raise ValueError("Different source observation")
    prefix = (
        "application_date_raw" if field == "application_date" else "expiry_date_raw"
    )
    fields = raw["source_fields"]
    variants = fields.get(prefix + "_variants", [fields.get(prefix, "")])
    if not any(literal_on_page(v, selected[field]) for v in variants):
        return "raw_not_confirmed"
    return "raw_and_page" if literal_on_page(page, selected[field]) else "raw_only"


def verify_projection(parsed, release):
    """Check every observation, including flags that disappeared in a newer release."""
    fields = (
        "source_key",
        "reference_date",
        "authority_key",
        "register_key",
        "capture_sha256",
        "population_scope",
        "source_row_ordinal",
        "name",
        "identifier_field_raw",
        "source_status",
        "application_date",
        "observed_expiry_date",
        "outcome_raw",
        "registered_office",
    )
    index = {r["record_locator"]: r for r in parsed}
    if not index or len(index) != len(parsed) or len(release) != len(index):
        raise ValueError("Unbound temporal denominator")
    for chosen in release:
        raw = index.pop(chosen["record_locator"], None)
        if not raw or any(raw.get(k) != chosen.get(k) for k in fields):
            raise ValueError("Temporal observation changed")


def verify_temporal_counts(report, rows, historical):
    """Require a complete partition and protect the previously verified scope."""
    expected = sum(len(targets(row)) for row in rows)
    if sum(report.values()) != expected or any(v < 0 for v in report.values()):
        raise ValueError("Temporal checks do not reconcile")
    if (
        report.get("unconfirmed_cell")
        or report.get("raw_not_confirmed")
        or report.get("raw_only")
    ):
        raise ValueError("Missing source support")
    if historical and (
        report.get("pending_review") or report.get("archive_required", 0) > 1
    ):
        raise ValueError("Historical coverage declined")
