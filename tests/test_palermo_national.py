from pathlib import Path
import gzip
import io
import json
from hashlib import sha256
from types import SimpleNamespace

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import palermo_national
    return palermo_national


CF, VAT = "RSSMRA85T10A562S", "01234567897"


def row(*codes, label="Example"):
    return dict(name=label, identifiers=list(codes), identifier_field_raw=" / ".join(codes))


def test_outside_scope_and_matches(audit):
    def result(rows, group="additional"):
        items = [dict(group=group, label="example", codes=[CF, VAT])]
        series = {("palermo",): dict(presences=1), ("another",): dict(presences=len(rows)),
                  ("receipt",): dict(presences=12)}
        counts = audit.compare(items, {("palermo",): [row(CF,VAT)], ("another",): rows}, series)
        assert counts["outside_details"] == len(rows) and counts["outside_not_detailed"] == 12
        assert counts["outside_authorities"] == counts["outside_series"] == 1
        assert counts[group + "_" + items[0]["result"]] == 1
        assert not any(token in str(counts) for token in (CF, VAT, "example"))
        return items[0]["result"]

    assert result([row(VAT,CF)]) == "single_full"
    assert result([row(CF,VAT),row(VAT,CF)]) == "repeated_full"
    assert result([row(CF),row(VAT)]) == "conflict"
    assert result([row(CF,VAT,label="Different")]) == "conflict"
    assert result([row(CF,VAT),row(CF)]) == "conflict"
    assert result([row("12345678903")]) == "name_only"
    assert result([row("12345678903",label="Different")], "original") == "no_hit"
    assert result([dict(row(CF,VAT),identifiers=[])]) == "conflict"
    assert result([dict(row(CF,VAT),identifier_field_raw=CF+" "+VAT+" 123")]) == "conflict"


def test_defect_not_restored_from_partial_evidence(audit):
    items = [dict(group="defect", label="example", codes=[CF]),
             dict(group="defect", label="example", codes=[])]
    counts = audit.compare(items, {("palermo",): [row(CF,VAT)]}, {("palermo",): dict(presences=1)})
    assert counts["defect_partial_review"] == counts["defect_name_only"] == 1
    assert items[0]["codes"] == [CF] and items[1]["codes"] == []
    with pytest.raises(ValueError, match="Incomplete"):
        audit.compare([], {("other",): [row(CF)]}, {("other",): dict(presences=2)})


def test_integrity_of_prior_private_review(monkeypatch, audit):
    selected, other = dict(presences=609), dict(presences=929)
    data = dict(schema_version=2, method="fiscal_fields_v1", publication_approved=False,
                revision="9dd10fadf4ce45e1e48ac5aaa6f7cf9e956e1c6a", selected=selected, other_selected=[other])
    encoded = json.dumps(data).encode()
    client = SimpleNamespace(get_object=lambda **kw: {"Body": io.BytesIO(gzip.compress(encoded))})
    store = SimpleNamespace(config=SimpleNamespace(bucket="test"), client=client)
    series = {("palermo", "", "", "applicant"): selected, ("palermo", "", "", "listed"): other}
    with pytest.raises(ValueError, match="Unverified"):
        audit.read_review(store, series)
    monkeypatch.setattr(audit, "REVIEW", sha256(encoded).hexdigest())
    assert audit.read_review(store, series) == data
    other["presences"] -= 1
    with pytest.raises(ValueError, match="Selection"):
        audit.read_review(store, series)
