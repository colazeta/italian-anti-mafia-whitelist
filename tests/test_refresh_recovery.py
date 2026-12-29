"""Race between the source push and the national census on 26 December."""
import ast
from contextlib import redirect_stdout
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("ops_recovery", "scripts/operational_queues.py")
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)


def producer(**overrides):
    data = dict(path=".github/workflows/" + ops.WORKFLOW, head_branch="main",
                event="workflow_run", head_repository={"full_name": "owner/project"},
                status="completed", conclusion="failure", id=21, run_attempt=1, head_sha="b"*40)
    return dict(data, **overrides)


def preparation_modules():
    """Follow static project imports, including local and relative imports."""
    workflow = Path(".github/workflows/reviewed-successors.yml").read_text()
    pending = {Path(p) for p in re.findall(r"python (scripts/\w+\.py)", workflow)}
    for module in re.findall(r"python -m (white_list_archive[.\w]+)", workflow):
        pending.add(Path("src", *module.split(".")).with_suffix(".py"))
    return _project_modules(pending)


def _project_modules(pending):
    pending.update(Path("src/white_list_archive").rglob("__init__.py"))
    seen = set()
    while pending:
        path = pending.pop()
        seen.add(path)
        source = path.read_text()
        yield path, source
        package = ".".join(path.parts[1:-1])
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = importlib.util.resolve_name("." * node.level + (node.module or ""), package)
                names = [base, *(base + "." + alias.name for alias in node.names)]
            else:
                continue
            for name in names:
                parts = name.split(".")
                if parts[0] == "white_list_archive":
                    target = Path("src", *parts).with_suffix(".py")
                elif len(parts) == 1 or parts[0] == "scripts":
                    target = Path("scripts", parts[-1] + ".py")
                else:
                    continue
                if target not in seen and target.is_file():
                    pending.add(target)


def _paths(workflow, event):
    block = workflow.split("\n  " + event + ":\n", 1)[1]
    block = re.split(r"^\S|^  \S", block, maxsplit=1, flags=re.MULTILINE)[0]
    return re.findall(r"^      - '([^']+)'", block.split("    paths:\n", 1)[1], flags=re.MULTILINE)


_PILOT_EXCEPTIONS = {
    "archived_positions": "national-fiscal-audit",
    "brescia_replay": "national-fiscal-audit",
    "identity_panel": "identity-history",
    "legacy_positions": "national-semantic-census",
}
_PILOT = Path(".github/workflows/cosenza-content-capture.yml")


def test_only_independent_pilot_inputs_are_excluded_and_have_both_other_checks():
    from fnmatch import fnmatchcase

    workflow = _PILOT.read_text()
    rules = _paths(workflow, "push")
    excluded = {"src/white_list_archive/semantic/" + name + ".py" for name in _PILOT_EXCEPTIONS}
    assert sorted(p[1:] for p in rules if p.startswith("!")) == sorted(excluded)

    def triggers(paths):
        for path in paths:
            enabled = False
            for pattern in rules:
                if fnmatchcase(path, pattern.lstrip("!")):
                    enabled = not pattern.startswith("!")
            if enabled:
                return True
        return False

    assert not triggers(excluded)
    for path in excluded:
        assert Path(path).is_file()
        other = _PILOT.with_name(_PILOT_EXCEPTIONS[Path(path).stem] + ".yml").read_text()
        for event in ("pull_request", "push"):
            assert path in _paths(other, event)
            assert "!" + path not in _paths(other, event)
        assert not triggers({path})
    assert not triggers(excluded | {"docs/README.md", "scripts/fiscal_freeze.py"})
    for related in (
        "semantic/new_check.py", "semantic/nested/brescia_replay.py", "semantic/pipeline.py",
        "semantic/pipeline_current.py", "semantic/combined_whitelist_v1.py", "semantic/internal_census.py",
        "semantic/edition_census.py", "parsers/registry.py", "persistence/capture_manifest.py",
        "publishing/actions_verification.py", "acquisition/cosenza_capture.py",
    ):
        assert triggers(excluded | {"src/white_list_archive/" + related})
    for other in (str(_PILOT), "data/source_registry/semantic_profiles.csv",
                  "data/captures/cosenza/combined_2026-06-28.json", "db/apply.sql", "pyproject.toml"):
        assert triggers(excluded | {other})
    assert str(_PILOT) in _paths(workflow, "pull_request")
    assert "\n  workflow_dispatch:" in workflow


