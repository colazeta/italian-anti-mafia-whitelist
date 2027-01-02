"""Synthetic, offline Actions API responses and a repository-format workflow."""

import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path("research").resolve()))
import workflow_calendar as calendar
import workflow_readback as readback
import workflow_snapshot as snapshot


NAME = calendar.ROBOTS
PATH = ".github/workflows/" + NAME
SHA = "1" * 40
SOURCE = """name: Synthetic workflow
on:
  push:
    branches: [main]
    paths:
      - src/**
      - '!src/lib'
  workflow_dispatch:
    inputs:
      key:
        type: choice
        required: true
        options:
          - discarded
  workflow_run:
    workflows: [Upstream]
    types: [completed]
  schedule:
    - cron: '17 4 * * 0'
    - cron: '17 4 * * 1-6'
    - cron: '17 16 * * *'
permissions:
  contents: read
concurrency:
  group: guard
jobs:
  check:
    runs-on: ubuntu-latest
    environment: discarded
    steps:
      - uses: actions/checkout@v6
  deploy:
    if: github.ref == 'refs/heads/main'
    needs: check
    runs-on: ubuntu-latest
    timeout-minutes: 10
    permissions:
      actions: read
    concurrency:
      group: ${{ github.ref }}-discarded
      cancel-in-progress: true
    strategy:
      max-parallel: 1
      matrix:
        key: [1,2]
    outputs:
      metric: discarded
    steps:
      - run: echo discarded
"""


def event(run_id=1, at="2026-12-26T16:17:00Z", trigger="schedule", **extra):
    row = dict(id=run_id, run_attempt=1, head_sha=SHA, path=PATH, event=trigger,
               head_branch="main", created_at=at, updated_at="2026-12-27T17:00:00Z",
               run_started_at=at, status="completed", conclusion="success", display_title="discarded")
    return {**row, **extra}


def sample(*runs):
    scheduled = [r for r in runs if r["event"] == "schedule"]
    workflow = dict(path=PATH, id=1, state="active", created_at="2026-01-01T00:00:00Z",
                    main_records=len(runs), recent=list(runs[:5]), last=next(iter(runs), None),
                    latest_success=next((r for r in runs if r["conclusion"] == "success"), None))
    return dict(checkout=SHA, remote_at_start=SHA, robot_state="2" * 40, registry_entries=4,
                start="2026-12-27T16:00:00Z", observed_at="2026-12-27T18:00:00Z",
                workflows={NAME: workflow}, schedule={NAME: scheduled}, schedule_totals={NAME: len(scheduled)})


def report(data, details=None, source=SOURCE):
    return readback.report(data, {PATH: source}, details)


def test_versioned_calendar_half_open_offsets_overlap_and_evidence():
    data = sample(event(4, "2026-12-27T16:17:01Z", "push"),
                  event(3, "2026-12-27T16:17:00Z", "workflow_dispatch"),
                  event(2, "2026-12-26T17:18:00+01:00", run_attempt=2, conclusion="failure"),
                  event(), event(5, "2026-12-26T16:16:59Z"))
    result = report(data)
    assert result["summary"]["recent_main"]["sample"] == 5
    assert result["summary"]["distinct_runs_timing"]["sample"] == 5
    clock = result["calendar"][NAME]
    assert clock["attempts_after_first"] == 1
    assert (clock["runs"], clock["successful_runs"]) == (3, 2)
    assert clock["schedule_health_windows_checked"] == 3
    assert clock["windows"][0]["start"] == "2026-09-28T04:17:00Z"
    first, second, third, current = clock["windows"][-4:]
    assert first["calendar_pr"] == 207 and first["ids"] == [5]
    assert first["end_exclusive"] == second["start"] == "2026-12-26T16:17:00Z"
    assert second["calendar_pr"] == 740 and second["ids"] == [1, 2]
    assert second["first_offset_s"] == 0 and second["failures"] == second["success"] == 1
    assert clock["multiple_starts"] == [second["start"]]
    assert third["start"] in clock["empty_closed"]
    assert third["start"] not in clock["confirmed_empty_api_windows"]
    assert current["open"] and not current["events"] and current["start"] not in clock["empty_closed"]
    assert clock["first_offset_s"]["n"] == 2
    del data["schedule_totals"]
    assert report(data)["calendar"][NAME]["confirmed_empty_api_windows"] is None


def test_weekly_first_sunday_and_before_calendar_change():
    name = calendar.TRANSFORM
    path = ".github/workflows/" + name
    source = Path(path).read_text()
    now = calendar.instant("2026-12-27T18:43:00Z")
    clock = calendar.calendar(name, source, readback.inventory(source), [], now, now, 0)
    assert clock["windows"][0]["start"] == "2026-11-08T18:43:00Z"
    assert clock["expected"] == 8 and clock["closed"] == len(clock["confirmed_empty_api_windows"]) == 7
    assert clock["windows"][-1]["observed_s"] == 0
    earlier = SOURCE.replace("    - cron: '17 4 * * 0'\n    - cron: '17 4 * * 1-6'\n"
                             "    - cron: '17 16 * * *'", "    - cron: '17 4 * * *'")
    data = sample()
    data["observed_at"] = data["start"] = "2026-12-25T18:00:00Z"
    windows = report(data, source=earlier)["calendar"][NAME]["windows"]
    assert {row["calendar_pr"] for row in windows} == {207}
    assert {row["start"][11:16] for row in windows} == {"04:17"}


