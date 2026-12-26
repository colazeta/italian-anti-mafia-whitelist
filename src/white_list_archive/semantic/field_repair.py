"""Private, additive evidence review for a verified public registry.

Only metrics() may be aggregated into logs. review() retains source text and
locators for the curator. It never mutates a source record or selects an event.
"""

import re
from datetime import date
from typing import NamedTuple

from white_list_archive.semantic.page_profiles import page_pointer
from white_list_archive.semantic.repeat_review import bergamo_pointer


class Layout(NamedTuple):
    parser: str
    version: str
    reference: str
    digest: str
    sheet: str
    first: int  # one-based source worksheet row
    count: int


# Only parsers that emit exactly one record for each consecutive source row.
# catania_openxml_november ranges 3..1866 and 5..177 (openpyxl, one-based).
# matera_openxml enumerates rows[1:] starting at 2 in both workbooks.
# piacenza_legacy_xls uses range(3,555) and range(4,22) in xlrd (zero-based).
# Each Piacenza archive holds one checked workbook. No grouped sector files.
_LAYOUTS = {
    "catania-listed": Layout(
        "catania_listed_2026_11",
        "2026-11-06.1",
        "2026-11-06",
        "ccd1a9abbf8144ae4edb43c7df07c1648c0273196a7aff278c03c62b39b733ff",
        "Foglio1",
        3,
        1864,
    ),
    "catania-applicants": Layout(
        "catania_applicants_2026_11",
        "2026-11-06.1",
        "2026-11-06",
        "adb590642773f68047e207beeb6aace3555ece674b6b64872c1347c0c7d4ffbb",
        "Foglio1",
        5,
        173,
    ),
    "matera-listed": Layout(
        "matera_listed",
        "1",
        "2026-07-31",
        "4a2a3fad0711f9d3c159d78c93210983b9f1699c2810d8154b60d8fc5d958d3f",
        "DPP1059056-20260722-WLIscrizion",
        2,
        248,
    ),
    "matera-applicants": Layout(
        "matera_applicants",
        "1",
        "2026-07-31",
        "e4dae926800d1c513e1274b8ae45267337987eaa5b62b1581cbbcc56f6da898c",
        "DPP1059056-20260731-WLIscrizion",
        2,
        90,
    ),
    "piacenza-listed": Layout(
        "piacenza_legacy_listed",
        "1",
        "2026-09-21",
        "e53d2f0a1c044efb2b28adf058893c4d482b2262396f936dc17a93a43f7aaea8",
        "Foglio1",
        4,
        552,
    ),
    "piacenza-applicants": Layout(
        "piacenza_legacy_applicants",
        "1",
        "2026-09-21",
        "99e2809359df95497ea921fdc69b2c4e826112ab4cd5d31209b38110a3c4d335",
        "Foglio1",
        5,
        18,
    ),
}


def _texts(*values):
    return [
        s
        for value in values
        for s in (value if isinstance(value, list) else [value])
        if isinstance(s, str) and s.strip()
    ]


def _locator(row, fields):
    direct = _texts(fields.get("physical_locator"), fields.get("physical_locators"))
    if direct:
        return {"state": "observed", "values": direct}
    page = page_pointer(row)
    if page:
        return {
            "state": "derived",
            "method": "pinned_page_profile_v1",
            "values": [page],
        }
    pdf_position = bergamo_pointer(row)
    if pdf_position:
        return {
            "state": "derived",
            "method": "pinned_pdf_grid_v1",
            "values": [pdf_position],
        }
    key = row.get("source_key", "")
    layout = _LAYOUTS.get(key)
    if layout:
        authority, population = key.split("-")
        n = row.get("source_row_ordinal")
        if (
            type(n) is int
            and 1 <= n <= layout.count
            and row.get("authority_key") == authority
            and row.get("register_key") == authority + "-ordinary"
            and row.get("population_scope")
            == ("listed" if population == "listed" else "applicant")
            and row.get("reference_date") == layout.reference
            and row.get("parser_name") == layout.parser
            and row.get("parser_version") == layout.version
            and row.get("capture_sha256") == layout.digest
            and row.get("record_locator") == f"{key}:{layout.reference}:{n}"
        ):
            return {
                "state": "derived",
                "method": "pinned_contiguous_sheet_v1",
                "values": [f"{layout.sheet}!{layout.first + n - 1}"],
            }
    return {"state": "unavailable", "values": []}


