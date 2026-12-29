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
    import json
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/project")
    run = dict(path=".github/workflows/" + ops.WORKFLOW, head_branch="main", event="schedule",
               head_repository={"full_name": "owner/project"}, status="completed",
               id=10, run_attempt=2, head_sha="abc")
    jobs = json.dumps({"jobs": [
        dict(id=i+1, name=f"transform ({i})", head_sha="abc", run_attempt=2,
             conclusion="failure", steps=[dict(name=name, conclusion="success")])
        for i, name in enumerate(("Prepare first editions independently of analytical storage",
                                  "Prepare bounded archived release-readiness metadata (no approval)"))
    ]})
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
    monkeypatch.setenv("SOURCE_RUN", "19")
    api.side_effect = [json.dumps(sweep)]
    api.reset_mock()
    assert ops.select_transform() == sweep
    api.assert_called_once_with("runs/19")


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


def test_blocked_stage_reports_only_known_guards(capsys):
    ops.report_blocked("refresh", ValueError("Changed refresh inputs"))
    ops.report_blocked("national", ValueError("Live national register mismatch"))
    ops.report_blocked("reuse", ValueError("Changed refresh inputs\nprivate-row"))
    ops.report_blocked("coverage", KeyError("https://example.test/secret"))
    ops.report_blocked("refresh", RuntimeError("Stale robot state", "secret"))
    assert capsys.readouterr().out.splitlines() == [
        "refresh blocked ValueError Changed refresh inputs",
        "national blocked ValueError Live national register mismatch",
        "reuse blocked ValueError unclassified",
        "coverage blocked KeyError unclassified",
        "refresh blocked RuntimeError unclassified",
    ]


def test_no_completed_robot_run_and_stale_shard_stop_before_log_access(monkeypatch):
    import json
    monkeypatch.delenv("SOURCE_RUN", raising=False)
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/project")
    api = Mock(return_value=b'{"workflow_runs":[]}')
    monkeypatch.setattr(ops, "api", api)
    with pytest.raises(ValueError, match="No completed robot transform"):
        ops.select_transform()
    run = dict(path=".github/workflows/" + ops.WORKFLOW, head_branch="main", event="workflow_run",
               head_repository={"full_name": "owner/project"}, status="completed",
               id=10, run_attempt=2, head_sha="abc")
    api.reset_mock()
    api.return_value = json.dumps({"jobs": [
        {"id": 1, "name": "transform (0)", "head_sha": "abc", "run_attempt": 1},
        {"id": 2, "name": "transform (1)", "head_sha": "abc", "run_attempt": 2},
    ]})
    with pytest.raises(ValueError, match="Missing or ambiguous transform job"):
        ops.jobs_for(run, "current")
    api.assert_called_once_with("runs/10/attempts/2/jobs?per_page=100")


def test_national_queue_verifies_both_exports_before_splitting_archive_gaps(monkeypatch):
    # Keep this offline even in authenticated shells. Rollout retries are tested separately.
    monkeypatch.delenv("GH_TOKEN", raising=False)
    import json
    from pathlib import Path
    from white_list_archive.publishing.presences import exports

    monkeypatch.syspath_prepend("scripts")
    import verify_documentary_publication as documentary

    expected = exports(Path("data/publication"))
    rows = json.loads(expected["presenze.json"])
    robots = json.loads(Path("data/source_registry/prefecture_robots.json").read_bytes())["robots"]
    archive = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    all_keys = {r["authority_key"] for r in robots}
    national = {r["authority_key"] for r in rows["series"]}
    selected = {r["authority_key"] for r in archive}
    calls = []

    def fetch(url, size):
        assert url.startswith(ops.public_snapshot.PAGES_URL + "data/")
        name = url.partition("?")[0].split("/")[-1]
        assert len(expected[name]) == size
        calls.append(name)
        return expected[name]

    monkeypatch.setattr(documentary, "download", fetch)
    queue = ops.verify_national()
    assert sorted(calls) == ["presenze.csv", "presenze.json"]
    assert queue["national_presences_verified"]["total"] == rows["total"]
    assert queue["delivery_credit"] is None
    review = queue["mapping_review"]
    ledger = json.loads(Path("data/monitoring/source_population_evidence.json").read_bytes())
    inventoried = {s["authority_key"] for s in ledger["scopes"]}
    assert review["inventory_authorities"] == len(inventoried)
    assert review["register_scopes"] == len(ledger["scopes"])
    assert [r["authority"] for r in review["pending"]] == sorted(
        all_keys - inventoried, key=lambda k: (k in national, k))
    assert all(r["next_action"] for r in review["pending"])
    assert {r["authority"] for r in queue["first_presence"]} == all_keys - national
    assert {r["authority"] for r in queue["extend_coverage"]} == national - selected
    assert set(queue["partial_counts"]) == national - selected
    assert queue["partial_counts"]["salerno"] == {"listed": 696, "applicant": 352}
    assert queue["partial_counts"]["varese"] == {"listed": 199}
    assert queue["partial_counts"]["savona"] == {"listed": 437, "applicant": 29}
    assert queue["partial_counts"]["oristano"] == {"listed": 283, "applicant": 19}
    assert queue["partial_counts"]["venezia"] == {"listed": 1499, "applicant": 251}
    assert queue["partial_with_both_roles"] == sum(
        min(roles.get("listed", 0), roles.get("applicant", 0)) > 0
        for roles in queue["partial_counts"].values())
    assert queue["absent"] + queue["partial"] + queue["archive_selected"] == len(all_keys)
    assert not any(token in json.dumps(queue) for token in ("https:", "source_url", "records"))

    monkeypatch.setattr(documentary.time, "sleep", lambda _: None)
    for stale in ("presenze.csv", "presenze.json"):
        monkeypatch.setattr(documentary, "download",
                            lambda url, size: b"old" if stale in url else fetch(url, size))
        with pytest.raises(ValueError, match="Live national register mismatch"):
            ops.verify_national()


