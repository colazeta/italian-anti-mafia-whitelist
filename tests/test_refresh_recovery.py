"""Race between the source push and the national census on 26 December."""
from contextlib import redirect_stdout
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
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
        self.assertFalse(triggered("data/source_registry/reviewed_capture_bindings.json"))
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
