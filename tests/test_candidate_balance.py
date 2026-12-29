"""Synthetic public aggregates only."""
import importlib.util
import json
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[1] / "research/candidate_balance.py"
spec = importlib.util.spec_from_file_location("candidate_balance", path)
balance = importlib.util.module_from_spec(spec)
spec.loader.exec_module(balance)


def sample():
    meta = dict(id=45, run_attempt=2, path=balance.PATH, status="completed", conclusion="failure",
                head_branch="main", head_repository={"full_name": balance.REPO},
                event="workflow_run", head_sha="a" * 40)
    jobs = [dict(id=100+i, run_id=45, run_attempt=2, status="completed", head_sha="a"*40,
                 conclusion="failure", name=f"transform ({i})") for i in range(4)]
    return meta, jobs


def lines(shard, **overrides):
    record = dict.fromkeys(balance.FIELDS, 0)
    record.update(schema_version=1, shard=shard, shards=4, new_attempts=3,
                  current_check_attempts=2, historical_attempts=1, extracted=1, fresh_quarantines=1,
                  reused=2, reused_quarantines=1, quarantined=2, attachment_reviews=2,
                  private_readback_verified=7)
    record.update(overrides)
    triage = dict(lane="unbound", report_verified=True, verified_rows=9, reused_rows=20,
                  failures=[dict(reason=k, count=1) for k in
                            ("prior_extraction_refusal", "new_extraction_refusal")],
                  new_attachments=[dict(files=1)], new_candidates=[dict(rows=9)])
    prefix = f"transform ({shard})\tExtract unbound archived candidates for private review\tstamp "
    return (prefix + "transform_triage " + json.dumps(triage) + "\n"
            + prefix + json.dumps(record, sort_keys=True))


def run(meta, jobs):
    def read(path):
        assert path.startswith("runs/45/attempts/2")
        return json.dumps(dict(total_count=len(jobs), jobs=jobs) if "/jobs?" in path else meta)

    def logs(run, attempt, job):
        assert (run, attempt) == (45, 2)
        return lines(job - 100)
    return balance.audit(45, 2, read, logs)


def test_failed_attempt_with_verified_results():
    result = run(*sample())
    assert result["transform_succeeded"] is False
    counts = result["candidates"]
    assert counts["verified_rows"] == 36 and counts["reused_rows"] == 80
    assert counts["new_attachments"] == 4 and counts["attachment_reviews"] == 8
    assert counts["quarantined"] == 8 and counts["fresh_quarantines"] == 4
    assert counts["new_attempts"] == 12


@pytest.mark.parametrize("changes", [dict(run_attempt=1), dict(run_id=46), dict(head_sha="b"*40),
                                     dict(id=101), dict(name="transform (1)"), dict(conclusion="skipped")])
def test_mixed_jobs(changes):
    meta, jobs = sample()
    jobs[0].update(changes)
    with pytest.raises(ValueError):
        run(meta, jobs)


def test_incomplete_or_duplicate():
    meta, jobs = sample()
    with pytest.raises(ValueError):
        run(meta, jobs[:-1])
    with pytest.raises(ValueError):
        balance.measure(lines(0) + "\n" + lines(0), 0)
    with pytest.raises(ValueError):
        balance.measure(lines(0).replace("true", "false"), 0)


@pytest.mark.parametrize("changes", [dict(private_readback_verified=6), dict(new_attempts=True),
                                     dict(publications=1), dict(fresh_quarantines=0), dict(extracted=-1)])
def test_bad_count(changes):
    with pytest.raises(ValueError):
        balance.measure(lines(0, **changes), 0)