@pytest.mark.parametrize("rule", ["'18 16 * * *'", "'*/15 * * * *'", "'17 16 * * *'\n      timezone: Europe/Rome"])
def test_unknown_calendar_is_not_backfilled(rule):
    clock = report(sample(event()), source=SOURCE.replace("'17 16 * * *'", rule))["calendar"][NAME]
    assert clock["expected"] is clock["confirmed_empty_api_windows"] is None
    assert not clock["windows"] and clock["runs"] == 1


def test_missing_or_conflicting_change_evidence(monkeypatch):
    def missing(*_):
        raise subprocess.CalledProcessError(1, ["git"])

    monkeypatch.setattr(calendar, "_literal_crons", missing)
    assert {r["evidence"] for r in report(sample())["calendar"][NAME]["evidence"]} == {"documented_only"}
    monkeypatch.setattr(calendar, "_literal_crons", lambda *_: ("other",))
    with pytest.raises(ValueError, match="differs"):
        report(sample())


def test_inventory_unobserved_and_project_definitions():
    result = report(sample())
    workflow = result["workflows"][0]
    assert workflow["triggers"]["push"]["paths"] == {"patterns": 2, "negated": 1}
    assert workflow["triggers"]["workflow_dispatch"]["inputs"]["key"] == dict(type="choice", required=True)
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"]["group"] == "guard"
    assert workflow["jobs"]["check"]["actions"] == ["actions/checkout@v6"]
    job = workflow["jobs"]["deploy"]
    assert job["needs"] == ["check"] and job["outputs"] == ["metric"]
    assert job["exact_main_guard"] and job["matrix_axes"] == ["key"]
    assert job["permissions"] == {"actions": "read"} and job["concurrency"]["dynamic"]
    assert workflow["sample"]["sample"] == 0 and workflow["last"] is None
    assert "discarded" not in json.dumps(result)
    for path in Path(".github/workflows").glob("*.y*ml"):
        assert readback.inventory(path.read_text())["jobs"]


@pytest.mark.parametrize("bad", [("needs: check", "needs: no_job"), ("on:\n", "on: [push]\n"),
                                 ("key:\n", "key:\n      key:\n"), ("paths:", "unknown:")])
def test_unsupported_workflow(bad):
    with pytest.raises(ValueError):
        readback.inventory(SOURCE.replace(*bad))


@pytest.mark.parametrize("change", [
    dict(head_branch="dev"), dict(path=PATH + "@dev"), dict(status="in_progress"),
    dict(event="private"), dict(run_attempt=True), dict(head_sha="1" * 7),
    dict(updated_at="2026-12-27T18:00:01Z"), dict(created_at="2026-12-26"),
    dict(created_at="2026-09-27T04:17:00Z"),
])
def test_mixed_revisions_invalid_times_and_wrong_branch_rejected(change):
    with pytest.raises(ValueError):
        report(sample(event(**change)))


def test_incomplete_pagination_unknown_workflows_wrong_trigger_and_conflicting_rows():
    cases = [
        dict(schedule_totals={NAME: 2}), dict(schedule={NAME: [event(trigger="workflow_run")]}),
        dict(schedule={NAME: [event(conclusion="failure")]}), dict(remote_at_start="3" * 40),
        dict(schedule={NAME: [event(2)]}), dict(workflows={}),
        dict(schedule={NAME: [event(), event()]}, schedule_totals={NAME: 2}),
    ]
    for fields in cases:
        with pytest.raises(ValueError):
            report({**sample(event()), **fields})
    data = sample(event(trigger="push"))
    data["workflows"][NAME]["latest_success"] = event(2, trigger="push")
    with pytest.raises(ValueError):
        report(data)


def jobs(*rows, **extra):
    return {"1": {**dict(run_id=1, run_attempt=1, head_sha=SHA, jobs=list(rows)), **extra}}


JOB = dict(status="completed", conclusion="success",
           started_at="2026-12-26T16:18:00Z", completed_at="2026-12-26T16:19:00Z")


