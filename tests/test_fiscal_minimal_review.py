"""Private triage exercised with synthetic cells on the selected public series metadata."""
from collections import Counter, defaultdict
from copy import deepcopy
import json
import logging
from pathlib import Path
import sys

import pytest

from white_list_archive.publishing import companies, presences
from white_list_archive.semantic import fiscal_audit as fiscal

sys.path.insert(0, str(Path("scripts").resolve()))
import fiscal_minimal_review as review


def number(i):
    stem = f"0123{i:06d}"
    return next(stem + digit for digit in "0123456789" if companies.valid_number(stem + digit))


@pytest.fixture
def population(monkeypatch):
    raw = presences.exports(Path("data/publication"))["presenze.json"]
    assert companies.digest(raw) == "3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09"
    current = json.loads(raw)["series"]
    series = {fiscal.key(s): s for s in current}
    groups, supplement = {}, []
    for k, s in series.items():
        if k[2] in review.TARGETS:
            for _ in range(s["presences"]):
                i = len(supplement)
                supplement.append(dict(s, name=f"Fixture {i} Srl", identifier_field_raw=number(i)))
        else:
            groups[k] = [dict(s, name="Outside")] * s["presences"]

    def selected(path):
        assert path == "synthetic"
        return series, defaultdict(list, {k: list(v) for k, v in groups.items()})

    monkeypatch.setattr(review.prior, "selected", selected)
    return current, groups, supplement


def test_all_eleven_series_without_any_mutation_or_inferred_fiscal_confirmation(population, capsys):
    current, _, supplement = population
    before = deepcopy(supplement)
    assert len(supplement) == 1362 and len({r["authority_key"] for r in supplement}) == 7
    assert Counter(r["population_scope"] for r in supplement) == {"listed": 1040, "applicant": 322}
    a = review.review("synthetic", current, supplement)
    assert a["status"] == "compared" and a["series"] == 188 and a["detailed"] == 85088
    assert a["rows"] == a["outcomes"]["single_pair"] == 1362
    assert a["single_pair_by_series"] == review.TARGETS
    assert a["single_pair_by_series"]["la-spezia-listed-observed-20261226"] == 65
    assert a["publication_approved"] is False and a["recoverable_cards"] is None
    assert a == review.review("synthetic", current, list(reversed(supplement)))
    assert supplement == before
    metrics = fiscal.measure(supplement)
    assert metrics["raw_only"] == metrics["valid_rows"] == 1362 and metrics["confirmed_single"] == 0
    assert "Fixture" not in json.dumps(a) and number(0) not in json.dumps(a)
    assert capsys.readouterr() == ("", "")


def test_all_exclusions_are_disjoint_and_the_other_role_can_only_veto(population):
    current, groups, supplement = population
    other = next(v for k, v in groups.items() if k[2] == "la-spezia-observed-20261226")
    outside = next(v for v in groups.values() if len(v) > 40)
    for i in range(10):
        supplement[i]["identifier_field_raw"] += " | " + number(i)
        supplement[10 + i]["name"] = "Example Srl LEGALE RAPPRESENTANTE Persona"
        other[i] = dict(other[i], name=supplement[20 + i]["name"])
        outside[i] = dict(outside[i], **{f: supplement[30 + i][f] for f in ("name", "identifier_field_raw")})
    result = review.review("synthetic", current, supplement)
    assert result["outcomes"] == dict(single_pair=1322, field_review=10, name_review=10,
                                       ambiguous=10, repeated=10)
    assert sum(result["single_pair_by_series"].values()) == 1322
    assert result["single_pair_by_series"][supplement[0]["source_key"]] == 25


@pytest.mark.parametrize("value", ["", "01234567898", "01234567890.", " 01234567890", "CF 01234567890",
                                   "01234567890 / 01234567890", "AAAAAA00A00A000A", None])
def test_never_take_a_partial_invalid_or_nonliteral_number(monkeypatch, value):
    monkeypatch.setattr(review, "TARGETS", {"x": 1})
    rows = {("a", "register", "x"): [dict(name="Example", identifier_field_raw=value)]}
    assert review._classify(rows)["x"] == {"field_review": 1}


def test_only_literal_repeats_are_distinguished_from_conflicts(monkeypatch):
    monkeypatch.setattr(review, "TARGETS", {"x": 12})
    rows = [dict(name=f"Fixture {i} Srl", identifier_field_raw=number(i)) for i in range(12)]
    rows[10] = dict(rows[9])
    outside = [
        dict(name="Fixture-0 S.R.L."),  # punctuation cannot create an exact match
        dict(name="Other", identifiers=[{"raw_value": number(1)}]),
        dict(name="Other", identifier_field_raw=number(2).lstrip("0")),
        dict(name="Other", identifier_field_raw=number(3)[:6] + " " + number(3)[6:]),
        dict(name="Other", identifier_field_raw=number(4)),
        dict(rows[5], identifiers=[number(5), number(6)]),
        dict(rows[7]),
        dict(rows[8], identifier_field_raw=number(8) + " | " + number(9)),
    ]
    result = review._classify({("a", "register", "x"): rows, ("b", "register", "y"): outside})
    # The repeated pair on the conflicting number is counted as ambiguous twice.
    assert result["x"] == {"ambiguous": 10, "repeated": 1, "single_pair": 1}


