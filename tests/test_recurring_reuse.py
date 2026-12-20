"""Old committed evidence remains inert. All approval and withdrawal scenarios use fictional records."""
from copy import deepcopy
from datetime import date
import json
from pathlib import Path

import pytest

from test_archive_commit import pair
from test_reuse_decision import case, DAY, REV
from test_reuse_sheet import make_summary
from white_list_archive.acquisition import reuse_decision as d, reuse_sheet as sheets, reuse_queue as queue


def previous(stem):
    trial = json.loads(sheets.trial_path(stem).read_bytes())
    proof = json.loads((Path("docs/publication/riuso") / stem / "verifica.json").read_bytes())
    sheets.draft(trial, proof)
    return trial, proof["reuse_evidence"]["profile"]


@pytest.mark.parametrize("name,first,last", [
    ("biella", "04", "14"), ("como", "01", "15"), ("potenza", "13", "16"), ("taranto", "11", "18")
])
def test_two_actual_rehearsals_per_family_share_only_a_pending_scope(name, first, last):
    drafts = []
    for day in (first, last):
        trial, profile = previous(f"{name}-2026-12-{day}")
        saved = deepcopy(trial)
        draft = d.recurring_template(trial, profile)
        drafts.append(draft)
        assert draft["decision"] == "pending" and not any(draft["evidence_sha256"].values())
        assert draft["source_scope_sha256"] != d.policy_template(trial, profile)["source_scope_sha256"]
        assert trial == saved
        with pytest.raises(ValueError):
            d.render_approved(trial, REV, profile, draft, today="2026-12-18")
    assert drafts[0]["source_scope_sha256"] == drafts[1]["source_scope_sha256"]
    assert drafts[0]["max_counts"] != drafts[1]["max_counts"]


@pytest.mark.parametrize("bad", ["day", "basis", "scope", "register", "parser", "sector", "negative", "bool"])
def test_narrow_exceptions_require_the_exact_method_and_bound_sector_counts(bad):
    trial, profile = previous("potenza-2026-12-16" if bad in ("day", "basis") else "biella-2026-12-14")
    s = trial["config"]["sources"][0]
    if bad == "day":
        s["last_source_update"] = "2026-12-13"
    elif bad == "basis":
        s["last_source_update_basis"] = s["last_source_update_basis"].replace("16 December", "15 December")
    elif bad == "parser":
        s["parser"] = trial["changes"][s["source_key"]]["parser"] = "elsewhere"
    elif bad == "scope":
        s["population_scope"] = "applicant"
    elif bad == "register":
        s["register_key"] = "elsewhere"
    else:
        s["expected_sector_rows"] = {"sector": None, "negative": -1, "bool": True}[bad]
    with pytest.raises(ValueError):
        d.recurring_template(trial, profile)


@pytest.fixture
def sample(case, tmp_path, monkeypatch):
    trial, profile, old = case
    for s in trial["config"]["sources"]:
        s.update(last_source_update=s["reference_date"], last_source_update_basis="Synthetic page check")
    policy = d.recurring_template(trial, profile)
    for k in ("decision", "approved_on", "valid_until", "evidence_sha256"):
        policy[k] = old[k]
    monkeypatch.chdir(tmp_path)
    sheets.POLICIES.mkdir(parents=True)
    file = sheets.POLICIES / (policy["source_scope_sha256"] + ".json")
    file.write_text(sheets.encoded(policy))
    return trial, profile, policy, file


def test_new_evidence_receives_an_exact_proposal_and_revocation_invalidates_it(sample, pair):
    trial, profile, policy, path = sample
    proof = sheets.receipt(trial, make_summary(trial, profile), sheets.RUN + "1")
    doc, request = sheets.proposal("example", trial, proof, today=DAY)
    marker = request["archive_delivery"]
    sheets.recheck(trial, marker, doc.encode(), registry=pair[2], today=DAY)
    newer = deepcopy(trial)
    s = newer["config"]["sources"][0]
    s.update(reference_date="2026-09-10", last_source_update="2026-09-10", sha256="d"*64)
    newer["changes"][s["source_key"]].update(reference_date=s["reference_date"], sha256=s["sha256"],
                                             records_sha256="b"*64)
    later = sheets.receipt(newer, make_summary(newer, profile), sheets.RUN + "2")
    fresh, _ = sheets.proposal("later", newer, later, today="2026-09-10")
    assert doc != fresh and "b"*64 in fresh
    with pytest.raises(ValueError):
        sheets.recheck(newer, marker, doc.encode(), today="2026-09-10")
    with pytest.raises(ValueError):
        sheets.proposal("later", newer, later, today="2026-10-01")
    path.unlink()
    assert sheets.proposal("later", newer, later, today="2026-09-10") is None
    with pytest.raises(ValueError):
        sheets.recheck(trial, marker, doc.encode(), today=DAY)


