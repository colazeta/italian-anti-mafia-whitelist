"""Frozen public metadata and synthetic in-memory documents only."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from white_list_archive.publishing import presences


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_pdf_fields
    return fiscal_pdf_fields


def _report(check):
    remaining = {
        "pdf": dict(short_digits=274, long_digits=97, split_review=24, mixed_cells=30,
                    other_format=67, recheck_projection=29, pooled=17),
        "word": dict(short_digits=36, long_digits=12, split_review=13, other_format=37, pooled=0),
        "workbooks": dict(short_digits=64, long_digits=38, pooled=21),
        "tables": dict(short_digits=42, pooled=13),
        "mixed": dict(pooled=19),
    }
    prior = check.mapping
    return dict(prior.FIXED, **deepcopy(prior.SCOPE), remaining=remaining, priority=prior._priority(remaining),
                literal_probes=prior._probes(remaining),
                separate=dict(failed_only=386, failed_with_valid=78, no_column=95, no_field_review=114, held=21))


def test_exact_prior_map_and_six_selected_series(check):
    report = _report(check)
    assert check.mapping.complete(report) and check.mapping._digest(report) == check.MAP
    configs = check._sources()
    current = json.loads(presences.exports(Path("data/publication"))["presenze.json"])["series"]
    families = check.mapping._families(current)
    selected = {check.fiscal.key(row): row for row in current}
    assert len(configs) == 6 and {cfg["source_key"] for cfg in configs} == check.READERS.keys()
    for cfg in configs:
        item = selected[check.fiscal.key(cfg)]
        source = cfg["source_key"]
        assert families[source] == "pdf"
        assert cfg["sha256"] == item["sha256"] and cfg["expected_source_rows"] == item["presences"]
        assert source not in check.mapping.residual.FOCUS and source not in check.mapping.residual.PINS
        assert source not in check.mapping.READBACK and source != check.mapping.spacing.SOURCE
    assert sum(c["expected_source_rows"] for c in configs) == 3188
    assert sum(check._members(c) for c in configs) == 3430


@pytest.mark.parametrize("text,expected", [
    ("12345678 002", True), ("AAAAAA01 A01Z00 1G", True), ("123 456 78002", True),
    ("12345678002", False), ("12345678 003", False), ("AAAAAA01 A01Z001", False),
    ("AAAAAA01 A01Z001H", False), ("1234", False), ("000000 00000", False),
    ("12345678/002", False), ("12345678;002", False), ("12345678  002", False),
    ("12345678 002 X", False), ("12345678 002+345", False), ("12\t345678002", False),
    ("IT12345678 002", False), ("12345678 00２", False), ("aaaaaa01 A01Z001G", False),
])
def test_whole_field_only_no_padding_or_qualification(check, text, expected):
    row = dict(identifier_field_raw=text, identifiers=[])
    before = deepcopy(row)
    assert check._potential(row) is expected
    assert row == before


@pytest.mark.parametrize("hold", ["identifiers", "reader_review", "fiscal_hold", "review", "verified_fiscal_columns",
                                  "fiscal_cells", "nested"])
def test_conflicting_context_is_a_veto(check, hold):
    row = dict(identifier_field_raw="12345678 002", identifiers=[])
    if hold == "nested":
        row["source_fields"] = dict(fiscal_cells=["12345678", "002"])
    else:
        row[hold] = ["other"]
    assert not check._potential(row)


def _document(*, second="wrap", invisible=False, obstacle=False):
    import pymupdf

    with pymupdf.open() as pdf:
        for index, mode in enumerate(("wrap", second), 1):
            page = pdf.new_page(width=470, height=110)
            for x in (10, 98, 171, 209, 265, 333, 401, 456):
                page.draw_line((x, 12), (x, 78), width=.5)
            for y in (12, 35, 78):
                page.draw_line((10, y), (456, y), width=.5)
            baseline = 52
            for x, y, value in [(13, 27, f"Sezione {index}"), (13, baseline, "SAMPLE"),
                                (101, baseline, f"SEAT {index}"), (268, baseline, "01.01.2026"),
                                (336, baseline, "01.01.2027")]:
                page.insert_text((x, y), value, fontname="cour", fontsize=10)
            page.insert_text((212, baseline), "12345678", fontname="cour", fontsize=10)
            x = 212 if mode == "wrap" else 222
            page.insert_text((x, baseline + 12), "002", fontname="cour", fontsize=10,
                             render_mode=3 if invisible else 0)
            if obstacle:
                page.draw_line((245, 40), (245, 60), width=.5)
        return pdf.tobytes()


def _pistoia(check, monkeypatch, raw):
    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.publishing.public_contract import public_record

    cfg, = (c for c in check._sources() if c["source_key"] == "pistoia-listed")
    cfg.update(sha256=check.companies.digest(raw), expected_source_rows=1, expected_sector_rows=2)
    batch = check.tables.parse_pistoia_listed(BytesIO(raw), cfg)
    batch = registry._apply_parser_lineage(batch, cfg["parser"], "1")
    digest = check.mapping._digest([public_record(r) for r in batch.records])
    monkeypatch.setitem(check.PINS, cfg["source_key"], (2, len(raw), digest))
    monkeypatch.setattr(check, "_sources", lambda: [cfg])
    return cfg


@pytest.mark.parametrize("second,status", [("wrap", "wrapped"), ("shift", "repeat_review")])
def test_real_in_memory_two_page_pdf_grouped_by_original_reader_and_checked_twice(check, monkeypatch, second, status):
    raw = _document(second=second)
    cfg = _pistoia(check, monkeypatch, raw)
    rows, targets, _ = check._projection(raw, cfg)
    assert len(rows) == 1 and targets == {0: True}
    assert rows[0]["identifier_field_raw"] == "12345678 002" and not rows[0]["identifiers"]
    assert check._inspect(raw) == {(True, status): 1}
    monkeypatch.setitem(check.PINS, cfg["source_key"], (2, len(raw), "other"))
    with pytest.raises(ValueError):
        check._inspect(raw)


@pytest.mark.parametrize("invisible,obstacle", [(False, False), (True, False), (False, True)])
def test_pdf_engines_reject_real_invisible_characters_and_split_cells(check, invisible, obstacle):
    import pdfplumber
    import pymupdf

    raw = _document(invisible=invisible, obstacle=obstacle)
    item = check.Physical(1, "row",
                          (("SAMPLE", (10, 35, 98, 78)), ("SEAT 1", (98, 35, 171, 78)),
                           ("01.01.2026", (265, 35, 333, 78))),
                          (("12345678 002", (209, 35, 265, 78)),))
    with pdfplumber.open(BytesIO(raw)) as pdf, pymupdf.open(stream=raw, filetype="pdf") as doc:
        readings = check._page(pdf.pages[0], doc[0])
        decision = check._proof("12345678 002", item, readings)
        if invisible or obstacle:
            assert decision in check.REVIEW
        else:
            assert decision == "wrapped"


def _grid(check, source, *, leading=False):
    import pymupdf

    listed = source.endswith("-listed")
    date = "01/01/2026" if source == "laquila-applicants" else "01.01.2026"
    body = ["SAMPLE", "SEAT", "", "1234", "", date, ""]
    if source == "agrigento-listed":
        body = ["SAMPLE", "SEAT", "", "ACT", "1234", date, "02.02.2027", ""]
        horizontal = list(check.ag._LISTED_BANDS.values())
    elif source == "benevento-applicants":
        body = ["SAMPLE", "SEAT", "1234", "ACT", "1/1/2026", ""]
        horizontal = [v[1:] for v in check.bn._APPLICANTS.columns]
    else:
        if listed:
            body.append("")
        if leading:
            body.insert(0, "")
        horizontal = [(10 + 85*n, 95 + 85*n) for n in range(len(body))]
    with pymupdf.open() as pdf:
        if source == "agrigento-listed":
            pdf.new_page(width=842, height=115)
        page = pdf.new_page(width=842, height=115)
        for x in [a for a, _ in horizontal] + [horizontal[-1][1]]:
            page.draw_line((x, 12), (x, 80), width=.5)
        for y in (12, 35, 80):
            page.draw_line((horizontal[0][0], y), (horizontal[-1][1], y), width=.5)
        for idx, (left, _) in enumerate(horizontal):
            label = {0: "Ragione Sociale", 4: "Data"}.get(idx, "")
            for y, text in ((26, label), (54, body[idx])):
                if text:
                    page.insert_text((left + 2, y), text, fontname="cour", fontsize=8)
        return pdf.tobytes()


def _record(source):
    return dict(name="SAMPLE", registered_office="SEAT", secondary_office="", identifier_field_raw="1234",
                population_scope="listed" if source.endswith("-listed") else "applicant",
                application_date="2026-01-01", observed_listing_date="2026-01-01",
                source_fields=dict(application_date_raw_variants=["01/01/2026"],
                                   listing_date_raw_variants=["01.01.2026"], requested_activities_source="ACT"))


@pytest.mark.parametrize("source,leading", [
    ("agrigento-listed", False), ("benevento-applicants", False), ("genova-listed", False),
    ("genova-listed", True), ("laquila-applicants", False),
])
def test_distinct_position_and_grid_readers_on_real_pdf_bytes(check, monkeypatch, source, leading):
    data = _grid(check, source, leading=leading)
    cfg = dict(source_key=source, expected_source_rows=1)
    monkeypatch.setitem(check.PINS, source, (2 if source == "agrigento-listed" else 1, len(data), "test"))
    row = _record(source)
    locations = {"p1:t1:r2": 0} if source == "genova-listed" else {}
    assert check._compare(data, cfg, [row], {0: False}, locations) == {(False, "continuous"): 1}
    with pytest.raises((KeyError, ValueError)):
        check._compare(data, cfg, [dict(row, registered_office="DIFFERENT")], {0: False}, locations)
    with pytest.raises((KeyError, ValueError)):
        check._compare(data, cfg, [dict(row, name="DIFFERENT")], {0: False}, locations)


def test_reviewed_fragment_without_date_cannot_supply_a_new_fiscal_comparison(check, monkeypatch):
    cfg = dict(source_key="genova-listed")
    data = [(47, "p47:t1:r1", ("SAMPLE", "SEAT", "", "1234", "ACT"), [None] * 5)]
    monkeypatch.setattr(check, "_grid_rows", lambda pdf: iter(data))
    result, = check._grids(None, cfg, [_record("genova-listed")], {"p47:t1:r1": 0})
    assert result[1].suspended and not result[1].fields


def _palermo(check, both=False):
    import pymupdf

    rows = []
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=1190, height=180)
        for n, y in ((1, 50), (3, 95)):
            for left, text in [(155, str(n)), (190, "SAMPLE"), (290, "SEAT"),
                               (489, "12345678" if both else "1234"), (840, "01.01.2026")]:
                page.insert_text((left, y), text, fontname="cour", fontsize=8)
            if both:
                page.insert_text((575, y), "002", fontname="cour", fontsize=8)
            row = _record("palermo-listed")
            row["source_row_ordinal"] = n
            row["source_fields"]["physical_locators"] = [f"page 1; source N° {n}"]
            row["identifier_field_raw"] = "12345678 002" if both else "1234"
            rows.append(row)
        return pdf.tobytes(), rows


@pytest.mark.parametrize("both", [True, False])
def test_numbered_rows_never_join_palermo_columns_even_if_the_combination_passes(check, monkeypatch, both):
    data, rows = _palermo(check, both)
    source = "palermo-listed"
    cfg = dict(source_key=source, expected_source_rows=2)
    monkeypatch.setitem(check.PINS, source, (1, len(data), "test"))
    monkeypatch.setattr(check.pa, "_LISTED_PAGE_ROWS", (2,))
    monkeypatch.setattr(check.pa, "_LISTED_SOURCE_NUMBERS", (1, 3))
    assert check._potential(rows[0]) is both
    result = check._compare(data, cfg, rows, {0: both, 1: both}, {})
    assert result == {(both, "column_review" if both else "continuous"): 2}
    rows[0]["source_fields"]["physical_locators"] = ["page 1; source N° 2"]
    with pytest.raises(ValueError):
        check._compare(data, cfg, rows, {0: both}, {})


def test_duplicate_anchors_or_unbound_physical_members_stop_the_series(check, monkeypatch):
    row = _record("agrigento-listed")
    with pytest.raises(ValueError):
        check._lookup([row, deepcopy(row)])
    item = check.Physical(2, "p2:r2", (), ())
    cfg = dict(source_key="agrigento-listed", expected_source_rows=2)
    for physical in ([(0, item)], [(0, item), (1, item)], [(0, item), (0, replace(item, position="other"))]):
        monkeypatch.setattr(check, "_positioned", lambda *args: iter(physical))
        with pytest.raises(ValueError):
            check._memberships(None, cfg, [row, row], {})


def _population(check, monkeypatch):
    prior = _report(check)
    groups, current, counts = {}, [], Counter()
    configs = check._sources()
    for i, cfg in enumerate(configs):
        n = 6 if i == 0 else 5
        cfg["expected_source_rows"] = n
        current.append(dict(cfg, presences=n))
        key = check.fiscal.key(cfg)
        source = cfg["source_key"]
        if source == "palermo-listed":
            monkeypatch.setattr(check.pa, "_LISTED_SOURCE_NUMBERS", tuple(range(1, n+1)))
        rows = []
        for j in range(1, n + 1):
            row = _record(source)
            row.update(authority_key=key[0], register_key=key[1], source_key=source, source_row_ordinal=j,
                       reference_date=key[4], capture_sha256=cfg["sha256"], identifiers=[])
            if j == 1:
                row["identifier_field_raw"] = "12345 678002"
            counts[check.mapping._cause(row)] += 1
            rows.append(row)
        groups[key] = rows
        monkeypatch.setitem(check.PINS, source, (1, None, check.mapping._digest(rows)))
    # Synthetic supplementary observations reproduce the known masked
    # margins. No real input or additional source is consulted.
    remaining = Counter(prior["remaining"]["pdf"])
    remaining.pop("pooled")
    remaining.update(literal_probe=8, no_digits=9)
    remaining.subtract(counts)
    other = ("other", "register", "synthetic", "listed", "2026-01-01")
    extras = [dict(source_key=other[2], identifiers=[], identifier_field_raw="1234", fixture=k)
              for k in remaining.elements()]
    groups[other] = extras
    current.append(dict(authority_key=other[0], register_key=other[1], source_key=other[2],
                        population_scope=other[3], reference_date=other[4], presences=len(extras)))
    cause = check.mapping._cause
    monkeypatch.setattr(check.mapping, "_cause", lambda row: row["fixture"] if "fixture" in row else cause(row))
    monkeypatch.setattr(check.mapping, "_families", lambda series: {s["source_key"]: "pdf" for s in series})
    monkeypatch.setattr(check, "_sources", lambda: configs)
    return current, groups, prior


@pytest.mark.parametrize("reason", [
    "none", "wrong_cache", "missing", "changed", "count", "candidates", "timeout", "extra", "type",
])
def test_review_reuses_verified_copies_and_isolates_failed_sources(check, monkeypatch, capsys, caplog, reason):
    args = _population(check, monkeypatch)
    before = deepcopy(args)
    bindings = {cfg["sha256"]: (n, k) for cfg, n, k in check._population(*args)}
    first, second, *others = list(bindings)
    cache = {first: first.encode(), second: second.encode()}
    if reason == "wrong_cache":
        cache[first] = b"unbound"
    original_cache = cache.copy()
    requests = []

    def read(digest):
        print("PRIVATE")
        logging.error("PRIVATE")
        requests.append(digest)
        if digest == others[0] and reason == "missing":
            raise SystemExit("PRIVATE")
        if digest == others[0] and reason == "changed":
            return b"other"
        return digest.encode()

    def isolated(raw):
        digest = raw.decode()
        n, k = bindings[digest]
        proof = Counter({(False, "continuous"): n-k, (True, "wrapped"): k})
        if digest == others[0]:
            if reason == "count":
                proof[False, "continuous"] += 1
            elif reason == "candidates":
                proof[False, "continuous"] += k
                proof[True, "wrapped"] -= k
            elif reason == "timeout":
                raise TimeoutError("PRIVATE")
            elif reason == "extra":
                proof[False, "PRIVATE"] = 1
            elif reason == "type":
                proof[True, "wrapped"] = True
        return proof

    monkeypatch.setattr(check, "_bytes", lambda cfg, value: check._require(value == cfg["sha256"].encode()))
    monkeypatch.setattr(check, "_isolated", isolated)
    level = logging.root.manager.disable
    result = check.run(SimpleNamespace(read_digest_verified=read), *args, originals=cache)
    assert requests == others and cache == original_cache and args == before
    assert check.valid(result) and check.complete(result) is (reason == "none")
    assert result["literal_support"] is None
    assert result["evidence"] == dict(text_minimum=20, pooled=11)
    assert result["corrections"] == result["writes"] == result["approvals"] == 0
    assert result["publication_approved"] is False
    assert not any(k in json.dumps(result) for k in (*bindings, *check.PINS, "PRIVATE", "12345 678002"))
    assert not any(capsys.readouterr()) and not caplog.records and logging.root.manager.disable == level


@pytest.mark.parametrize("drift", [
    "map", "margins", "presences", "outside", "missing", "date", "capture", "ordinal", "name",
    "field", "extra", "role", "prior", "recheck", "sha", "previous",
])
def test_abort_before_archive_on_any_drift(check, monkeypatch, drift):
    current, groups, report = args = _population(check, monkeypatch)
    source = check._sources()[0]["source_key"]
    target = next(values for key, values in groups.items() if key[2] == source)
    if drift == "map":
        report["prior_job"] += 1
    elif drift == "margins":
        report["remaining"]["mixed"] = dict(other_format=19, pooled=0)
        report["priority"] = check.mapping._priority(report["remaining"])
        assert check.mapping.complete(report)
    elif drift == "presences":
        current[0]["presences"] -= 1
    elif drift == "outside":
        next(values for key, values in groups.items() if key[2] == "synthetic")[0]["fixture"] = "long_digits"
    elif drift == "missing":
        groups.pop(next(iter(groups)))
    elif drift == "extra":
        groups["other"] = []
    elif drift == "prior":
        monkeypatch.setitem(check.mapping.residual.FOCUS, source, ())
    elif drift == "previous":
        monkeypatch.setattr(check.mapping, "_previous", lambda r: "other")
    elif drift == "recheck":
        monkeypatch.setattr(check.mapping, "READBACK", {source})
    elif drift == "sha":
        current[0]["sha256"] = "other"
    else:
        attr = dict(date="reference_date", capture="capture_sha256", ordinal="source_row_ordinal", name="name",
                    field="identifier_field_raw", role="population_scope")[drift]
        target[0][attr] = "changed"
    store = Mock()
    assert check.run(store, *args) == dict(check.FIXED, status="held_population")
    store.read_digest_verified.assert_not_called()


@pytest.mark.parametrize("reason", ["signature", "changed", "length", "large", "type"])
def test_digest_signature_size_and_byte_limit_are_independent_gates(check, monkeypatch, reason):
    cfg = check._sources()[0]
    raw = b"%PDF-1.6 synthetic"
    cfg["sha256"] = check.companies.digest(raw)
    monkeypatch.setitem(check.PINS, cfg["source_key"], (1, len(raw), "projection"))
    check._bytes(cfg, raw)
    if reason == "signature":
        raw = b"x" + raw[1:]
        cfg["sha256"] = check.companies.digest(raw)
    elif reason == "changed":
        raw = raw[:-1] + b"x"
    elif reason == "length":
        raw += b"x"
        cfg["sha256"] = check.companies.digest(raw)
    elif reason == "large":
        monkeypatch.setattr(check, "MAX_BYTES", len(raw) - 1)
    else:
        raw = bytearray(raw)
    with pytest.raises(ValueError):
        check._bytes(cfg, raw)


def _chars(text, x, y=15):
    return [(v, (x + 4*i, y, x + 4*i + 4, y + 7), True) for i, v in enumerate(text)]


def _evidence(check):
    item = check.Physical(1, "row",
                          (("NAME", (0, 10, 30, 35)), ("TOWN", (30, 10, 60, 35)), ("DATE", (130, 10, 160, 35))),
                          (("12345678 002", (70, 10, 120, 35)),))
    first = _chars("NAME", 2) + _chars("TOWN", 32) + _chars("DATE", 132) + _chars("12345678002", 74)
    return item, first


@pytest.mark.parametrize("drift,reason", [
    ("none", "continuous"), ("missing", "glyph_review"), ("duplicate", "glyph_review"),
    ("extra", "glyph_review"), ("invisible", "glyph_review"), ("crossing", "glyph_review"),
    ("x", "glyph_review"), ("y", "glyph_review"), ("different_lines", "glyph_review"),
    ("name", "anchor_review"), ("shifted_anchor", "anchor_review"), ("few_anchors", "anchor_review"),
    ("leading", "projection_review"), ("printed_space", "spacing_review"),
    ("obstacle", "boundary_review"), ("nan", "boundary_review"), ("negative", "boundary_review"),
    ("no_box", "boundary_review"), ("height", "boundary_review"), ("overlap", "boundary_review"),
    ("moved", "boundary_review"), ("off_page", "boundary_review"),
])
def test_synthetic_glyph_inventory_must_be_complete_and_aligned(check, drift, reason):
    item, first = _evidence(check)
    second = first.copy()
    spaces, obstacles = [], []
    raw = item.fields[0][0]
    if drift == "missing":
        second.pop()
    elif drift == "duplicate":
        second.append(second[-1])
    elif drift == "extra":
        second.extend(_chars("X", 116))
    elif drift == "invisible":
        second[-1] = (*second[-1][:2], False)
    elif drift == "crossing":
        second.extend(_chars("X", 119))
    elif drift == "x":
        second[-1] = _chars("2", 116)[0]
    elif drift == "y":
        second[12:] = _chars("12345678002", 74, 19)
    elif drift == "different_lines":
        second[-3:] = _chars("002", 74, 25)
    elif drift == "name":
        second[0] = _chars("X", 2)[0]
    elif drift == "shifted_anchor":
        second[4:8] = _chars("TOWN", 36)
    elif drift == "few_anchors":
        item = replace(item, anchors=item.anchors[:-1])
    elif drift == "leading":
        raw = "0" + raw
    elif drift == "printed_space":
        spaces.append((88, 17))
    elif drift == "obstacle":
        obstacles.append((100, 8, 100, 40))
    elif drift == "moved":
        item = replace(item, suspended=True)
    elif drift != "none":
        box = dict(nan=(70, 10, float("nan"), 35), negative=(-1, 10, 120, 35), no_box=None,
                   height=(70, 15, 120, 35), overlap=(59, 10, 120, 35), off_page=(70, 10, 180, 35))[drift]
        item = replace(item, fields=((raw, box),))
    result = check._proof(raw, item, ((first, second), spaces, obstacles, (160, 60)))
    assert result == reason


@pytest.mark.parametrize("other_y,other_x,first_x,expected", [
    (24, 86, 86, "wrapped"), (31, 86, 86, "glyph_review"), (24, 92, 86, "spacing_review"),
    (24, 75, 75, "spacing_review"), (29, 86, 86, "spacing_review"),
])
def test_actual_line_order_and_wrap_geometry_required(check, other_y, other_x, first_x, expected):
    item, first = _evidence(check)
    first[12:] = _chars("12345678", first_x) + _chars("002", other_x, other_y)
    result = check._proof(item.fields[0][0], item, ((first, first), [], [], (160, 60)))
    assert result == expected


def test_protected_lower_bounds_and_formal_answers_indistinguishable(check):
    for agreed in range(32):
        reports = []
        for candidates in range(10):
            for supported in range(max(0, candidates + agreed - 31), min(candidates, agreed) + 1):
                counts = Counter({(False, "continuous"): agreed - supported, (True, "wrapped"): supported,
                                  (False, "anchor_review"): 31 - agreed - candidates + supported,
                                  (True, "spacing_review"): candidates - supported})
                report = check._protect(counts, True)
                evidence = report["evidence"]
                assert check.complete(report) and report["literal_support"] is None
                assert evidence.get("text_minimum", 0) <= agreed
                assert evidence.get("review_minimum", 0) <= 31 - agreed
                assert sum(evidence.values()) == 31 and evidence["pooled"] == 11 and min(evidence.values()) >= 10
                reports.append(report)
        assert all(r == reports[0] for r in reports)
    for count in (-1, 10, 32):
        with pytest.raises(ValueError):
            check._protect(Counter({(True, "continuous"): count, (False, "continuous"): 31 - count}), True)
    with pytest.raises(ValueError):
        check._protect(Counter({(False, "input_review"): 31}), True)


@pytest.mark.parametrize("key,invalid", [
    ("status", "complete"), ("prior_job", 0), ("literal_support", 0), ("literal_support", True),
    ("rows", 3189), ("members", 3188), ("unresolved", 32), ("pdf_residue", 537), ("series", 5),
    ("approvals", True), ("corrections", 1), ("writes", False), ("publication_approved", 0), ("private", "text"),
    ("evidence", {}), ("evidence", dict(text_minimum=20.0, pooled=11)),
    ("evidence", dict(text_minimum=22, pooled=9)), ("evidence", dict(text_minimum=31, pooled=0)),
    ("evidence", dict(unknown=20, pooled=11)), ("evidence", dict(text_minimum=10, pooled=21)),
])
def test_malformed_reports_never_pass(check, key, invalid):
    report = check._protect(Counter({(False, "continuous"): 31}), True)
    report[key] = invalid
    assert not check.valid(report) and not check.complete(report)
    assert not check.complete(None) and not check.valid({})


@pytest.mark.skipif(sys.platform != "linux", reason="Protected worker requires Linux file descriptors")
def test_real_isolated_worker_rejects_unknown_file_without_printing(check, capfd):
    with pytest.raises(ValueError):
        check._isolated(b"PRIVATE")
    assert not any(capfd.readouterr())


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_only_bounded_binary_counts_accepted_from_worker(check, monkeypatch, delta):
    raw = b"PRIVATE"
    counts = Counter({(False, "continuous"): 25, (True, "wrapped"): 6})
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "PRIVATE")

    def launch(argv, **kwargs):
        assert "-IB" in argv and not any("PRIVATE" in k for k in argv)
        assert kwargs["input"] == raw and kwargs["timeout"] == 180
        assert kwargs["env"] == {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1"}
        assert kwargs["stdout"] == kwargs["stderr"] == check.subprocess.DEVNULL
        fd, = kwargs["pass_fds"]
        wire = bytes(counts[k] for k in check.WIRE) + b"x"
        os.write(fd, wire[:len(check.WIRE) + delta])
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(check.subprocess, "run", launch)
    if delta:
        with pytest.raises(ValueError):
            check._isolated(raw)
    else:
        assert check._isolated(raw) == counts
