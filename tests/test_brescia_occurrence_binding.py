from collections import defaultdict
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_brescia_partition as module
    from white_list_archive.publishing import official_names

    monkeypatch.setattr(module.companies, "_identifier", lambda row: "synthetic")
    monkeypatch.setattr(module.companies, "corporate_name", lambda name: ("F", "", "variant"))
    monkeypatch.setattr(module, "reason", lambda *args: "admitted")
    monkeypatch.setattr(official_names, "parse", lambda name, forms: {"form": "F"})
    return module


def sample(audit, statuses):
    records = [dict(source_key="test", reference_date="2026-12-22", name="Example",
                    source_status=status) for status in statuses]
    items = []
    for record in reversed(records):
        status, listed, expiry, application, sections = audit.detail(record)
        items.append(dict(identifier="synthetic", name="", form="F", status=status,
                          listed=listed, expiry=expiry, application=application, sections=list(sections)))
    group = dict(key="test", date="2026-12-22", total=len(records), rows=items)
    projection = dict(series=[group])
    candidates = defaultdict(list)
    audit.split(records, projection, candidates=candidates)
    return candidates, projection


def test_repeated_identifier_and_distinct_status(audit):
    candidates, projection = sample(audit, ["listed", "pending", "listed"])
    assert audit.binding_outcomes(candidates, projection) == {
        "unique_candidate": 1, "ambiguous_occurrence": 2}
    assert all(not row["name"] for row in projection["series"][0]["rows"])


def test_partial_group_rejected(audit):
    candidates, projection = sample(audit, ["listed", "listed"])
    projection["series"][0]["rows"][0]["name"] = "Example"
    with pytest.raises(ValueError):
        audit.binding_outcomes(candidates, projection)


@pytest.mark.parametrize("field", ["date", "key", "form", "application", "identifier"])
def test_wrong_scope_or_signature(audit, field):
    candidates, projection = sample(audit, ["pending"])
    group = projection["series"][0]
    target = group if field in group else group["rows"][0]
    target[field] = "changed"
    with pytest.raises(ValueError):
        audit.binding_outcomes(candidates, projection)


def test_review_gates(audit, monkeypatch):
    from white_list_archive.publishing import official_names

    candidates, projection = sample(audit, ["pending"])
    monkeypatch.setattr(audit, "reason", lambda *args: "contact_or_shape")
    assert audit.binding_outcomes(candidates, projection) == {"source_hold": 1}
    monkeypatch.setattr(official_names, "parse", lambda *args: None)
    assert audit.binding_outcomes(candidates, projection) == {"text_or_form_review": 1}
