"""Frozen source selection and synthetic independent tables. No data downloads."""
from collections import Counter
import json
import logging
from pathlib import Path
from types import SimpleNamespace
import pytest

from test_biella_parser_semantics import _source_html


@pytest.fixture
def cells(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_html_cells
    return fiscal_html_cells


def _tr(values):
    return "<tr>" + "".join("<td>" + v + "</td>" for v in values) + "</tr>"


def fixture(cells, source):
    area, role = source.split("-")
    if area == "biella":
        return _source_html().encode()
    html = cells.archived_positions.como_html
    if role == "listed":
        title, header = html._LISTED_TITLE, html._LISTED_HEADER
        count = "NUMERO AZIENDE ISCRITTE:"
        fields = ["Test", "Seat", "", "1/1/2026", "1/1/2027", "I", "", ""]
    else:
        title, header = html._APPLICANT_TITLE, html._APPLICANT_HEADER
        count = "NUMERO AZIENDE IN FASE ISCRIZIONE:"
        fields = ["Test", "Seat", "00001", "", "", "I", "", "set-26"]
    return ("<table></table><table>" + _tr([title]) + _tr([count, "1"] + [""]*6)
            + _tr(header) + _tr(fields) + "</table>").encode()


def setup_source(cells, monkeypatch, source):
    raw = fixture(cells, source)
    cfg = cells._sources()[source].copy()
    area = cfg["authority_key"]
    parser = cells.archived_positions.HTML[area].PARSERS[cfg["parser"]]
    records = parser(cells._Input(raw), cfg).records
    rows = len(records)
    cfg["expected_source_rows"] = rows
    cfg["semantic_sha256"] = cells.registry._semantic_digest(records)
    monkeypatch.setattr(cells, "_sources", lambda: {source: cfg})
    monkeypatch.setattr(cells, "_body", lambda _cfg, _raw: None)
    monkeypatch.setitem(cells.PINS, source, (rows, 10 if source == "biella-listed" else rows))
    return raw, cfg, records


def test_four_distinct_roles_not_the_historical_series(cells):
    sources = cells._sources()
    assert len(sources) == 4 and len({c["sha256"] for c in sources.values()}) == 3
    assert {s["reference_date"] for s in sources.values()} == {"2026-12-14", "2026-12-15"}
    assert sum(a for a, _ in cells.PINS.values()) == 661
    assert sum(b for _, b in cells.PINS.values()) == 767
    for key, cfg in sources.items():
        assert cfg["sha256"] != cells.PAIRS[key][3][1]
        assert cfg["sha256"] != cells.archived_positions.EDITIONS[key].sha
        with pytest.raises(ValueError):
            cells._body(cfg, b"X" * cells.PAIRS[key][2][2])


@pytest.mark.parametrize("source", ["biella-listed", "biella-applicants", "como-listed", "como-applicants"])
def test_two_parsers_require_every_occurrence_and_agree_on_blank(cells, monkeypatch, source):
    raw, cfg, records = setup_source(cells, monkeypatch, source)
    checks = cells._inspect(source, raw)
    assert checks.total() == len(records)
    if source == "biella-listed":
        # Same sector group with a leading apostrophe on only the first occurrence.
        assert sum(v for (_, ok), v in checks.items() if not ok) == 1
    elif source == "como-listed":
        assert checks == {("empty_fields", True): 1}
    else:
        assert checks["short_digits", True] == 1
        assert all(ok for (_, ok) in checks)
    records[0]["name"] = "DRIFT"
    with pytest.raises(ValueError):
        cells._cohort(cfg, records)


def table(identifier, *, attrs="", heading="C.F./P.I.", prefix="", pre=""):
    return ('<html>' + pre + '<table><tr></tr><tr><th>Ragione Sociale</th>'
            '<th>Sede Legale</th><th>' + heading + '</th></tr>' + prefix
            + '<tr><td>Test</td><td>Seat</td><td ' + attrs + '>' + identifier
            + '</td></tr></table></html>').encode()


@pytest.mark.parametrize("html,expected", [
    (" 00<span>01</span>2 ", "00012"), ("0&#x30;<strong>0</strong><i>12</i>", "00012"),
    ("00<br>012", "00 012"), ("0&nbsp;00  12", "0 00 12"), ("00<!--xxx-->012", "00012"),
    ("00'012", "00'012"), ("", ""), ("é 012", "é 012"), ("001+23", "001+23"),
])
def test_literal_cell_keeps_leading_zeros_breaks_and_separators(cells, html, expected):
    grid = cells._grid(table(html, pre="<table></table>"), 3)
    assert grid["t2:r3"] == (("Test", "Seat", expected), True)


@pytest.mark.parametrize("change", [
    dict(attrs="hidden"), dict(attrs='aria-hidden="true"'), dict(attrs='style="display: none"'),
    dict(attrs='style="visibility:hidden"'), dict(attrs='colspan="2"'), dict(attrs='rowspan="2"'),
    dict(prefix='<tr><td rowspan="2">Test</td></tr>'), dict(heading="P. IVA"),
])
def test_ambiguous_grid_keeps_the_veto(cells, change):
    grid = cells._grid(table("012", **change), 3)
    assert not list(grid.values())[-1][1]


@pytest.mark.parametrize("field", ["<input>", "<noscript>012</noscript>", "<span hidden>012</span>",
                                    "<script>012</script>", "<style>012</style>", "<img>"])
def test_nonliteral_descendants(cells, field):
    assert not cells._grid(table(field), 3)["t1:r3"][1]


@pytest.mark.parametrize("body", [b"\xff", b"\x00", b"<p>None</p>", table("<table></table>"),
                                   table("123", attrs='rowspan="0"'), table("123", attrs='colspan="x"')])
def test_unsafe_input_is_held(cells, body):
    with pytest.raises(ValueError):
        cells._grid(body, 3)


@pytest.mark.parametrize("bad", ["duplicate", "mismatch", "column", "empty", "member", "kind", "extra"])
def test_coordinates_cannot_follow_record_order(cells, bad):
    anchor = cells.archived_positions.Anchor("t1:r3", ("Test", "Seat", "12"), 3)
    group = [anchor]
    n = 1
    if bad == "duplicate":
        group *= 2
        n = 2
    if bad == "mismatch":
        group = [anchor._replace(cells=("Other", "Seat", "12"))]
    if bad == "column":
        group = [anchor._replace(identifier_column=4)]
    if bad == "empty":
        group = []
    if bad == "member":
        n = 2
    kinds = ["unknown" if bad == "kind" else "short_digits"]
    if bad == "extra":
        kinds.append("other")
    with pytest.raises(ValueError):
        cells._compare(3, cells._grid(table("12"), 3), [dict(identifier_field_raw="12")], kinds, [group], n)


def test_only_selected_html_copies_are_retained_without_new_reads(cells, monkeypatch):
    import compare_selected_routes as routes

    all_inputs, calls = {}, []
    configs = cells._sources()
    for area in ("biella", "como"):
        selected = {}
        for source, cfg in configs.items():
            if cfg["authority_key"] == area:
                selected[cfg["population_scope"]] = dict(cfg, presences=cfg["expected_source_rows"], digest_basis="raw")
        stem = cells.fiscal_final.TRIALS[area]
        trial = json.loads((Path("data/publication/archive_trials") / (stem + ".json")).read_bytes())

        def parse(path, cfg):
            assert path.read_bytes() == fixture(cells, cfg["source_key"])
            counts = trial["changes"][cfg["source_key"]]["statuses"]
            return SimpleNamespace(records=[dict(cfg, source_status=k) for k, n in counts.items() for _ in range(n)])

        def read(store, source, route, pin):
            calls.append(source)
            return fixture(cells, source), True

        for p in cells.archived_positions.HTML[area].PARSERS:
            monkeypatch.setitem(cells.archived_positions.HTML[area].PARSERS, p, parse)
        monkeypatch.setattr(routes, "read", read)
        series = list(selected.values())
        expected = cells.fiscal_final.replay(None, area, series)
        assert expected == cells.fiscal_final.replay(None, area, series, html_inputs=all_inputs)
        assert len(expected) == sum(r["presences"] for r in series)
        assert set(all_inputs) == set(calls)
    assert Counter(calls) == Counter({k: 2 for k in configs})
    assert all_inputs["biella-listed"] == all_inputs["biella-applicants"]
    with pytest.raises(ValueError):
        cells.fiscal_final.replay(None, area, series, html_inputs=all_inputs)


@pytest.mark.parametrize("reason", ["ok", "pin", "schema", "keys", "family", "cases", "scope",
                                    "copies", "input", "different", "population", "physical", "older_map"])
def test_full_cohort_and_checks_before_the_worker(cells, monkeypatch, reason):
    configs = cells._sources()
    inputs = {k: fixture(cells, k) for k in configs}
    current = [dict(cfg, presences=cfg["expected_source_rows"]) for cfg in configs.values()]
    families = {k: "tables" for k in inputs}
    groups = {cells.fiscal.key(row): [] for row in current}
    monkeypatch.setattr(cells.mapping, "_families", lambda items: families)
    monkeypatch.setattr(cells.mapping, "complete", lambda report: reason != "schema")
    monkeypatch.setattr(cells.mapping, "_digest", lambda report: "old" if reason == "older_map" else cells.MAP_SHA)
    if reason != "input":
        monkeypatch.setattr(cells, "_body", lambda *args: None)

    def cohort(cfg, records):
        n = cfg["expected_source_rows"]
        target = ["other"] * n
        if cfg["source_key"] == "biella-listed":
            target[:48] = ["short_digits"]*42 + ["other_fields"]*4 + ["empty_fields", "failed_checks"]
            if reason == "cases":
                target[43] = "short_digits"
            if reason == "physical":
                target[44] = "other"
            if reason == "population":
                target.pop()
        return target

    monkeypatch.setattr(cells, "_cohort", cohort)
    if reason == "pin":
        current[0]["sha256"] = "0"*64
    if reason == "scope":
        current[0]["presences"] = 0
    if reason == "copies":
        inputs.pop("como-listed")
    if reason == "different":
        inputs["biella-listed"] += b" "
    if reason == "keys":
        groups.popitem()
    if reason == "family":
        families["biella-listed"] = "pdf"
    if reason != "ok":
        with pytest.raises(ValueError):
            cells._population(inputs, current, groups, {})
    else:
        counts = cells._population(inputs, current, groups, {})
        assert sum(counts.values(), Counter()).total() == 661


@pytest.mark.parametrize("reason", ["ok", "length", "returncode", "counts", "extra"])
def test_fixed_size_child_has_no_inherited_environment_or_path(cells, monkeypatch, reason):
    source = "biella-listed"
    raw = b"PRIVATE"
    expected = Counter(other=133)

    def child(cmd, **kwargs):
        assert cmd[1:3] == ["-I", "-B"] and cmd[-1] == source and "PRIVATE" not in repr(cmd)
        assert kwargs["env"] == {} and kwargs["input"] == raw and kwargs["close_fds"]
        assert kwargs["stderr"] == cells.subprocess.DEVNULL and kwargs["timeout"] == 55
        return SimpleNamespace(returncode=int(reason == "returncode"),
                               stdout=b"\x00"*(17 if reason == "length" else 18) + (132 if reason == "counts" else 133).to_bytes(2, "big")
                               + (b"!" if reason == "extra" else b""))

    monkeypatch.setattr(cells.subprocess, "run", child)
    if reason == "ok":
        assert cells._isolated(source, raw, expected) == Counter({("other", True): 133})
    else:
        with pytest.raises(ValueError):
            cells._isolated(source, raw, expected)


def test_wrong_copy_rejected_in_real_child(cells, capfd):
    with pytest.raises(ValueError):
        cells._isolated("biella-listed", b"PRIVATE", Counter(other=133))
    assert capfd.readouterr() == ("", "")


@pytest.mark.parametrize("case", ["ok", "exception", "system", "extra", "summary", "short", "fewer", "counts"])
def test_summary_preserves_the_prior_disclosure_boundary(cells, monkeypatch, capsys, caplog, case):
    level = logging.root.manager.disable
    calls = []

    def population(*args):
        return {k: Counter() for k in cells.PINS}

    def isolated(source, body, counts):
        assert body == b"PRIVATE"
        calls.append(source)
        logging.error("PRIVATE")
        print("PRIVATE")
        if case == "exception":
            raise ValueError("PRIVATE")
        if case == "system":
            raise SystemExit("PRIVATE")
        n = cells.PINS[source][0]
        if source == "biella-listed":
            short = 41 if case == "fewer" else 42
            return Counter({("short_digits", case != "short"): short, ("other", True): n - short})
        return Counter({("other" if case != "extra" else "PRIVATE", True): n + int(case == "counts")})

    monkeypatch.setattr(cells, "_population", population)
    monkeypatch.setattr(cells, "_isolated", isolated)
    if case == "summary":
        monkeypatch.setattr(cells, "_summary", lambda *_: {"status": "PRIVATE"})
    result = cells.run({k: b"PRIVATE" for k in cells.PINS}, [], {}, {})
    assert "PRIVATE" not in json.dumps(result) and capsys.readouterr() == ("", "")
    assert not caplog.records and logging.root.manager.disable == level
    if case in {"ok", "short", "fewer"}:
        assert cells.complete(result) and calls == list(cells.PINS)
        assert result["prior_short_class"] == ("literal_underlength" if case == "ok" else "review")
        assert result["all_rows"] == ("review" if case == "short" else "literal")
    else:
        assert not cells.complete(result) and result["status"].startswith("held_")


@pytest.mark.parametrize("key,invalid", [
    ("rows", True), ("members", 766), ("prior_job", 1), ("all_rows", "PRIVATE"),
    ("prior_short_class", "PRIVATE"), ("publication_approved", 0), ("writes", True),
    ("status", "complete"), ("extra", None),
])
def test_unexpected_disclosures_never_pass(cells, key, invalid):
    report = cells._summary(Counter({("short_digits", True): 42, ("other", True): 619}))
    assert cells.complete(report)
    report[key] = invalid
    assert not cells.complete(report)