def test_national_review_keeps_separate_regimes_and_rejects_bad_evidence():
    import json
    from hashlib import sha256

    rows = [{"authority_key": "a", "source_key": "one", "presences": 20},
            {"authority_key": "b", "source_key": "two", "population_scope": "listed", "presences": 10, "coverage": "corporate_only"},
            {"authority_key": "b", "source_key": "three", "population_scope": "applicant", "presences": 0, "coverage": "corporate_only"}]
    data = dict(series=rows, authorities=2, total=30, partial_authorities=1, latest="2026-10-12")
    files = {"presenze.csv": b"csv", "presenze.json": json.dumps(data).encode()}
    receipt = dict(files={k: sha256(v).hexdigest() for k, v in files.items()},
                   authorities=2, total=30, latest=data["latest"], series=3)
    robots = [dict(authority_key=k) for k in "abcd"]
    archive = [dict(authority_key="a")]
    first = dict(authority_key="d", regime_code="one", automation_next_gate="REVIEW_SOURCE_PARSER_AND_APPROVAL",
                 next_gate="untrusted", automation_routing_complete=True)
    second = dict(first, regime_code="two", automation_next_gate="RESOLVE_EVIDENCE_CONFIGURATION")
    ledger = dict(scopes=[first, second], register_scope_count=2, automation_routing_complete=True)

    def review():
        return ops.national_review(files, receipt, robots, archive, ledger)

    q = review()
    assert q["mapping_review"] == dict(inventory_authorities=1, register_scopes=2, pending=[
        dict(authority="c", coverage="absent", next_action="review_documentary_roles"),
        dict(authority="a", coverage="national", next_action="review_documentary_roles"),
        dict(authority="b", coverage="corporate_only", next_action="review_documentary_roles")])
    assert ops.review_summary(q).count("| Prima presenza |") == 2
    assert q["partial_counts"] == {"b": {"listed": 10, "applicant": 0}}
    assert q["partial_with_both_roles"] == 0
    assert "| b | corporate_only | 10 | 0 |" in ops.review_summary(q)
    assert q["selected_reviews"] == [dict(authority="a", coverage="national", automation_next_gate={})]
    assert q["first_presence"] == [
        dict(authority="d", coverage="absent", automation_next_gate={
            "one": first["automation_next_gate"], "two": second["automation_next_gate"]}),
        dict(authority="c", coverage="absent", automation_next_gate={}),
    ]
    assert q["extend_coverage"] == [dict(authority="b", coverage="corporate_only", automation_next_gate={})]
    for obj, key, wrong in ((ledger, "automation_routing_complete", False),
                            (first, "automation_routing_complete", False),
                            (first, "automation_next_gate", None),
                            (first, "automation_next_gate", "arbitrary message"),
                            (second, "regime_code", "one"),
                            (receipt, "files", {"presenze.csv": "stale"}),
                            (receipt, "total", 29),
                            (robots[-1], "authority_key", "b")):
        old = obj[key]
        obj[key] = wrong
        with pytest.raises(ValueError):
            review()
        obj[key] = old


def test_national_mismatch_does_not_skip_other_checks(monkeypatch, capsys):
    import json
    from pathlib import Path
    selector = json.loads(Path("data/publication/public_snapshot.json").read_bytes())
    monkeypatch.setitem(sys.modules, "edition_pipeline", SimpleNamespace(
        load_cohorts=lambda: [], load_progress=lambda: [], progress=lambda *_: {}))
    monkeypatch.setattr(ops, "verify_national", Mock(side_effect=ValueError("Live national register mismatch")))
    checks = Mock(side_effect=["revision", json.dumps(dict(
        robot_revision="revision", selector=selector["release_tag"])), b"{}"])
    monkeypatch.setattr(ops.subprocess, "check_output", checks)
    refresh = Mock()
    monkeypatch.setattr(ops, "prepare", refresh)
    pages = Mock(return_value={"live_files_verified": selector["files"]})
    monkeypatch.setattr(ops.public_snapshot, "verify_live", pages)
    assert ops.main() == 1
    assert checks.call_count == 3
    refresh.assert_called_once()
    pages.assert_called_once_with(selector)
    lines = capsys.readouterr().out.splitlines()
    assert not any("national_review" in line for line in lines)
    assert json.loads(lines[-1]) == dict(mode="review_only", blocked=["national"], delivery_credit=None)


