"""Private, read-only Milano comparisons for #162 and #955. No archive or network access."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from itertools import combinations
import json
import logging
import os
from pathlib import Path
import re

from white_list_archive.acquisition import historical_object_audit as history
from white_list_archive.parsers import milano_webapp as web, reviewed_mutable as mutable
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing.companies import valid_number
from white_list_archive.semantic.fiscal_audit import valid_cf


MANIFEST = Path(__file__).resolve().parents[1] / "data/publication/public_snapshot.json"
MANIFEST_SHA = "c8916f5ca2cd9666a905ae61e7c76c32eb738b8f2323ff452a6d7c9e95ccbc6d"
REGISTRY = (113124950, "c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7")
SUBSET = "cce08f865fa15b00b61eef0a8495ae3cbafd892c5e995e1262835a110d77db7c"
SELECTED = "fe508b739494d6af29e494f90ac45646a3d24c6bd7bd5448ccaed4d779096b6d"
PINS = {
    "selected": (968796, SELECTED),
    "registered": (561865, "5c76ede7a994f7717a8f3d4f0cc20e6c3b63a0cdedfb23a84790ef0ab13b5e2d"),
    "sep22": (971247, history.PINS[2][1]),
    "sep27": (972493, history.PINS[3][1]),
    "current": mutable.PINS["milano_combined"][2:],
}
STATUSES = ("listed", "renewal_update_in_progress", "pending")
CURRENT = dict(zip(STATUSES, (1029, 503, 1133), strict=True))
BAD = re.compile(r"[\udc80-\udcff]")
CONFIG = dict(source_key="milano-combined", register_key="milano-ordinary", register_name="White List",
              authority_key="milano", authority_name="Prefettura di Milano", population_scope="listed_and_applicant",
              source_page_url="https://prefettura.interno.gov.it/it/prefetture/milano/evidenza/white-list",
              resource_url="https://whitelist.prefmi.it/elenco/elenco.php", parser="milano_combined",
              reference_date="")


def _require(ok):
    if not ok:
        raise ValueError("Unverified Milano comparison")


@dataclass(frozen=True)
class Observation:
    name: str
    number: str
    office: str
    status_dates: tuple
    sections: tuple
    notes: tuple
    positions: tuple
    exact: bool = True


def _reference(path):
    """The selected export uses parser version 1. Never call it a replay of the missing HTML."""
    manifest = MANIFEST.read_bytes()
    _require(sha256(manifest).hexdigest() == MANIFEST_SHA)
    selected = json.loads(manifest)
    _require(selected["release_tag"] == "public-data-51875676598-1"
             and selected["repository"] == "colazeta/italian-anti-mafia-whitelist"
             and selected["files"]["registry.json"] == dict(bytes=REGISTRY[0], sha256=REGISTRY[1]))
    with Path(path).open("rb") as stream:
        raw = stream.read(REGISTRY[0]+1)
    _require(len(raw) == REGISTRY[0] and sha256(raw).hexdigest() == REGISTRY[1])
    # The pinned compact JSON has one contiguous Milano block. Verify both
    # hashes before parsing it, so 74k unrelated records need not be materialised.
    start = b'{"record_locator":"milano-combined:'
    a = raw.index(start)
    b = raw.index(b',{"record_locator":', raw.rindex(start))
    _require(raw.count(start) == 2611 and sha256(raw[a:b]).hexdigest() == SUBSET)
    return _selected_rows(json.loads(b"["+raw[a:b]+b"]"))


def _selected_rows(rows):
    by_code, seen = {}, set()
    for i, record in enumerate(rows, 1):
        code = record["identifier_field_raw"]
        fields = record["source_fields"]
        sec = tuple(int(re.fullmatch(r"Sezione ([1-9]|10)", s)[1]) for s in fields["sections"])
        _require(record["source_key"] == web._SOURCE_KEY and record["authority_key"] == "milano"
                 and record["register_key"] == CONFIG["register_key"]
                 and record["population_scope"] == CONFIG["population_scope"]
                 and record["capture_sha256"] == SELECTED and record["reference_date"] == "2026-09-21"
                 and record["parser_name"] == web.PARSER_NAME and record["parser_version"] == "1"
                 and record["source_row_ordinal"] == i
                 and record["record_locator"] == f"milano-combined:2026-09-21:id-{code}"
                 and code not in by_code and record["identifiers"] == [code] and web._STRICT_IDENTIFIER.fullmatch(code)
                 and record["name"] and record["registered_office"] and sec and sec == tuple(sorted(set(sec)))
                 and record["requested_activities"] == [_activity(n) for n in sec])
        for number, loc in zip(sec, fields["physical_locators"], strict=True):
            hit = re.fullmatch(r"section-([1-9]|10):row-([1-9][0-9]*)", loc)
            _require(hit and int(hit[1]) == number and int(hit[2]) >= 3 and loc not in seen)
            seen.add(loc)
        dates = record["application_date"], record["observed_listing_date"], record["observed_expiry_date"]
        status = record["source_status"]
        for label, stamp in zip(("application", "listing", "expiry"), dates, strict=True):
            _require([_date(v) for v in fields[label+"_date_raw_variants"]] == ([stamp] if stamp else []))
        _require(bool(fields["in_aggiornamento"]) == (status == STATUSES[1])
                 and tuple(map(bool, dates)) == (status == "pending", status == "listed", status == "listed")
                 and dates[1] <= dates[2] and len(fields["notes"]) <= 1)
        by_code[code] = Observation(record["name"], code, record["registered_office"], (status, *dates),
                                    sec, tuple(fields["notes"]), tuple(fields["physical_locators"]))
    _require(len(by_code) == 2611 and len(seen) == 4205
             and sum(valid_number(k) for k in by_code) == 2570 and sum(valid_cf(k) for k in by_code) == 30
             and Counter(o.status_dates[0] for o in by_code.values()) == web._EXPECTED_STATUS_COUNTS)
    return by_code


def _date(value):
    """Second calendar implementation. No event day is used as an edition date."""
    _require(re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", value))
    d, m, y = map(int, value.split("/"))
    return date(y, m, d).isoformat()


def _status(first, second):
    if second:
        start, end = _date(first), _date(second)
        _require(start <= end)
        return "listed", "", start, end
    if first.upper() == "IN AGGIORNAMENTO":
        return STATUSES[1], "", "", ""
    day = re.fullmatch(r"RICHIESTA ISCRIZIONE \(([^()]+)\)", first.upper())
    _require(day)
    return "pending", _date(day[1]), "", ""


def _activity(n):
    return web._EXPECTED_SECTION_PREFIXES[n-1].removeprefix(f"Sezione {n} ")


class _Reader(web._TableParser):
    """Retain the physical widths before expansion by the original reader."""
    def __init__(self):
        super().__init__()
        self.spans = []

    def handle_starttag(self, tag, attrs):
        if tag == "tr" and self._table is not None:
            _require(len(self.spans) < 12000)
            self.spans.append([])
        if tag in {"td", "th"} and self._row is not None:
            values = dict(attrs)
            _require(len(values) == len(attrs) and values.get("rowspan", "1") == "1")
            width = int(values.get("colspan", "1"))
            _require(1 <= width <= 9 and len(self.spans[-1]) < 9)
            self.spans[-1].append(width)
        super().handle_starttag(tag, attrs)


def _dom(raw):
    """libxml2 without recovery. Replacement characters are used for geometry only."""
    from lxml import etree

    parser = etree.HTMLParser(encoding="UTF-8", no_network=True, recover=False, huge_tree=False)
    root = etree.fromstring(raw.decode("cp1252", errors="replace").encode("utf-8"), parser)
    tables = root.findall(".//table")
    _require(not parser.error_log and len(tables) == 10)
    for i, table in enumerate(tables, 1):
        _require(not table.findall(".//table"))
        rows = table.findall(".//tr")
        _require(len(rows) >= 3)
        for j, row in enumerate(rows, 1):
            values, widths = [], []
            for node in row:
                if node.tag not in {"th", "td"}:
                    _require(not isinstance(node.tag, str))
                    continue
                span = int(node.get("colspan", "1"))
                _require(1 <= span <= 9 and node.get("rowspan", "1") == "1")
                value = _clean((" " if j == 1 else "").join(node.itertext()))
                values.extend([value]+[""]*(span-1))
                widths.append(span)
            yield (i, j), tuple(widths), tuple(values)


def _read(raw, key):
    """Compare every position, including the defect, before leaving a hole at that exact position."""
    text = raw.decode("cp1252", errors="surrogateescape")
    _require(text.encode("cp1252", errors="surrogateescape") == raw)
    parser = _Reader()
    parser.feed(text)
    parser.close()
    tables = parser.tables
    _require(len(tables) == 10 and all(v is None for v in (parser._table, parser._row, parser._cell)))
    original = (((s, r), row) for s, t in enumerate(tables, 1) for r, row in enumerate(t, 1))
    groups, affected = defaultdict(list), {}
    for ((s, r), values), spans, (pos, widths, cells) in zip(original, parser.spans, _dom(raw), strict=True):
        _require((s, r) == pos and tuple(spans) == widths
                 and cells == tuple(BAD.sub("\ufffd", v) for v in values))
        if r == 1:
            _require(widths in {(9,), (6,), (1,)} and cells[0] == web._EXPECTED_SECTION_PREFIXES[s-1])
        elif r == 2:
            _require(cells == web._HEADER and widths == (1,)*6)
        else:
            _require(len(cells) == 6 and widths in {(1,)*6, (1, 1, 1, 2, 1)}
                     and cells[0] and cells[1] and re.fullmatch(r"[0-9]{11}|[A-Za-z0-9]{16}", cells[2]))
            if any(BAD.search(v) for v in values):
                _require(len(BAD.findall(values[0])) == 1 and not any(BAD.search(v) for v in values[1:]))
                affected[pos] = tuple(values)
                continue
            _require(not any("\ufffd" in v for v in cells))
            groups[cells[2].upper()].append((pos, cells))
    holes = mutable._isolate(tables)
    _require(len(BAD.findall(text)) == len(affected) == len(holes)
             and set(affected) == {(h["section"], h["row"]) for h in holes})
    if key == "current":
        _require(set(affected) == {(4, 127)} and len(parser.spans) == 4312)
    else:
        _require(not affected)
    return tables, groups, affected


def _support(affected, groups):
    """Private links between intact fields only. Never copy, reconstruct or publish a missing name."""
    links = {}
    for pos, cells in affected.items():
        name, _, number, *_ = cells
        peers = groups.get(number, ())
        if not valid_number(number) or not peers or any(p[0] == pos[0] for p, _ in peers):
            continue
        if not all(other[1:] == cells[1:] for _, other in peers):
            continue
        names = {other[0] for _, other in peers}
        prefix, suffix = BAD.split(name)
        if (len(names) == 1 and prefix.strip() and suffix.strip()
                and all(len(n) == len(name) and n.startswith(prefix) and n.endswith(suffix) for n in names)):
            links[pos] = tuple(p for p, _ in peers)
    return links


def _independent(groups):
    """Regroup by unique number, checking every other field across all appearances."""
    observed = {}
    for key, entries in groups.items():
        _, first = entries[0]
        name, office, number, _, _, note = first
        states = {_status(c[3], c[4]) for _, c in entries}
        sections = tuple(pos[0] for pos, _ in entries)
        _require(len(states) == 1 and len(sections) == len(set(sections))
                 and all(web._normalise_text(c[0]) == web._normalise_text(name)
                         and web._normalise_address(c[1]) == web._normalise_address(office)
                         and web._normalise_text(c[5]) == web._normalise_text(note) for _, c in entries))
        observed[key] = Observation(name, number, office, states.pop(), sections,
                                    (note,) if note else (),
                                    tuple(f"section-{s}:row-{r}" for (s, r), _ in entries),
                                    all(c == first for _, c in entries))
    return observed


def _replay(key, tables, groups, observed):
    statuses = Counter(o.status_dates[0] for o in observed.values())
    intact = sum(map(len, groups.values()))
    notes = sum(bool(o.notes) for o in observed.values())
    formal = sum(valid_number(k) or valid_cf(k) for k in observed)
    if key == "current":
        _require((intact, len(observed), statuses, notes, formal) == (4291, 2665, CURRENT, 1, 2653))
    elif key == "selected":
        _require((intact, len(observed), statuses, notes, formal)
                 == (4205, 2611, web._EXPECTED_STATUS_COUNTS, 1, 2600))
    elif key == "sep22":
        _require((intact, len(observed), statuses) == (4215, 2615, dict(zip(STATUSES, (941, 523, 1151)))))
    elif key == "registered":
        _require(len(observed) == 1464 and not statuses["pending"])
    cfg = dict(CONFIG, sha256=PINS[key][1])
    # Compare the independent profile with the original reader's full
    # projection. For September these denominators are measured, not approved.
    batch = web._group_tables(tables, cfg, intact, len(observed), dict(statuses), len(observed), notes)
    seen = set()
    for record in batch.records:
        code, = record["identifiers"]
        row = observed[code]
        entries = groups[code]
        fields = record["source_fields"]
        _require(code not in seen and not record["reference_date"]
                 and (record["name"], record["identifier_field_raw"], record["registered_office"])
                 == (row.name, row.number, row.office)
                 and (record["source_status"], record["application_date"], record["observed_listing_date"],
                      record["observed_expiry_date"]) == row.status_dates
                 and (fields["status_or_listing_raw"], fields["expiry_raw"], fields["note"]) == entries[0][1][3:]
                 and tuple(fields["physical_locators"]) == row.positions
                 and fields["sections"] == [f"Sezione {s}" for s in row.sections]
                 and record["requested_activities"] == [_activity(s) for s in row.sections])
        seen.add(code)
    _require(seen == observed.keys() and intact == sum(len(t)-2 for t in tables)-sum(
        not row for t in tables for row in t[2:]))
    return dict(observations=len(observed), formal=formal, **{s: statuses[s] for s in STATUSES})


CANDIDATES = ("sep27", "current")
PARTS = ("same_fields", "status_or_dates", "sections", "office_or_notes", "multiple_changes")
MEASURES = ("sector_rows", "observations", "formal", "repeated_numeric", *STATUSES)
KNOWN = {0, 11, 12, 30, 4205, 4215, 4292, 2611, 2615, 2665, 2570, 2600, 2653, 1464, 1532,
         944, 520, 1147, 941, 523, 1151, 1029, 503, 1133, 2091, 1667, 2092, 1674, 2162, 1636}
STATES = {"missing", "input_hold", "structure_hold", "status_hold", "replay_hold", "comparison_hold"}
FIXED = dict(scope="milano_changes_v1", review_required=True, corrections=0, inferred_dates=0,
             approvals=0, promotions=0, writes=0, publications=0)


def _overlap(reference, observed, excluded):
    """One exact name and literal valid number per side. Compare all remaining attributes jointly."""
    parts = Counter()
    for code, right in observed.items():
        left = reference.get(code)
        if (not left or code in excluded or not right.exact or not valid_number(code)
                or (left.name, left.number) != (right.name, right.number)):
            continue
        differences = [left.status_dates != right.status_dates, left.sections != right.sections,
                       (left.office, left.notes) != (right.office, right.notes)]
        group = 0 if not any(differences) else differences.index(True)+1 if sum(differences) == 1 else 4
        parts[PARTS[group]] += 1
    return dict(pairs=parts.total(), **{k: parts[k] for k in PARTS})


def _compare(raw, key, reference):
    size, digest = PINS[key]
    if type(raw) is not bytes or len(raw) != size or sha256(raw).hexdigest() != digest:
        return {"state": "input_hold"}, None
    stage = "structure_hold"
    try:
        tables, groups, affected = _read(raw, key)
        stage = "status_hold"
        observed = _independent(groups)
        stage = "replay_hold"
        measures = _replay(key, tables, groups, observed)
        summary = dict(state="checked")
        if key in CANDIDATES:
            stage = "comparison_hold"
            links = _support(affected, groups)
            corroborated = {affected[pos][2] for pos in links}
            measures["repeated_numeric"] = sum(
                row.exact and valid_number(k) and (len(row.sections) > 1 or k in corroborated)
                for k, row in observed.items())
            measures["sector_rows"] = sum(len(t)-2 for t in tables)
            # Even a complete set of intact fields cannot supply a missing
            # name or an extra membership to the cross-edition comparison.
            excluded = {cells[2].upper() for cells in affected.values()}
            overlap = _overlap(reference, observed, excluded) if reference is not None else None
            summary.update(measures=measures, comparison=overlap)
        return summary, observed
    except Exception:
        return {"state": stage}, None


def _peer(registered, combined):
    """Only the 21 and 22 September evidence documents share this sibling."""
    if registered is None or combined is None:
        return "unavailable"
    subset = {n: r for n, r in combined.items() if r.status_dates[0] != "pending"}
    if (registered.keys() == subset.keys() and all(r.exact and subset[n].exact
            and (r.name, r.number) == (subset[n].name, subset[n].number) for n, r in registered.items())):
        return "same_literal_pairs"
    return "review"


def _safe(values, known):
    ordered = sorted(set(values))
    return (all(n == 0 or n >= 10 for n in ordered)
            and all(b-a >= 10 for a, b in zip(ordered, ordered[1:]))
            and all(not 0 < abs(n-cut) < 10 for n in ordered for cut in known))


def _unions(values, total):
    sums = {0}
    for n in values:
        sums |= {s+n for s in sums}
    return sums | {total-s for s in sums}


def _comparison(raw, known):
    total = raw["pairs"]
    _require(sum(raw[k] for k in PARTS) == total <= 2570)
    # Use the same broad range across the entire upper band. Suppressing
    # just the last few matches would itself signal a rare complement.
    if total >= 2500:
        return dict(dict.fromkeys(raw), coverage="2500_to_2570")
    if not _safe([total], known):
        return dict(dict.fromkeys(raw), coverage="withheld")
    positive = tuple(k for k in PARTS if raw[k])
    shown = ()
    for n in reversed(range(1, len(positive)+1)):
        if len(positive)-n == 1:
            continue
        candidates = [v for v in combinations(positive, n) if _safe(_unions([raw[k] for k in v], total), known)]
        if candidates:
            shown = max(candidates, key=lambda v: sum(raw[k] for k in v))
            break
    known.update(_unions([raw[k] for k in shown], total))
    return dict({k: v if k == "pairs" or not v or k in shown else None for k, v in raw.items()}, coverage="exact")


def _protect(versions):
    """Suppress before return. Include earlier margins and the other visible version in the cuts."""
    known = KNOWN.copy()
    for key in CANDIDATES:
        row = versions[key]
        if row["state"] != "checked":
            continue
        m = row["measures"]
        total = m["observations"]
        _require(sum(m[k] for k in STATUSES) == total <= m["sector_rows"] <= 12000
                 and 0 <= m["repeated_numeric"] <= m["formal"] <= total
                 and m["repeated_numeric"] <= m["sector_rows"]-total)
        for k in ("sector_rows", "observations", "formal", "repeated_numeric"):
            value = m[k]
            if _safe([value], known):
                known.add(value)
            else:
                m[k] = None
        sums = _unions([m[k] for k in STATUSES], total)
        if m["observations"] is None or not _safe(sums, known):
            m.update(dict.fromkeys(STATUSES))
        else:
            known.update(sums)
        if row["comparison"] is not None:
            row["comparison"] = _comparison(row["comparison"], known)


def _count(v):
    return type(v) is int and (v == 0 or 10 <= v <= 12000)


def _check_data(key, row, known, compared):
    _require(row.keys() == {"state", "measures", "comparison"})
    m, overlap = row["measures"], row["comparison"]
    _require(type(m) is dict and m.keys() == set(MEASURES) and all(v is None or _count(v) for v in m.values()))
    _require(m["sector_rows"] != 0 and m["observations"] != 0)
    if key == "current":
        expected = dict(sector_rows=4292, observations=2665, formal=2653, **CURRENT)
        _require(expected.items() <= m.items())
    present = [m[k] for k in ("sector_rows", "observations", "formal", "repeated_numeric") if m[k] is not None]
    _require(present == sorted(present, reverse=True) and _safe(present, known))
    if all(m[k] is not None for k in ("sector_rows", "observations", "repeated_numeric")):
        _require(m["repeated_numeric"] <= m["sector_rows"]-m["observations"])
    known.update(present)
    if not all(m[k] is None for k in STATUSES):
        _require(all(_count(m[k]) for k in STATUSES) and sum(m[k] for k in STATUSES) == m["observations"])
        sums = _unions([m[k] for k in STATUSES], m["observations"])
        _require(_safe(sums, known))
        known.update(sums)
    if not compared:
        _require(overlap is None)
        return
    _require(type(overlap) is dict and overlap.keys() == {"coverage", "pairs", *PARTS})
    total = overlap["pairs"]
    if total is None:
        _require(overlap["coverage"] in {"2500_to_2570", "withheld"}
                 and all(overlap[k] is None for k in PARTS))
        if overlap["coverage"] == "2500_to_2570":
            _require(all(m[k] is None or m[k] >= 2500 for k in ("formal", "observations")))
        return
    _require(overlap["coverage"] == "exact" and _count(total) and total < 2500 and all(
        m[k] is None or m[k] >= total for k in ("formal", "observations")))
    shown = [overlap[k] for k in PARTS if overlap[k] is not None]
    hidden = len(PARTS)-len(shown)
    _require(all(_count(n) for n in shown)
             and (not hidden and sum(shown) == total or hidden >= 2 and total-sum(shown) >= 10))
    sums = _unions(shown, total)
    _require(_safe(sums, known))
    known.update(sums)


def safe_for_log(summary):
    """Only a closed, internally balanced and redacted report can leave the isolated worker."""
    try:
        _require(type(summary) is dict and summary.keys() == FIXED.keys() | {
            "registry", "versions", "selected_export", "registered_check"})
        _require(all(type(summary[k]) is type(v) and summary[k] == v for k, v in FIXED.items()))
        reference = summary["registry"]
        _require(reference in {"verified", "missing", "unverified"})
        versions, peers = summary["versions"], summary["registered_check"]
        _require(type(versions) is dict and versions.keys() == PINS.keys()
                 and type(peers) is dict and peers.keys() == {"registry", "selected", "sep22"})
        known = KNOWN.copy()
        for key in PINS:
            row = versions[key]
            _require(type(row) is dict and row["state"] in STATES | {"checked"})
            if row["state"] == "checked" and key in CANDIDATES:
                _check_data(key, row, known, reference == "verified")
            else:
                _require(row.keys() == {"state"})
        checked = {k for k in PINS if versions[k]["state"] == "checked"}
        if reference == "verified":
            checked.add("registry")
        _require(summary["selected_export"] in ({"equal", "review"} if {"registry", "selected"} <= checked
                                                else {"unavailable"}))
        for key, value in peers.items():
            _require(value in ({"same_literal_pairs", "review"} if {key, "registered"} <= checked
                               else {"unavailable"}))
        return True
    except Exception:
        return False


def complete(report):
    """Declared absences are permitted. Failed checks and unverified inputs remain blockers."""
    return (safe_for_log(report) and report["registry"] != "unverified"
            and report["selected_export"] != "review" and "review" not in report["registered_check"].values()
            and all(r["state"] in {"checked", "missing"} for r in report["versions"].values()))


def review(inputs, *, registry=None):
    """Use only the supplied byte map and the pinned public export. Never fetch a missing input."""
    _require(type(inputs) is dict and inputs.keys() <= PINS.keys())
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            reference, state = None, "missing"
            if registry is not None:
                try:
                    reference = _reference(registry)
                    state = "verified"
                except Exception:
                    state = "unverified"
            versions, docs = {}, {"registry": reference}
            for key in PINS:
                if key in inputs:
                    versions[key], docs[key] = _compare(inputs[key], key, reference)
                else:
                    versions[key], docs[key] = {"state": "missing"}, None
            _protect(versions)
            selection = "unavailable"
            if reference is not None and docs["selected"] is not None:
                selection = "equal" if docs["selected"] == reference else "review"
            peers = {k: _peer(docs["registered"], docs[k]) for k in ("registry", "selected", "sep22")}
            result = dict(FIXED, registry=state, versions=versions,
                          selected_export=selection, registered_check=peers)
            _require(safe_for_log(result))
            return result
    finally:
        logging.disable(previous)
