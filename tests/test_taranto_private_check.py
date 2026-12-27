"""Private Taranto assessment uses synthetic source HTML and no production I/O."""
from collections import Counter
import hashlib
import json
from types import SimpleNamespace

import pytest

from test_frozen_release_select import FakeCatalogue, _capture, _resource, _select
from test_release_readiness import _taranto_census_fixture
from test_taranto_html import _cfg
from white_list_archive.acquisition import taranto_private_check as check
from white_list_archive.publishing.public_national_registry import _parse_source, _semantic_digest
from white_list_archive.publishing.publication_handoff import records_digest


def _synthetic(tmp_path, kind, day, extras, archive):
    key = "taranto-" + kind
    scope = "listed" if kind == "listed" else "applicant"
    template = _taranto_census_fixture(scope)
    start = template.index("<tr><td>EXAMPLE")
    end = template.index("</tr>", start) + len("</tr>")
    extra = "".join(template[start:end].replace("EXAMPLE", f"EXAMPLE-{i}").replace(
        "01234567890", token) for i, token in enumerate(extras))
    month = "11 dicembre" if day == "2026-12-11" else "6 novembre"
    raw = (template[:end] + extra + template[end:] + "<p>Ultimo aggiornamento " + month + " 2026</p>").encode()
    digest = hashlib.sha256(raw).hexdigest()
    archive[digest] = raw
    cfg = {**_cfg(kind), "parser": "taranto_html_" + kind, "sha256": digest, "reference_date": day,
           "last_source_update": day, "expected_source_rows": 1 + len(extras), "approval_mode": "semantic_sha256"}
    path = tmp_path / "synthetic.html"
    path.write_bytes(raw)
    rows = _parse_source(path, cfg).records
    cfg["semantic_sha256"] = _semantic_digest(rows)
    change = dict(sha256=digest, records_sha256=records_digest(rows), count=len(rows),
                  reference_date=day, parser=cfg["parser"], statuses=dict(Counter(r["source_status"] for r in rows)))
    return key, cfg, rows, change


@pytest.fixture
def pair(tmp_path, monkeypatch):
    objects, pins = {}, {}
    store = SimpleNamespace(read_verified=lambda c: objects[c["sha256"]], read_digest_verified=objects.__getitem__)
    prior = dict(config={"sources": []}, changes={})
    request = dict(config={"sources": []}, changes={}, parser_versions={})
    selection = dict(schema_version=2, release_id="synthetic", sources=[])
    rows, reports = [], []
    for kind in ("listed", "applicants"):
        key, cfg, _, change = _synthetic(tmp_path, kind, "2026-11-06", [], objects)
        prior["config"]["sources"].append(cfg)
        prior["changes"][key] = change
        tokens = [f"ABCDEF80A01X00{n}Y" for n in range(4)]
        if kind == "applicants":
            tokens[-1] = "1234-56"
        key, cfg, records, change = _synthetic(tmp_path, kind, "2026-12-11", tokens, objects)
        request["config"]["sources"].append(cfg)
        request["changes"][key] = change
        request["parser_versions"][key] = "1"
        capture = _capture(key, cfg["resource_url"], None)
        capture.update(captured_at="2026-12-13T04:11:00Z", sha256=cfg["sha256"],
                       byte_size=len(objects[cfg["sha256"]]), content_type="text/html")
        binding = dict(**_resource(capture), reviewed_resource_url=cfg["resource_url"],
                       source_reference_date="2026-12-11")
        selection["sources"].append(dict(source_key=key, parser_revision=cfg["parser"] + "@1",
                                         projector_revision=check.PUBLIC_PROJECTOR_REVISION, resources=[binding]))
        reports.append({f: cfg[f] for f in ("source_key", "authority_key", "register_key", "population_scope",
                                            "reference_date", "parser", "sha256")})
        rows.extend(records)
        pins[key] = dict(bytes=capture["byte_size"], sha256=cfg["sha256"], semantic=cfg["semantic_sha256"],
                         records=change["records_sha256"], statuses=change["statuses"],
                         counts=dict(prior_rows=1, same_substantive_rows=1,
                                     new_identifier_shape_contexts=4 if kind == "listed" else 3,
                                     new_raw_only_contexts=0 if kind == "listed" else 1))
    file = tmp_path / "prior.json"
    file.write_text(json.dumps(prior))
    monkeypatch.setattr(check, "_PRIOR", file)
    monkeypatch.setattr(check, "_PINS", pins)
    monkeypatch.setattr(check.review, "prior_request", lambda job: prior)
    catalogue = FakeCatalogue()
    monkeypatch.setattr(check, "CaptureCatalogue", lambda store: catalogue)
    manifest = _select(request["config"], selection, store, catalogue=catalogue)
    meta = dict(contract_version=3, record_count=len(rows), source_count=2, sources=reports,
                authority_counts={"taranto": len(rows)}, authority_count=1,
                register_counts={"taranto-ordinary": len(rows)}, register_count=1,
                status_counts=dict(Counter(r["source_status"] for r in rows)))
    return request, manifest, dict(meta=meta, records=rows), store


