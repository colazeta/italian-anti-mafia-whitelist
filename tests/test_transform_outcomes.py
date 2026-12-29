"""Synthetic aggregate reports and control flow, no network or production data."""
import json
from pathlib import Path
import re

import pytest

WORKFLOW = Path(".github/workflows/transform-reviewed-captures.yml").read_text()


def label(lane):
    return {"archive": "Archivio", "candidate": "Candidati", "sql": "SQL"}[lane]


def step(name):
    return WORKFLOW.split("      - name: " + name + "\n", 1)[1].split("\n      - name: ", 1)[0]


def permitted(name, *, cancelled=False, **state):
    """Model the conjunctions in this workflow. Reject unrecognised guards."""
    expression = re.search(r"if: \$\{\{ (.+) \}\}", step(name))[1]
    terms = expression.split(" && ")
    assert "!cancelled()" in terms  # Avoid implicit success() after a failure.
    allowed = not cancelled
    for term in terms:
        if term in {"!cancelled()", "always()"}:
            continue
        key, value = re.fullmatch(r"steps\.(.+) == '(success|true)'", term).groups()
        allowed &= state[key] == value
    return allowed


CONTRACTS = "Validate transformer and candidate-extraction selection contracts"
INDEX = "Load safe current capture index"
ARCHIVE = "Retain reviewed observations independently of PostgreSQL"
CANDIDATES = "Extract unbound archived candidates for private review"
SQL = "Interpret changed captures from verified archive objects"
BACKFILL = "Backfill bounded missing snapshots of exact approved archived inputs"


@pytest.mark.parametrize("failure", ["none", "legacy", "probe", "runtime", "contracts", "index", "cancelled"])
def test_failed_checks_preserve_only_independent_work(failure):
    state = {
        "parser-runtime.outcome": "failure" if failure == "runtime" else "success",
        "transform-contracts.outputs.prior_checks": "failure" if failure == "legacy" else "success",
        "db-preflight.outcome": "success",
        "db-preflight.outputs.available": "false" if failure == "probe" else "true",
        "cancelled": failure == "cancelled",
    }
    assert "id: parser-runtime" in step("Prepare parser runtime")
    assert "PRIOR_CHECKS: ${{ job.status }}" in step(CONTRACTS)
    assert 'echo "prior_checks=$PRIOR_CHECKS" >> "$GITHUB_OUTPUT"' in step(CONTRACTS)
    assert "tests/test_candidate_extract.py" in step(CONTRACTS)
    assert "tests/test_transform_outcomes.py" in step(CONTRACTS)
    for name, result, fault in ((CONTRACTS, "transform-contracts", "contracts"),
                                (INDEX, "load-capture-index", "index")):
        passed = "failure" if failure == fault else "success"
        state[result + ".outcome"] = passed if permitted(name, **state) else "skipped"
    for name in (ARCHIVE, CANDIDATES):
        assert permitted(name, **state) is (failure in ("none", "legacy", "probe"))
        assert "EVIDENCE_DATABASE_URL: ''" in step(name)
        assert "continue-on-error" not in step(name)
    for name in (SQL, BACKFILL):
        assert permitted(name, **state) is (failure == "none")
    assert "--archive-only" in step(ARCHIVE)
    assert "fail-fast: false" in WORKFLOW
    assert "steps.candidate-extract.outcome" in step("Record safe operational totals")
    assert "id: candidate-extract" in step(CANDIDATES)


def test_pinned_index_never_uses_branch_head_as_input():
    body = step(INDEX)
    assert '[[ "$ROBOT_STATE_REVISION" =~ ^[0-9a-f]{40}$ ]]' in body
    assert 'git cat-file -e "$ROBOT_STATE_REVISION:state.json" || git fetch --no-tags origin robot-state' in body
    assert 'git show "$ROBOT_STATE_REVISION:state.json" >' in body
    assert "FETCH_HEAD" not in body and "git show robot-state" not in body


