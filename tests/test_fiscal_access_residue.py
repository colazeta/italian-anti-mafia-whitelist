"""Public selection metadata, synthetic cells and no document, database or network access."""
from collections import Counter, defaultdict
from copy import deepcopy
import json
import logging
from pathlib import Path
import sys

import pytest

from white_list_archive.publishing import companies, presences
from white_list_archive.semantic.fiscal_audit import key, receipt

sys.path.insert(0, str(Path("scripts").resolve()))
import fiscal_access_residue as audit


def number(i):
    stem = f"0123{i:06d}"
    return next(stem+c for c in "0123456789" if companies.valid_number(stem+c))


def wrong(i):
    code = number(i)
    return code[:-1] + str((int(code[-1])+1) % 10)


def cell(s, j, i):
    """Match the historic aggregate, never a private distribution by area or person."""
    area = s["authority_key"]
    n, passed = receipt(s)
    r = dict(s, name=f"Fixture{i} Srl", identifier_field_raw=number(i))
    if n:
        if j >= passed:
            r["identifier_field_raw"] = ""
        if area == "siena" and j < 10:
            r["name"] = f"Fixture{i} Di Altro Srl"
        r["identifiers"] = [r["identifier_field_raw"]] if r["identifier_field_raw"] else []
    elif area == "vicenza":
        r["identifier_field_raw"] = ""
    elif area == "verona" and j < 212:
        r["identifier_field_raw"] = "IT"+number(i)
    elif area == "terni":
        if j < 5:
            return dict(s, fiscal_hold="formula")
        if j < 11:
            return dict(s, name=r["name"], fiscal_hold="conflict")
        if j < 45:
            r["identifier_field_raw"] = ""
        elif j < 54:
            r["identifier_field_raw"] = "unreadable"
        elif j < 65:
            r["identifier_field_raw"] = wrong(i)
        elif j < 154:
            r["identifier_field_raw"] += " | " + (wrong(i+5000) if j < 68 else number(i+5000))
    elif area == "rovigo" and s["population_scope"] == "applicant" and j < 10:
        return dict(s, name=r["name"], fiscal_hold="documentary")
    return r


@pytest.fixture(scope="module")
def published():
    raw = presences.exports(Path("data/publication"))["presenze.json"]
    assert companies.digest(raw) == audit.mixed.FILES["presenze.json"][1]
    return json.loads(raw)["series"]


@pytest.fixture
def population(published, monkeypatch):
    series = {key(s): s for s in deepcopy(published)}
    groups, supplied, cells = {}, [], {}
    for k, s in series.items():
        n = s["presences"]
        active = (s.get("coverage") == "documentary_only" and k[2] not in audit.mixed.depth.PDF_SERIES
                  and k[2] not in audit.mixed.depth.SALERNO_ROWS)
        withheld = n - audit.mixed.CARDS.get(k[2], 0) if active else 0
        status = "documented_request" if k[3] == "applicant" else "documented_listing"
        if k[2] in audit.mixed.CARDS and k[3] == "listed":
            status = "withheld"
        cells[k[2]] = dict(date=k[4], cells={status: withheld} if withheld else {})
        if active and k[2] not in audit.mixed.CARDS:
            for j in range(n):
                supplied.append(cell(s, j, len(supplied)))
        else:
            groups[k] = [dict(s, name="Outside")] * n
    minimal = dict(series=cells, minimal=5360, corporate=79728)

    def selected(path):
        assert str(path) == "local/registry.json"
        return series, defaultdict(list, {k: list(v) for k, v in groups.items()})

    def load(path):
        assert path == Path("local/minime.json")
        return minimal

    monkeypatch.setattr(audit.national.prior, "selected", selected)
    monkeypatch.setattr(audit.mixed, "_load", load)
    return list(series.values()), groups, supplied, minimal


def evaluate(population):
    current, _, supplied, _ = population
    return audit.review("local/registry.json", current, supplied)


