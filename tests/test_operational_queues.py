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


def test_source_only_push_uses_one_robot_triggered_attempt(monkeypatch):
    import json
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/project")
    monkeypatch.setenv("SOURCE_RUN", "20")
    push = dict(path=".github/workflows/" + ops.WORKFLOW, head_branch="main",
                event="push", head_repository={"full_name": "owner/project"},
                status="completed", id=20, run_attempt=1, head_sha="a" * 40)
    sweep = dict(push, event="workflow_run", id=19, head_sha="b" * 40)
    api = Mock(side_effect=[json.dumps(push), json.dumps({"workflow_runs": [sweep]})])
    compatible = Mock()
    monkeypatch.setattr(ops, "api", api)
    monkeypatch.setattr(ops, "require_compatible_inputs", compatible)
    assert ops.select_transform() == sweep
    assert "event=workflow_run" in api.call_args_list[1].args[0]
    compatible.assert_called_once_with(sweep)

    # A robot-triggered source remains pinned, even if its reports fail.
    api.side_effect = [json.dumps(sweep)]
    api.reset_mock()
    assert ops.select_transform() == sweep
    api.assert_called_once_with("runs/20")


def test_queue_push_or_dispatch_requires_robot_trigger_and_compatible_inputs(monkeypatch):
    import json
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/project")
    monkeypatch.delenv("SOURCE_RUN", raising=False)
    sweep = dict(path=".github/workflows/" + ops.WORKFLOW, head_branch="main",
                 event="workflow_run", head_repository={"full_name": "owner/project"},
                 status="completed", id=19, run_attempt=1, head_sha="b" * 40)
    api = Mock(return_value=json.dumps({"workflow_runs": [sweep]}))
    monkeypatch.setattr(ops, "api", api)
    compatible = Mock(side_effect=ValueError("Changed refresh inputs"))
    monkeypatch.setattr(ops, "require_compatible_inputs", compatible)
    with pytest.raises(ValueError, match="Changed refresh inputs"):
        ops.select_transform()
    compatible.assert_called_once_with(sweep)
    api.return_value = json.dumps({"workflow_runs": [dict(sweep, event="push")]})
    with pytest.raises(ValueError, match="Expected robot-triggered transform"):
        ops.select_transform()


def test_blocked_stage_reports_guard_message(capsys):
    ops.report_blocked("refresh", ValueError("Changed refresh inputs"))
    assert "refresh blocked ValueError Changed refresh inputs" in capsys.readouterr().out


def test_compatible_inputs_require_ancestor_and_unchanged_review_paths(monkeypatch):
    run = {"head_sha": "b" * 40}
    execute = Mock(side_effect=[SimpleNamespace(returncode=0), SimpleNamespace(returncode=1)])
    monkeypatch.setattr(ops.subprocess, "run", execute)
    with pytest.raises(ValueError, match="Changed refresh inputs"):
        ops.require_compatible_inputs(run)
    commands = [c.args[0] for c in execute.call_args_list]
    assert commands[0] == ["git", "merge-base", "--is-ancestor", run["head_sha"], "HEAD"]
    assert "data" in commands[1] and "src" in commands[1] and "scripts" in commands[1]
    execute.reset_mock()
    execute.side_effect = [SimpleNamespace(returncode=0)] * 2
    ops.require_compatible_inputs(run)
    assert execute.call_count == 2
