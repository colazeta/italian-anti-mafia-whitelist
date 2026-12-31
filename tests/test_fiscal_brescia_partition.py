from collections import Counter
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_brescia_partition
    return fiscal_brescia_partition


def test_complementary_counts(audit):
    assert audit.summary(Counter(multiplicity=38), 38)["groups"] == {"multiplicity": 38}
    assert audit.summary(Counter(multiplicity=35, source_hold=3), 38)["groups"] == {"withheld": 38}
    with pytest.raises(ValueError):
        audit.summary(Counter(mismatch=37), 38)


def test_same_number_different_occurrences(audit, monkeypatch):
    monkeypatch.setattr(audit.companies, "_identifier", lambda row: "synthetic")
    row = dict(source_key="test", reference_date="2026-12-22", name="Example One")
    key = "test", "2026-12-22", "synthetic"
    assert audit.classify([row, dict(row, name="Example Two")], {key: 2}) == {"multiplicity": 2}
    with pytest.raises(ValueError):
        audit.classify([dict(row, reference_date="2026-12-15")], {key: 1})


def test_exact_occurrences_and_holds(audit):
    from residual_review import batch

    day = "2026-12-22"
    row = dict(source_key="test", reference_date=day, name="Example",
               identifiers=[], source_status="pending")
    rows = [row, row.copy(), dict(row, name="OMISSIS")]
    group = dict(key="test", date=day, total=3, rows=[])
    entries, _ = batch(rows, [group], {"test"})
    represented, additional = audit.split(rows, dict(series=[group]))
    assert not represented and len(entries) == 2 and len(additional) == 3
    assert audit.check_entries(additional, entries) == {"literal_review": 1}
    with pytest.raises(ValueError):
        audit.check_entries(additional, [entries[0], entries[0]])
    for change in (dict(position="test/2026-12-15/1"), dict(position="test/2026-12-22/4"),
                   dict(status="listed"), dict(name="Other"), dict(source_codes=[{}])):
        with pytest.raises(ValueError):
            audit.check_entries(additional, [["test", day, dict(entries[0][2], **change)]])
    with pytest.raises(ValueError):
        audit.split(rows, dict(series=[dict(group, date="2026-12-15")]))
