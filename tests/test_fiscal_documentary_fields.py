"""Offline checks with synthetic values only."""
from types import SimpleNamespace
import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    import fiscal_documentary_fields
    return fiscal_documentary_fields


def test_field_causes(check):
    number = "01234567897"
    assert check._field({}) == "no_field"
    assert check._field(dict(identifier_field_raw="illeggibile")) == "unresolved"
    assert check._field(dict(identifier_field_raw=number)) == "recoverable"
    assert check._field(dict(identifier_field_raw=number, identifiers=["01234567898"])) == "conflicts"
    assert check._field(dict(identifier_field_raw="01234567898")) == "failed_rows"


def test_name_filters_keep_literals(check):
    values = ["", " ALFA", "ALFA S.N.C.", "ALFA COSTRUZIONI S.R.L.", "ALFA"]
    assert [check._name(dict(name=n)) for n in values] == [
        "empty", "spacing", "partnership", "literal_form", "no_recognised_form"]


def test_exact_role_and_unique_position(check):
    hit = SimpleNamespace(role="listed", pair=("ALFA", "01"), positions=[(1, 1)],
                          same_text=True, columns=[(1, 2, "CF")], fiscal_heading=True, event_date=True)
    assert check._trace([hit], "listed", "ALFA", "01") == "fields_checked"
    for role, name, code in (("applicant", "ALFA", "01"), ("listed", "ALFA", "1"), ("listed", "alfa", "01")):
        assert check._trace([hit], role, name, code) == "position_review"
    hit.event_date = False
    assert check._trace([hit], "listed", "ALFA", "01") == "semantic_review"
    hit.positions *= 2
    assert check._trace([hit], "listed", "ALFA", "01") == "position_review"


def test_pdf_locator_cannot_supply_a_date(check):
    targets = {"a": dict(authority_key="venezia")}
    wanted = [("a", dict(name="ALFA", physical_locator="page-2!group-1"), "01234567897")]
    assert check._physical(None, targets, wanted) == {"pdf_date_role_review": 1}
    with pytest.raises(ValueError):
        check._physical(None, targets, wanted * 2)


def test_drift_blocks_reads_and_small_groups_are_pooled(check, monkeypatch):
    targets = [dict(source_key=i) for i in range(9)]
    groups = {i: [] for i in range(9)}
    with pytest.raises(ValueError):
        check.run(None, targets, groups, None)
    monkeypatch.setattr(check, "BASE", dict(name_review=15, physical_review=10, field_review=10))
    monkeypatch.setattr(check.first, "_routes", lambda item, _: (item["reason"],))
    monkeypatch.setattr(check, "_physical", lambda *args: {"semantic_review": 10})
    for reason, row, count in (("name_review", {}, 1), ("name_review", dict(name="ALFA"), 14),
                               ("field_review", {}, 10),
                               ("physical_review", dict(identifiers=["01234567897"]), 10)):
        groups[0].extend([dict(reason=reason, evidence=row)] * count)
    assert check.run(None, targets, groups, None) == dict(
        name_review={"pooled_review": 15}, field_review={"no_field": 10},
        physical_review={"semantic_review": 10})
