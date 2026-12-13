"""Use only synthetic HTML, local profiles and fictional controller evidence."""
from copy import deepcopy
from datetime import date
import hashlib
import json

import pytest

from test_archive_commit import pair
from white_list_archive.acquisition import reuse_decision as d
from white_list_archive.acquisition.reuse_profile import profile_reuse
from white_list_archive.publishing.frozen_release import configuration_sha256

REV = "a"*40
DAY = date(2026, 9, 8)


@pytest.fixture
def case(pair):
    base, _, registry, _ = pair
    trial = dict(base, trial={"review_document": "docs/sources/sample.md"}, robot_revision="d"*40)
    profile = profile_reuse(registry, trial["changes"])
    policy = d.policy_template(trial, profile)
    policy.update(decision="approved", approved_on="2026-09-08", valid_until="2026-09-30")
    for k in policy["evidence_sha256"]:
        policy["evidence_sha256"][k] = hashlib.sha256(f"synthetic evidence document {k}".encode()).hexdigest()
    return trial, profile, policy


def render(case, *, today=DAY, revision=REV):
    trial, profile, policy = case
    return d.render_approved(trial, revision, profile, policy, today=today)


def test_draft_is_inert_even_when_the_aggregate_profile_is_verified(case):
    trial, profile, _ = case
    draft = d.policy_template(trial, profile)
    assert draft["decision"] == "pending" and draft["approved_on"] is draft["valid_until"] is None
    assert draft["valid_from"] == "2026-09-07"
    assert set(draft["evidence_sha256"].values()) == {None}
    assert not profile["publication_approved"] and profile["review_required"]
    with pytest.raises(ValueError):
        render((trial, profile, draft))


def test_exact_finite_document_is_stable_and_omits_private_material(case, capsys):
    trial, profile, policy = case
    before = deepcopy(case)
    body = render(case)
    assert body == render(case, today="2026-09-30")
    assert body == render(json.loads(json.dumps(case, sort_keys=True)))
    assert case == before
    assert f"auto.review_policy_sha256={configuration_sha256(policy)}" in body.splitlines()
    assert f"auto.review_profile_sha256={configuration_sha256(profile)}" in body.splitlines()
    assert f"trial_sha256={configuration_sha256(trial)}" in body and f"trial_revision={REV}" in body
    for record in trial["changes"].values():
        assert f"records_sha256={record['records_sha256']}" in body
    assert [line for line in body.splitlines() if line.startswith("review.")] == [
        "review.purpose=yes", "review.legal_basis=yes", "review.identifier_necessity=yes",
        "review.retention=yes", "review.transparency_and_rights=yes", "review.distribution_approved=yes"]
    assert not any(token in body for token in (
        "EXAMPLE COMPANY", "01234567890", "https:", *policy["evidence_sha256"].values()))
    assert capsys.readouterr() == ("", "")


def test_a_subsequent_covered_edition_needs_its_own_document(case):
    original = render(case)
    trial, _, policy = case
    source = trial["config"]["sources"][0]
    changed = trial["changes"][source["source_key"]]
    source.update(reference_date="2026-09-11", sha256="d"*64)
    changed.update(reference_date="2026-09-11", sha256="d"*64, records_sha256="b"*64)
    body = render(case, today="2026-09-11", revision="c"*40)
    assert body != original and "b"*64 in body and "c"*40 in body
    assert configuration_sha256(policy) in body and configuration_sha256(policy) in original
    with pytest.raises(ValueError):
        render(case, today="2026-09-10")


@pytest.mark.parametrize("kind", d.EVIDENCE)
def test_every_evidence_document_is_required(case, kind):
    case[2]["evidence_sha256"][kind] = None
    with pytest.raises(ValueError):
        render(case)


