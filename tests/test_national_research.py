"""Verify the private partial view with synthetic rows and the actual source metadata."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from white_list_archive.publishing import companies, documentary_depth as depth
from white_list_archive.publishing.official_names import parse
from white_list_archive.publishing.public_artifact import index_summary


@pytest.fixture(scope="module")
def metadata():
    with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
        import national_research as study
        exports = study.presences.exports(study.SELECTOR.parent)
        pins = study.reviews()
        return exports, pins, study.savona_supplement(pins)


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import national_research

    def forbidden(*_):
        pytest.fail("No network, private replay or historical substitution")

    monkeypatch.setattr(national_research.snapshot, "download", forbidden)
    monkeypatch.setattr(national_research, "_verified_pair", forbidden)
    return national_research


@pytest.fixture
def fixture(study, metadata, monkeypatch):
    exports, pins, release = deepcopy(metadata)
    # Freeze the verified selector before replacing the two pair digests
    # with synthetic equivalents. Keep the actual local metadata checks.
    monkeypatch.setattr(study.presences, "exports", lambda folder: exports)
    groups = []
    for area in ("ORISTANO", "VENEZIA"):
        counts = getattr(depth, area + "_COUNTS")
        field = area + "_INDEX_SHA"
        original = []
        for key in sorted(counts):
            _, source, _ = study._partial_pair(key)
            entry = source(key)
            status = "listed" if entry["population_scope"] == "listed" else "pending"
            rows = [dict(name="" if i < 2 else "ENERGIA ITALIA SRL", form="SRL", identifier="12345678903",
                         status=status, listed="", expiry="", application="", sections=[])
                    for i in range(counts[key][3])]
            group = dict(key=key, authority=entry["authority_key"], label=entry["authority_name"],
                         register=entry["register_key"], date=entry["reference_date"], url=entry["source_url"],
                         population=entry["population_scope"], total=counts[key][2], rows=rows)
            original.append(deepcopy(group))
            rows[0].update(parse("ESEMPIO RISERVATO SRL", companies.FORMS))
            rows[1].update(name="AZIENDA SINTETICA SRL", edition_literal=True)
            groups.append(group)
        path, pin = pins.pop(getattr(depth, field))
        projection = companies.summary(dict(schema_version=1, series=original))
        pins[projection["sha256"]] = (path, dict(pin, corporate_projection=projection))
        monkeypatch.setattr(depth, field, projection["sha256"])
    data = dict(schema_version=1, series=groups)
    release.result = index_summary(data)
    calls = []

    def download(url, limit):
        calls.append((url, limit))
        return companies.encode(data)

    monkeypatch.setattr(study, "reviews", lambda: pins)
    monkeypatch.setattr(study, "savona_supplement", lambda _: release)
    monkeypatch.setattr(study.snapshot, "download", download)
    return SimpleNamespace(groups={g["key"]: g for g in groups}, data=data, pins=pins,
                           release=release, calls=calls, exports=exports)


def test_current_national_limit_comes_from_the_review_and_hash_is_required(study, monkeypatch):
    approved = study.savona_supplement(study.reviews()).result
    requests = []

    def corrupt(url, size):
        requests.append((url, size))
        return b"x" * size

    monkeypatch.setattr(study.snapshot, "download", corrupt)
    with pytest.raises(ValueError, match="unavailable"):
        study.research_series("oristano-listed")
    assert requests == [(study.snapshot.PAGES_URL + "data/companies.json", approved["bytes"])]


def test_exact_both_roles_restore_current_names_without_expanding_fields(study, fixture, capsys):
    raw = companies.encode(fixture.data)
    expected = {"oristano-listed": 117, "oristano-applicants": 8, "venezia-listed": 496, "venezia-applicants": 166}
    for key, n in expected.items():
        _, source, _ = study._partial_pair(key)
        meta = dict(source(key), coverage="corporate_only", presences=n)
        fields = {"name", "form", "identifier", "status", "listed", "expiry", "application", "sections"}
        records = study.research_series(key)
        assert len(records) == n
        assert records == [dict({k: row[k] for k in fields}, **meta) for row in fixture.groups[key]["rows"]]
    assert fixture.calls == [(study.snapshot.PAGES_URL + "data/companies.json", len(raw))] * 4
    assert companies.encode(fixture.data) == raw
    assert capsys.readouterr() == ("", "")


def test_a_partial_observation_never_creates_a_geography(study, fixture):
    def match(value, *, country_code):
        assert (value, country_code) == ("", "")
        return None

    rows = study.research_office_candidates("oristano-applicants", SimpleNamespace(match=match))
    assert len(rows) == 8 and all(match is None and "registered_office" not in row for row, match in rows)


@pytest.mark.parametrize("defect", [
    "authority", "label", "register", "date", "url", "population", "key", "total",
    "duplicate", "missing", "extra_row", "missing_row", "status", "changed_observation",
    "extra_field", "unapproved_name", "peer_hash", "national_hash", "size",
])
def test_disagreement_in_sibling_rejects_both_even_with_the_same_count(study, fixture, defect, capsys):
    # Request listed rows but change the applicant side. A valid national
    # checksum alone must never suffice for changed documentary metadata.
    group = fixture.groups["venezia-applicants"]
    if defect in {"authority", "label", "register", "date", "url", "population", "key", "total"}:
        group[defect] = fixture.groups["oristano-listed"][defect]
    elif defect == "duplicate":
        fixture.data["series"].append(group)
    elif defect == "missing":
        fixture.data["series"].remove(group)
    elif defect == "extra_row":
        group["rows"].append(group["rows"][-1])
    elif defect == "missing_row":
        group["rows"].pop()
    elif defect == "status":
        group["rows"][0]["status"] = "listed"
    elif defect == "changed_observation":
        group["rows"][0]["application"] = "2026-01-01"
    elif defect == "extra_field":
        group["rows"][0]["registered_office"] = "PRIVATE"
    elif defect == "unapproved_name":
        group["rows"][0].update(parse("RISERVATO SRL IN LIQUIDAZIONE", companies.FORMS))
    elif defect == "peer_hash":
        fixture.pins[depth.VENEZIA_INDEX_SHA] = fixture.pins[depth.ORISTANO_INDEX_SHA]
    elif defect == "national_hash":
        fixture.groups["oristano-listed"]["rows"][0]["name"] = "x" * len("ESEMPIO RISERVATO SRL")
    elif defect == "size":
        fixture.release.result["bytes"] += 1
    if defect not in ("national_hash", "size"):
        body = companies.encode(fixture.data)
        fixture.release.result.update(bytes=len(body), sha256=companies.digest(body))
    with pytest.raises(ValueError, match="unavailable") as exc:
        study.research_series("venezia-listed")
    assert exc.value.__context__ is None and capsys.readouterr() == ("", "")


@pytest.mark.parametrize("defect", ["approval", "selection", "pair", "trial", "metadata"])
def test_missing_or_changed_local_evidence_blocks_download(study, fixture, monkeypatch, defect):
    if defect == "approval":
        monkeypatch.setattr(study, "savona_supplement", lambda _: None)
    elif defect == "pair":
        fixture.pins.pop(depth.ORISTANO_INDEX_SHA)
    elif defect == "selection":
        fixture.exports["presenze.json"] += b" "
    elif defect == "trial":
        selection = fixture.release.selection()
        peer = next(s for s in selection["series"] if s["source_key"] == "oristano-applicants")
        peer["sha256"] = "a" * 64
        monkeypatch.setattr(fixture.release, "selection", lambda: selection)
    elif defect == "metadata":
        source = json.loads(fixture.exports["presenze.json"])
        next(s for s in source["series"] if s["source_key"] == "oristano-listed")["reference_date"] = "2025-01-01"
        fixture.exports["presenze.json"] = companies.encode(source)
    with pytest.raises(ValueError, match="unavailable"):
        study.research_series("oristano-listed")
    assert not fixture.calls


def test_documentary_denials_do_not_contact_pages_or_private_replay(study):
    for key in ("savona-listed", "savona-applicants", "la-spezia-listed-observed-20261226"):
        with pytest.raises(ValueError, match="unavailable"):
            study.research_series(key)