def test_independent_readbacks_are_outside_cosenza_console_and_projector_dependencies():
    import csv
    import tomllib

    workflow = _PILOT.read_text()
    commands = set(re.findall(r"^\s+(white-list-[a-z0-9-]+)\s", workflow, re.M))
    assert len(commands) >= 13 and "white-list-semantic-pipeline" in commands
    scripts = tomllib.loads(Path("pyproject.toml").read_text())["project"]["scripts"]
    names = {scripts[command].split(":")[0] for command in commands}
    names.update(re.findall(r"(?:python -m|from|import) (white_list_archive[.\w]+)", workflow))
    with Path("data/source_registry/semantic_profiles.csv").open(newline="") as stream:
        names.update(row["projector_module"] for row in csv.DictReader(stream))
    assert {"white_list_archive.semantic." + name for name in
            ("internal_census", "edition_census", "pipeline_current", "combined_whitelist_v1")} <= names
    roots = {Path("src", *name.split(".")).with_suffix(".py") for name in names}
    modules = dict(_project_modules(roots))
    assert Path("src/white_list_archive/publishing/actions_verification.py") in modules
    for name in _PILOT_EXCEPTIONS:
        assert Path("src/white_list_archive/semantic", name + ".py") not in modules
        assert name not in workflow.split('jobs:', 1)[1]
        assert not any(name in source for source in modules.values())
    dynamic = []
    for path, source in modules.items():
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Call) and ast.unparse(node.func).split(".")[-1] in {
                "import_module", "__import__", "spec_from_file_location", "run_module", "run_path", "exec"
            }:
                dynamic.append((path.name, ast.unparse(node)))
    assert sorted(dynamic) == [(name, "importlib.import_module(profile.projector_module)")
                               for name in ("pipeline.py", "pipeline_current.py")]


def test_preparation_does_not_depend_on_the_excluded_readbacks():
    modules = dict(preparation_modules())
    assert {Path("scripts/coverage_census.py"), Path("scripts/reviewed_successors.py"),
            Path("src/white_list_archive/acquisition/release_readiness.py")} <= modules.keys()
    assert not set(map(Path, ops.INDEPENDENT_READBACKS)).intersection(modules)
    for path, source in modules.items():
        assert "source_population_evidence" not in source, path
        if path.name == "stage_reviewed_national_candidate.py":
            # Only proposals read the catalogue. The census enters through
            # run_private_trials, which exits before creating a proposal.
            functions = {f.name: f for f in ast.parse(source).body if isinstance(f, ast.FunctionDef)}
            source = source.replace(ast.get_source_segment(source, functions["companion_files"]), "")
            assert "stage(path, None, trial_only=True)" in ast.unparse(functions["run_private_trials"])
            stage = functions["stage"]
            guard, = [node for node in ast.walk(stage) if isinstance(node, ast.If)
                      and ast.unparse(node.test) == "trial_only" and isinstance(node.body[-1], ast.Return)]
            proposal, = [node for node in ast.walk(stage) if isinstance(node, ast.Call)
                         and ast.unparse(node.func) == "propose_review_inputs"]
            assert guard.end_lineno < proposal.lineno
            assert source.count("companion_files(") == 1
            assert "companion_files(" in ast.unparse(functions["propose_review_inputs"])
        elif "stage_reviewed_national_candidate" in source:
            assert path.name == "coverage_census.py"
            assert source.count("stage_reviewed_national_candidate") == 1
            assert "from stage_reviewed_national_candidate import run_private_trials\n" in source
        assert "catalog.csv" not in source, path