def packet_fixture():
    meta, jobs = sample()
    raw = {}
    for i, job in enumerate(jobs):
        job["steps"] = [dict(name=balance.STEP, number=62, status="completed", conclusion="failure",
                             started_at="2026-12-29T01:01:01Z", completed_at="2026-12-29T01:01:04Z")]
        lane, report = [json.loads(row.split("stamp ")[-1].removeprefix("transform_triage "))
                        for row in lines(i).splitlines()]
        lane["source"] = report["private"] = lane["failures"][0]["detail"] = "excluded"
        lane["new_candidates"][0]["trace"] = "excluded"
        raw[f"jobs/{job['id']}/logs"] = "\n".join([
            "2026-12-29T01:01:00.0352Z transform_triage " + json.dumps(lane),
            "2026-12-29T01:01:01.0000Z ##[group]Run python -m white_list_archive.acquisition.candidate_extract --state",
            "2026-12-29T01:01:02.98412Z " + json.dumps(report, sort_keys=True),
            "2026-12-29T01:01:02.98412Z transform_triage " + json.dumps(dict(lane, lane="bound")),
            "2026-12-29T01:01:03.523Z transform_triage " + json.dumps(lane),
            "2026-12-29T01:01:05.533Z " + json.dumps(report, sort_keys=True),
        ])

    def read(path):
        if path in raw:
            return raw[path]
        assert path.startswith("runs/45/attempts/2")
        return json.dumps(dict(total_count=len(jobs), jobs=jobs) if "/jobs?" in path else meta)
    return read, jobs, raw


def test_collect_then_compare(tmp_path):
    read, jobs, raw = packet_fixture()
    out = tmp_path / "calculations.json"
    first = balance.audit(45, 2, read, collect=out)
    assert first["evidence"] == "github_job_output"
    packet = out.read_bytes()
    assert b"excluded" not in packet
    raw.clear()
    second = balance.audit(45, 2, read, aggregates=packet)
    assert second["evidence"] == "supplied_aggregates"
    assert first["aggregate_sha256"] == second["aggregate_sha256"]
    assert first["candidates"] == second["candidates"] == run(*sample())["candidates"]
    with pytest.raises(ValueError):
        balance.audit(45, 2, read, collect=out, aggregates=packet)
    with pytest.raises(ValueError):
        balance.audit(45, 2, read, logs=lambda *_: "")


@pytest.mark.parametrize("bad", [
    "missing", "inverted", "empty", "wrong_lane", "step", "started", "status", "command", "duplicate",
    "wrong_attempt", "extra_step", "extra_field", "bad_number", "id", "trace", "unbalanced", "shard",
    "unknown_refusal", "invalid_rows", "bad_revision", "repeated", "malformed", "bad_job", "extra_column",
    "wrong_marker", "mismatched", "missing_job", "superseded", "extra_top", "other_lane", "wrong_time",
])
def test_bad_evidence(tmp_path, bad):
    read, jobs, raw = packet_fixture()
    out = tmp_path / "evidence"
    balance.audit(45, 2, read, collect=out)
    packet = json.loads(out.read_bytes())
    part = packet["parts"][2]
    triage = part["triage"]
    step = jobs[2]["steps"][0]
    changes = {
        "missing": lambda: packet["parts"].pop(),
        "inverted": lambda: part.update(reported_at="2026-12-29T01:01:04Z"),
        "empty": lambda: part.update(triaged_at=""),
        "wrong_lane": lambda: triage.update(lane="bound"),
        "step": lambda: step.update(number=63),
        "started": lambda: step.update(started_at="2026-12-29T01:01:03Z"),
        "status": lambda: step.update(status="cancelled"),
        "command": lambda: step.update(name="Not the right step"),
        "duplicate": lambda: jobs[2]["steps"].append(step),
        "wrong_attempt": lambda: packet.update(attempt=1),
        "extra_step": lambda: part.update(detail="excluded"),
        "extra_field": lambda: triage["new_attachments"][0].update(detail="excluded"),
        "bad_number": lambda: part["counts"].update(extracted=True),
        "id": lambda: part.update(job=103),
        "trace": lambda: triage["failures"][0].update(trace="excluded"),
        "unbalanced": lambda: part["counts"].update(extracted=9),
        "shard": lambda: part["counts"].update(shard=3),
        "unknown_refusal": lambda: triage["failures"].append(dict(reason="unknown", count=0)),
        "invalid_rows": lambda: triage.update(new_candidates={}),
        "bad_revision": lambda: packet.update(revision="f" * 40),
        "repeated": lambda: packet["parts"].reverse(),
        "malformed": lambda: triage.update(report_verified=False),
        "bad_job": lambda: jobs[2].update(id=0),
        "extra_column": lambda: part["counts"].update(detail="excluded"),
        "wrong_marker": lambda: packet.update(schema=True),
        "mismatched": lambda: packet.update(run=44),
        "missing_job": lambda: jobs.pop(),
        "superseded": lambda: step.update(conclusion="skipped"),
        "extra_top": lambda: packet.update(notes="excluded"),
        "other_lane": lambda: triage.update(extra="excluded"),
        "wrong_time": lambda: part.update(triaged_at="2026-12-29T01:01:05Z"),
    }
    changes[bad]()
    with pytest.raises(ValueError):
        balance.audit(45, 2, read, aggregates=json.dumps(packet).encode())