def test_attempt_duration_cost_proxy_and_retry_exclusions():
    details = jobs(JOB, {**JOB, "completed_at": "2026-12-26T16:20:00Z"}, {**JOB, "conclusion": "skipped"})
    result = report(sample(event()), details)
    span = result["attempts"]["1"]
    assert span["attempt_span_s"] == 120 and span["summed_job_s"] == 180
    assert span["first_job_latency_s"] == 60 and span["timed_jobs"] == 2
    assert result["summary"]["recent_main_timing"]["run_and_all_jobs_succeeded"] == 0
    assert result["workflows"][0]["sample"]["billable_minutes"] is None
    retry = report(sample(event(run_attempt=2)), jobs(JOB, run_attempt=2))
    assert retry["summary"]["recent_main"]["first_start_s"]["n"] == 0
    assert retry["attempts"]["1"]["first_job_latency_s"] is None
    assert calendar.stats([1, 2, 3, 10, None]) == dict(n=4, excluded=1, median=2.5, p95=10)


@pytest.mark.parametrize(("evidence", "reason"), [
    (jobs(), "no_jobs"), (jobs({**JOB, "conclusion": "skipped"}), "all_skipped"),
    (jobs(JOB, {**JOB, "status": "in_progress"}), "inconsistent_job_state"),
    (jobs({**JOB, "started_at": None}), "missing_timestamps"), (None, "not_supplied"),
])
def test_unmeasurable_attempts_preserve_run_outcome(evidence, reason):
    clock = report(sample(event()), evidence)["calendar"][NAME]
    assert clock["successful_runs"] == 1
    assert clock["timing"]["attempt_span_s"] == dict(n=0, excluded=1, median=None, p95=None)
    assert clock["timing"]["timing_statuses"] == {reason: 1}


@pytest.mark.parametrize("evidence", [
    jobs(JOB, run_attempt=2), jobs(JOB, head_sha="2" * 40), jobs(JOB, total_count=2),
    jobs({**JOB, "completed_at": "2026-12-26T16:00:00Z"}), {"9": {}},
])
def test_attempt_identity_counts_and_chronology(evidence):
    with pytest.raises(ValueError):
        report(sample(event()), evidence)


def test_snapshot_capture_skips_historical_registry_entries_and_deduplicates_jobs(monkeypatch):
    class Frozen:
        @staticmethod
        def now(tz):
            return calendar.instant("2026-12-27T18:00:00Z")

    monkeypatch.setattr(snapshot, "datetime", Frozen)
    monkeypatch.setattr(snapshot, "sources", lambda _: {PATH: SOURCE})
    monkeypatch.setattr(snapshot, "git", lambda *_: SHA)
    calls = []

    def get(route):
        calls.append(route)
        if route.startswith("git/ref/heads/"):
            return dict(object=dict(sha=SHA))
        if route.startswith("actions/workflows?"):
            entries = [sample()["workflows"][NAME], dict(id=2, path="old")]
            return dict(total_count=2, workflows=entries)
        if route.startswith("actions/workflows/1/runs?branch=main"):
            return dict(total_count=1, workflow_runs=[event()])
        assert route == "actions/runs/1/attempts/1/jobs?per_page=100&page=1"
        row = dict(id=2, run_id=1, run_attempt=1, head_sha=SHA, steps="discarded", **JOB)
        return dict(total_count=1, jobs=[row])

    data = snapshot.collect(get)
    collected = snapshot.attempts(get, data)
    assert snapshot.attempts(get, data, collected) == collected
    assert sum("jobs?" in route for route in calls) == 1
    assert data["registry_entries"] == 2 and len(data["workflows"]) == 1
    assert "discarded" not in json.dumps([data, collected, report(data, collected)])
    for ids in ((1, 1), (1, None)):
        pages = iter(ids)

        def partial(_):
            key = next(pages)
            return dict(total_count=2, jobs=[dict(id=key)] if key else [])

        with pytest.raises(ValueError):
            snapshot._pages(partial, "route", "jobs")


def test_cli_reproduces_safe_csv_and_json_and_refuses_overwrite(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(readback, "sources", lambda _: {PATH: SOURCE})
    monkeypatch.setattr(readback, "git", lambda *_: "1")
    source, evidence = tmp_path / "input", tmp_path / "jobs"
    source.write_text(json.dumps(sample(event())))
    evidence.write_text(json.dumps(jobs(JOB)))
    output = tmp_path / "out"
    args = [str(source), str(output), "--jobs", str(evidence)]
    readback.main(args)
    result = json.loads((output / "report.json").read_text())
    assert result["input_sha256"] == sha256(source.read_bytes()).hexdigest()
    assert result["jobs_sha256"] == sha256(evidence.read_bytes()).hexdigest()
    assert result["summary"] == json.loads(capsys.readouterr().out)
    with (output / "workflows.csv").open(encoding="utf-8-sig") as stream:
        row, = csv.DictReader(stream)
        assert row["checkout"] == SHA and row["attempt_median_s"] == "60"
    assert (output / "windows.csv").is_file()
    for path in output.iterdir():
        assert "discarded" not in path.read_text()
    with pytest.raises(SystemExit):
        readback.main(args)
    source.write_text('{"checkout":"discarded","checkout":"discarded"}')
    with pytest.raises(SystemExit):
        readback.main([str(source), str(tmp_path / "new")])
    assert not (tmp_path / "new").exists() and "discarded" not in capsys.readouterr().err