@pytest.mark.parametrize("bad", ["scope", "count", "status", "evidence", "extra", "url", "ambiguous", "null", "symlink"])
def test_never_fall_back_to_another_policy_or_another_source(sample, bad):
    trial, profile, policy, path = sample
    if bad == "scope":
        policy["source_scope_sha256"] = "1"*64
    elif bad == "count":
        policy["max_counts"]["rows"] = 1
    elif bad == "status":
        policy["allowed_statuses"]["taranto-listed"] = ["other_or_unknown"]
    elif bad == "evidence":
        policy["evidence_sha256"]["source_reuse"] = None
    elif bad == "extra":
        policy["max_sector_rows"]["taranto-listed"] = 1
    elif bad == "url":
        trial["config"]["sources"][0]["resource_url"] += "/other"
    else:
        other = d.policy_template(trial, profile)
        record = sheets.POLICIES / (other["source_scope_sha256"] + ".json")
        if bad == "symlink":
            record.symlink_to("missing")
        else:
            record.write_text(sheets.encoded(other if bad == "ambiguous" else None))
    path.write_text(sheets.encoded(policy))
    proof = sheets.receipt(trial, make_summary(trial, profile), sheets.RUN + "1")
    if bad == "url":
        assert sheets.proposal("sample", trial, proof, today=DAY) is None
    else:
        with pytest.raises(ValueError):
            sheets.proposal("sample", trial, proof, today=DAY)


def test_separate_physical_ceiling_is_enforced_on_both_series(sample):
    trial, profile, policy, path = sample
    for source in trial["config"]["sources"]:
        key = source["source_key"]
        target = key.replace("taranto", "biella")
        parser = source["parser"].replace("taranto", "biella")
        source.update(source_key=target, parser=parser, authority_key="biella", register_key="biella-ordinary",
                      expected_sector_rows=3)
        trial["changes"][target] = dict(trial["changes"].pop(key), parser=parser)
        trial["parser_versions"][target] = trial["parser_versions"].pop(key)
    approved = d.recurring_template(trial, profile)
    for k in ("decision", "approved_on", "valid_until", "evidence_sha256"):
        approved[k] = policy[k]
    for s in trial["config"]["sources"]:
        s["expected_sector_rows"] = 2
        d.render_approved(trial, REV, profile, approved, today=DAY)
        for limit in (4, True, 0):
            s["expected_sector_rows"] = limit
            with pytest.raises(ValueError):
                d.render_approved(trial, REV, profile, approved, today=DAY)
        s["expected_sector_rows"] = 3