@pytest.mark.parametrize("bad", ["no_output", "no_command", "repeated", "repeated_field", "no_triage"])
def test_failed_collect_never_writes(tmp_path, bad):
    read, _, raw = packet_fixture()
    path = "jobs/103/logs"
    lines = raw[path].splitlines()
    raw[path] = {
        "no_output": "",
        "no_command": raw[path].replace("##[group]", "ordinary"),
        "repeated": raw[path] + "\n" + lines[2],
        "repeated_field": raw[path].replace('"lane":', '"lane":"bound","lane":'),
        "no_triage": raw[path].replace("transform_triage", "other"),
    }[bad]
    out = tmp_path / "should-not-exist"
    with pytest.raises(ValueError):
        balance.audit(45, 2, read, collect=out)
    assert not out.exists()


def test_preserve_file_and_refuse_duplicate_keys(tmp_path):
    read, _, _ = packet_fixture()
    out = tmp_path / "preexisting"
    out.write_bytes(b"untouched")
    with pytest.raises(FileExistsError):
        balance.audit(45, 2, read, collect=out)
    assert out.read_bytes() == b"untouched"
    with pytest.raises(ValueError, match="Duplicate JSON field"):
        balance.audit(45, 2, read, aggregates=b'{"schema":1,"schema":1}')


def test_compare_separate_attempts(tmp_path, monkeypatch):
    import csv

    monkeypatch.syspath_prepend(str(path.parent))
    import candidate_series

    read, jobs, _ = packet_fixture()
    first, second = tmp_path / "first", tmp_path / "second"
    balance.audit(45, 2, read, collect=first)
    second.write_bytes(first.read_bytes().replace(b'"attempt": 2', b'"attempt": 3'))

    def two_attempts(key):
        value = read(key.replace("/attempts/3", "/attempts/2"))
        if "/attempts/3" in key:
            return value.replace('"run_attempt": 2', '"run_attempt": 3')
        return value

    attempts = candidate_series.compare([second, first], read=two_attempts)
    target = tmp_path / "results"
    candidate_series.write(attempts, target)
    results = json.loads((target / "tentativi.json").read_bytes())
    assert [r["attempt"] for r in results] == [2, 3]
    assert [r["candidates"]["new_attempts"] for r in results] == [12, 12]
    assert "excluded" not in (target / "tentativi.json").read_text()
    with (target / "tentativi.csv").open() as stream:
        assert [row["fresh_quarantines"] for row in csv.DictReader(stream)] == ["4", "4"]
    text = (target / "tentativi.md").read_text()
    assert "45/attempts/2" in text and "45/attempts/3" in text
    assert text.count("non riuscito") == 2 and "Totale" not in text
    with pytest.raises(FileExistsError):
        candidate_series.write(attempts, target)
    with pytest.raises(ValueError):
        candidate_series.compare([first, first], read=two_attempts)
    with pytest.raises(ValueError):
        candidate_series.compare([], read=two_attempts)
