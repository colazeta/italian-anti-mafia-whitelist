"""Private, one-based page anchors for the four historical date checks in #217."""

import hashlib

from white_list_archive.semantic.page_profiles import page_pointer
from white_list_archive.semantic.repeat_review import bergamo_pointer

# The Bari and Bergamo byte pins are enforced by the shared coordinate helpers.
_PROFILES = {
    "bari-applicants": ("bari_applicants", "2026-08-31", 605, 14, None),
    "bergamo-applicants": (
        "bergamo_positioned_applicants",
        "2026-08-27",
        612,
        56,
        None,
    ),
    "roma-applicants": (
        "roma_positioned_applicants",
        "2026-09-14",
        2259,
        142,
        "9bf34641f92b7480492646f0ab442b47305438a06547e1739dafd324c2b1b32a",
    ),
    "caserta-listed": (
        "caserta_listed",
        "2026-08-31",
        950,
        89,
        "d323335641b3a84a2e13c047e403030b5bb6a98ec6d034c8648d1286d703585a",
    ),
}


def _caserta_rows(path):
    from white_list_archive.parsers.caserta_tables import _data_rows

    return _data_rows(path, pages=89, width=9, population="listed")


def source_positions(path, cfg, parsed):
    """Check a complete raw replay before attaching pages. Never return business values."""
    key = cfg["source_key"]
    if key not in _PROFILES:
        raise ValueError("Unreviewed date source")
    parser, day, count, pages, digest = _PROFILES[key]
    authority, role = key.split("-")
    if (
        cfg["parser"] != parser
        or cfg["reference_date"] != day
        or cfg["authority_key"] != authority
        or cfg["register_key"] != authority + "-ordinary"
        or cfg["population_scope"] != ("listed" if role == "listed" else "applicant")
        or len(parsed) != count
        or cfg["expected_source_rows"] != count
        or (digest and cfg["sha256"] != digest)
        or hashlib.sha256(path.read_bytes()).hexdigest() != cfg["sha256"]
    ):
        raise ValueError("Unverified date edition")
    physical = _caserta_rows(path) if authority == "caserta" else None
    if physical is not None and len(physical) != count:
        raise ValueError("Caserta denominator mismatch")
    result = {}
    previous = (0, 0)
    for n, row in enumerate(parsed, 1):
        locator = f"{key}:{day}:{n}"
        if (
            row.get("record_locator") != locator
            or type(row.get("source_row_ordinal")) is not int
            or row["source_row_ordinal"] != n
            or row.get("capture_sha256") != cfg["sha256"]
            or row.get("parser_name", parser) != parser
            or row.get("parser_version", "1") != "1"
            or any(
                row.get(k) != cfg[k]
                for k in (
                    "source_key",
                    "reference_date",
                    "authority_key",
                    "register_key",
                    "population_scope",
                )
            )
        ):
            raise ValueError("Date replay scope mismatch")
        if physical is not None:
            entry = physical[n - 1]
            raw = row["source_fields"].get("expiry_date_raw_variants", [])
            if (
                entry["index"] != n
                or entry["table"] != 1
                or raw != ([entry["cells"][6]] if entry["cells"][6] else [])
            ):
                raise ValueError("Caserta expiry anchor mismatch")
            page, rank = entry["page"], entry["row"]
        elif authority == "roma":
            fields = row["source_fields"]
            page, rank = fields.get("source_page"), fields.get("source_row_on_page")
        else:
            resolve = page_pointer if authority == "bari" else bergamo_pointer
            pointer = resolve(dict(row, parser_name=parser, parser_version="1"))
            if not pointer:
                raise ValueError("Unavailable date anchor")
            page_text, rank_text = pointer.split(":")
            page = int(page_text[1:])
            rank = int(rank_text.removeprefix("company").removeprefix("r"))
        if (
            type(page) is not int
            or type(rank) is not int
            or not 1 <= page <= pages
            or rank < 1
            or (page, rank) <= previous
            or page > previous[0] + 1
        ):
            raise ValueError("Invalid date coordinate")
        previous = (page, rank)
        result[locator] = page
    if previous[0] != pages:
        raise ValueError("Incomplete date page coverage")
    return result