def test_queue_respects_the_latest_dates_and_keeps_drafts_separate(sample, monkeypatch, tmp_path, capsys):
    trial, profile, policy, path = sample
    root = sheets.ROOT
    selector = {"schema_version": 1}
    config = deepcopy(trial["config"])
    for s in config["sources"]:
        s["reference_date"] = "2026-09-01"
    trial["trial"].update(baseline_manifest_sha256=sheets.digest(selector),
                          source_config_sha256=sheets.digest(trial["config"]))
    (root / "public_snapshot.json").write_text(sheets.encoded(selector))
    (root / "multi_prefecture_pilot.json").write_text(sheets.encoded(config))
    stem = "taranto-example"
    target = sheets.trial_path(stem)
    target.parent.mkdir()
    target.write_text(sheets.encoded(trial))
    proof = sheets.receipt(trial, make_summary(trial, profile), sheets.RUN + "1")
    sheet, original = sheets.draft(trial, proof)
    dest = Path("docs/publication/riuso") / stem
    dest.mkdir(parents=True)
    (dest / "verifica.json").write_text(sheets.encoded(proof))
    (dest / "scheda.md").write_text(sheet)
    (dest / "proposta.json").write_text(sheets.encoded(original))
    monkeypatch.setattr(queue, "_pinned", lambda p, r: None)
    out = tmp_path / "separate"
    report = queue.inspect_queue(today=DAY, output=out)
    assert report["states"]["taranto"] == "proposal_for_review"
    assert report["states"]["biella"] == "unverified"
    assert report["approvals"] == report["publications"] == 0
    impact = json.loads((out / "impact/taranto.json").read_bytes())
    assert impact["comparison"] == "first_documented_profile"
    assert impact["review_required"] and impact["publication_approved"] is False
    assert "policy" not in impact and "changes" not in impact
    assert not (out / "impact/biella.json").exists()
    assert queue.inspect_queue(today=DAY) == report
    out = out / "proposal_for_review"
    assert len(list(out.rglob("*.*"))) == 2
    existing = root / "archive_replay_requests" / (stem + ".json")
    existing.parent.mkdir()
    existing.write_bytes(next(out.rglob("*.json")).read_bytes())
    review = Path(json.loads(existing.read_bytes())["publication"]["review_document"])
    review.parent.mkdir(parents=True)
    review.write_bytes(next(out.rglob("*.md")).read_bytes())
    assert queue.inspect_queue(today=DAY)["states"]["taranto"] == "request_exists"
    review.write_bytes(review.read_bytes() + b" ")
    assert queue.inspect_queue(today=DAY)["states"]["taranto"] == "replacement_for_review"
    review.write_bytes(next(out.rglob("*.md")).read_bytes())
    policy["valid_until"] = "2026-09-28"
    path.write_text(sheets.encoded(policy))
    revised = tmp_path / "revised"
    assert queue.inspect_queue(today=DAY, output=revised)["states"]["taranto"] == "replacement_for_review"
    assert next(revised.rglob("*.md")).read_bytes() != review.read_bytes()
    assert next((revised / "replacement_for_review").rglob("*.json")).read_bytes() != existing.read_bytes()
    assert queue.inspect_queue(today=date(2026, 10, 1))["states"]["taranto"] == "decision_review"
    path.unlink()
    assert queue.inspect_queue(today=DAY)["states"]["taranto"] == "decision_review"
    existing.unlink()
    out = tmp_path / "next"
    assert queue.inspect_queue(today=DAY, output=out)["states"]["taranto"] == "controller_review"
    pending, = (out / "controller_review").rglob("*.*")
    assert json.loads((out / "impact/taranto.json").read_bytes()) == impact
    assert pending.name.endswith(".pending.json") and json.loads(pending.read_bytes())["decision"] == "pending"
    with pytest.raises(FileExistsError):
        queue.inspect_queue(today=DAY, output=out)
    other = sheets.trial_path("taranto-other")
    other.write_bytes(target.read_bytes())
    assert queue.inspect_queue(today=DAY)["states"]["taranto"] == "unverified"
    for row in trial["changes"].values():
        row["reference_date"] = "2026-09-08"
    other.write_text(sheets.encoded(trial))
    assert queue.inspect_queue(today=DAY)["states"]["taranto"] == "assessment_required"
    (root / "public_snapshot.json").write_text("{}")
    assert queue.inspect_queue(today=DAY)["states"]["taranto"] == "replay_required"
    assert not capsys.readouterr().out


@pytest.mark.parametrize("name,first,last", [
    ("biella", "04", "14"), ("como", "01", "15"), ("potenza", "13", "16"), ("taranto", "11", "18")
])
def test_private_impact_uses_verified_profiles_and_only_aggregate_fields(name, first, last, monkeypatch):
    # Work with just these two documented trials, independent of later deposits.
    monkeypatch.setattr(queue, "_pinned", lambda path, revision: None)
    candidates = [item for item in queue._trials(name)
                  if item[0].stem in {f"{name}-2026-12-{day}" for day in (first, last)}]
    assert len(candidates) == 2
    path, trial, days = queue._latest(candidates)
    proof, template = queue._verified(path, trial)
    report = queue._impact(candidates, path, days, template)
    _, baseline = previous(f"{name}-2026-12-{first}")
    assert report["comparison"] == "last_documented_profile"
    assert report["counts"] == {"rows": proof["reuse_evidence"]["profile"]["rows"],
                                **proof["reuse_evidence"]["profile"]["counts"]}
    assert report["previous_counts"] == {"rows": baseline["rows"], **baseline["counts"]}
    assert report["changes"] == {k: v - report["previous_counts"][k] for k, v in report["counts"].items()}
    assert set(report) == {"schema_version", "review_required", "publication_approved", "comparison",
                           "current_dates", "counts", "previous_dates", "previous_counts", "changes",
                           "trials_without_profile_folder", "increased_shares", "status_sets_changed"}
    assert report["publication_approved"] is False and report["review_required"] is True
    assert set(report["increased_shares"]) <= sheets.LABELS.keys()
    if name == "como":
        # Equal absolute counts can still represent a greater share of a smaller edition.
        assert report["changes"]["malformed_date_rows"] == 0
        assert "malformed_date_rows" in report["increased_shares"]
    if name == "taranto":
        assert len(set(report["current_dates"].values())) == 2
    with pytest.raises(ValueError):
        d.render_approved(trial, REV, proof["reuse_evidence"]["profile"], report, today="2026-12-18")