def test_production_receipt_precedes_selector_reconciliation():
    from pathlib import Path
    raw = Path(".github/workflows/operational-queues.yml").read_text()
    assert '"Public retro portal"' in raw.partition("  workflow_dispatch:")[0]
    assert "data/publication/public_snapshot.json" not in raw.split("  push:")[1].split("permissions:")[0]
    assert "workflow_run.head_repository.full_name == github.repository" in raw
    assert "workflow_run.head_branch == 'main'" in raw
    assert "workflow_run.event == 'push'" in raw and "workflow_run.conclusion == 'success'" in raw
    assert "SOURCE_RUN: ${{ github.event.workflow_run.name == 'Transform reviewed captures into private observations' && github.event.workflow_run.id || '' }}" in raw
    assert "contents: read" in raw and "actions: read" in raw and ": write" not in raw


def test_deploy_readback_keeps_all_seven_files_and_never_uses_stale_census(tmp_path, monkeypatch, capsys):
    import json
    from pathlib import Path
    run = dict(name="Public retro portal", path=".github/workflows/public-pages.yml", event="push",
               conclusion="success", head_repository={"full_name": "owner/project"},
               head_branch="main", head_sha="b"*40)
    event = tmp_path / "event"
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_run")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/project")
    for field, wrong in (("event", "pull_request"), ("head_branch", "other"), ("head_sha", "-a"),
                         ("head_repository", {"full_name":"other/project"}), ("conclusion","failure")):
        event.write_text(json.dumps({"workflow_run": dict(run, **{field:wrong})}))
        with pytest.raises(ValueError, match="Untrusted Pages"):
            ops.pages_event()
    event.write_text(json.dumps({"workflow_run": run}))
    summary = tmp_path / "summary"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.syspath_prepend("scripts")
    import verify_documentary_publication as documentary
    from white_list_archive.publishing.presences import exports
    expected = exports(Path("data/publication"))
    monkeypatch.setattr(documentary, "download", lambda url, size: expected[url.split("?")[0].split("/")[-1]])
    monkeypatch.setattr(ops.subprocess, "check_output", Mock(side_effect=lambda cmd, **kw:
        json.dumps({"robots": {}}) if cmd[1] == "show" else "revision"))
    monkeypatch.setattr(ops, "prepare", Mock(side_effect=AssertionError))
    monkeypatch.setattr(ops, "deployment_superseded", Mock(return_value=True))
    pages = Mock(return_value={"live_files_verified": dict.fromkeys("abcde")})
    monkeypatch.setattr(ops.public_snapshot, "verify_live", pages)
    assert ops.main() == 0
    assert "superseded_deployment" in capsys.readouterr().out
    pages.assert_not_called()
    assert not summary.exists()
    ops.deployment_superseded.return_value = False
    assert ops.main() == 0
    assert "deployment_readback" in capsys.readouterr().out
    table = summary.read_text()
    assert "## Tempestività" in table and "| agrigento | missing |" in table
    data = json.loads(expected["presenze.json"])
    robots = json.loads(Path("data/source_registry/prefecture_robots.json").read_bytes())["robots"]
    roster = {r["authority_key"] for r in robots}
    covered = {r["authority_key"] for r in data["series"] if r["presences"]}
    partial = {r["authority_key"] for r in data["series"]
               if r.get("coverage") in {"documentary_only", "corporate_only"}}
    # Empty first-presence queues have no placeholder row. Keep the extension
    # queue for every partial authority, including those without both sources.
    for title, keys in (("Prima presenza", roster - covered), ("Estensione", partial)):
        rows = [line.split("|")[2].strip() for line in table.splitlines()
                if line.startswith(f"| {title} |")]
        assert sorted(rows) == sorted(keys)
    assert f"{len(covered)}/{len(roster)} autorità" in table
    assert f"{len(roster - covered)} senza presenze" in table
    assert str(data["total"]) in table and "https:" not in table
    pages.assert_called_once()
    monkeypatch.setattr(ops, "verify_national", Mock(side_effect=ValueError("Live national register mismatch")))
    assert ops.main() == 1
    assert pages.call_count == 2
    assert summary.read_text() == table
    ops.prepare.assert_not_called()


