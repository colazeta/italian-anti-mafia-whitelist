"""Private, derived page evidence for verified archive rows.

Each profile binds a single PDF to a parser with checked page denominators
and one output per company entry, in original page order. The suffix companyN
is a one-based rank among company entries on that page, excluding headings,
blank cells and other non-company lines. It is not a PDF table-row index.

* bari_tables._company_rows uses _LISTED_PAGE_COUNTS / _APPLICANT_PAGE_COUNTS
  after dropping two header rows per page. Its public adapter uses version 1
  because the parser diagnostics omit a revision despite the module constant.
* udine_positioned checks _LISTED_PAGE_COUNTS / _APPLICANT_PAGE_COUNTS against
  sorted company anchors on each page. Section headings are separate.
* messina_tables and lucca_tables check _EXPECTED_LISTED_PAGE_ROWS and
  _EXPECTED_APPLICANT_PAGE_ROWS after header handling. Messina can skip blank
  lines. For both Messina editions the selected public signature is @1 in
  data/history/public_history.json, despite module version 2. Lucca skips the first row of the first page when it is a header.
* viterbo_pages verifies one numbered company per page. The source ordinal
  is the page itself, so no additional rank is derived.

The immutable profiles copy counts from the reviewed parsers. Reading a
different PDF, even with the same shape, requires a new reviewed profile.
"""

from typing import NamedTuple


class Profile(NamedTuple):
    day: str
    parser: str
    version: str
    sha: str
    entries: tuple[int, ...]


def _counts(text):
    return tuple(map(int, text.split()))


_PROFILES = {
    # Temporal evidence job 51952285122. The first page is a cover.
    "agrigento-applicants": Profile(
        "2026-09-04",
        "agrigento_applicants",
        "1",
        "cfbf0dc1f9059437eb0d7801ff9867f9243f2fb83a91f2342e88ec9ed75416e9",
        _counts("0 16 21 21 20 20 19 19 23 20 23 23 21 22 22 16"),
    ),
    "bari-listed": Profile(
        "2026-08-31",
        "bari_listed",
        "1",
        "a28fe31e102e601ea0253c3fc93c559c3f964dd28d5cfa55c64e9c309a5517d9",
        _counts(
            "41 36 31 35 38 32 37 36 42 38 38 38 36 39 40 34 34 36 37 41 40 41 37 41 32 39 39 38 19"
        ),
    ),
    "bari-applicants": Profile(
        "2026-08-31",
        "bari_applicants",
        "1",
        "9164ec87debb629291415f0eaf125ee35fd191775466b3582e9e34dea78cf36d",
        _counts("40 44 42 46 45 44 42 46 46 46 48 49 44 23"),
    ),
    "udine-listed": Profile(
        "2026-09-09",
        "udine_positioned_listed",
        "1",
        "0bd74200cbe5d96b313f943a889acbfe1fe6278293516a76ad0702e28b293fba",
        _counts(
            "20 24 25 27 27 25 26 25 23 28 15 24 27 17 15 26 24 27 27 26 25 28 28 26 26 14 22 24 23 25 13 21 23 23 22 27 24 23 22 22 23 23 20 22 25 11 24 23 26 27 25 24 15 5 12 15 19 7 24 24 27 24 25 22"
        ),
    ),
    "udine-applicants": Profile(
        "2026-09-09",
        "udine_positioned_applicants",
        "1",
        "4ea03173171bda5df4a3abba120feae3842506f436f28f5c0604099388523971",
        _counts("17 2"),
    ),
    "messina-listed": Profile(
        "2026-09-11",
        "messina_listed",
        "1",
        "cf1219ccdfb4f6abafd1bb23edf325fdb8dc16d5611a7498378aeed51754644e",
        _counts("88 101 102 102 102 102 101 102 80"),
    ),
    "messina-applicants": Profile(
        "2026-09-11",
        "messina_applicants",
        "1",
        "852f8f59db96f134fae8e2f95ef3b75b041699a1eb4115639d5eb3a0c5e699e4",
        _counts("44 69 41"),
    ),
    "lucca-listed": Profile(
        "2026-09-11",
        "lucca_listed",
        "1",
        "d5a0f11c68a0a3dfb01d10b30f35130c7899795bb46e0239226ad5ea575b5c67",
        _counts(
            "5 14 12 12 14 14 12 13 14 14 13 13 15 14 14 14 16 15 13 15 13 13 13 14 11 1"
        ),
    ),
    "lucca-applicants": Profile(
        "2026-09-08",
        "lucca_applicants",
        "1",
        "fd9cdc163e09c411ce5fd1f716d85811a15503f3527ac0f5abdaec909de4f084",
        _counts("1 17 15 17 18 3"),
    ),
    "viterbo-listed": Profile(
        "2026-09-02",
        "viterbo_listed",
        "1",
        "ee6bdb1f9020689ae4e24d91397cdf07e7bf17999a85f4f2620eb127541f2e78",
        (1,) * 237,
    ),
    "viterbo-applicants": Profile(
        "2026-09-02",
        "viterbo_applicants",
        "1",
        "a0a2280f4c4352e29997ab3b5b532500f1a7d5eb57b5e44f82a62515ac66a545",
        (1,) * 23,
    ),
}


def page_pointer(row):
    """Return a derived page and optional company rank, or None on any drift."""
    key = row.get("source_key")
    profile = _PROFILES.get(key)
    if profile is None:
        return None
    authority, role = key.split("-")
    n = row.get("source_row_ordinal")
    if (
        type(n) is not int
        or n < 1
        or row.get("authority_key") != authority
        or row.get("register_key") != authority + "-ordinary"
        or row.get("population_scope")
        != ("listed" if role == "listed" else "applicant")
        or row.get("reference_date") != profile.day
        or row.get("parser_name") != profile.parser
        or row.get("parser_version") != profile.version
        or row.get("capture_sha256") != profile.sha
        or row.get("record_locator") != f"{key}:{profile.day}:{n}"
    ):
        return None
    for page, size in enumerate(profile.entries, 1):
        if n <= size:
            return f"p{page}" if authority == "viterbo" else f"p{page}:company{n}"
        n -= size
    return None