@pytest.fixture
def reports(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import transform_outcomes as audit

    common = dict(schema_version=1, shard=1, shards=4, publications=0, deferred=2, blocked=0,
                  source_quality_flags=0, secret="PRIVATE")
    archive = dict(common, changed_sources=2, transformed=2, reused=0, quarantined=0, archive_verified=2,
                   database_verified=0, database_tls_verified=False, private_report_verified=True)
    sql = dict(archive, transformed=1, reused=1, archive_verified=0, database_verified=2, database_tls_verified=True)
    candidate = dict(common, new_attempts=6, current_check_attempts=4, historical_attempts=2,
                     extracted=4, reused=2, quarantined=4, fresh_quarantines=1, reused_quarantines=2,
                     unverified_attempts=1, private_readback_verified=10, attachment_reviews=1)
    states = {"archive": "success", "sql": "success", "candidate": "failure"}
    data = {"archive": archive, "sql": sql, "candidate": candidate}

    def run(sql_available="true"):
        for key, body in data.items():
            path = tmp_path / audit.LANES[key] / "summary.json"
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps(body))
        text, invalid = audit.summary(tmp_path, 1, states, sql_available)
        assert "PRIVATE" not in text
        return text, invalid

    return states, data, run


def test_private_sql_unavailable_and_held_candidate_are_visible(reports):
    states, data, run = reports
    states["sql"] = "skipped"
    del data["sql"]
    assert run()[1]  # Affirmative probe, missing step.
    text, invalid = run("false")
    assert not invalid
    assert "**SQL** · non eseguito" in text and "**Archivio** · riuscito" in text
    assert "**Candidati** · fallito" in text
    assert "rifiuti nuovi 1" in text and "rifiuti riusati 2" in text and "non verificati 1" in text


def test_zero_input_does_not_claim_private_readback(reports):
    _, data, run = reports
    data["archive"].update(changed_sources=0, transformed=0, archive_verified=0, private_report_verified=False)
    text, invalid = run()
    assert not invalid and "Rapporto privato riletto n.d." in text
    assert "**SQL** · riuscito" in text and "TLS verificato sì" in text


@pytest.mark.parametrize("lane,overrides", [
    ("archive", {"transformed": 1}), ("archive", {"archive_verified": False}),
    ("archive", {"database_verified": 2}), ("archive", {"private_report_verified": False}),
    ("archive", {"publications": 1}), ("sql", {"database_tls_verified": False}),
    ("sql", {"database_verified": 1}), ("sql", {"shard": 2}),
    ("candidate", {"historical_attempts": -1}), ("candidate", {"private_readback_verified": 9}),
    ("candidate", {"fresh_quarantines": 0}), ("candidate", {"extracted": 2}),
    ("candidate", {"shards": 3}), ("candidate", {"reused": "PRIVATE"})])
def test_bad_proof_does_not_hide_other_lanes(reports, lane, overrides):
    _, data, run = reports
    data[lane].update(overrides)
    text, invalid = run()
    assert invalid and text.count("incompleto") == 1
    assert f"**{label(lane)}** · esito incompleto" in text
    assert text.count("riuscito") >= 1


@pytest.mark.parametrize("lane", ["sql", "archive", "candidate"])
def test_missing_reports_never_receive_success_credit(reports, lane):
    states, data, run = reports
    states[lane] = "success"
    del data[lane]
    text, invalid = run()
    assert invalid and f"**{label(lane)}** · esito incompleto" in text


def test_reused_refusals_alone_cannot_become_success(reports):
    states, data, run = reports
    states["candidate"] = "success"
    data["candidate"].update(new_attempts=0, current_check_attempts=0, historical_attempts=0,
                             extracted=0, fresh_quarantines=0, unverified_attempts=0,
                             quarantined=2, private_readback_verified=5)
    assert run()[1]
    states["candidate"] = "failure"
    text, invalid = run()
    assert not invalid and "rifiuti riusati 2" in text and "**Candidati** · fallito" in text


@pytest.mark.parametrize("available", [None, "false", "True"])
def test_report_needs_affirmative_probe_for_sql_credit(reports, available):
    _, _, run = reports
    text, invalid = run(available)
    assert invalid and "**SQL** · esito incompleto" in text
    assert "TLS" not in text and "**Archivio** · riuscito" in text