def test_superseded_only_on_new_export_inputs(monkeypatch):
    from subprocess import CompletedProcess, CalledProcessError
    for code in (0, 1, 128):
        git = Mock(side_effect=[CompletedProcess([],0), CompletedProcess([],code)])
        monkeypatch.setattr(ops.subprocess, "run", git)
        if code == 128:
            with pytest.raises(CalledProcessError):
                ops.deployment_superseded("b"*40)
        else:
            assert ops.deployment_superseded("b"*40) is bool(code)
        assert git.call_args_list[0].kwargs["check"] is True
        assert "src/white_list_archive/publishing/observations.py" in git.call_args.args[0]
        assert "src/white_list_archive/publishing/documentary_depth.py" in git.call_args.args[0]
        paths = git.call_args.args[0]
        assert "data/publication/archive_trials" not in paths
        assert "data/publication/archive_trials/potenza-2026-12-16.json" not in paths
        assert "data/publication/archive_trials/biella-2026-12-14.json" in paths
        assert "docs/publication/societa/editions/savona-2026-12-23.json" in paths
        assert "data/publication/documentary/venezia-2026-12-18.json" in paths
        assert "data/publication/documentary/vibo-listed-2026-12-28.json" in paths
        assert "data/publication/documentary/vicenza-2026-12-28.json" in paths
        assert "data/publication/documentary/la-spezia-2026-12-26.json" in paths


def test_age_and_last_attempt_are_not_publication_lag():
    from datetime import datetime, timezone
    now = datetime(2026, 12, 27, tzinfo=timezone.utc)
    rows = [dict(authority_key="a", source_key="a-listed", reference_date="2026-09-01",
                 date_basis="source_reference"),
            dict(authority_key="a", source_key="a-applicant", reference_date="2026-12-26",
                 date_basis="observation")]
    scopes = [dict(authority_key="a", regime_code=code, automation_next_gate=action)
              for code, action in [("ordinary", "MAINTAIN_APPROVED_SOURCES_AND_CHECK_FRESHNESS"),
                                   ("other", "REVIEW_SOURCE_PARSER_AND_APPROVAL")]]
    reports = {"a": dict(status="partial", checked_at=now.isoformat(),
                         last_successful_check_at="2026-12-23T12:00:00Z", resources="SENSITIVE"),
               "b": dict(status="unchanged", checked_at="2026-12-21T12:00:00Z")}
    result = ops.freshness_summary(rows, scopes, {"a", "b", "c"}, reports, now)
    assert "mediana 117 giorni" in result and "oss. 2026-12-26" in result
    assert "0 con tutti" in result and "SENSITIVE" not in result
    assert "| a | partial | 2026-12-27 00:00 | 2026-12-23 12:00 |" in result
    assert "| b | stale |" in result and "| c | missing |" in result
    assert "mediana —" in ops.freshness_summary(rows[1:], [], {"a"}, {}, now)
    with pytest.raises(ValueError):
        ops.freshness_summary([dict(rows[0], date_basis="unknown")], [], {"a"}, {}, now)


@pytest.mark.parametrize("status", ["completed", "in_progress", "queued"])
def test_rollout_never_accepts_stale_bytes(monkeypatch, status):
    import json
    monkeypatch.setenv("GH_TOKEN", "test")
    monkeypatch.setattr(ops, "api", lambda _: json.dumps({"workflow_runs": [{"status": status}]}))
    sleep = Mock()
    monkeypatch.setattr(ops.time, "sleep", sleep)
    mismatch = ValueError("Live national register mismatch")
    confirm = Mock(side_effect=[mismatch, mismatch])
    with pytest.raises(ValueError, match="Live national register mismatch"):
        ops.confirm_during_rollout(confirm)
    assert confirm.call_count == (1 if status == "completed" else 2)
    if status == "completed":
        sleep.assert_not_called()
    else:
        sleep.assert_called_once_with(180)
        receipt = {"verified": True}
        assert ops.confirm_during_rollout(Mock(side_effect=[mismatch, receipt])) is receipt


def test_four_dates_and_partial_diagnostics():
    from datetime import datetime, timezone
    event = dict(sha256="x", http_status=200, capture_id="id", captured_at="2026-12-10T01:00:00Z")
    reports = {"a": dict(resources={"private": dict(capture_history=[
        event, dict(event, captured_at="2026-12-20T01:00:00Z"), dict(event, sha256="y")])},
        status="partial", errors=[dict(url="private", stage="acquisition", http_status=403)])}
    series = dict(authority_key="a", source_key="a-listed", sha256="x", digest_basis="raw",
                  date_basis="observation", reference_date="2026-12-09")
    now = datetime(2026, 12, 27, tzinfo=timezone.utc)
    a, b = ops.series_timeline([series, dict(series, digest_basis="semantic",
                                date_basis="source_reference")], reports, now)
    assert a["edition_date"] is None and a["first_observed_at"] == "2026-12-09"
    assert a["last_acquired_at"].startswith("2026-12-20") and a["release_published_at"] is None
    assert b["edition_date"] == "2026-12-09" and b["last_acquired_at"] is None
    issue, = ops.partial_diagnostics(reports, [dict(authority_key="a", landing_pages=["private"], sources=[])])
    assert issue["issues"][0]["role"] == "page" and "private" not in str(issue)


