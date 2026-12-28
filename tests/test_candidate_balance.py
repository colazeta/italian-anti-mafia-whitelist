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
