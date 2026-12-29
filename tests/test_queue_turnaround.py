"""Regression tests for the 26 December interruption and concurrent receipts."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

spec = importlib.util.spec_from_file_location(
    "queue_runner", "scripts/operational_queues.py"
)
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)


class RefreshInputs(unittest.TestCase):
    def test_only_independent_review_changes_allow_reuse(self):
        def git(*args):
            return subprocess.check_output(["git", *args], text=True).strip()

        def change(path):
            file = Path(path)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("updated")
            git("add", path)
            git("commit", "-qm", "change")

        with tempfile.TemporaryDirectory() as work:
            previous = os.getcwd()
            os.chdir(work)
            try:
                git("init", "-q")
                git("config", "user.name", "Test")
                git("config", "user.email", "test@example.org")
                change("README.md")
                run = {"head_sha": git("rev-parse", "HEAD")}
                change("scripts/preserve_salerno_review.py")
                ops.require_compatible_inputs(run)
                change("scripts/depth_ragusa.py")
                change("scripts/operational_queues.py")
                for path in ops.INDEPENDENT_READBACKS:
                    change(path)
                ops.require_compatible_inputs(run)
                for path in (
                    "data/source_registry/reviewed_capture_bindings.json",
                    "data/monitoring/national_coverage.json",
                    "data/monitoring/source_population_evidence_v2.json",
                    "src/white_list_archive/semantic/fiscal_audit.py",
                    "src/white_list_archive/semantic/locator_replay_v2.py",
                    "scripts/coverage_census.py",
                    "scripts/new_reader.py",
                    "scripts/depth_unreviewed.py",
                    "src/white_list_archive/publishing/observations.py",
                    "data/publication/public_snapshot.json",
                    "pyproject.toml",
                    ".github/workflows/transform-reviewed-captures.yml",
                    ".github/workflows/reviewed-successors.yml",
                ):
                    with self.subTest(path=path):
                        before = {"head_sha": git("rev-parse", "HEAD")}
                        change(path)
                        # A real input still blocks reuse in the presence of
                        # all catalogue and diagnostic changes since run.
                        with self.assertRaises(ops.SupersededInputs):
                            ops.require_compatible_inputs(run)
                        with self.assertRaisesRegex(
                            ValueError, "Changed refresh inputs"
                        ):
                            ops.require_compatible_inputs(before)
                with self.assertRaisesRegex(ValueError, "Changed refresh inputs"):
                    ops.require_compatible_inputs({"head_sha": "0" * 40})
            finally:
                os.chdir(previous)


@patch.dict(os.environ, GITHUB_REPOSITORY="owner/project")
class ParallelReceipts(unittest.TestCase):
    def setUp(self):
        self.run = {
            "id": 19,
            "head_sha": "a" * 40,
            "head_branch": "main",
            "event": "workflow_run",
            "path": ".github/workflows/reviewed-successors.yml",
            "run_attempt": 2,
            "head_repository": {"full_name": "owner/project"},
            "status": "completed",
            "conclusion": "success",
        }
        self.job = {
            "id": 34,
            "name": "successors",
            "conclusion": "success",
            "run_attempt": 2,
            "head_sha": self.run["head_sha"],
        }
        self.api = Mock()
        self.sleep = Mock()
        for ctx in (
            patch.object(ops, "api", self.api),
            patch.object(ops.time, "sleep", self.sleep),
            patch.dict(
                sys.modules,
                prepare_refresh_trial=SimpleNamespace(_lines=str.splitlines),
            ),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)

    def runs(self, **changes):
        return json.dumps({"workflow_runs": [dict(self.run, **changes)]})

    def measure(self):
        return ops.successor_evidence(self.run, "current", "release")

    def test_accepts_receipt_that_finishes_second(self):
        self.api.side_effect = [
            self.runs(status="in_progress", conclusion=None),
            self.runs(),
            json.dumps({"jobs": [self.job]}),
            b'{"scope": "reviewed_successors", "revision": "current", "selector": "release"}',
        ]
        self.assertEqual(self.measure()["revision"], "current")
        self.sleep.assert_called_once_with(20)
        self.assertEqual(self.api.call_args.args[0], "jobs/34/logs")

    def test_wait_is_bounded(self):
        self.api.return_value = self.runs(status="queued", conclusion=None)
        with self.assertRaises(ValueError):
            self.measure()
        self.assertEqual(self.sleep.call_args_list, [call(20), call(40), call(60)])
        self.assertEqual(self.api.call_count, 4)

    def test_no_retry_of_failure_or_untrusted_run(self):
        for result in (
            self.runs(head_sha="other"),
            self.runs(head_repository={"full_name": "fork/project"}),
            self.runs(event="push"),
            self.runs(head_branch="dev"),
            self.runs(path="another.yml"),
            json.dumps(
                {
                    "workflow_runs": [
                        self.run,
                        dict(self.run, id=20, conclusion="failure"),
                    ]
                }
            ),
        ):
            self.api.return_value = result
            with self.assertRaises(ValueError):
                self.measure()
        self.sleep.assert_not_called()

    def test_no_stale_attempt_revision_or_selector(self):
        self.api.side_effect = [
            self.runs(),
            json.dumps({"jobs": [dict(self.job, run_attempt=1)]}),
        ]
        with self.assertRaises(ValueError):
            self.measure()
        for revision, selector in (("current", "wrong"), ("stale", "release")):
            log = json.dumps(
                {
                    "scope": "reviewed_successors",
                    "revision": revision,
                    "selector": selector,
                }
            ).encode()
            self.api.side_effect = [self.runs(), json.dumps({"jobs": [self.job]}), log]
            with self.assertRaises(ValueError):
                self.measure()
        self.sleep.assert_not_called()