def _public_compare(monkeypatch):
    from datetime import datetime
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    raw = {"listed": "a"*64, "applicant": "b"*64}
    owner, register = "a", "a-ordinary"
    clock = "2026-12-28T13:02:00+00:00"
    now = datetime.fromisoformat(clock)
    routes = [dict(authority=owner, register=register, version="f"*64, action="review_binding_packet",
                   originals=raw, waiting_hours=12), dict(authority="other", register=None)]
    checks = {role: dict(candidate_date="2026-12-23", comparison="different_tokens", date_signal="margin_only")
              for role in raw}
    hint = dict(state="review_replacement_pair", originals=raw.copy(), document_checks=checks)
    census = dict(report_verified=True, roster=2, replacements=dict(results={owner: hint}))
    docs = {role: dict(sha256=sha, archived_sha256=sha, capture_ids=["capture"], last_checked_at=clock,
                        byte_size=30, capture_history=[dict(sha256=sha, http_status=200, byte_size=30,
                        captured_at=clock, capture_id="capture", source_key="a-robot-discovery")])
            for role, sha in raw.items()}
    robot = dict(authority_key=owner, checked_at=clock, last_successful_check_at=clock, status="changed",
                 resources=docs, captured_urls=list(docs), discovered_documents=list(docs))
    series = [dict(authority_key=owner, register_key=register, population_scope=k, reference_date="2026-12-18",
                   date_basis="source_reference", sha256="d"*64, digest_basis="raw") for k in raw]
    return routes, census, series, {owner: robot, "other": dict(authority_key="other")}, now


def test_presence_dates_compare_live_version_not_archive_or_first_detection(monkeypatch, tmp_path):
    items = _public_compare(monkeypatch)
    work, census, series, robots, now = items
    result = ops.presence_backlog(*items)
    assert result["classifications"] == {"both_later": 1}
    assert result["details"][0]["roles"]["applicant"]["edition_gap_days"] == 5
    assert (result["authorities"], result["authorities_with_pair"]) == (2, 1)
    assert result["official_to_first_publication"] is None
    assert result["link_to_capture_seconds"] == {"n": 0, "mean": None, "median": None}
    for s in series:
        s["sha256"] = work[0]["originals"][s["population_scope"]]
    robots["a"]["document_observations"] = {"listed": {"first_seen_at": "2026-12-28T13:01:50+00:00"}}
    result = ops.presence_backlog(*items)
    assert result["classifications"] == {"online": 1}
    assert result["link_to_capture_seconds"] == {"n": 1, "mean": 10, "median": 10}
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "report"))
    ops.report_presence_backlog(result)
    assert "| a-ordinary | online |" in (tmp_path / "report").read_text()
    assert "products" not in work[0] and work[0]["waiting_hours"] == 12


@pytest.mark.parametrize("reason", ["observation", "wrong_register", "other_basis", "duplicate", "stale",
                                   "missing_receipt", "pending", "date_conflict", "same_day", "future",
                                   "unconfirmed_content", "ambiguous_document"])
def test_presence_backlog_refuses_unsafe_comparisons(monkeypatch, reason):
    items = _public_compare(monkeypatch)
    work, census, series, robots, now = items
    robot = robots["a"]
    hint = census["replacements"]["results"]["a"]["document_checks"]["listed"]
    if reason == "observation":
        series[0]["date_basis"] = "observation"
    if reason == "wrong_register":
        series[0]["register_key"] = "a-special"
    if reason == "other_basis":
        series[0]["digest_basis"] = "derived"
    if reason == "duplicate":
        series.append(series[0])
    if reason == "stale":
        robot["resources"]["listed"]["last_checked_at"] = "2026-12-27T13:02:00+00:00"
    if reason == "missing_receipt":
        robot["resources"]["listed"]["capture_history"][0]["capture_id"] = ""
    if reason == "pending":
        robot["pending_urls"] = ["private"]
    if reason == "date_conflict":
        hint["date_signal"] = "review_dates"
    if reason == "same_day":
        hint["candidate_date"] = "2026-12-18"
    if reason == "future":
        hint["candidate_date"] = "2027-01-03"
    if reason == "unconfirmed_content":
        hint["comparison"] = "insufficient_tokens"
    if reason == "ambiguous_document":
        robot["resources"]["second"] = robot["resources"]["listed"]
        robot["discovered_documents"].append("second")
        robot["captured_urls"].append("second")
    result = ops.presence_backlog(*items)
    item, = result["details"]
    assert item["roles"]["listed"]["state"] in {"not_comparable", "different_bytes"}
    assert item["category"] == ("review" if reason == "pending" else "one_later")
    assert "private" not in str(result)