def test_private_comparison_never_falls_back_to_an_older_profile(monkeypatch, capsys):
    candidates = [item for item in queue._trials("taranto")
                  if item[0].stem in {"taranto-2026-12-11", "taranto-2026-12-18"}]
    candidates.append((sheets.trial_path("taranto-unassessed-fixture"), {},
                       {key: date(2026, 12, 16) for key in candidates[0][2]}))
    path, trial, days = queue._latest(candidates)
    monkeypatch.setattr(queue, "_pinned", lambda path, revision: None)
    _, template = queue._verified(path, trial)
    report = queue._impact(candidates, path, days, template)
    assert report["trials_without_profile_folder"] == 1
    assert set(report["previous_dates"].values()) == {"2026-12-11"}
    altered = dict(template, source_scope_sha256="b" * 64)
    changed = queue._impact(candidates, path, days, altered)
    assert changed["comparison"] == "scope_changed" and "changes" not in changed
    prior = next(item for item in candidates if item[0].stem.endswith("-11"))
    duplicate = queue._impact([*candidates, prior], path, days, template)
    assert duplicate["comparison"] == "baseline_unverified" and "changes" not in duplicate

    def reject(path, revision):
        raise ValueError("private diagnostic")

    monkeypatch.setattr(queue, "_pinned", reject)
    broken = queue._impact(candidates, path, days, template)
    assert broken["comparison"] == "baseline_unverified" and "changes" not in broken
    assert "private diagnostic" not in str(broken)
    assert not capsys.readouterr().out


def test_same_date_correction_requires_variant_review_without_selecting_or_proposing(monkeypatch):
    candidates = [item for item in queue._trials("taranto")
                  if item[0].stem in {"taranto-2026-12-18",
                                      "taranto-2026-12-18-rcb6684e66ff7aa35"}]
    assert len(candidates) == 2
    monkeypatch.setattr(queue, "_trials", lambda authority: candidates)
    # The existing proof tests isolate the real git ancestry gate in this way.
    monkeypatch.setattr(queue, "_pinned", lambda path, revision: None)
    selector = json.loads((sheets.ROOT / "public_snapshot.json").read_bytes())
    config = json.loads((sheets.ROOT / "multi_prefecture_pilot.json").read_bytes())
    impact = {}
    state, files = queue._assess("taranto", date(2026, 12, 19), selector, config, impact=impact)
    assert state == "variant_review" and not impact
    assert set(files) == {"variant-review.json"}
    report = json.loads(files["variant-review.json"])
    assert report["publication_approved"] is False and report["review_required"]
    assert set(report["dates"].values()) == {"2026-12-16", "2026-12-18"}
    assert sorted(item["counts"]["rows"] for item in report["variants"]) == [627, 628]
    assert len({item["trial_sha256"] for item in report["variants"]}) == 2
    assert all(type(item["baseline_matches_selector"]) is bool for item in report["variants"])
    # Neither a date tie nor the private report grants an automatic choice.
    with pytest.raises(ValueError):
        queue._latest(candidates)
    def reject(path, trial):
        raise ValueError("Unverified proof")
    monkeypatch.setattr(queue, "_verified", reject)
    with pytest.raises(ValueError):
        queue._assess("taranto", date(2026, 12, 19), selector, config)
    with pytest.raises(ValueError):
        queue._variant_report(candidates, selector, date(2026, 12, 17))

