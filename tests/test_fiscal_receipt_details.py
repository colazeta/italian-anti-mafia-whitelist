"""Synthetic, in-memory retained datasets. No access to original documents."""
from copy import deepcopy
import gzip
import io
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from white_list_archive.publishing import companies, observations
from white_list_archive.semantic import fiscal_audit as fiscal

sys.path.insert(0, str(Path("scripts").resolve()))
import fiscal_receipt_details as review


def test_survey_pins():
    assert set(review.PINS) == set(fiscal.RECEIPTS) == set(review.six.SOURCES)
    assert companies.digest(companies.encode(review.PINS)) == (
        "ecd3acc3a6f36f44cf18a3017e63c831759ffc1bab93ececafa6b773186a64a9")


def number(i):
    stem = f"01234567{i:02d}"
    return next(stem + digit for digit in "0123456789" if companies.valid_number(stem + digit))


def fixture(area):
    n = fiscal.RECEIPTS[area][1]
    pairs = [(f"Fixture {i} Srl", "2025-01-03") for i in range(n)]
    projection = review.six.project(area, pairs)
    records = [(*p, number(i)) for i, p in enumerate(pairs)]
    if area == "la-spezia":
        from white_list_archive.acquisition.la_spezia_archive_preflight import _HEADER_CONTRACTS
        data = review.six.research_applications(projection, pairs)
        header = "".join(f"<th>{column}</th>" for column in _HEADER_CONTRACTS["applicant"])
        html = f"<html><body><h1>imprese hanno richiesto iscrizione</h1><table><tr>{header}</tr>"
        for i, row in enumerate(data["domande"]):
            token = "01234567898" if i == 0 else number(i)
            cell = "ZZZZZZ00A00Z000Z / " + token if i in (1, 2) else token
            html += (f"<tr><td>{row['denominazione']}</td><td>Town</td><td></td>"
                     f"<td>{cell}</td><td>Test</td><td>03/01/2025</td><td></td></tr>")
        metrics = review.six.research_linkage(data, (html + "</table></body></html>").encode())
        assert metrics["passed"] == 12 and metrics["alphanumeric"] == 2
    elif area == "trieste":
        data = review.six.trieste_research(pairs, records)
    elif area == "verbano-cusio-ossola":
        data = review.six.verbano_research(pairs, records)
    else:
        if area == "siena":
            records[0] = (*pairs[0], number(0)[:5] + "\n" + number(0)[5:])
        if area == "isernia":
            records[-1] = (*pairs[-1], number(0))  # two observations, same value
        data = review.six.listing_research(area, pairs, records)
    return data, companies.digest(companies.encode(projection))


@pytest.fixture
def bundle(monkeypatch):
    national = observations.append_observations(dict(total=0, authorities=0, partial_authorities=0, series=[]))
    series = [s for s in national["series"] if fiscal.receipt(s)[0]]
    pins, objects, streams = {}, {}, []
    for area in review.PINS:
        data, projection = fixture(area)
        raw = companies.encode(data)
        digest = companies.digest(raw)
        pins[area] = (len(raw), digest, projection)
        objects[f"history/v1/observations/{digest}.json.gz"] = gzip.compress(raw)
    monkeypatch.setattr(review, "PINS", pins)

    def get_object(*, Bucket, Key):
        assert Bucket == "test"
        stream = io.BytesIO(objects[Key])
        streams.append(stream)
        return {"Body": stream}

    store = SimpleNamespace(client=SimpleNamespace(get_object=get_object), config=SimpleNamespace(bucket="test"))
    return store, series, objects, streams


