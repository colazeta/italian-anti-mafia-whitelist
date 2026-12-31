"""Synthetic populations only. No store access."""
import json
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_brescia_successor
    return fiscal_brescia_successor


def test_exact_pair_and_no_decision(audit, monkeypatch):
    trial = json.loads(audit.REQUEST.read_bytes())
    assert audit.digest(trial) == audit.TRIAL
    groups, rows = [], []
    for key, change in trial["changes"].items():
        groups.append(dict(key=key, date=change["reference_date"], total=change["count"], rows=[]))
        rows.extend(dict(source_key=key, source_status=status, name="synthetic")
                    for status, count in change["statuses"].items() for _ in range(count))
    projection = dict(series=groups)
    monkeypatch.setattr(audit.companies, "summary", lambda data: audit.PROJECTION)
    registry = dict(records=rows)
    result = audit._audit(trial, registry, projection)
    assert not result["publication_approved"] and "synthetic" not in json.dumps(result)
    assert set(result["series"]) == set(audit.SIZES)
    assert sum(v["without_single_confirmation"] for v in result["series"].values()) == 3174
    groups[0]["date"] = "2026-12-15"
    with pytest.raises(ValueError):
        audit._audit(trial, registry, projection)
    groups[0]["date"] = "2026-12-22"
    rows[0]["source_status"] = "unexpected"
    with pytest.raises(ValueError):
        audit._audit(trial, registry, projection)


def test_status_partition_and_suppression(audit):
    group = dict(total=50, rows=[dict(status="listed")] * 14 + [dict(status="renewal")] * 10)
    assert audit._balance(dict(listed=30, renewal=20), group) == dict(
        corporate=dict(listed=14, renewal=10), outside_projection=dict(listed=16, renewal=10))
    assert audit._balance(dict(listed=31, renewal=19), group) is None
    group["rows"].pop()
    assert audit._balance(dict(listed=30, renewal=20), group) is None
    with pytest.raises(ValueError):
        audit._balance(dict(listed=50), group)
    with pytest.raises(ValueError):
        audit._balance(dict(listed=13, renewal=37), group)


def test_projection_digest_drift(audit, monkeypatch):
    trial = json.loads(audit.REQUEST.read_bytes())
    monkeypatch.setattr(audit.companies, "summary", lambda data: dict(audit.PROJECTION, sha256="0" * 64))
    with pytest.raises(ValueError):
        audit._audit(trial, {}, {})
