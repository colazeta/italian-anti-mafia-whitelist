"""Private reconciliation of the 11 tables and the separate applications table."""
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256

from white_list_archive.acquisition.la_spezia_applicant import inspect_applicant, _date
from white_list_archive.acquisition.la_spezia_archive_preflight import (
    _table_identity, review_source_content, _HEADER_CONTRACTS, _header_normalise)
from white_list_archive.acquisition.release_readiness import explicit_update_date
from depth_latina import _ids, _valid, _token
import check_la_spezia_observation as baseline

PIN = dict(url="https://prefettura.interno.gov.it/it/prefetture/spezia/elenco-ditte-iscritte-alla-white-list",
           sha256="ba0726931dd0d5d1bb7ad8b0ebcca021bb08c01646aa93a7eea8158401143d98",
           byte_size=148347)


def _require(ok):
    if not ok:
        raise ValueError("Unverified La Spezia pair")


def _grids(raw, role):
    from lxml import html
    profile, _, primary = _table_identity(raw, role)
    second = html.fromstring(raw, parser=html.HTMLParser(encoding="utf-8", no_network=True, recover=False))
    tables = second.xpath("//table")
    _require(profile["population_h1_cue"] and profile["html_tables"] == len(tables))
    _require(len(tables) == (11 if role == "listed" else 1))
    result = []
    for i, table in enumerate(tables, 1):
        a = [row for number, _, row in primary if number == i]
        b = [tuple(" ".join(" ".join(c.itertext()).split()) for c in r.xpath("./th|./td"))
             for r in table.xpath(".//tr")]
        _require(len(a) == len(b))
        unsafe = bool(table.xpath(".//table|.//script|.//style|.//noscript|"
                                  "ancestor-or-self::*[@hidden or @aria-hidden or @style]"))
        result.append([(one, two, not unsafe and one == two and not row.xpath(
            "descendant-or-self::*[@hidden or @aria-hidden or @style or @rowspan or @colspan]"))
            for one, two, row in zip(a, b, table.xpath(".//tr"), strict=True)])
    return result


def _screen(records, applications, *, fiscal=None):
    names, codes = set(), set()
    groups, values = defaultdict(list), defaultdict(set)
    counts = Counter(listed_rows=0, listed_agree_rows=0, valid_code=0, complete_dates=0,
                     listed_repetitions=0, listed=0, applicant=len(applications), applicant_rows=len(applications))

    def veto(cells):
        if cells:
            names.add(_token(cells[0]))
            for value in cells:
                codes.update(_ids(value))

    for row in applications:
        veto(row)
    for section, left, right, aligned in records:
        counts["listed_rows"] += 1
        if not (section and aligned and left == right and len(left) == 6):
            veto(left)
            veto(right)
            continue
        counts["listed_agree_rows"] += 1
        name, seat, code, start, end, note = left
        if not (_token(name) and _token(seat) and _valid(code)):
            veto(left)
            continue
        counts["valid_code"] += 1
        a, b = _date(start), _date(end)
        if not (a and b and date(2012, 1, 1) <= a <= date(2026, 12, 21) and a < b and
                date(2026, 12, 26) <= b <= date(2028, 12, 26) and not note):
            veto(left)
            continue
        counts["complete_dates"] += 1
        groups[code].append((section, left))
        values[_token(name)].add(code)
    for code, members in groups.items():
        name = _token(members[0][1][0])
        if (name in names or code.lstrip("0") in codes or len(values[name]) != 1
                or len({s for s, _ in members}) != len(members) or len({r for _, r in members}) != 1):
            continue
        if fiscal is not None:
            fiscal.append((members[0][1][0], code))
        counts["listed"] += 1
        counts["listed_repetitions"] += len(members) - 1
    counts["listed_excluded_rows"] = counts["listed_rows"] - counts["listed"] - counts["listed_repetitions"]
    return dict(counts)


def diagnostics(listed, applicant, *, fiscal=None):
    _require(len(listed) == PIN["byte_size"] and sha256(listed).hexdigest() == PIN["sha256"])
    _require(explicit_update_date(listed, "2026-12-26T00:08:40+00:00") == baseline.PAGE_UPDATED)
    _require(explicit_update_date(applicant, baseline.CAPTURED) == baseline.PAGE_UPDATED)
    actual = inspect_applicant(applicant, digest=baseline.DIGEST, size=baseline.SIZE, observed=baseline.OBSERVED)
    _require(actual["unique_dated_documentary_candidates"] == baseline.COUNT == 13)
    apps, = _grids(applicant, "applicant")
    _require(len(apps) == 14 and all(ok and len(a) == 7 and not a[6] for a, _, ok in apps[1:]))
    physical = review_source_content(listed, "listed")
    _require(physical["physical_rows"] == 359 and physical["counts"]["exact_header_rows"] == 10)
    records, headers = [], 0
    for table, rows in zip(physical["tables"], _grids(listed, "listed"), strict=True):
        section = table["single_section_label_candidate"]
        if table["exact_first_row_header"]:
            a, b, ok = rows.pop(0)
            _require(a == b and tuple(map(_header_normalise, a)) == _HEADER_CONTRACTS["listed"])
            if not ok:
                section = None
            headers += 1
        else:
            section = None
        records.extend((section, *row) for row in rows)
    _require(headers == 10 and len(records) == 349)
    return dict(_screen(records, [a for a, _, _ in apps[1:]], fiscal=fiscal), header_sections=headers)


def review_metrics(counts):
    if (counts["listed"] < 10 or counts["applicant"] != 13 or counts["listed_excluded_rows"] < 10
            or counts["listed"] + counts["listed_excluded_rows"] + counts["listed_repetitions"] != 349):
        raise ValueError("Ineligible La Spezia comparison")
    return counts
