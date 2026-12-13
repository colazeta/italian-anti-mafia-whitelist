"""Private source review with synthetic observations and zero external I/O."""
from collections import Counter
from copy import deepcopy
import json

import pytest

from test_public_history import fixture_registry, reconcile
from white_list_archive.acquisition.reuse_profile import COUNTERS, profile_reuse, validate_profile
from white_list_archive.publishing.publication_handoff import records_digest


def _case(rows):
    registry = reconcile(rows)
    changes = {}
    for report in registry["meta"]["sources"]:
        key = report["source_key"]
        group = [r for r in rows if r["source_key"] == key]
        for field in ("authority_key", "register_key", "population_scope"):
            report[field] = group[0][field]
        # The dispatch label need not match the physical parser name.
        report["parser"] = "synthetic_dispatch"
        changes[key] = dict(count=len(group), statuses=dict(Counter(r["source_status"] for r in group)),
                            records_sha256=records_digest(group),
                            **{k: report[k] for k in ("parser", "sha256", "reference_date")})
    return registry, changes


def test_private_profile_never_exposes_values_or_alters_evidence(capsys):
    rows = fixture_registry(statuses=("listed", "rejected_or_denied", "pending"))["records"]
    rows[0].update(name="Example TESTAB12C34D567E", identifiers=[{"raw_value": "testab12c34d567e"}],
                   identifier_field_raw="TESTAB12C34D567E", secondary_office="Example",
                   source_fields={"notes": ["contact@example.test", "tel. 0000"],
                                  "malformed_date_pairs": ["listing=31/02", "expiry=31/02"]})
    rows[1].update(identifiers=[], identifier_field_raw="123",
                   source_fields={"registered_office_variants": ["Office"],
                                  "outcome": {"dates": [{"raw_value": "TESTAB12C34D567E"}]}})
    rows[2].update(identifiers=["TESTAB12C34D567E", "TESTAB12C34D567E"],
                   identifier_field_raw="TESTAB12C34D567E")
    registry, changes = _case(rows)
    before = deepcopy((registry, changes))
    result = profile_reuse(registry, changes)
    assert (registry, changes) == before
    assert result == dict(schema_version=1, series=1, rows=3, review_required=True,
                          publication_approved=False, counts=dict(
                              name_rows=3, office_rows=2, identifier_rows=3, raw_only_rows=1,
                              identifier_shape_rows=2, other_field_shape_rows=2, contact_clue_rows=1,
                              notes_rows=1, status_review_rows=1, malformed_date_rows=1,
                              additional_review_rows=3, unique_status_dates_rows=3,
                              unique_status_dates_activities_rows=3))
    assert set(result["counts"]) == set(COUNTERS)
    text = json.dumps(result)
    assert all(v not in text for v in ("TESTAB", "Example", "31/02", "fixture", "contact@", "Office"))
    assert capsys.readouterr() == ("", "")


def test_combined_and_split_series_preserve_multiplicity_and_only_count_requested_scopes():
    rows = fixture_registry(statuses=("listed",) * 4)["records"]
    # Within one population two observations have the same date and activities.
    # A third has the same date but differently ordered activities.
    for i, row in enumerate(rows):
        row.update(observed_listing_date="2026-03-03" if i < 3 else "2026-03-04",
                   requested_activities=["B", "A"] if i == 2 else ["A", "B"])
    sibling = dict(rows[3], source_key="second", record_locator="second:1")
    outside = dict(rows[3], source_key="outside", record_locator="outside:1",
                   source_fields={"notes": ["other@example.test"]})
    registry, changes = _case(rows + [sibling, outside])
    del changes["outside"]
    result = profile_reuse(registry, changes)
    assert result["rows"] == 5 and result["series"] == 2
    assert result["counts"]["unique_status_dates_rows"] == 2
    assert result["counts"]["unique_status_dates_activities_rows"] == 3
    assert result["counts"]["additional_review_rows"] == 0
    assert result["review_required"] and not result["publication_approved"]
    registry["records"].reverse()
    assert profile_reuse(registry, changes) == result


@pytest.mark.parametrize("damage", ["empty", "missing", "content", "count", "status", "parser", "population",
                                    "sha", "fields", "nested", "date", "locator"])
def test_profile_fails_closed_without_echoing_input(damage, capsys):
    registry, changes = _case(fixture_registry()["records"])
    row = registry["records"][0]
    report = registry["meta"]["sources"][0]
    change = next(iter(changes.values()))
    private = "private@example.test"
    if damage == "empty":
        changes.clear()
    elif damage == "missing":
        changes[private] = change
    elif damage == "content":
        row["name"] = private
    elif damage == "count":
        change["count"] += 1
    elif damage == "status":
        change["statuses"] = {private: 2}
    elif damage == "parser":
        report["parser"] = private
    elif damage == "population":
        report["population_scope"] = private
    elif damage == "sha":
        change["sha256"] = "0"*64
    elif damage == "fields":
        row[private] = private
    elif damage == "nested":
        row["source_fields"] = {"outcome": {private: private}}
    elif damage == "date":
        change["reference_date"] = "2026-01-01"
    else:
        row["record_locator"] = registry["records"][1]["record_locator"]
    with pytest.raises(ValueError, match="Cannot verify the exact source editions") as exc:
        profile_reuse(registry, changes)
    assert private not in str(exc.value)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("key,value", [
    ("schema_version", True), ("rows", True), ("series", 0), ("review_required", False),
    ("publication_approved", True), ("private@example.test", 1), ("counts", {}),
    ("counts.private@example.test", "raw"), ("counts.identifier_rows", 0),
    ("counts.name_rows", True), ("counts.office_rows", -1), ("counts.raw_only_rows", 3),
    ("counts.notes_rows", 2), ("counts.status_review_rows", 1), ("counts.additional_review_rows", 0),
    ("counts.unique_status_dates_activities_rows", 1),
])
def test_invalid_or_permissive_summaries_do_not_pass_readback(key, value):
    rows = fixture_registry()["records"]
    rows[0].update(identifiers=["TESTAB12C34D567E"])
    registry, changes = _case(rows)
    profile = profile_reuse(registry, changes)
    if key.startswith("counts."):
        profile["counts"][key.removeprefix("counts.")] = value
    else:
        profile[key] = value
    with pytest.raises(ValueError, match="Invalid closed reuse profile"):
        validate_profile(profile, changes)
