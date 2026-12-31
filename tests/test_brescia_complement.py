from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_brescia_partition
    return fiscal_brescia_partition


def test_partition_preserves_occurrences_and_suppresses_complement(audit):
    rows = {("source", "2026-12-22", n): {} for n in range(1, 34)}
    causes = dict(zip(rows, ["missing_id"] * 20 + ["unrecognised_suffix"] * 12
                      + ["identity_conflict"], strict=True))
    assert audit.corporate_holds(rows, causes) == {
        "checked": 33, "groups": {"identifier": 20, "withheld": 13}}


@pytest.mark.parametrize("key,cause", [
    ("wrong", "missing_id"), ("source", "admitted"), ("source", "unknown"),
])
def test_reject_unbound_or_unknown_reason(audit, key, cause):
    with pytest.raises(ValueError, match="Unreconciled"):
        audit.corporate_holds({("source", "day", 1): {}}, {(key, "day", 1): cause})


def test_repeated_literal_keeps_distinct_positions(audit):
    rows = [dict(source_key="source", reference_date="day", name="Example", identifiers=[],
                 source_status="listed") for _ in range(2)]
    projection = {"series": [dict(key="source", date="day", total=2, rows=[])]}
    reasons = {}
    _, extra = audit.split(rows, projection, exclusions=reasons)
    assert reasons == {("source", "day", i): "missing_id" for i in (1, 2)}
    assert audit.corporate_holds(extra, reasons) == {"checked": 2, "groups": {}}
    assert audit.check_entries(extra, []) == {"match_review": 2}
    with pytest.raises(ValueError, match="Unreconciled"):
        audit.reconcile(rows, projection, projection, {}, [])