def test_the_three_groups_are_disjoint_and_the_receipts_are_included_once(population, capsys):
    current, _, supplied, _ = population
    before = deepcopy(supplied)
    groups = audit.national._groups("local/registry.json", current, supplied)
    targets = audit._scope("local/registry.json", current, groups)
    assert len({s["authority_key"] for s in targets.values()}) == 14
    assert Counter(s["population_scope"] for s in targets.values()) == {"listed": 9, "applicant": 9}
    assert not targets.keys() & (audit.mixed.CARDS.keys() | audit.national.TARGETS.keys())
    assert "savona-applicants" not in targets and audit.mixed.CARDS["savona-applicants"] == 0
    assert {s["population_scope"] for s in targets.values()
            if s["authority_key"] in {"vicenza", "la-spezia"}} == {"applicant"}
    assert sum(receipt(s)[0] for s in targets.values()) == 266
    assert len(supplied) == 3763 and 3763+1597 == 5360
    result = evaluate(population)
    assert result["status"] == "compared" and result["detailed"] == 85088 and result["national_series"] == 188
    assert result["series"] == 18 and result["authorities"] == 14
    assert result["rows"] == 2401 and (result["listed"], result["applicant"]) == (1183, 1218)
    assert result["receipt_rows"] == 266 and result["publication_approved"] is False
    assert result["recoverable_cards"] is result["decision_only_cards"] is None and result["writes"] == 0
    counts = audit._classify(targets, groups)
    assert counts == dict(reader_hold=21, no_fiscal_column=95, missing_literal=35, multiple=89,
                          failed_number=11, context_review=489, other_literal=9, name_hold=10,
                          dossier_review=255, source_review=1387)
    assert result["outcomes"] == audit._summary(counts)
    assert result["outcomes"]["dossier_review"] == 255 and result["outcomes"]["source_review"] == 1387
    assert supplied == before
    assert evaluate((current, None, supplied[::-1], None)) == result
    assert all(v not in json.dumps(result) for v in ("Fixture", number(0), "siena", "2026-12", "fiscal_hold"))
    assert capsys.readouterr() == ("", "")


def test_pre_and_post_verona_projection_are_equivalent_and_preserve_the_literal(population):
    _, _, supplied, _ = population
    original = evaluate(population)
    assert original["status"] == "compared"
    for r in supplied:
        if r["authority_key"] == "verona" and r["identifier_field_raw"].startswith("IT"):
            r["identifiers"] = [r["identifier_field_raw"][2:]]
    before = deepcopy(supplied)
    assert evaluate(population) == original
    assert supplied == before


@pytest.mark.parametrize("case", ["missing", "base", "date", "status", "swap", "counts", "extra", "sha256", "cards"])
def test_unbalanced_selection_or_changed_published_access_is_held(population, case):
    current, groups, supplied, minimal = population
    source = "isernia-observed-20261226"
    cells = minimal["series"][source]
    if case == "missing":
        supplied.pop()
    elif case == "base":
        del groups[next(iter(groups))]
    elif case == "date":
        cells["date"] = "2026-12-27"
    elif case == "status":
        cells["cells"] = {"documented_request": 42}
    elif case == "swap":
        cells["cells"] = {"documented_listing": 41}
        minimal["series"]["savona-listed"]["cells"]["withheld"] += 1
    elif case == "counts":
        minimal["minimal"] -= 1
    elif case == "extra":
        groups[key(supplied[0])] = []
    elif case == "sha256":
        current[0]["sha256"] = "0"*64
    elif case == "cards":
        minimal["series"]["savona-listed"]["cells"]["withheld"] += 1
        minimal["series"]["savona-applicants"]["cells"]["documented_request"] -= 1
    result = evaluate(population)
    assert result["status"] == "held_selection" and "outcomes" not in result


@pytest.mark.parametrize("case", ["receipt", "count", "raw", "missing_name", "drift", "typed", "formula", "foreign",
                                  "hold", "extra", "partial", "verona", "column", "approved", "digest"])
def test_projection_and_fiscal_anchor_are_mandatory(population, case):
    _, _, supplied, _ = population
    receipt_row = next(r for r in supplied if r["authority_key"] == "siena")
    ordinary = next(r for r in supplied if r["authority_key"] == "vibo-valentia")
    prefixed = next(r for r in supplied if r["authority_key"] == "verona")
    if case == "receipt":
        receipt_row["identifiers"] = []
    elif case == "count":
        receipt_row.update(identifiers=[], identifier_field_raw="")
    elif case == "raw":
        ordinary["identifier_field_raw"] = 1234567890
    elif case == "missing_name":
        ordinary["name"] = " "
    elif case == "drift":
        ordinary["identifier_field_raw"] = wrong(1)
    elif case == "typed":
        ordinary["verified_fiscal_columns"] = [["vat", ordinary["identifier_field_raw"]]]
    elif case == "formula":
        next(r for r in supplied if r.get("fiscal_hold") == "formula")["name"] = "Extra"
    elif case == "foreign":
        del ordinary["identifier_field_raw"]
        ordinary["fiscal_hold"] = "conflict"
    elif case == "hold":
        next(r for r in supplied if r.get("fiscal_hold") == "documentary")["identifier_field_raw"] = number(100)
    elif case == "extra":
        ordinary["identifiers"] = [ordinary["identifier_field_raw"]]
    elif case == "partial":
        prefixed["identifiers"] = [prefixed["identifier_field_raw"][2:]]
    elif case == "verona":
        prefixed["identifiers"] = [number(7000)]
    elif case == "column":
        next(r for r in supplied if r["authority_key"] == "vicenza" and r["population_scope"] == "applicant")[
            "identifier_field_raw"] = number(20)
    elif case == "approved":
        ordinary["publication_approved"] = True
    elif case == "digest":
        ordinary["sha256"] = "0"*64
    result = evaluate(population)
    assert result["status"] == "held_fields" and "outcomes" not in result and result["writes"] == 0


