"""Private applicant-date replay for the selected archive and the #217 release.

Coordinates are one-based PDF pages except for Fermo, where each is the physical
worksheet row in Foglio1 (column E). Neither coordinates nor raw values are public
diagnostics. Validate the selected registry separately before comparing records.
"""

import hashlib
import importlib
import re
from typing import NamedTuple


class Profile(NamedTuple):
    module: str
    parser: str
    count: int
    pages: int | None
    digest: str


_EDITIONS = {
    ("alessandria-applicants", "2026-09-04"): Profile(
        "multi_prefecture_tables",
        "alessandria_applicants",
        71,
        11,
        "34f151daa69ad3d84e0ad892cbc5048ff516ad9ae371805321bbe5156c82deb0",
    ),
    ("alessandria-applicants", "2026-10-28"): Profile(
        "alessandria_october",
        "alessandria_applicants_2026_10",
        65,
        10,
        "b10733818c5e7f04b40c3b7d76da837acbe12e300e2d2e9b79f249bd48837b34",
    ),
    ("asti-applicants", "2026-08-03"): Profile(
        "asti_positioned",
        "asti_applicants",
        17,
        6,
        "ae5d69a85541dae61ffd67f4983a78831f2a97d096bd752aeb8b93c9a88943a5",
    ),
    ("fermo-applicants", "2026-05-22"): Profile(
        "fermo_openxml",
        "fermo_applicants",
        75,
        None,
        "fa17e1f6676f84dc51e8abd1fd6e7627a1a2ed684a55c490708a06990e48676f",
    ),
    ("viterbo-applicants", "2026-09-02"): Profile(
        "viterbo_pages",
        "viterbo_applicants",
        23,
        23,
        "a0a2280f4c4352e29997ab3b5b532500f1a7d5eb57b5e44f82a62515ac66a545",
    ),
}
PROFILES = {key: profile.module for (key, _), profile in sorted(_EDITIONS.items())}


def _profile(cfg):
    key = cfg.get("source_key")
    profile = _EDITIONS.get((key, cfg.get("reference_date")))
    if profile is None:
        raise ValueError("Unreviewed applicant edition")
    authority = key.removesuffix("-applicants")
    if (
        cfg.get("authority_key") != authority
        or cfg.get("register_key") != authority + "-ordinary"
        or cfg.get("population_scope") != "applicant"
        or cfg.get("parser") != profile.parser
        or cfg.get("expected_source_rows") != profile.count
        or cfg.get("sha256") != profile.digest
    ):
        raise ValueError("Applicant source profile changed")
    return profile


def module_for(cfg):
    return _profile(cfg).module


def _verify(path, cfg):
    profile = _profile(cfg)
    if hashlib.sha256(path.read_bytes()).hexdigest() != profile.digest:
        raise ValueError("Applicant capture changed")
    return profile


def parse(path, cfg):
    profile = _verify(path, cfg)
    module = importlib.import_module("white_list_archive.parsers." + profile.module)
    return module.PARSERS[profile.parser](path, cfg)


def _cells(path, cfg, profile):
    """Match original cell values in parser order, retaining the physical page."""
    if profile.pages is None:
        from white_list_archive.parsers import fermo_openxml as workbook

        rows, _ = workbook._workbook_rows(path, population="applicant")
        for item in workbook._extract(rows, population="applicant"):
            yield (
                item["source_row"],
                item["application_raw"],
                item["application_date"],
                item["name"],
                item["identifier_raw"],
            )
        return

    import pdfplumber
    from white_list_archive.parsers.multi_prefecture_tables import (
        _DMY_FLEX,
        _clean,
        _iso_date,
    )

    with pdfplumber.open(path) as pdf:
        if len(pdf.pages) != profile.pages:
            raise ValueError("Applicant page count changed")
        for page_no, page in enumerate(pdf.pages, 1):
            if cfg["authority_key"] == "viterbo":
                text = (
                    page.extract_text(layout=True, x_tolerance=1, y_tolerance=2) or ""
                )
                dates = re.findall(
                    r"Data\s+Richiesta\s+Iscrizione\s+(\d{2}/\d{2}/\d{4})",
                    text,
                    re.IGNORECASE,
                )
                if len(dates) != 1:
                    raise ValueError("Ambiguous Viterbo application date")
                yield page_no, dates[0], _iso_date(dates[0]), None, None
                continue
            tables = page.extract_tables() or []
            asti = cfg["authority_key"] == "asti"
            if asti and len(tables) != 1:
                raise ValueError("Asti page table changed")
            for table in tables:
                for cells in table[1:] if asti else table:
                    values = [_clean(x) for x in cells]
                    if asti:
                        if len(values) != 7:
                            raise ValueError("Asti column drift")
                        if not any(values):
                            continue
                        raw, identifier = values[5], values[3]
                    else:
                        if len(values) < 5 or not _DMY_FLEX.fullmatch(values[4]):
                            continue
                        if len(values) < 6 or not values[0] or not values[2]:
                            raise ValueError("Incomplete Alessandria applicant row")
                        raw, identifier = values[4], values[2]
                    yield page_no, raw, _iso_date(raw), values[0], identifier


def anchors(path, cfg, batch):
    """Check all records before returning the two private locator maps."""
    profile = _verify(path, cfg)
    if len(batch.records) != profile.count:
        raise ValueError("Applicant denominator changed")
    pages, dates = {}, {}
    previous = 0
    for ordinal, (row, cell) in enumerate(
        zip(batch.records, _cells(path, cfg, profile), strict=True), 1
    ):
        position, raw, projected, name, identifier = cell
        locator = f"{cfg['source_key']}:{cfg['reference_date']}:{ordinal}"
        if (
            row.get("record_locator") != locator
            or type(row.get("source_row_ordinal")) is not int
            or row["source_row_ordinal"] != ordinal
            or row.get("capture_sha256") != profile.digest
            or row.get("parser_name", profile.parser) != profile.parser
            or row.get("parser_version", "1") != "1"
            or any(
                row.get(k) != cfg[k]
                for k in (
                    "source_key",
                    "authority_key",
                    "register_key",
                    "population_scope",
                    "reference_date",
                )
            )
            or type(position) is not int
            or position < 1
            or position < previous
            or (profile.pages is None and position == previous)
            or (
                name is not None
                and (
                    row.get("name") != name
                    or row.get("identifier_field_raw") != identifier
                )
            )
            or row.get("application_date") != projected
        ):
            raise ValueError("Applicant coordinate mismatch")
        if cfg["authority_key"] in ("viterbo", "fermo"):
            variants = row["source_fields"].get("application_date_raw_variants", [])
            if variants != ([raw] if raw else []):
                raise ValueError("Applicant source cell drift")
        pages[locator] = position
        dates[locator] = raw
        previous = position
    return pages, dates


def pages_for(path, cfg, batch):
    return anchors(path, cfg, batch)[0]


def raw_dates(path, cfg, batch):
    return anchors(path, cfg, batch)[1]
