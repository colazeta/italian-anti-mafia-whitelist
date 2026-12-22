"""Private two-reader diagnostic for a bound La Spezia applicant capture.

Caller must obtain digest, size and observation date from the authorised
protected capture binding (never from returned page text). This diagnostic
does not authorise an edition, identity, status, privacy or distribution.
"""
from datetime import date, datetime
from hashlib import sha256
import re

from .la_spezia_archive_preflight import (
    _table_identity, _HEADER_CONTRACTS, _header_normalise, MAX_HTML_BYTES,
)


def _date(value):
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    return None


def _normal(value):
    return "".join(value.upper().split())


def inspect_applicant(raw, *, digest, size, observed):
    """Report only aggregate candidate and held counts; no raw cell output."""
    if (not isinstance(raw, bytes) or type(size) is not int
            or not 0 < size <= MAX_HTML_BYTES or len(raw) != size
            or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest)
            or sha256(raw).hexdigest() != digest
            or not isinstance(observed, str)):
        raise ValueError("Unbound input")
    try:
        cutoff = date.fromisoformat(observed)
    except ValueError:
        raise ValueError("Invalid observation date") from None
    if cutoff.isoformat() != observed or cutoff < date(2012, 1, 1):
        raise ValueError("Invalid observation date")

    # Independent engine; errors cannot export source cell content.
    try:
        from lxml import html
        profile, _, primary = _table_identity(raw, "applicant")
        root = html.fromstring(
            raw, parser=html.HTMLParser(encoding="utf-8", no_network=True, recover=False)
        )
        tables = root.xpath("//table")
    except Exception:
        raise ValueError("Bounded applicant read failed") from None
    if len(tables) != 1 or profile["html_tables"] != 1 or not profile["population_h1_cue"]:
        raise ValueError("Unverified applicant table")
    table = tables[0]
    if table.xpath(".//table|.//script|.//style|.//noscript|"
                   ".//*[@hidden or @aria-hidden or @style or @rowspan or @colspan]|"
                   "ancestor-or-self::*[@hidden or @aria-hidden or @style]"):
        raise ValueError("Unsupported table structure")
    secondary = [
        tuple(" ".join(" ".join(c.itertext()).split()) for c in row.xpath("./th|./td"))
        for row in table.xpath(".//tr")
    ]
    rows = [cells for _, _, cells in primary]
    if (not rows or rows != secondary or
            tuple(map(_header_normalise, rows[0])) != _HEADER_CONTRACTS["applicant"]):
        raise ValueError("Independent table mismatch")

    keys = set()
    invalid = duplicates = 0
    for row in rows[1:]:
        if len(row) != 7:
            raise ValueError("Unresolved applicant row layout")
        value = _date(row[5])
        if (not _normal(row[0]) or not _normal(row[1]) or value is None
                or not date(2012, 1, 1) <= value <= cutoff):
            invalid += 1
            continue
        key = (_normal(row[0]), _normal(row[1]), value)
        duplicates += key in keys
        keys.add(key)
    if len(rows) - 1 != len(keys) + invalid + duplicates:
        raise ValueError("Incomplete accounting")
    return {
        "physical_rows": len(rows), "header_rows": 1,
        "unique_dated_documentary_candidates": len(keys),
        "held_invalid": invalid, "held_duplicate": duplicates,
        "distribution": False, "edition_approved": False,
        "status_approved": False, "privacy_approved": False,
    }