def test_baseline_only_replay_needs_its_own_receipt_and_is_not_a_new_edition(sample, monkeypatch):
    trial, profile, _, policy_file = sample
    policy_file.unlink()
    selector = {"schema_version": 1}
    config = deepcopy(trial["config"])
    for source in config["sources"]:
        source["reference_date"] = "2026-09-01"
    trial["trial"].update(baseline_manifest_sha256=sheets.digest(selector),
                          source_config_sha256=sheets.digest(trial["config"]))
    previous_trial = deepcopy(trial)
    previous_trial["trial"]["baseline_manifest_sha256"] = "a" * 64
    old = sheets.trial_path("taranto-prior-baseline")
    new = sheets.trial_path("taranto-current-baseline")
    old.parent.mkdir()
    old.write_text(sheets.encoded(previous_trial))
    new.write_text(sheets.encoded(trial))
    monkeypatch.setattr(queue, "_pinned", lambda path, revision: None)

    def assess_file(path, value, job):
        proof = sheets.receipt(value, make_summary(value, profile), sheets.RUN + job)
        sheet, template = sheets.draft(value, proof)
        folder = Path("docs/publication/riuso") / path.stem
        folder.mkdir(parents=True)
        (folder / "verifica.json").write_text(sheets.encoded(proof))
        (folder / "scheda.md").write_text(sheet)
        (folder / "proposta.json").write_text(sheets.encoded(template))
        return folder / "verifica.json"

    prior_proof = assess_file(old, previous_trial, "1")
    assert queue._assess("taranto", DAY, selector, config) == ("assessment_required", None)
    assess_file(new, trial, "2")
    impact = {}
    state, files = queue._assess("taranto", DAY, selector, config, impact=impact)
    assert state == "controller_review"
    assert set(files) == {new.stem + ".pending.json"}
    assert json.loads(next(iter(files.values())))["decision"] == "pending"
    assert impact["comparison"] == "first_documented_profile"
    assert impact["publication_approved"] is False
    assert queue._assess("taranto", DAY, {"schema_version": 2}, config) == ("replay_required", None)

    # A same-date documentary correction must still surface as a separate
    # variant even after the earlier edition has a verified national replay.
    corrected = deepcopy(trial)
    source = corrected["config"]["sources"][0]
    source["sha256"] = "e" * 64
    corrected["changes"][source["source_key"]].update(sha256=source["sha256"], records_sha256="f" * 64)
    corrected["trial"]["source_config_sha256"] = sheets.digest(corrected["config"])
    variant = sheets.trial_path("taranto-correction")
    variant.write_text(sheets.encoded(corrected))
    assess_file(variant, corrected, "3")
    state, files = queue._assess("taranto", DAY, selector, config)
    assert state == "variant_review"
    report = json.loads(files["variant-review.json"])
    assert len(report["variants"]) == 2 and report["publication_approved"] is False
    assert all(item["baseline_matches_selector"] for item in report["variants"])
    variant.unlink()

    # With a genuinely later edition, the two historical replay files must
    # yield one previous documented profile, not an ambiguous impact baseline.
    newer = deepcopy(trial)
    for index, source in enumerate(newer["config"]["sources"]):
        source.update(reference_date=DAY.isoformat(), last_source_update=DAY.isoformat(),
                      sha256=str(index + 1) * 64)
        newer["changes"][source["source_key"]].update(
            reference_date=DAY.isoformat(), sha256=source["sha256"], records_sha256=str(index + 3) * 64)
    newer["trial"]["source_config_sha256"] = sheets.digest(newer["config"])
    later = sheets.trial_path("taranto-later-edition")
    later.write_text(sheets.encoded(newer))
    assess_file(later, newer, "4")
    impact = {}
    state, _ = queue._assess("taranto", DAY, selector, config, impact=impact)
    assert state == "controller_review"
    assert impact["comparison"] == "last_documented_profile"
    assert impact["previous_counts"] == impact["counts"]
    assert not any(impact["changes"].values())
    later.unlink()

    verified = queue._verified

    def different_profile(path, value):
        proof, template = verified(path, value)
        return (dict(proof, reuse_sha256="b" * 64) if path == old else proof), template

    monkeypatch.setattr(queue, "_verified", different_profile)
    with pytest.raises(ValueError):
        queue._assess("taranto", DAY, selector, config)
    monkeypatch.setattr(queue, "_verified", verified)

    # A same-baseline duplicate, different original context or missing predecessor
    # proof never turns a tie into a current selection.
    duplicate = sheets.trial_path("taranto-duplicate")
    duplicate.write_bytes(new.read_bytes())
    with pytest.raises(ValueError):
        queue._assess("taranto", DAY, selector, config)
    duplicate.unlink()
    changed = deepcopy(previous_trial)
    changed["robot_revision"] = "b" * 40
    old.write_text(sheets.encoded(changed))
    with pytest.raises(ValueError):
        queue._assess("taranto", DAY, selector, config)
    old.write_text(sheets.encoded(previous_trial))
    prior_proof.unlink()
    with pytest.raises(ValueError):
        queue._assess("taranto", DAY, selector, config)

