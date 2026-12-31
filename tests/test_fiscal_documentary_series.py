"""Synthetic workbook cells, no personal data or source samples."""
from collections import defaultdict
from copy import deepcopy
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

from test_fiscal_minimal_review import number
from test_fiscal_access_candidates import target, coordinates

with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
    import fiscal_documentary_series as series

audit = series.proof.candidates


@pytest.fixture
def population(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    targets = target()
    sources = {k: targets[k] for k in series.columns.SERIES}
    applicant = next(s for s in audit.depth.groups("vicenza") if s["population_scope"] == "applicant")
    current = [*sources.values(), applicant]
    rows, observed, positions = [], [], defaultdict(list)
    docs = {area: [{}]*24 for area in series.AREAS}
    for key, source in sources.items():
        area, role = source["authority_key"], source["population_scope"]
        label = {"la-spezia": "P. IVA", "varese": "C.F."}.get(area, "CF / P. IVA")
        for _ in range(source["presences"]):
            i = len(rows)+20
            name, code = f"Impresa Prova {i} Srl", number(i)
            rows.append(dict(source, name=name, identifier_field_raw=code))
            trace = audit.sources._Trace(role, (name, code), (coordinates(area, role, i),),
                                         True, True, columns=((1, 3, label),))
            positions[key].append(series.columns._cell(area, trace, [{}]*24, set()))
            if area in series.AREAS:
                observed.append(audit._Observation(key, trace, audit.sources._fields(trace), area != "latina"))
    rows.extend(dict(applicant, name="Test", identifier_field_raw="") for _ in range(95))
    selection = series.companies.digest(series.companies.encode(current))
    payload = dict(schema_version=1, method="selected_documentary_columns_v1", national_selection=selection,
                   observations=sources, positions=positions, documents=docs,
                   binding_approved=False, publication_approved=False)
    raw = series.companies.encode(payload)
    monkeypatch.setattr(audit.prior, "SELECTION", selection)
    monkeypatch.setattr(series, "COLUMNS", series.companies.digest(raw))
    monkeypatch.setattr(series, "_read", lambda *_: raw)
    monkeypatch.setattr(series.columns, "_documents", lambda store, area, selected: docs[area])
    return current, rows, observed, targets


def test_measure_once_without_mutating_the_frozen_comparison(population):
    current, rows, _, _ = population
    before = deepcopy(rows)
    result = series.national(None, current, rows)
    assert rows == before
    metrics = series.fiscal_audit.measure(result)
    assert [metrics[k] for k in ("structured", "valid_rows", "cf_valid", "vat_valid", "no_field")] == [
        1197, 1197, 199, 65, 95]
    rows[0]["identifier_field_raw"] = rows[1]["identifier_field_raw"]
    with pytest.raises(ValueError):
        series.national(None, current, rows)


def test_separate_roles_protected_groups_and_receipt(population, monkeypatch):
    current, _, observed, targets = population
    raw = series.companies.encode(dict(schema_version=1, observations=[
        dict(series.proof._origin(current[-1]), name=f"Costruzioni Test {i} Srl") for i in range(81)]))
    monkeypatch.setattr(series, "CURRENT", series.companies.digest(raw))
    profiles = audit._screen(targets, observed, set())
    # One masked source cannot contribute. Never mix up two distinct roles.
    hidden = "sondrio-observed-20261226"
    subset = [(v, p) for v, p in zip(observed, profiles) if v.source in {hidden, "mantova-listed-observed-20261226"}]
    obs, checks = zip(*subset)
    body, result = series.project(None, raw, current, targets, obs, checks, set(), set())
    assert result["count"] == 81 + len(obs)
    assert all(r.keys() == {"name", "authority", "role", "observed_on", "source_url"}
               for r in json.loads(body)["observations"])
    with pytest.raises(ValueError):
        series.project(None, raw, current, targets, obs, checks, set(), {hidden})
    monkeypatch.setattr(series.columns, "_documents", lambda *_: [])
    with pytest.raises(ValueError):
        series.project(None, raw, current, targets, obs, checks, set(), set())


def test_complete_cells_keep_untyped_numbers_separate_from_holds_and_composites():
    current, rows = [], []
    for area, invalid in (("rovigo", 1), ("vibo-valentia", 3), ("novara", 6), ("ragusa", 0)):
        for source in audit.depth.groups(area):
            current.append(source)
            for i in range(source["presences"]):
                if area == "rovigo" and source["population_scope"] == "applicant" and i < 5:
                    rows.append(dict(source, name="Test", fiscal_hold="documentary"))
                    continue
                value = number(len(rows)+1)
                if invalid:
                    value = "00000000000"
                    invalid -= 1
                elif area == "ragusa" and not i:
                    value += " | " + number(2026)
                rows.append(dict(source, name="Test", identifier_field_raw=value))
    before = deepcopy(rows)
    result = series._single_cells(current, rows)
    assert rows == before
    metrics = series.fiscal_audit.measure(result)
    assert [metrics[k] for k in ("structured", "recoverable", "cf_valid", "vat_valid", "held_documentary")] == [
        1149, 2, 0, 0, 5]
    with pytest.raises(ValueError):
        series._single_cells(current, rows[:-1])


def test_vibo_literal_requires_exact_two_reader_case_before_folding():
    code = "RSSMRA85T10A562S"
    raw = code.casefold()
    assert series._vibo_literal(raw, {raw: [(code, code)]}) == code
    assert series._vibo_literal(raw, {raw: [(raw, raw)]}) == raw
    for pairs in ([], [(code, raw)], [(code, code)] * 2, [(code+"9", code+"9")]):
        assert series._vibo_literal(raw, {raw: pairs}) is None
    invalid = code[:-1]+"Z"
    assert series._vibo_literal(invalid.casefold(), {invalid.casefold(): [(invalid, invalid)]}) is None


def test_ragusa_keeps_both_literals_in_order_or_holds_the_complete_batch():
    cf = "RSSMRA85T10A562S"
    base = dict(authority_key="ragusa", source_key="ragusa-observed-20261221", population_scope="applicant")
    rows = [dict(base, identifier_field_raw=number(i), identifiers=[number(i)]) for i in range(1, 243)]
    for i in range(243, 252):
        pair = [cf, number(i)] if i % 2 else [number(i), cf]
        rows.append(dict(base, identifier_field_raw=" / ".join(pair)))
    original = deepcopy(rows)
    result = series._ragusa_pairs(rows)
    assert rows == original
    assert all(r["identifiers"] == r["identifier_field_raw"].split(" / ") for r in result[-9:])
    for extra in (" 8", " | " + cf):
        damaged = [*rows[:-1], dict(rows[-1], identifier_field_raw=rows[-1]["identifier_field_raw"]+extra)]
        assert series._ragusa_pairs(damaged) == damaged