def test_seven_tokens_and_raw_exception_stay_private_and_unapproved(pair, capsys):
    report = check.check_pair(*pair)
    assert report["new_identifier_contexts"] == 7 and report["new_raw_only_contexts"] == 1
    assert report["private_comparison_verified"] and report["privacy_review_required"]
    assert report["publication_approved"] is False
    listed = report["sources"]["taranto-listed"]
    applicants = report["sources"]["taranto-applicants"]
    assert listed["new_16_standalone"] == 4 and applicants["new_16_cf_like"] == 3
    assert applicants["new_raw_delimited_numeric"] == 1
    assert all(type(count) is int and count >= 0 for source in (listed, applicants) for count in source.values())
    assert not any(token in json.dumps(report) for token in ("ABCDEF", "1234-56", "EXAMPLE", "01234567890", "https:"))
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("bad", ["record", "request", "source", "date", "capture", "baseline", "scope",
                                 "malformed", "catalogue", "parser", "provider", "report"])
def test_failed_checks_are_silent_and_sanitised(pair, bad, monkeypatch, capsys):
    request, manifest, registry, store = pair
    if bad == "record":
        registry["records"][0]["identifiers"] = ["PRIVATE"]
    elif bad == "request":
        request["changes"]["taranto-listed"]["records_sha256"] = "0"*64
    elif bad == "source":
        store.read_verified = lambda c: b"PRIVATE"
    elif bad == "date":
        monkeypatch.setattr(check, "explicit_update_date", lambda *a: "2026-12-10")
    elif bad == "capture":
        manifest["sources"][0]["resources"][0]["capture"]["resource_url"] = "https://example.test/PRIVATE"
    elif bad == "baseline":
        store.read_digest_verified = lambda digest: b"PRIVATE"
    elif bad == "scope":
        request["changes"].pop("taranto-applicants")
    elif bad == "malformed":
        check._PINS["taranto-listed"]["counts"]["malformed_rows"] = 1
    elif bad == "catalogue":
        monkeypatch.setattr(check, "CaptureCatalogue", lambda store: FakeCatalogue(fail=True))
    elif bad == "parser":
        manifest["sources"][0]["parser_revision"] = "private@3"
    elif bad == "provider":
        def fail(_):
            raise RuntimeError("PRIVATE")
        store.read_verified = fail
    else:
        registry["meta"]["sources"][0]["parser"] = "PRIVATE"
    with pytest.raises(ValueError) as error:
        check.check_pair(*pair)
    assert str(error.value) == "Private Taranto pair reconciliation failed"
    assert error.value.__suppress_context__
    assert capsys.readouterr().out == ""


def test_multiset_counts_and_different_exception_categories():
    prev = check.review._occurrences()
    current = check.review._occurrences()
    prior_sibling = check.review._occurrences()
    token = "ABCDEF80A01X001Y"
    key = (("listed", "PRIVATE", token + " 12345678901"), token)
    current["identifier_shape_contexts"][key] = 3
    prev["identifier_shape_contexts"][key] = 1
    current["other_field_shapes"][(1, token)] = 1
    prior_sibling["identifier_shapes"][token] = 1
    for raw in ("1234567890", "123456789012", "1234-56789", "PRIVATE", "private@example.test"):
        current["raw_only_contexts"][("listed", "PRIVATE", raw)] += 1
    classified = check._classify(current, prev, prior_sibling)
    assert classified["new_16_with_other_identifier"] == classified["new_16_seen_in_prior_sibling"] == 2
    assert classified["new_16_also_outside_identifier"] == 2
    assert all(v == 1 for k, v in classified.items() if k.startswith("new_raw_"))
    assert "PRIVATE" not in json.dumps(classified)