@pytest.mark.parametrize("case", ["missing_detail", "overlap", "foreign", "withdrawn", "new_scope",
                                  "different_digest", "unexpected_fields", "duplicated", "partial"])
def test_any_unbalanced_comparison_blocks_the_claim(population, case):
    current, groups, supplement = population
    if case == "missing_detail":
        del groups[next(k for k in groups if k[2] == "la-spezia-observed-20261226")]
    if case == "overlap":
        groups[fiscal.key(supplement[0])] = [supplement[0]]
    if case == "foreign":
        supplement[0]["source_key"] = "unknown"
    if case == "withdrawn":
        del supplement[:65]
    if case == "new_scope":
        current[0]["presences"] += 1
    if case == "different_digest":
        supplement[0]["sha256"] = "0" * 64
    if case == "unexpected_fields":
        supplement[0]["identifiers"] = [number(0)]
    if case == "duplicated":
        supplement.append(supplement[0])
    if case == "partial":
        supplement.pop()
    result = review.review("synthetic", current, supplement)
    assert result == dict(status="held_selection", recoverable_cards=None, publication_approved=False)


def test_private_failure_does_not_log_values(population, monkeypatch, capsys, caplog):
    def fail(groups):
        print("Private")
        print("Private", file=sys.stderr)
        logging.error("Private")
        raise ValueError("Private")

    monkeypatch.setattr(review, "_classify", fail)
    current, _, supplement = population
    before = logging.root.manager.disable
    result = review.review("synthetic", current, supplement)
    assert result == dict(status="held_comparison", recoverable_cards=None, publication_approved=False)
    assert "Private" not in caplog.text and capsys.readouterr() == ("", "")
    assert logging.root.manager.disable == before


def test_suppression_prevents_recovery_of_small_cells_by_subtraction(monkeypatch):
    monkeypatch.setattr(review, "TARGETS", {"a": 65, "b": 65, "c": 65})
    groups = {"a": Counter(single_pair=64, name_review=1), "b": Counter(single_pair=50, ambiguous=15),
              "c": Counter(single_pair=50, ambiguous=15)}
    result = review._summary(groups)
    assert result["single_pair_by_series"] == {"a": None, "b": None, "c": None}
    assert result["outcomes"]["single_pair"] == 164
    assert result["outcomes"]["name_review"] is result["outcomes"]["ambiguous"] is None
    groups["b"] = Counter(single_pair=5, field_review=60)
    result = review._summary(groups)
    assert result["single_pair_by_series"] == {"a": None, "b": None, "c": 50}
    groups["a"] = Counter(single_pair=1, name_review=64)
    groups["b"] = groups["c"] = Counter(field_review=65)
    result = review._summary(groups)
    assert result["outcomes"]["single_pair"] is None
    assert all(v is None for v in result["single_pair_by_series"].values())


def test_non_text_cell_holds_the_comparison_without_conversion(population):
    current, _, supplement = population
    supplement[0]["identifier_field_raw"] = 1234567890
    assert review.review("synthetic", current, supplement)["status"] == "held_comparison"


@pytest.mark.parametrize("drift,blocked", [
    ("none", []), ("no_marker", []), ("minimal_only", []), ("previous", ["selected-names"]),
    ("occurrences", ["selected-names"]), ("new", ["residual-names"]), ("incomplete", ["minimal-review"]),
    ("moved", ["minimal-review"]), ("promoted", ["minimal-review"]),
    ("multiple", ["selected-names", "residual-names", "minimal-review"]),
])
def test_private_measurements_are_separate_and_require_full_delivery(drift, blocked, monkeypatch, capsys):
    import fiscal_name_evidence as first
    import fiscal_residual_names as second
    from white_list_archive.semantic.brescia_replay import _selected_diagnostics

    source = dict(approvals=0, publications=0,
                  macerata=dict(cards=8, occurrences=13, outcomes={"missing_boundary": 8}),
                  cagliari=dict(cards=1, occurrences=1, outcomes={"field_hold": 1}))
    newer = dict(expected=11, reviewed=11, unverified=0, outcomes={"literal_review": 11},
                 approvals=0, publications=0)
    minimal = dict(status="compared", detailed=85088, series=188, rows=1362,
                   publication_approved=False, recoverable_cards=None)
    if drift in {"previous", "multiple"}:
        source["macerata"] = dict(unverified=True)
    if drift == "occurrences":
        source["macerata"]["occurrences"] -= 1
    if drift in {"new", "multiple"}:
        newer.update(unverified=1, reviewed=10)
    if drift in {"incomplete", "multiple"}:
        minimal = dict(status="held_selection")
    if drift == "moved":
        minimal.update(series=189)
    if drift == "promoted":
        minimal.update(recoverable_cards=10)
    monkeypatch.setattr(first, "run", lambda *args: source)
    monkeypatch.setattr(second, "run", lambda *args: newer)
    monkeypatch.setattr(review, "review", lambda *args: minimal)
    message = {"no_marker": "", "minimal_only": "[minimal-review]"}.get(drift, "[name-residue] [minimal-review]")
    assert _selected_diagnostics(message, None, None, [], [], []) == blocked
    out = capsys.readouterr().out
    assert ("Selected name evidence" in out) == ("[name-residue]" in message)
    assert ("Residual name evidence" in out) == ("[name-residue]" in message)
    assert ("Minimal review" in out) == ("[minimal-review]" in message)