def test_presence_backlog_refuses_crossed_evidence(monkeypatch):
    items = _public_compare(monkeypatch)
    items[0].append(items[0][0])
    with pytest.raises(ValueError, match="Duplicate replacement"):
        ops.presence_backlog(*items)
    items[0].pop()
    items[1]["replacements"]["results"]["a"]["originals"]["listed"] = "c"*64
    with pytest.raises(ValueError, match="Replacement evidence mismatch"):
        ops.presence_backlog(*items)
    items[1]["report_verified"] = False
    with pytest.raises(ValueError, match="Incomplete replacement scope"):
        ops.presence_backlog(*items)


@pytest.mark.parametrize("case", ["child", "fork", "unrelated", "merge", "wrong_sha", "completed",
                                  "failed", "cancelled", "other_git_error", "missing_commit"])
def test_checkout_precedes_new_archive_push(monkeypatch, case):
    import json
    from subprocess import DEVNULL
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/project")
    old = dict(path=".github/workflows/reviewed-successors.yml", head_branch="main",
               head_repository={"full_name": "owner/project"}, event="push", id=21, head_sha="a"*40,
               status="completed", conclusion="success", run_attempt=1)
    child = dict(old, id=22, head_sha="c"*40, status="pending", conclusion=None)
    local = "b" * 40
    if case == "fork":
        child.update(head_repository={"full_name": "other/project"})
    if case in {"completed", "failed", "cancelled"}:
        child.update(status="completed", conclusion="success" if case == "completed" else case)
    proof = dict(sha=child["head_sha"], parents=[dict(sha=local)])
    if case == "unrelated":
        proof["parents"][0]["sha"] = "d"*40
    if case == "merge":
        proof["parents"].append(dict(sha="e"*40))
    if case == "wrong_sha":
        proof["sha"] = old["head_sha"]
    api = Mock(side_effect=[json.dumps({"workflow_runs": [child]}),
                            "{}" if case == "missing_commit" else json.dumps(proof)])
    monkeypatch.setattr(ops, "api", api)
    git = Mock(side_effect=[SimpleNamespace(returncode=c) for c in
                            ([0, 1, 0, 128] if case == "other_git_error" else [0, 1, 128])])
    monkeypatch.setattr(ops.subprocess, "run", git)
    monkeypatch.setattr(ops.subprocess, "check_output", Mock(return_value=local+"\n"))
    with pytest.raises(ops.CensusInProgress if case == "child" else ValueError) as outcome:
        ops.current_census(old, archive=True)
    if case == "child":
        assert outcome.value.run_id == 22 and outcome.value.resume_on == "preparation_completed"
        assert api.call_args.args == ("commits/" + child["head_sha"],)
        git.assert_called_with(["git", "merge-base", "--is-ancestor", child["head_sha"], "HEAD"],
                               stdout=DEVNULL, stderr=DEVNULL)
    assert not any("/logs" in c.args[0] for c in api.call_args_list)


def _inventory_inputs(monkeypatch):
    _, _, series, robots, now = _public_compare(monkeypatch)
    a = robots["a"]
    a["document_observations"] = {"private-example": dict(last_seen_at="2026-12-27T13:02:00Z")}
    a["discovered_documents"].append("listed")
    for url, meta in a["resources"].items():
        meta["resolved_url"] = url
        a["document_observations"][url] = dict(first_seen_at="2026-12-26T13:02:00Z",
                                                last_seen_at=a["checked_at"])
    series[0]["sha256"] = "a"*64
    series.append(dict(series[1], authority_key="other", sha256="b"*64))
    return series, set(robots), robots, now


def test_inventory_uses_authority_and_bytes_and_counts_link_once(monkeypatch, capsys):
    from io import StringIO
    result = ops.attachment_inventory(*_inventory_inputs(monkeypatch))
    assert result["authorities"] == 2 and result["with_links"] == 1
    assert (result["links"], result["matched"], result["other"]) == (2, 1, 1)
    assert (result["new_links"], result["other_new"], result["recently_unseen"]) == (2, 1, 1)
    assert result["link_to_capture_seconds"] == dict(n=2, mean=172800, median=172800, by_48h=2)
    out = StringIO()
    ops.report_attachments(out, result)
    logs = capsys.readouterr().out + out.getvalue()
    for token in ("private-example", "listed", "applicant", "a"*64):
        assert token not in logs


@pytest.mark.parametrize("reason", ["missing_id", "stale", "partial", "scope", "source", "moved",
                                    "same_url", "derived", "no_time", "missing_body", "bad_size"])