@pytest.mark.parametrize("raw, name, reason", [
    ("  ", "Fixture Srl", "missing_literal"),
    (number(1)+" "+number(1), "Fixture Srl", "multiple"),
    (number(1)+" / AAAAAA00A00A000A", "Fixture Srl", "multiple"),
    ("AAAAAA00A00A000A", "Fixture Srl", "other_literal"),
    (" "+number(1), "Fixture Srl", "other_literal"),
    ("P.IVA "+number(1), "Fixture Srl", "other_literal"),
    (number(1)[1:], "Fixture Srl", "other_literal"),
    (wrong(45), "Fixture Srl", "failed_number"),
    (number(11), "IN CORSO DI ISCRIZIONE", "name_review"),
    (number(11), "Rinnovo Srl", "name_review"),
    (number(11), "Denominazione Srl", "name_review"),
    (number(11), "Fixture Srl In istruttoria", "name_review"),
    (number(11), "Fixture Srl LEGALE RAPPRESENTANTE Persona", "name_review"),
    (number(11), "Fixture Srl SOSPESA", "name_review"),
    (number(11), "PEC Fixture Srl", "name_review"),
])
def test_the_whole_literal_is_required_without_any_reconstruction(raw, name, reason):
    assert audit._screen(dict(name=name, authority_key="terni", identifier_field_raw=raw)) == reason


def test_the_same_comparison_preserves_status_priority_in_the_mixed_population(monkeypatch):
    seen = []
    compare = audit.national._pair_outcomes

    def trace(groups, candidates):
        seen.extend(source for source, _, _ in candidates)
        yield from compare(groups, candidates)

    monkeypatch.setattr(audit.national, "_pair_outcomes", trace)
    rows = [dict(name=f"Fixture{i} Srl", authority_key="venezia", source_status="other_or_unknown",
                 identifiers=[number(i)], identifier_field_raw=number(i)) for i in range(4)]
    rows[-1]["source_status"] = "listed"
    outside = [dict(name="Fixture-0 S.R.L."), dict(rows[1])]
    result = audit.mixed._classify(rows, {"main": rows, "others": outside})
    assert seen == [r["source_status"] for r in rows]
    assert result == {"ambiguous": 1, "repeated": 1, "source_hold": 1, "single_pair": 1}


def test_the_same_or_conflicting_literal_can_never_be_a_distinct_review_case():
    item = dict(authority_key="terni", register_key="register", source_key="source",
                population_scope="listed", reference_date="2026-12-21", presences=9)
    rows = [dict(item, name=f"Fixture{i} Srl", identifier_field_raw=number(i)) for i in range(9)]
    rows[2] = dict(rows[1])
    rows[6]["name"] = "Example"
    rows[7]["name"] = "Fixture Di Altro Srl"
    others = [dict(rows[0]), dict(name="Fixture-3 S.R.L."), dict(identifiers=[{"raw_value": number(4)}]),
              dict(identifier_field_raw=number(5)[1:])]
    result = audit._classify({"source": item}, {key(item): rows, "other": others})
    assert result == dict(repeated=3, ambiguous=3, form_review=1, name_hold=1, source_review=1)


def test_no_small_cell_or_complement_even_against_published_fiscal_subtotals():
    totals = Counter(dossier_review=264, source_review=1200, reader_hold=21, no_fiscal_column=95,
                     missing_literal=36, failed_number=11, context_review=490, multiple=92, repeated=5,
                     ambiguous=187)
    public = audit._summary(totals)
    assert public["reader_hold"] == 21 and public["no_fiscal_column"] == 95
    for reason in ("dossier_review", "missing_literal", "failed_number", "context_review", "multiple", "repeated"):
        assert public[reason] is None
    masked = [k for k, v in public.items() if v is None]
    assert len(masked) > 6 and sum(totals[k] for k in masked) >= 10
    for small in (1, 9):
        counts = Counter(ambiguous=small, source_review=110, form_review=10)
        values = audit._summary(counts)
        assert values["ambiguous"] is None and sum(v is None for v in values.values()) >= 2


def test_a_failure_never_exports_an_exception_or_private_value(population, monkeypatch, capsys, caplog):
    def fail(*args):
        logging.critical("private material")
        print("private material", file=sys.stderr)
        print("private material")
        raise SystemExit("private material")

    previous = logging.root.manager.disable
    monkeypatch.setattr(audit, "_classify", fail)
    result = evaluate(population)
    assert result["status"] == "held_comparison" and "rows" not in result
    assert "private material" not in caplog.text + json.dumps(result)
    assert logging.root.manager.disable == previous and capsys.readouterr() == ("", "")
