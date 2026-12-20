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
