"""Only one trusted transform attempt may supply both reports."""
import importlib.util
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

spec = importlib.util.spec_from_file_location("ops_runner", "scripts/operational_queues.py")
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)


def test_pinned_jobs(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/project")
    run = dict(path=".github/workflows/" + ops.WORKFLOW, head_branch="main", event="schedule",
               head_repository={"full_name": "owner/project"}, status="completed",
               id=10, run_attempt=2, head_sha="abc")
    jobs = b'{"jobs":[{"id":1,"name":"transform (0)","head_sha":"abc"},{"id":2,"name":"transform (1)","head_sha":"abc"}]}'
    api = Mock(side_effect=[jobs, b"one", b"two"] * 2)
    monkeypatch.setattr(ops, "api", api)
    evidence = Mock(return_value=(None, "current"))
    monkeypatch.setitem(sys.modules, "prepare_refresh_trial", SimpleNamespace(evidence=evidence))
    with pytest.raises(ValueError):
        ops.jobs_for(dict(run, head_branch="other"), "current")
    api.assert_not_called()
    with pytest.raises(ValueError):
        ops.jobs_for(run, "stale")
    assert ops.jobs_for(run, "current")[1] == "current"
    assert api.call_args_list[0].args[0] == "runs/10/attempts/2/jobs?per_page=100"
    evidence.assert_called_with("one", "two")


def test_potenza_draft_requires_current_verified_pair(monkeypatch):
    from pathlib import Path
    import json
    from hashlib import sha256

    def digest(value):
        return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                 separators=(",", ":")).encode()).hexdigest()

    def trial(day):
        return json.loads(Path(f"data/publication/archive_trials/potenza-2026-12-{day}.json").read_bytes())

    previous, expected = trial(13), trial(16)
    old = previous["config"]["sources"][0]
    queue = SimpleNamespace(comparison_trial=lambda _: previous, comparable=lambda *_: old)
    monkeypatch.setitem(sys.modules, "prepare_refresh_trial", SimpleNamespace(queue=queue, digest=digest))
    key = "potenza-combined"
    target = expected["config"]["sources"][0]
    national = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())
    state = {"robots": {"potenza": {"resources": {old["resource_url"]: {"sha256": target["sha256"]}}}}}
    selector = {"release_tag": "test"}
    inputs = (None, expected["robot_revision"], state, national, selector)
    sig = dict(independently_verified_receipts=2, publication_approved=False, parser_revision="potenza_combined@2",
               official_edition_date_verified=False, observed_on=target["reference_date"],
               source_sha256=target["sha256"], semantic_sha256=target["semantic_sha256"],
               public_records_sha256=expected["changes"][key]["records_sha256"])
    entry = dict(state="review_changed_records", baseline_date=old["reference_date"], observations=1063,
                 physical_reconciled=True, next_trial_signatures=sig, physical_census=dict(
                     complete=True, observations=1063, physical_rows=1063, **expected["changes"][key]["statuses"]))
    summary = dict(selector="test", revision=inputs[1], report_verified=True,
                   selected_refresh=dict(trial_comparisons={key: entry}))
    draft = ops.potenza_draft(summary, inputs)
    assert draft["config"]["sources"] == [target]
    assert draft["changes"] == expected["changes"]
    assert draft["trial"]["baseline_manifest_sha256"] == digest(selector)
    for field, value in [("independently_verified_receipts", 1), ("publication_approved", True),
                         ("observed_on", old["reference_date"]), ("source_sha256", old["sha256"])]:
        before = sig[field]
        sig[field] = value
        with pytest.raises(ValueError):
            ops.potenza_draft(summary, inputs)
        sig[field] = before