def _calendar(text):
    """Only explicit ISO or Italian DMY dates with a complete year."""
    text = text.strip()
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            return date.fromisoformat(text).isoformat()
        match = re.fullmatch(r"([0-9]{1,2})([./-])([0-9]{1,2})\2([0-9]{4})", text)
        if match:
            return date(int(match[4]), int(match[3]), int(match[1])).isoformat()
    except ValueError:
        pass
    return None


_ROLES = {
    "listing": "observed_listing_date",
    "expiry": "observed_expiry_date",
    "application": "application_date",
}


def _roles(markers, evidence):
    """Recognise named source cells, or the two documented listing | expiry pairs."""
    roles = set()
    for marker in markers:
        cells = [part.strip() for part in marker.split("|")]
        if len(cells) == 2 and not any("=" in x or ":" in x for x in cells):
            if any(
                cell and cell not in evidence[role]["raw"]
                for cell, role in zip(cells, ("listing", "expiry"), strict=True)
            ):
                return set()
            roles.update(("listing", "expiry"))
            continue
        for cell in cells:
            if cell == "reviewed_source_column_shift=missing_identifier":
                continue
            match = re.fullmatch(
                r"(listing|expiry|application)(?:_date)?[:=](.*)", cell
            )
            if not match or (
                match[2].strip() and match[2].strip() not in evidence[match[1]]["raw"]
            ):
                return set()
            roles.add(match[1])
    return roles


def _evidence(row, fields, role):
    raw = _texts(
        fields.get(role + "_date_raw_variants"), fields.get(role + "_date_raw")
    )
    projected = _texts(
        row.get(_ROLES[role]),
        row.get("application_dates") if role == "application" else None,
    )
    normalized = _texts(fields.get("normalised_" + role + "_date_variants"))
    parsed = [_calendar(x) for x in raw]
    valid = {x for x in parsed if x}
    existing = {_calendar(x) for x in projected + normalized}
    # A clean peer can corroborate an already-projected date even when another
    # source cell is malformed. A malformed cell alone cannot justify a change.
    candidate = None
    if len((valid | existing) - {None}) > 1:
        state = "ambiguous"
    elif len(valid) != 1 or None in existing:
        state = "unresolved"
    elif projected:
        state = "corroborated"
    elif None in parsed:
        state = "unresolved"
    else:
        state = "candidate"
        candidate = next(iter(valid))
    return {
        "raw": raw,
        "projected": projected,
        "normalised": normalized,
        "state": state,
        "candidate": candidate,
    }


def review(row):
    fields = row.get("source_fields", {})
    conflicts = _texts(fields.get("date_conflict_fields"))
    malformed = _texts(fields.get("malformed_date_pairs"))
    dates = {"conflicts": conflicts, "malformed": malformed, "state": "unflagged"}
    if conflicts or malformed:
        evidence = {k: _evidence(row, fields, k) for k in _ROLES}
        targets = _roles(malformed, evidence)
        states = {evidence[k]["state"] for k in targets}
        if conflicts:
            # Conflict flags describe the group, even when this row has one valid date.
            state = "conflict"
        elif not targets or states.intersection({"ambiguous", "unresolved"}):
            state = "unresolved"
        elif "candidate" in states:
            state = "candidate"
        else:
            state = "corroborated"
        for k, item in evidence.items():
            if k not in targets or state != "candidate":
                item["candidate"] = None
        dates.update(state=state, evidence=evidence, affected=sorted(targets))
    return {
        "dates": dates,
        "locator": _locator(row, fields),
        "rule": "field_review_v1",
        "lineage": {
            k: row.get(k)
            for k in (
                "source_key",
                "reference_date",
                "capture_sha256",
                "record_locator",
                "parser_name",
                "parser_version",
            )
        },
    }


def metrics(row):
    result = review(row)
    dates = result["dates"]
    flags = dates["conflicts"]
    bad = bool(dates["malformed"])
    date_fields = {"listing_date", "expiry_date", "application_date", *_ROLES.values()}
    counts = {
        "date_review.flagged": int(bool(flags) or bad),
        "date_review.conflict": int(bool(flags)),
        "date_review.malformed": int(bad),
        "date_review.both": int(bool(flags) and bad),
        "date_review.update_status": int("update_status" in flags),
        "date_review.date_field_conflict": int(bool(date_fields.intersection(flags))),
    }
    for state in ("conflict", "unresolved", "corroborated", "candidate"):
        counts["date_review.state." + state] = int(dates["state"] == state)
    for state in ("observed", "derived", "unavailable"):
        counts["locator." + state] = int(result["locator"]["state"] == state)
    return counts
