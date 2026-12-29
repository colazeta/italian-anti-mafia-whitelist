"""Private audit of explicitly fiscal cells. Return a selected-only overlay and fixed counts."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from white_list_archive.parsers import barletta_andria_trani_tables as bat, bergamo_positioned as bergamo
from white_list_archive.parsers.multi_prefecture_tables import _clean, _iso_date
from white_list_archive.publishing import companies
from white_list_archive.publishing.structural_rows import excluded
from white_list_archive.semantic import fiscal_audit as fiscal
from white_list_archive.semantic.fiscal_pairs import compact


@dataclass(frozen=True)
class Pin:
    size: int
    selection: str
    config: str
    records: str


REGISTRY = "c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7"
BAT = "barletta-andria-trani-listed"
BERGAMO = "bergamo-applicants"
LIVORNO = "livorno-observed-20261221"
# SHA-256 of the entire selected item, frozen reader settings and all historical records in order.
PINS = {
    "frosinone-listed": Pin(
        1230003,
        "77f14b44132b9dd6351789e320ef1b4e1db44486b22e47128a398b58ccf2b6ea",
        "197dd2fef1a71ce4de7481af252a5673a7594ade40dd4881e37f870ede9ea240",
        "1a3dda34b07b5b36efc545e6cd4893266468f78f9e3dc7d2859d5725f59c29a9"),
    "frosinone-applicants": Pin(
        775657,
        "694dc8a7f7709e6e770a72be186882523f4fd94d25854a211ce68be83917a56a",
        "8bbe3c51b459a7022e58fab3bbbaf271f699bc7e4744639bad1b092dcb8d16e4",
        "34c225c7eae69ecbebe6aff43bc5b9b6c6d7a4b63e10412a9a541bc0a862dd54"),
    "crotone-applicants": Pin(
        642296,
        "804ed358d93eef2e0fa12fbcc571353b384fb1922d2eed99a5897c33a5ab3825",
        "2c2fe8feeeec7b71757e71160619aa4b926dd06cbd972f076871e4491815cfc2",
        "381b627cbb4806dedb8d84de0695d12fa48a7fc964e80bb0f23ff45a32857ff3"),
    "barletta-andria-trani-listed": Pin(
        1949183,
        "c69d92bf0102eee85f0837a9b2c07e4585cefcd56865609a973d90e605dcddf6",
        "0d2345d25001e9377acccbe5a5a2096be39f4a9c5bb7f1a44ba626d3fe3c83a8",
        "f412983adddf42ce247b9eb3ebbeec9e6723718aa4f723738920caebff75fad4"),
    "bergamo-applicants": Pin(
        141130,
        "c996325b5e1c16ff14ff62c73544ea7b5f7bacd2e65079f68932919378c8b001",
        "f3a547d805cc545294d6a3c701ebfcba0ac9e93b96770449a4d4ac860a670c30",
        "0e7b2d84aea3e45713f90ee18a5042ce0f85e8866ccc63796989537998f98a0c"),
}
# The four largest groups are diagnostic only. Livorno is supplied by the existing grid replay.
FOCUS = {
    "caserta-listed": (
        "a5c0c7c1e511bc6fa288863ea5d58ec6c7d5cb7d3c515486c27fa4b987a53d2f",
        "c06ac934e40ee4f2bc74592d6c9deda4c13ad032b48ea419bced797ce64c13d3"),
    "caserta-applicants": (
        "b2b66bd2d96c126e40463824c10b45be7b113bd8ec97445866b1f1866c6f7cc0",
        "4d82c3d158ffdd163ba62d6c4f851479181a02a1cf3db1dc059cb8d5ca653422"),
    "roma-listed": (
        "e9b3fc93b3e127632e5f2e08994b07f9c6a9dbb003915373eefed90a200648db",
        "deec643b9c102d66e66e51bdbff1c3f1b08aba99c79a85e3d1eb592a30d0a56e"),
    "roma-applicants": (
        "ef0589a84c63350047f467bad4ace4b5933547ffdf0170ae58b2463a0bf8118a",
        "1c1ea321d6e2b1f1256ff64c5b51f17fe1ec6d81f28109ec01301bd8f06d910c"),
    "pordenone-provincial-listed": (
        "9cb305f6b13e193696e84a2b09f5af324115febaab2652c8d06b283277cb0b76",
        "18f33e0a9ad391a58db53815f214371a02d0de30f25856d5a06f8a83f389cb4d"),
    LIVORNO: ("6e1f00889ed609d66058f96ed17d910abfae6d5ae6e5e46aa678fa312407dd88", None),
}
# Number of pages, name column, fiscal column and date column, zero based.
GRID = {
    "frosinone-listed": (91, 0, 2, 3),
    "frosinone-applicants": (37, 0, 3, 5),
    "crotone-applicants": (46, 1, 0, 5),
}
# Shape only, deliberately no candidate check character.
SHORT = re.compile(r"[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}")


def _require(ok):
    if not ok:
        raise ValueError("Unbound fiscal evidence")


def _digest(data):
    return companies.digest(companies.encode(data))


def _settings(current, source):
    pin = PINS[source]
    item, = (r for r in current if r["source_key"] == source)
    configs = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    cfg, = (r for r in configs if r["source_key"] == source)
    _require(_digest(item) == pin.selection and _digest(cfg) == pin.config
             and fiscal.key(cfg) == fiscal.key(item) and cfg["sha256"] == item["sha256"])
    return item, cfg


def _registry(path):
    body = Path(path).read_bytes()
    _require(companies.digest(body) == REGISTRY)
    groups = defaultdict(list)
    for row in json.loads(body)["records"]:
        source = row["source_key"]
        if (source in PINS or source in FOCUS) and not excluded(row):
            groups[source].append(row)
    return groups


def _unresolved(rows):
    return [r for r in rows if fiscal.measure([r])["unresolved"]]


def _shape(raw):
    text = fiscal.clean(raw)
    if re.fullmatch(r"[0-9]+", text):
        return "short_digits" if len(text) < 11 else "long_digits" if len(text) > 11 else "eleven"
    if re.fullmatch(r"(?:C\.F\.|P\. *IVA) *[0-9]{1,10}", text):
        return "short_labelled_digits"
    if re.fullmatch(r"(?:C\.F\.|P\. *IVA) *[0-9]{12,}", text):
        return "long_labelled_digits"
    if SHORT.fullmatch(text):
        return "alpha_incomplete"
    if "/" in text:
        return "multiple_or_mixed"
    return "non_numeric" if not re.search("[0-9]", text) else "other_format"


def _focus(groups, current, supplement):
    report = {}
    for source, (pin, digest) in FOCUS.items():
        try:
            item, = (s for s in current if s["source_key"] == source)
            _require(_digest(item) == pin)
            if source == LIVORNO:
                rows = [r for r in supplement if r["source_key"] == source]
                for i, row in enumerate(rows, 1):
                    occurrence, = row["occurrences"]
                    _require(row["record_locator"] == f"{source}/{item['reference_date']}/{i}"
                             and occurrence["table"] == 1 and len(occurrence["cells"]) == 4
                             and row["identifier_field_raw"] == occurrence["cells"][0])
            else:
                rows = groups[source]
                _require(_digest(rows) == digest)
            _require(len(rows) == item["presences"] and all(fiscal.key(r) == fiscal.key(item) for r in rows))
            pending = _unresolved(rows)
            counts = Counter(_shape(r["identifier_field_raw"]) for r in pending)
            report[source] = dict(rows=len(rows), unresolved=len(pending), causes=dict(counts))
        except (Exception, SystemExit):
            report[source] = {"unverified": True}
    return report


def _candidate(source, row):
    """Single entire field only. Bare numbers, pairs and truncated values stay out."""
    if row["source_key"] != source or (source not in GRID and source != BAT):
        return None
    raw = row["identifier_field_raw"]
    if (row["identifiers"] or row.get("fiscal_hold") or row.get("verified_fiscal_columns")
            or not re.fullmatch(r"[A-Za-z0-9. ]+", raw) or not fiscal.measure([row])["unresolved"]):
        return None
    text = raw.upper().replace(" ", "")
    if text.startswith("C.F.") and source != "crotone-applicants":
        value = text[4:]
    elif text.startswith("P.IVA") and source == BAT:
        value = text[5:]
        return ("vat", value) if companies.valid_number(value) else None
    elif source != BAT:
        value = text
    else:
        return None
    return ("cf", value) if fiscal.valid_cf(value) else None


def _entire(text, scheme):
    """Allow an actual line wrap, never an internal space between two values on one line."""
    if not text or not re.fullmatch(r"[A-Za-z0-9. \n]+", text):
        return None
    value = text.strip().upper()
    label = r"P\. *IVA *" if scheme == "vat" else r"C\. *F\. *"
    value = re.sub("^" + label, "", value)
    lines = [line.strip() for line in value.strip().split("\n")]
    if not (1 <= len(lines) <= 2 and all(re.fullmatch("[A-Z0-9]+", part) for part in lines)):
        return None
    return "".join(lines)


def _cell(other, boxes, cells, row, source, field, name, date, candidate):
    """Both engines must see the whole original field, with label, on the same row."""
    box = boxes[field]
    anchors = (name, date)
    if not box or not all(boxes[i] for i in anchors):
        return "boundary"
    for i in (field, *anchors):
        pos = boxes[i]
        if (pos[0] >= pos[2] or pos[1] >= pos[3]
                or any(abs(pos[j] - box[j]) > 0.5 for j in (1, 3))):
            return "boundary"
    if any(max(box[0], boxes[i][0]) < min(box[2], boxes[i][2]) for i in anchors):
        return "boundary"
    expected_date = row["observed_listing_date" if source in (BAT, "frosinone-listed") else "application_date"]
    if (not row["name"] or not expected_date or _clean(cells[name]) != row["name"]
            or _iso_date(_clean(cells[date])) != expected_date
            or any(compact(other.get_textbox(boxes[i])) != compact(cells[i]) for i in anchors)):
        return "anchor"
    first, second = cells[field], other.get_textbox(box)
    scheme, token = candidate
    if (_clean(first) != row["identifier_field_raw"] or compact(first) != compact(second)
            or _entire(first, scheme) != token or _entire(second, scheme) != token):
        return "cell"
    return "verified"


def _coordinates(source, cells, tracked):
    if source in GRID:
        _, name, field, date = GRID[source]
        if len(cells) > max(name, field, date) and compact(cells[field]) in tracked:
            yield field, name, date
        return
    # BAT's layout varies. Require the exact labelled fiscal cell, never search for an unlabelled number.
    for field in range(2, len(cells)):
        if compact(cells[field]) in tracked and not any(_iso_date(_clean(x)) for x in cells[2:field]):
            date = next((i for i in range(field + 1, len(cells)) if _iso_date(_clean(cells[i]))), None)
            yield field, 0, date


def _space(page, other):
    _require(not page.rotation and not other.rotation and abs(page.width - other.rect.width) <= 0.5
             and abs(page.height - other.rect.height) <= 0.5)


def _grid(pdf, doc, rows, source):
    expected = bat._LISTED_PAGES if source == BAT else GRID[source][0]
    _require(len(pdf.pages) == len(doc) == expected)
    counts, tracked, evidence = Counter(), {}, defaultdict(list)
    for row in _unresolved(rows):
        candidate = _candidate(source, row)
        if candidate:
            raw = compact(row["identifier_field_raw"])
            _require(raw not in tracked)
            tracked[raw] = row, candidate
        else:
            counts[_shape(row["identifier_field_raw"])] += 1
    markers, section = [], None
    for p, page in enumerate(pdf.pages, 1):
        other = doc[p - 1]
        _space(page, other)
        if source == BAT:
            marker = bat._SECTION_RE.search(_clean(page.extract_text()))
            if marker:
                roman = marker[1].upper()
                markers.append((p, roman))
                section = f"Sezione {bat._ROMAN_TO_NUMBER[roman]}"
        for t, table in enumerate(page.find_tables(), 1):
            for r, (grid, cells) in enumerate(zip(table.rows, table.extract(), strict=True), 1):
                for field, name, date in _coordinates(source, cells, tracked):
                    raw = compact(cells[field])
                    row, candidate = tracked[raw]
                    label = ("anchor" if date is None else
                             _cell(other, grid.cells, cells, row, source, field, name, date, candidate))
                    evidence[raw].append((label, section, (p, t, r, field + 1)))
        page.close()
    if source == BAT:
        _require(tuple(markers) == bat._EXPECTED_SECTION_MARKERS)
    verified = {}
    for raw, (row, candidate) in tracked.items():
        observations = evidence[raw]
        if not observations:
            counts["no_whole_cell"] += 1
            continue
        labels, sections, pointers = zip(*observations, strict=True)
        if list(sections) != (row["requested_activities"] if source == BAT else [None]):
            counts["multiplicity"] += 1
        elif any(v != "verified" for v in labels):
            counts[next(v for v in labels if v != "verified")] += 1
        else:
            counts["verified"] += 1
            verified[row["record_locator"]] = candidate, pointers
    _require(len(verified) == counts["verified"])
    return verified, counts, len(tracked)


def _band_outcome(raw, characters, other):
    """Truncation probe only, even when both geometric readings show additional text."""
    first = compact("".join(c["text"] for c in sorted(characters, key=lambda c: (c["top"], c["x0"]))))
    second = compact(other)
    if first != second:
        return "reader_disagreement"
    if first == raw:
        return "both_short"
    if first.startswith(raw) and len(first) == 16:
        return "extra_glyph_review"
    return "band_review"


def _bergamo(pdf, doc, rows):
    profile = bergamo._APPLICANT_PAGE_COUNTS
    _require(len(pdf.pages) == len(doc) == len(profile) and sum(profile) == len(rows))
    pending = {r["record_locator"] for r in _unresolved(rows)}
    counts, i, probes = Counter(), 0, 0
    bands = bergamo._BANDS["applicant"]
    for p, page in enumerate(pdf.pages, 1):
        other = doc[p - 1]
        _space(page, other)
        words = page.extract_words(x_tolerance=1, y_tolerance=2, keep_blank_chars=False, use_text_flow=False)
        anchors = bergamo._targets("applicant", p, profile[p - 1])
        for j, y in enumerate(anchors):
            row = rows[i]
            i += 1
            _require(row["source_row_ordinal"] == i)
            if row["record_locator"] not in pending:
                continue
            raw = fiscal.clean(row["identifier_field_raw"])
            if not SHORT.fullmatch(raw):
                counts[_shape(raw)] += 1
                continue
            probes += 1
            low, high = y - 4, anchors[j + 1] - 4 if j + 1 < len(anchors) else min(y + 38, page.height - 15)
            left, right = bands["identifier"]
            name_left, name_right = bands["name"]
            if (bergamo._text_band(words, left, right, low, high) != row["identifier_field_raw"]
                    or bergamo._text_band(words, name_left, name_right, low, high) != row["name"]
                    or compact(other.get_textbox((name_left, low, name_right, high))) != compact(row["name"])):
                counts["anchor"] += 1
                continue
            chars = [c for c in page.chars if left <= c["x0"] < c["x1"] <= right
                     and low <= c["top"] < c["bottom"] <= high]
            counts[_band_outcome(raw, chars, other.get_textbox((left, low, right, high)))] += 1
        page.close()
    return {}, counts, probes


def _read(raw, source, rows):
    import fitz
    import pdfplumber
    with pdfplumber.open(BytesIO(raw)) as pdf, fitz.open(stream=raw, filetype="pdf") as doc:
        if source == BERGAMO:
            return _bergamo(pdf, doc, rows)
        return _grid(pdf, doc, rows, source)


def _enrich(source, records, verified):
    _require(_digest(records) == PINS[source].records)
    updated, matched, seen = [], set(), set()
    for row in records:
        locator = row["record_locator"]
        if locator in verified:
            candidate, pointers = verified[locator]
            _require(locator not in matched and candidate == _candidate(source, row)
                     and candidate and pointers and len(pointers) == len(set(pointers))
                     and not seen.intersection(pointers))
            matched.add(locator)
            seen.update(pointers)
            scheme, token = candidate
            row = dict(row, identifiers=[token])
            if scheme == "vat":
                # Only BAT's explicit, complete P.IVA cell has a verified numeric type.
                row["verified_fiscal_columns"] = [["vat", token]]
        updated.append(row)
    _require(matched == verified.keys())
    return updated


def _overlay(changes):
    def apply(groups):
        result = groups.copy()
        for scope, verified in changes.items():
            _require(scope in groups)
            result[scope] = _enrich(scope[2], groups[scope], verified)
        return result

    return apply


OUTCOMES = frozenset({
    "short_digits", "long_digits", "alpha_incomplete", "multiple_or_mixed", "non_numeric", "other_format",
    "short_labelled_digits", "long_labelled_digits", "no_whole_cell", "multiplicity", "boundary", "cell",
    "anchor", "verified", "both_short", "reader_disagreement", "extra_glyph_review", "band_review",
})


def _balance(source, rows, verified, counts, probes):
    _require(set(counts) <= OUTCOMES and all(type(n) is int and n >= 0 for n in counts.values()))
    enriched = _enrich(source, rows, verified)
    before, after = fiscal.measure(rows), fiscal.measure(enriched)
    n = len(verified)
    _require(before["unresolved"] == counts.total() and counts["verified"] == n <= probes <= counts.total()
             and before["unresolved"] - after["unresolved"] == n
             and after["valid_rows"] - before["valid_rows"] == n
             and sum(after[k] - before[k] for k in ("cf_valid", "vat_valid")) == n
             and all(before[k] == after[k] for k in (
                 "rows", "names", "raw", "multiple", "confirmed_single", "conflicts", "failed_rows", *fiscal.HOLDS)))
    return dict(rows=len(rows), unresolved_before=before["unresolved"], unresolved_after=after["unresolved"],
                valid_before=before["valid_rows"], valid_after=after["valid_rows"], outcomes=dict(counts),
                verified=n, candidates=0 if source == BERGAMO else probes,
                truncation_probes=probes if source == BERGAMO else 0)


def _replay(raw, cfg):
    """Allow an explicit offline replay without a registry file. The same record pin still applies."""
    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.publishing.public_contract import public_record

    with TemporaryDirectory() as root:
        path = Path(root) / "source.pdf"
        path.write_bytes(raw)
        batch = registry._parse_source(path, cfg)
        registry._validate_batch(cfg, batch)
        return [public_record(r) for r in batch.records]


def review(store, current, *, path=None, supplement=()):
    """No new acquisitions, SQL or publication. Each group can fail independently."""
    changes, series = {}, {}
    previous = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            try:
                groups = _registry(path) if path is not None else {}
            except (Exception, SystemExit):
                groups = {}
            focus = _focus(groups, current, supplement)
            for source, pin in PINS.items():
                stage = "selection"
                try:
                    item, cfg = _settings(current, source)
                    if path is not None:
                        stage = "registry"
                        _require(source in groups and _digest(groups[source]) == pin.records)
                    stage = "original"
                    raw = store.read_digest_verified(item["sha256"])
                    _require(len(raw) == pin.size and companies.digest(raw) == item["sha256"])
                    stage = "registry"
                    rows = groups[source] if path is not None else _replay(raw, cfg)
                    _require(_digest(rows) == pin.records and len(rows) == item["presences"]
                             and all(fiscal.key(r) == fiscal.key(item)
                                     and r["capture_sha256"] == item["sha256"] for r in rows))
                    stage = "readers"
                    verified, counts, probes = _read(raw, source, rows)
                    stage = "balance"
                    series[source] = _balance(source, rows, verified, counts, probes)
                    if verified:
                        changes[fiscal.key(item)] = verified
                except (Exception, SystemExit):
                    series[source] = {"unverified": True, "gate": stage}
    finally:
        logging.disable(previous)
    report = dict(publication_approved=False, focus=focus, series=series,
                  verified=sum(len(v) for v in changes.values()),
                  unverified_series=sum(item.get("unverified", False) for item in series.values()))
    return _overlay(changes) if changes else None, report