@pytest.mark.parametrize("field,value", [
    ("decision", "withdrawn"), ("approved_on", "2026-09-09"), ("valid_from", "2026-09-08"),
    ("valid_until", "2026-09-07"), ("approved_on", "20260908"), ("approved_on", True),
    ("valid_from", "2026-02-29"), ("schema_version", True), ("extra", True),
    ("field_contract_sha256", "d"*64), ("source_scope_sha256", "b"*64),
    ("channels", ["consultation"]), ("channels", [*d.CHANNELS, "extra"]),
])
def test_damaged_outdated_incomplete_or_expanded_policy_fails(case, field, value):
    case[2][field] = value
    with pytest.raises(ValueError):
        render(case)


@pytest.mark.parametrize("field", [
    "authority_key", "register_key", "population_scope", "source_page_url", "resource_url", "parser",
    "parser_version", "source_count", "source_key", "bundle_member", "contract",
])
def test_scope_and_contract_cannot_drift(case, field, monkeypatch):
    trial, profile, policy = case
    sources = trial["config"]["sources"]
    source = sources[0]
    key = source["source_key"]
    if field == "parser_version":
        trial["parser_versions"][key] = "2"
    elif field == "source_count":
        sources.append(deepcopy(source))
    elif field == "source_key":
        source["source_key"] = "elsewhere"
        for k in ("changes", "parser_versions"):
            trial[k]["elsewhere"] = trial[k].pop(key)
    elif field == "bundle_member":
        source["resources"] = {"first": dict(resource_url=source.pop("resource_url"), sha256="b"*64)}
        source["sha256"] = trial["changes"][key]["sha256"] = d._bundle_digest({"first": "b"*64})
        policy["source_scope_sha256"] = d.policy_template(trial, profile)["source_scope_sha256"]
        render(case)
        source["resources"]["first"]["resource_url"] = "https://example.test/unreviewed"
    elif field == "contract":
        monkeypatch.setattr(d.contract, "SOURCE_FIELDS", d.contract.SOURCE_FIELDS | {"new_text"})
    elif field == "parser":
        source[field] = trial["changes"][key][field] = "other_parser"
    elif field == "population_scope":
        source[field] = "listed_and_applicant"
    else:
        source[field] += "-other"
    with pytest.raises(ValueError):
        render(case)


@pytest.mark.parametrize("bad", [
    "unknown_status", "new_status", "extra_counter", "counter_type", "missing_counter",
    "breach", "extra_status", "duplicate_status", "missing_status", "unexpected_decision",
    "wrong_version", "false_evidence", "untrusted_field", "bad_revision",
])
def test_unexpected_content_and_limit_breaches_are_not_echoed(case, bad, capsys):
    trial, profile, policy = case
    ceilings = policy["max_counts"]
    statuses = policy["allowed_statuses"]
    key = next(iter(statuses))
    private = "private@example.test"
    revision = REV
    if bad == "unknown_status":
        statuses[key] = ["other_or_unknown"]
    elif bad == "new_status":
        statuses[key] = ["expired_observed"]
    elif bad == "extra_counter":
        ceilings[private] = 0
    elif bad == "counter_type":
        ceilings["rows"] = True
    elif bad == "missing_counter":
        del ceilings["contact_clue_rows"]
    elif bad == "breach":
        profile["counts"].update(contact_clue_rows=1, additional_review_rows=1)
    elif bad == "extra_status":
        statuses[private] = ["pending"]
    elif bad == "duplicate_status":
        statuses[key] *= 2
    elif bad == "missing_status":
        del statuses[key]
    elif bad == "unexpected_decision":
        profile["publication_approved"] = True
    elif bad == "wrong_version":
        profile["schema_version"] = True
    elif bad == "false_evidence":
        policy["evidence_sha256"]["controller"] = "0"*64
    elif bad == "untrusted_field":
        trial["changes"][key]["records_sha256"] = private
    else:
        revision = private
    with pytest.raises(ValueError, match="No current") as exc:
        render(case, revision=revision)
    assert private not in str(exc.value) and capsys.readouterr() == ("", "")