class Recovery(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "GITHUB_REPOSITORY": "owner/project", "SOURCE_RUN": "20",
            "GITHUB_EVENT_NAME": "workflow_run",
        }))
        self.api = self.enterContext(patch.object(ops, "api"))
        self.compatible = self.enterContext(patch.object(ops, "require_compatible_inputs"))
        self.push = producer(id=20, event="push", head_sha="a"*40)
        self.active = producer(status="in_progress", conclusion=None)
        self.refresh = SimpleNamespace(evidence=Mock())
        self.enterContext(patch.dict(sys.modules, {"prepare_refresh_trial": self.refresh}))

    def event(self, latest):
        self.api.side_effect = [json.dumps(self.push), json.dumps({"workflow_runs": [latest]})]

    def test_incoming_push_cannot_use_an_older_completed_transform(self):
        for state in ("queued", "pending", "requested", "waiting", "in_progress"):
            with self.subTest(state=state):
                self.event(dict(self.active, status=state))
                with self.assertRaises(ops.CensusInProgress) as pending:
                    ops.select_transform()
                self.assertEqual(pending.exception.run_id, 21)
                path = self.api.call_args.args[0]
                self.assertIn("event=workflow_run", path)
                self.assertNotIn("status=completed", path)
                self.assertNotIn("/logs", path)
        self.refresh.evidence.assert_not_called()

    def test_incompatible_or_untrusted_is_not_pending(self):
        for wrong in (dict(head_branch="feature"), dict(head_repository={"full_name": "a/fork"}),
                      dict(path="other.yml"), dict(event="pull_request"), dict(run_attempt=0),
                      dict(status="unknown"), dict(status="queued", conclusion="cancelled")):
            with self.subTest(wrong=wrong):
                self.event(dict(self.active, **wrong))
                with self.assertRaises(ValueError):
                    ops.select_transform()
        self.event(self.active)
        self.compatible.side_effect = ValueError("Changed refresh inputs")
        with self.assertRaisesRegex(ValueError, "Changed refresh inputs"):
            ops.select_transform()
        self.refresh.evidence.assert_not_called()

    def test_pending_keeps_independent_checks_and_is_not_delivery(self):
        self.enterContext(patch.object(ops, "pages_event", return_value=None))
        self.enterContext(patch.object(sys, "path", ["scripts", *sys.path]))
        import edition_pipeline
        self.enterContext(patch.object(edition_pipeline, "load_cohorts", return_value=[]))
        self.enterContext(patch.object(edition_pipeline, "load_progress", return_value=[]))
        self.enterContext(patch.object(ops, "verify_national", return_value=({}, ([], [], set()))))
        self.enterContext(patch.object(ops, "review_summary", return_value=""))
        pages = self.enterContext(patch.object(ops.public_snapshot, "verify_live"))
        checks = self.enterContext(patch.object(ops.subprocess, "check_output"))
        summary = Path(self.enterContext(tempfile.TemporaryDirectory())) / "summary"
        os.environ["GITHUB_STEP_SUMMARY"] = str(summary)
        tag = json.loads(Path("data/publication/public_snapshot.json").read_bytes())["release_tag"]
        for count in (5, 4):
            self.event(self.active)
            pages.return_value = {"live_files_verified": dict.fromkeys("abcde"[:count])}
            checks.side_effect = ["revision", b'{"robots": {}}',
                                  json.dumps(dict(robot_revision="revision", selector=tag)), b"{}"]
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(ops.main(), 0 if count == 5 else 1)
            lines = output.getvalue().splitlines()
            self.assertIn('{"edition_readback": []}', lines)
            waiting, = [json.loads(s)["refresh_pending"] for s in lines if s.startswith('{"refresh_pending":')]
            self.assertEqual(waiting, dict(run=21, attempt=1, resume_on="transform_completed",
                                           approvals=0, publications=0))
            self.assertEqual(json.loads(lines[-1]), dict(mode="refresh_pending",
                             blocked=[] if count == 5 else ["pages"], delivery_credit=None))
            self.assertIn("Censimento 21", summary.read_text())
        self.assertEqual(pages.call_count, 2)
        self.refresh.evidence.assert_not_called()

    def test_callback_consumes_only_both_successful_steps_from_that_attempt(self):
        os.environ["SOURCE_RUN"] = "21"
        names = ("Prepare first editions independently of analytical storage",
                 "Prepare bounded archived release-readiness metadata (no approval)")
        workflow = Path(".github/workflows/" + ops.WORKFLOW).read_text()
        jobs = []
        for i, name in enumerate(names):
            self.assertIn("- name: " + name, workflow)
            jobs.append(dict(id=80+i, name=f"transform ({i})", head_sha="b"*40,
                             run_attempt=1, conclusion="failure",
                             steps=[dict(name=name, conclusion="success")]))
        self.api.side_effect = [json.dumps(producer()), json.dumps(dict(jobs=jobs)), b"one", b"two"]
        self.refresh.evidence.return_value = ("proof", "state")
        with redirect_stdout(StringIO()):
            self.assertEqual(ops.jobs_for(ops.select_transform(), "state"), ("proof", "state"))
        self.assertEqual([x.args[0] for x in self.api.call_args_list],
                         ["runs/21", "runs/21/attempts/1/jobs?per_page=100", "jobs/80/logs", "jobs/81/logs"])
        for bad in ([], [dict(name=names[1], conclusion="failure")],
                    [dict(name=names[1], conclusion="skipped")], jobs[1]["steps"] * 2):
            invalid = [jobs[0], dict(jobs[1], steps=bad)]
            self.api.side_effect = [json.dumps(dict(jobs=invalid)), b"one"]
            with self.assertRaisesRegex(ValueError, "Incomplete protected refresh step"):
                ops.jobs_for(producer(), "state")
        self.refresh.evidence.assert_called_once_with("one", "two")

    def test_callback_identity_cannot_change(self):
        self.api.side_effect = [json.dumps(producer())]
        with self.assertRaisesRegex(ValueError, "Untrusted transform"):
            ops.select_transform()
        self.compatible.assert_not_called()

    def test_only_a_real_input_diff_may_select_a_fresh_archive_replay(self):
        replay = producer(id=24, head_sha="d"*40, event="push", conclusion="success",
                          path=".github/workflows/reviewed-successors.yml")
        self.api.side_effect = [json.dumps(self.push), json.dumps({"workflow_runs": [producer()]}),
                                json.dumps({"workflow_runs": [replay]})]
        self.compatible.side_effect = [ops.SupersededInputs("Changed refresh inputs"), None]
        self.assertEqual(ops.select_transform(), replay)
        self.assertIn("reviewed-successors.yml/runs?branch=main&event=push", self.api.call_args.args[0])
        self.assertEqual(self.compatible.call_args.args, (replay,))
        jobs = [dict(id=80, name="successors", head_sha="d"*40, run_attempt=1,
                     conclusion="success", steps=[dict(name="Recompute both archived refresh reports",
                                                       conclusion="success")])]
        self.api.side_effect = [json.dumps(dict(jobs=jobs)), b"combined"]
        self.refresh.evidence.return_value = ("proof", "state")
        self.assertEqual(ops.jobs_for(replay, "state"), ("proof", "state"))
        self.refresh.evidence.assert_called_once_with("combined", "combined")
        self.api.side_effect = [json.dumps(dict(jobs=jobs)), b"combined"]
        with self.assertRaisesRegex(ValueError, "Stale robot state"):
            ops.jobs_for(replay, "different")
        self.api.side_effect = [json.dumps(dict(jobs=[dict(jobs[0], run_attempt=2)]))]
        with self.assertRaisesRegex(ValueError, "Missing or ambiguous"):
            ops.jobs_for(replay, "state")

    def test_archive_replay_must_be_current_successful_and_its_own_attempt(self):
        os.environ["SOURCE_RUN"] = ""
        os.environ["PREPARATION_RUN"] = "23"
        os.environ["PRODUCER_ATTEMPT"] = "2"
        replay = producer(id=23, event="push", run_attempt=2, conclusion="success",
                          path=".github/workflows/reviewed-successors.yml")
        for wrong in (dict(head_branch="dev"), dict(event="workflow_run"), dict(run_attempt=1),
                      dict(path=".github/workflows/" + ops.WORKFLOW), dict(status="in_progress"),
                      dict(conclusion="failure"), dict(conclusion="cancelled"), dict(id=19)):
            with self.subTest(wrong=wrong):
                self.api.side_effect = [json.dumps(dict(replay, **wrong))]
                with self.assertRaises(ValueError):
                    ops.select_transform()
        self.api.side_effect = [json.dumps(replay)]
        self.assertEqual(ops.select_transform(), replay)
        self.api.side_effect = [json.dumps(replay), json.dumps({"workflow_runs": [
            dict(replay, id=24, head_sha="e"*40, status="in_progress", conclusion=None)]})]
        self.compatible.side_effect = [ops.SupersededInputs("Changed refresh inputs"), None]
        with self.assertRaises(ops.CensusInProgress) as pending:
            ops.select_transform()
        self.assertEqual(pending.exception.resume_on, "preparation_completed")
        self.assertEqual(pending.exception.run_id, 24)
        self.refresh.evidence.assert_not_called()

    def test_push_recovery_is_a_protected_archive_replay_without_sql_or_new_collector(self):
        source = Path(".github/workflows/reviewed-successors.yml").read_text()
        queue = Path(".github/workflows/operational-queues.yml").read_text()
        self.assertIn("environment: evidence-archive", source)
        from fnmatch import fnmatchcase
        patterns = [s.strip()[3:-1] for s in source.split("  workflow_run:")[0].splitlines()
                    if s.strip().startswith("- '")]
        def triggered(path):
            enabled = False
            for pattern in patterns:
                if fnmatchcase(path, pattern.lstrip("!")):
                    enabled = not pattern.startswith("!")
            return enabled
        self.assertTrue(triggered("data/publication/archive_trials/example.json"))
        self.assertTrue(triggered("data/publication/public_snapshot.json"))
        self.assertTrue(triggered("src/white_list_archive/publishing/observations.py"))
        binding = "data/source_registry/reviewed_capture_bindings.json"
        robots = Path(".github/workflows/prefecture-robots.yml").read_text()
        self.assertIn(f"      - '{binding}'", robots.split("  schedule:")[0])
        # Exact set of preparation-relevant changes in #985 and #993.
        changes = {binding, "data/catalog.csv", "data/monitoring/source_population_evidence.csv",
                   "data/monitoring/source_population_evidence.json"}
        self.assertFalse(any(map(triggered, changes)))
        audits = [Path(f".github/workflows/national-{name}.yml").read_text().split("permissions:")[0]
                  for name in ("semantic-census", "fiscal-audit")]
        def audited(source, event, path):
            part = re.split(r"^  [a-z_]+:", source.split(f"  {event}:")[1], maxsplit=1, flags=re.M)[0]
            return any(fnmatchcase(path, line.strip()[3:-1]) for line in part.splitlines()
                       if line.strip().startswith("- '"))
        for path in ops.INDEPENDENT_READBACKS:
            self.assertIn("!" + path, patterns)
            self.assertFalse(triggered(path), path)
            if path.endswith(".py") and Path(path).is_file():
                self.assertTrue(any(all(audited(audit, event, path) for event in ("pull_request", "push"))
                                    for audit in audits), path)
        for path in ("data/monitoring/national_coverage.json",
                     "data/monitoring/source_population_evidence_v2.json",
                     "src/white_list_archive/semantic/locator_replay_v2.py",
                     "src/white_list_archive/semantic/fiscal_audit.py",
                     "scripts/fiscal_final_v2.py", "scripts/fiscal_future_reader.py",
                     "src/white_list_archive/semantic/archived_positions_v2.py",
                     "src/white_list_archive/semantic/page_profiles.py",
                     "src/white_list_archive/parsers/brescia_openxml.py",
                     "scripts/stage_reviewed_national_candidate.py"):
            self.assertTrue(any(map(triggered, changes | {path})), path)
        self.assertIn('test "$(git rev-parse refs/remotes/origin/robot-state)" = "$ROBOT_STATE_REVISION"', source)
        self.assertFalse(triggered("scripts/operational_queues.py"))
        for path in ("scripts/national_quality.py", "scripts/verify_quality_snapshot.py"):
            self.assertFalse(triggered(path))
        self.assertIn("      - 'scripts/national_quality.py'", queue)
        self.assertNotIn("scripts/verify_quality_snapshot.py", queue)
        for path in ("scripts/coverage_census.py", "scripts/reviewed_successors.py",
                     "scripts/national_quality_helper.py", "scripts/new.py"):
            self.assertTrue(triggered(path))
        self.assertNotIn("pull_request", source)
        self.assertNotIn(": write", source + queue)
        self.assertNotIn("EVIDENCE_DATABASE_URL", source + queue)
        self.assertNotIn("EVIDENCE_ACCESS_KEY_ID", queue)
        self.assertIn("PREPARATION_RUN:", queue)
        self.assertIn("PRODUCER_ATTEMPT:", queue)
        step = source.split("- name: Recompute both archived refresh reports")[1]
        for marker in ("github.event_name == 'push'", "ROBOT_STATE_REVISION", "git rev-parse HEAD",
                       "scripts/coverage_census.py", "acquisition.release_readiness", "set -euo pipefail"):
            self.assertIn(marker, step)
        self.assertNotIn("upload-artifact", step)
        self.assertNotIn("continue-on-error", step)
