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


def targets(row):
    """Issue 217 checks application and expiry years and pending chronology."""
    result = {}
    for key in ("application_date", "observed_expiry_date"):
        value = row.get(key)
        if not value:
            continue
        observed = _iso(value)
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
                row.get(k) and _iso(row[k]) is None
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
