from pathlib import Path
from unittest.mock import patch

import pytest

from white_list_archive.semantic.fiscal_audit import measure


TOKEN = "12345678903"


@pytest.fixture
def remaining(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_remaining
    return fiscal_remaining


def item(area, role, presences):
    return dict(authority_key=area, population_scope=role, presences=presences,
                reference_date="2026-12-26",
                digest_basis="semantic" if area == "varese" else "raw",
                sha256="d", coverage="documentary_only")


def replay(remaining, area, roles, enabled):
    groups = {role: [("A", TOKEN)] * count for role, count in roles.items()}
    digests = {role: "d" for role in roles}
    series = [item(area, role, count) for role, count in roles.items()]
    with patch.object(remaining, "paired", return_value=(groups, digests)):
        return remaining.replay(None, area, series, structured_literals=enabled)


@pytest.mark.parametrize("area", ["sondrio", "varese"])
def test_exact_literal_is_structured_only_when_enabled(remaining, area):
    before = replay(remaining, area, {"listed": 1}, False)[0]
    after = replay(remaining, area, {"listed": 1}, True)[0]
    assert "identifiers" not in before
    assert after["identifiers"] == [TOKEN]
    assert after["identifier_field_raw"] == TOKEN
    old = measure([before])
    new = measure([after])
    assert (old["structured"], old["raw_only"], old["recoverable"], old["confirmed_single"]) == (0, 1, 1, 0)
    assert (new["structured"], new["raw_only"], new["recoverable"], new["confirmed_single"]) == (1, 0, 0, 1)
    assert new["valid_rows"] == old["valid_rows"] == 1
    assert new["cf_valid"] == new["vat_valid"] == old["cf_valid"] == old["vat_valid"] == 0


def test_cohort_delta_is_358_structured_rows_without_new_valid_rows(remaining):
    roles = {"sondrio": {"listed": 132, "applicant": 27}, "varese": {"listed": 199}}
    before = []
    after = []
    for area, scopes in roles.items():
        before.extend(replay(remaining, area, scopes, False))
        after.extend(replay(remaining, area, scopes, True))
    old = measure(before)
    new = measure(after)
    assert len(before) == len(after) == 358
    assert new["structured"] - old["structured"] == 358
    assert new["raw_only"] - old["raw_only"] == -358
    assert new["recoverable"] - old["recoverable"] == -358
    assert new["confirmed_single"] - old["confirmed_single"] == 358
    assert new["valid_rows"] == old["valid_rows"] == 358
    assert new["cf_valid"] == old["cf_valid"] == 0
    assert new["vat_valid"] == old["vat_valid"] == 0


@pytest.mark.parametrize("area", ["sondrio", "varese"])
@pytest.mark.parametrize("value", ["001", "12345 678903", "12345678904", 12345678903, (TOKEN, None)])
def test_invalid_literal_fails_closed(remaining, area, value):
    groups = {"listed": [("A", value)]}
    with patch.object(remaining, "paired", return_value=(groups, {"listed": "d"})):
        with pytest.raises(ValueError):
            remaining.replay(None, area, [item(area, "listed", 1)], structured_literals=True)


def test_other_areas_and_disabled_structuring_are_unchanged(remaining):
    assert remaining._structured_literal("novara", "001", "001", True) is None
    assert remaining._structured_literal("varese", "001", "001", False) is None


@pytest.mark.parametrize("message,expected", [
    ("", False),
    ("[structured-literals]", True),
    ("Merge verified literals [structured-literals]", True),
    ("[structured-literals]x", False),
])
def test_marker_must_be_single_and_exact(remaining, message, expected):
    assert remaining.literal_structuring_requested(message) is expected


def test_duplicate_marker_fails_closed(remaining):
    with pytest.raises(ValueError):
        remaining.literal_structuring_requested("[structured-literals] [structured-literals]")