def test_inventory_preserves_uncertainty(monkeypatch, reason):
    series, roster, reports, now = args = _inventory_inputs(monkeypatch)
    robot = reports["a"]
    doc = robot["resources"]["listed"]
    if reason == "scope":
        with pytest.raises(ValueError):
            ops.attachment_inventory(series, {"a"}, reports, now)
        return
    if reason == "source":
        robot["authority_key"] = "other"
        with pytest.raises(ValueError):
            ops.attachment_inventory(*args)
        return
    if reason in ("partial", "stale"):
        robot["errors"] = ["network"] if reason == "partial" else []
        if reason == "stale":
            from datetime import timedelta
            now += timedelta(days=2)
        r = ops.attachment_inventory(series, roster, reports, now)
        assert r["complete"] == r["other_new"] == r["recently_unseen"] == 0
        assert r["link_to_capture_seconds"]["n"] == 0
        return
    if reason == "same_url":
        doc["capture_history"].append(dict(doc["capture_history"][0], sha256="c"*64))
        r = ops.attachment_inventory(*args)
        assert r["multiple_bodies"] == 1 and r["link_to_capture_seconds"]["n"] == 1
        return
    if reason == "derived":
        series[0]["digest_basis"] = "derived"
        assert ops.attachment_inventory(*args)["matched"] == 0
        return
    if reason == "missing_id":
        doc["capture_ids"] = []
    elif reason == "moved":
        doc["resolved_url"] = "other"
    elif reason == "no_time":
        robot["document_observations"]["listed"]["first_seen_at"] = None
    elif reason == "missing_body":
        doc.pop("archived_sha256")
    elif reason == "bad_size":
        doc["byte_size"] = 0
    r = ops.attachment_inventory(*args)
    assert (r["matched"], r["other"], r["unverified"]) == (0, 1, 1)


def test_unobserved_authorities_are_explicit_and_never_credited(monkeypatch):
    series, roster, _, now = _inventory_inputs(monkeypatch)
    result = ops.attachment_inventory(series, roster, {}, now)
    assert result["missing"] == result["authorities"] == 2
    assert result["links"] == result["complete"] == 0
    assert all(not row["complete"] for row in result["details"])


def test_cohort_matches_only_raw_bytes_in_exact_scope(monkeypatch):
    monkeypatch.syspath_prepend("scripts")
    import edition_pipeline as pipeline
    item = dict(authority="a", register="r", originals={"listed": "a"*64, "applicant": "b"*64},
                verified=True)
    item["version"] = pipeline.edition_key("a", "r", item["originals"])
    monkeypatch.setattr(pipeline, "load_cohorts", lambda root: [item, dict(item, verified=False)])
    monkeypatch.setattr(pipeline, "load_progress", lambda root: [])
    source = dict(authority_key="a", register_key="r", population_scope="listed",
                  digest_basis="raw", sha256="a"*64)
    applicant = dict(source, population_scope="applicant", sha256="b"*64)

    def match(rows):
        result, = ops.cohort_readback(rows)
        assert set(result["products"].values()) == {"verified"}
        assert "https:" not in ops.cohort_summary([result])
        return result["raw_match"]

    assert match([]) == "none"
    assert match([source, applicant]) == "all"
    assert match([source, source, applicant]) == "ambiguous"
    for field, value in (("authority_key", "b"), ("register_key", "other"),
                         ("digest_basis", "semantic"), ("digest_basis", "bundle"),
                         ("population_scope", "listed"), ("sha256", "d"*64)):
        assert match([source, dict(applicant, **{field: value})]) == "partial"


def test_quality_only_diff_preserves_archive_inputs(tmp_path, monkeypatch):
    """Use a real two-commit diff, including a mixed push and a similar filename."""
    import subprocess

    monkeypatch.chdir(tmp_path)

    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()

    git("init", "-q")
    git("config", "user.email", "test@example.invalid")
    git("config", "user.name", "Test")
    folder = tmp_path / "scripts"
    folder.mkdir()

    def change(*names):
        for name in names:
            with (folder / name).open("a") as stream:
                stream.write("# revision\n")
        git("add", "scripts")
        git("commit", "-qm", "test")

    change("coverage_census.py")
    run = {"head_sha": git("rev-parse", "HEAD")}
    change("national_quality.py", "verify_quality_snapshot.py")
    ops.require_compatible_inputs(run)
    for name in ("national_quality_helper.py", "coverage_census.py"):
        run = {"head_sha": git("rev-parse", "HEAD")}
        change(name, "national_quality.py")
        with pytest.raises(ops.SupersededInputs):
            ops.require_compatible_inputs(run)