def test_full_replay_replaces_only_the_corresponding_receipts(bundle, capsys):
    store, series, _, streams = bundle
    before = fiscal.reconcile(fiscal.RECEIPTS, series, [])
    details, report = review.replay(store, series, [])
    assert len(details) == report["detailed"] == 266
    assert report["outcomes"] == dict.fromkeys(review.PINS, "verified")
    assert len(streams) == 6 and all(stream.closed for stream in streams)
    coverage = {}
    after = fiscal.reconcile(fiscal.RECEIPTS, series, [], details, coverage=coverage)
    assert (before["selected"]["rows"], before["selected"]["receipt_rows"]) == (0, 266)
    assert (after["selected"]["rows"], after["selected"]["receipt_rows"]) == (266, 0)
    assert fiscal.audit_queue(before)["audited"] == fiscal.audit_queue(after)["audited"] == 266
    assert after["historical"] == before["historical"]
    assert set(coverage.values()) == {"detail"}
    assert not review.replay(store, series, details)[0] and len(streams) == 6
    assert not any("data_domanda" in r or "data_iscrizione" in r or "verified_fiscal_columns" in r for r in details)
    assert not after["selected"]["vat"]
    assert after["authorities"]["isernia"]["distinct_valid"] == 41
    assert after["authorities"]["la-spezia"]["failed_rows"] >= 1
    assert after["authorities"]["la-spezia"]["multiple"] == 2
    split = next(r for r in details if "\n" in r["identifier_field_raw"])
    assert split["identifiers"] == [number(0)] and split["identifier_field_raw"].startswith("01234\n")
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("corruption", ["unavailable", "size", "hash", "gzip", "projection"])
def test_local_fallback_does_not_exclude_other_areas(bundle, corruption, capsys):
    store, series, objects, streams = bundle
    size, digest, projection = review.PINS["la-spezia"]
    key = f"history/v1/observations/{digest}.json.gz"
    if corruption == "unavailable":
        objects.pop(key)
    elif corruption == "size":
        objects[key] = gzip.compress(b"z" * (size * 8))
    elif corruption == "hash":
        objects[key] = gzip.compress(b"z" * size)
    elif corruption == "gzip":
        objects[key] = b"PRIVATE"
    else:
        review.PINS["la-spezia"] = (size, digest, "0"*64)
    details, result = review.replay(store, series, [])
    assert len(details) == 253 and all(s.closed for s in streams)
    assert result["outcomes"]["la-spezia"].startswith("held_")
    selected = fiscal.reconcile(fiscal.RECEIPTS, series, [], details)["selected"]
    assert (selected["rows"], selected["receipt_rows"], selected["receipt_numeric_pass"]) == (253, 13, 12)
    assert not any(secret in str(result) for secret in ("PRIVATE", "Fixture", number(1), digest))
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("key", ["sha256", "authority_key", "population_scope", "register_key", "coverage",
                                 "reference_date", "source_url", "date_basis", "digest_basis", "presences"])
def test_changed_selection_is_rejected_before_fetch(bundle, key):
    store, series, _, streams = bundle
    item = next(s for s in series if s["authority_key"] == "la-spezia")
    item[key] = "changed"
    details, result = review.replay(store, [item], [])
    assert result["outcomes"]["la-spezia"] == "held_selection"
    assert not streams and not details


def test_distinct_la_spezia_roles_and_duplicate_prevention(bundle):
    store, series, _, streams = bundle
    item = next(s for s in series if s["authority_key"] == "la-spezia")
    listing = dict(item, source_key="la-spezia-listed-observed-20261226", population_scope="listed")
    assert not review.replay(store, [listing], [listing])[0]
    assert not review.replay(store, [item, item], [listing])[0]
    assert not streams
    details, _ = review.replay(store, [item, listing], [listing])
    assert len(details) == 13 and all(r["population_scope"] == "applicant" for r in details)


@pytest.mark.parametrize("change", ["cell", "code", "order", "day", "section", "origin", "extra"])
def test_rehashed_payload_alone_is_insufficient(bundle, change):
    _, series, *_ = bundle
    item = next(s for s in series if s["authority_key"] == "trieste")
    data = deepcopy(fixture("trieste")[0])
    row = data["iscrizioni"][0]
    if change == "cell":
        row["campo_originale"] = number(2)
    elif change == "code":
        row["numero_11"] = number(3)
    elif change == "order":
        data["iscrizioni"].reverse()
    elif change == "day":
        row["data_iscrizione"] = "2024-01-01"
    elif change == "section":
        data["sezione"] = "II"
    elif change == "origin":
        data["sha256_fonte"] = "b"*64
    else:
        row["extra"] = "sensitive"
    with pytest.raises(ValueError):
        review._rows("trieste", item, data)
