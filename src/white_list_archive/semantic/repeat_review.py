"""Aggregate evidence for repeated observations in one verified source edition.

Call after the business signature and section splits. These categories describe
rows, never unique enterprises. No category authorises removing an observation.
"""

import json

from white_list_archive.semantic.page_profiles import page_pointer

# Exact reviewed profiles from bergamo_positioned, avellino_positioned and
# padova_tables. No positional assumptions carry over to another source edition.
_PROFILES = {
    "bergamo-listed": (
        "2026-08-27",
        "bergamo_positioned_listed",
        1434,
        "b5f6229d4aac3674bcaf68895f93f5f5c60848a1bb6ab78b2e3d98a6c89ecaef",
    ),
    "bergamo-applicants": (
        "2026-08-27",
        "bergamo_positioned_applicants",
        612,
        "65f3db950b3c75f073edc2eaba47cebee9771b706b6c6dcbae21ef881a523ce6",
    ),
    "avellino-listed": (
        "2026-09-01",
        "avellino_listed",
        383,
        "9ada9195d72ba3b773448df0f0f46bab5efdd72ad7da35236bad389ad860eaf0",
    ),
    "avellino-applicants": (
        "2026-09-01",
        "avellino_applicants",
        244,
        "b541e057787e9d26982eb1e87c1233002e88a376e865b637d223c027a6b210be",
    ),
    "padova-applicants": (
        "2026-08-14",
        "padova_applicants",
        174,
        "b2cce4c2d34db016a7b84ac83f71032acdf319c020e1bf881d923ef1d45601a3",
    ),
}
_REASONS = (
    "reviewed_source_repeat",
    "different_source_values",
    "separate_positions",
    "separate_anchors",
    "partial_positions",
    "indistinguishable",
)


def _pinned(row):
    key = row.get("source_key")
    if key not in _PROFILES:
        return False
    day, parser, length, sha = _PROFILES[key]
    authority, role = key.split("-")
    n = row.get("source_row_ordinal")
    return (
        row.get("authority_key") == authority
        and row.get("register_key") == authority + "-ordinary"
        and row.get("population_scope")
        == ("listed" if role == "listed" else "applicant")
        and row.get("reference_date") == day
        and row.get("capture_sha256") == sha
        and row.get("parser_name") == parser
        and row.get("parser_version") == "1"
        and type(n) is int
        and 1 <= n <= length
        and row.get("record_locator") == f"{key}:{day}:{n}"
    )


def bergamo_pointer(row):
    """Derive a PDF page and one-based row from the pinned parser's fixed grid."""
    if row.get("authority_key") != "bergamo" or not _pinned(row):
        return None
    n = row["source_row_ordinal"]
    # Nine then 129 pages of eleven and six final rows for listed.
    # Ten then 54 pages of eleven and eight final rows for applicants.
    first = 9 if row["population_scope"] == "listed" else 10
    if n <= first:
        return f"p1:r{n}"
    page, offset = divmod(n - first - 1, 11)
    return f"p{page + 2}:r{offset + 1}"


def _positions(row):
    fields = row.get("source_fields", {})
    explicit = {
        v.strip()
        for v in [fields.get("physical_locator"), *fields.get("physical_locators", [])]
        if isinstance(v, str) and v.strip()
    }
    if explicit:
        return explicit
    derived = bergamo_pointer(row) or page_pointer(row)
    return {derived} if derived else set()


def _values(row):
    # Compare remaining public source evidence exactly, except empty placeholders.
    # Internal record numbers and parser metadata do not establish physical positions.
    return json.dumps(
        {
            key: value
            for key, value in row.get("source_fields", {}).items()
            if key not in ("physical_locator", "physical_locators") and value
        },
        sort_keys=True,
    )


def _classify(group):
    source = group[0]["source_key"]
    if len({_values(row) for row in group}) > 1:
        return "different_source_values"
    pinned = all(_pinned(row) for row in group)
    # Padova's parser verifies these two applicant rows against the same full
    # source cell vector before projecting them into the reviewed public export.
    if (
        source == "padova-applicants"
        and pinned
        and {r["source_row_ordinal"] for r in group} == {38, 39}
    ):
        return "reviewed_source_repeat"
    positions = [_positions(r) for r in group]
    if all(positions) and len(set().union(*positions)) == sum(map(len, positions)):
        return "separate_positions"
    # Avellino emits one record per distinct, non-overlapping date anchor.
    # No public per-page denominators exist to infer precise coordinates.
    if source in ("avellino-listed", "avellino-applicants") and pinned:
        return "separate_anchors"
    if any(positions) and any(p != positions[0] for p in positions):
        return "partial_positions"
    return "indistinguishable"


def metrics(group):
    """Partition a residual group by its strongest observed difference."""
    if len(group) < 2:
        raise ValueError("Repeated observations expected")
    for field in (
        "authority_key",
        "register_key",
        "population_scope",
        "source_key",
        "reference_date",
        "capture_sha256",
    ):
        if not group[0].get(field) or len({row.get(field) for row in group}) != 1:
            raise ValueError("Repeated group crosses edition boundaries")
    if len({r.get("record_locator") for r in group}) != len(group) or not all(
        r.get("record_locator") for r in group
    ):
        raise ValueError("Distinct observation locators required")
    reason = _classify(group)
    return {
        "repeat_review." + key: len(group) if key == reason else 0 for key in _REASONS
    }