def _waiting_fixture(monkeypatch, n=2):
    from datetime import datetime, timedelta, timezone
    monkeypatch.syspath_prepend("scripts")
    from edition_pipeline import edition_key
    base = datetime(2026, 12, 21, tzinfo=timezone.utc)
    routes, pairs = [], []
    for i in range(1, n+1):
        a, r = f"a{i}", f"r{i}"
        originals = dict(listed="a"*64, applicant="b"*64)
        pair = dict(authority=a, register=r, version=edition_key(a, r, originals),
                    acquired_pair_at=(base-timedelta(hours=i)).isoformat())
        routes.append(dict(pair, originals=originals, action="review_dates_or_contents"))
        pairs.append(pair)
    reference = dict(as_of=base.isoformat(), revision="a"*40, release_tag="public-data-123-1",
                     pairs=pairs, review_url="https://github.com/colazeta/italian-anti-mafia-whitelist/"
                                             "actions/runs/123/job/456")
    return routes, dict(pending_pairs=n, as_of=(base+timedelta(days=2)).isoformat()), reference


def test_queue_drop_and_recovered_visibility_are_not_delivery(monkeypatch):
    routes, wait, ref = _waiting_fixture(monkeypatch)
    hidden = dict(authority="a2", register="r2", action="recover_original_check", confidential="PRIVATE")
    held = ops.compare_waiting([routes[0], hidden], dict(wait, pending_pairs=1), ref, routes)
    assert held["current"] == 1 and held["previous"] == 2 and held["delivery_credit"] is None
    assert held["status"] == {"same_pair": 1, "check_incomplete": 1}
    assert held["exited"][0]["version"] == routes[1]["version"] and "PRIVATE" not in repr(held)
    assert held["incomplete_48h_from_discovery"] == 1
    assert held["previous_age_seconds"]["median"] == 3600
    assert held["current_age_seconds"]["median"] == 49*3600
    assert held["incomplete_age_seconds"]["p95"] == 50*3600
    restored = ops.compare_waiting(routes, wait, ref, routes)
    assert restored["status"] == {"same_pair": 2} and restored["incomplete_age_seconds"]["n"] == 0
    assert restored["added"] == 0 and not restored["exited"]


def test_changed_version_and_unconfirmed_clock_are_separate(monkeypatch):
    routes, wait, ref = _waiting_fixture(monkeypatch, 4)
    from edition_pipeline import edition_key
    changed = dict(listed="d"*64, applicant="a"*64)
    work = [dict(routes[0], version=edition_key("a1", "r1", changed), originals=changed),
            dict(routes[1], acquired_pair_at=None), dict(routes[2], action="watch_selected")]
    result = ops.compare_waiting(work, dict(wait, pending_pairs=2), ref, routes)
    assert result["added"] == 1 and len(result["exited"]) == 3
    assert result["status"] == dict(same_pair_unmatched_clock=1, watch_selected=1,
                                   different_version=1, missing_route=1)
    assert result["current_age_seconds"] == dict(n=0, median=None, p95=None)
    assert result["delivery_credit"] is None


def test_repeated_scope_future_clock_and_unverified_baselines_fail(monkeypatch):
    routes, wait, ref = _waiting_fixture(monkeypatch)
    for work, check, baseline in (
        (routes + routes, wait, ref), (routes, dict(wait, pending_pairs=1), ref),
        ([dict(routes[0], version="f"*64), routes[1]], wait, ref),
        (routes, wait, dict(ref, pairs=ref["pairs"]*2)), (routes, wait, dict(ref, revision="b")),
        (routes, wait, dict(ref, as_of="2026-12-19T13:00:00Z")),
        (routes, wait, dict(ref, as_of="2026-12-22T13:00:00")),
        (routes, wait, dict(ref, review_url="https://example.test/")),
        (routes, wait, dict(ref, pairs=[dict(ref["pairs"][0], version="d"*64)]))):
        with pytest.raises(ValueError):
            ops.compare_waiting(work, check, baseline, routes)


@pytest.mark.parametrize("count,p95", [(1, 1), (19, 19), (20, 19), (21, 20), (40, 38)])
def test_age_uses_nearest_rank_on_same_version(count, p95, monkeypatch):
    routes, wait, ref = _waiting_fixture(monkeypatch, count)
    report = ops.compare_waiting(routes, wait, ref, routes)
    assert report["previous_age_seconds"] == dict(n=count, p95=p95*3600, median=(count+1)*1800)


def test_current_queue_reference_is_backed_by_full_edition_cohorts(monkeypatch, tmp_path, capsys):
    import json
    from pathlib import Path
    monkeypatch.syspath_prepend("scripts")
    from edition_pipeline import load_cohorts

    baseline = json.loads(Path("docs/operations/edition-queue-reference.json").read_bytes())
    original = {r["version"]: r["originals"] for r in load_cohorts()}
    work = [dict(r, action="review_dates_or_contents", originals=original[r["version"]])
            for r in baseline["pairs"]]
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    wait = dict(pending_pairs=len(work), as_of=baseline["as_of"])
    ops.report_waiting(dict(work=work, acquisition_wait=wait))
    report = json.loads(capsys.readouterr().out)["queue_comparison"]
    assert report["status"] == {"same_pair": len(work)}
    assert report["current_age_seconds"] == report["previous_age_seconds"]
    assert report["added"] == 0 and "p95" in summary.read_text()
