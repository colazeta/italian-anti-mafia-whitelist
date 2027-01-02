"""Synthetic, offline. Never require access to private observations."""
from collections import Counter
import json
import pytest


@pytest.fixture
def route(monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    import fiscal_documentary_routes
    return fiscal_documentary_routes


NAME = "ALFA COSTRUZIONI S.R.L."
CODE = "01234567897"


def sample(**changes):
    row = dict(name=NAME, identifiers=[CODE], identifier_field_raw=CODE)
    row.update(changes)
    return dict(state="residual", evidence=row, single=True, corporate_name=True)


def test_two_products_never_infer_a_status(route):
    item = sample()
    overlap = route._comparison({"a": [item["evidence"]]}, {}, {})
    assert route._routes(item, overlap) == ("physical_review", "status_review")
    listed = sample(source_status="listed")
    assert route._routes(listed, overlap) == ("physical_review", "projection_review")
    alternative = sample(identifier_field_raw="CODICE FISCALE: " + CODE)
    assert route._routes(alternative, overlap) == ("physical_review", "index_field_review")
    with pytest.raises(ValueError):
        route._routes(dict(item, state="visible"), overlap)


@pytest.mark.parametrize("changes,outcome", [
    ({"reader_review": True}, "source_hold"),
    ({"fiscal_hold": "formula"}, "source_hold"),
    ({"identifier_field_raw": CODE + " 12345678903"}, "field_review"),
    ({"name": " " + NAME}, "name_review"),
    ({"name": "ALFA S.R.L."}, "privacy_review"),
])
def test_first_unmet_check(route, changes, outcome):
    assert route._routes(sample(**changes), lambda *_: None) == (outcome, outcome)


@pytest.mark.parametrize("other", [
    dict(name="ALFA COSTRUZIONI S.P.A."), dict(name=NAME),
    dict(identifier_field_raw=CODE[1:]), dict(identifiers=[dict(raw_value=CODE)]),
    sample()["evidence"],
])
def test_cross_role_repetitions_veto_without_deduplication(route, other):
    item = sample()
    groups = {"listed": [item["evidence"]], "applicant": [other]}
    assert route._comparison(groups, {}, {})(NAME, CODE) == "national_overlap"
    assert len(groups) == 2 and item["evidence"]["identifiers"] == [CODE]


@pytest.mark.parametrize("alias", [
    {"previous_name": NAME}, {"source_name": NAME}, {"abbreviation": NAME},
    {"source_codes": [{"value": CODE}]},
])
def test_index_aliases_and_documentary_pages_veto(route, alias):
    rows = {"one": [sample()["evidence"]]}
    index = {"two": [dict(identifier="12345678903", **alias)]}
    assert route._comparison(rows, index, {})(NAME, CODE) == "visible_overlap"
    assert route._comparison(rows, {}, {"two": [NAME]})(NAME, CODE) == "visible_overlap"


def test_replay_checks_all_bytes_including_location_and_role(route, monkeypatch):
    source = dict(authority_key="x", source_key="x-listed", register_key="ordinary",
                  population_scope="listed", reference_date="2026-12-01",
                  presences=1, coverage="documentary_only")
    row = dict(source, **sample()["evidence"], record_locator="test")
    groups = {route.fiscal.key(row): [row]}
    cohort = route.recovery.recover(source, [row], [], [], 1)
    raw = route.companies.encode(dict(
        schema_version=1, method="documentary_occurrences_v2", national=route.consultation.NATIONAL,
        index=route.consultation.INDEX, consultation=route.V2_CONSULTATION,
        cohorts=[cohort], publication_approved=False))
    monkeypatch.setattr(route, "_read", lambda store, digest: raw)
    monkeypatch.setattr(route.recovery, "TARGETS", {"x": 1})
    args = (None, [source], groups, {}, {}, {"x-listed": 1})
    assert route._bind(*args) == cohort["rows"]
    with monkeypatch.context() as change:
        change.setattr(route, "V2_CONSULTATION", "f" * 64)
        with pytest.raises(ValueError):
            route._bind(*args)
    row["record_locator"] = "different"
    with pytest.raises(ValueError):
        route._bind(*args)
    row["record_locator"] = "test"
    row["population_scope"] = "applicant"
    with pytest.raises(ValueError):
        route._bind(*args)


def test_complementary_suppression_and_no_data_in_logs(route, monkeypatch):
    assert route._safe(Counter(first=1, second=12, third=20)) == dict(third=20, pooled_review=13)
    rows = ([sample()] * 12 + [sample(source_status="listed")] +
            [dict(sample(), single=False)] * 14 + [dict(sample(), corporate_name=False)] * 12 +
            [dict(sample(), single=False, corporate_name=False)] * 10)
    monkeypatch.setattr(route.recovery, "TARGETS", {"x": len(rows)})
    report = route._report(rows, lambda *_: None)
    assert report["both_flags"] == 13
    assert report["documentary"]["physical_review"] == report["corporate"]["index_review"] == 13
    assert "projection_review" not in report["corporate"]
    assert sum(report["documentary"].values()) == sum(report["corporate"].values()) == len(rows)
    assert not report["publication_approved"] and not report["new_cards"]
    assert all(v not in json.dumps(report) for v in (CODE, NAME, "identifier", "ordinal"))
    rows[-1] = sample()
    assert "both_flags" not in route._report(rows, lambda *_: None)


def test_national_groups_validate_each_series_and_disallow_overlap(route, monkeypatch):
    from collections import defaultdict

    current = [dict(authority_key="test", register_key="test", source_key=str(i),
                    population_scope="listed", reference_date="2026-01-01",
                    presences=1 if i else 85088 - 187) for i in range(188)]
    series = {route.fiscal.key(row): row for row in current}

    def baseline(path):
        groups = defaultdict(list)
        for row in current[:-1]:
            groups[route.fiscal.key(row)] = [row] * row["presences"]
        return series, groups

    monkeypatch.setattr(route.selection, "selected", baseline)
    assert len(route._groups(None, current, current[-1:])) == 188
    for additions in ([], current[-2:], [current[-1]] * 2,
                      [dict(current[-1], population_scope="applicant")]):
        with pytest.raises(ValueError):
            route._groups(None, current, additions)


def test_comparison_preserves_literal_zeroes_and_ignores_outside_names(route):
    item = sample()
    raw = json.dumps(item)
    groups = {"target": [item["evidence"]], "control": [{"name": "BETA SRL"}]}
    assert route._comparison(groups, {}, {})(NAME, CODE) is None
    assert json.dumps(item) == raw
    with pytest.raises(ValueError):
        route._comparison(groups, {}, {})(NAME, "99999999999")
