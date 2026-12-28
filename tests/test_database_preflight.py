from contextlib import contextmanager
from pathlib import Path

import pytest

from white_list_archive.acquisition import database_preflight as qa


def test_probe_missing_config_does_not_connect():
    def connect(_):
        pytest.fail("unexpected database connection")
    assert qa.probe("", connect) == (False, "private_database_configuration_missing")


@pytest.mark.parametrize("row,expected", [((1,), True), ((0,), False), (None, False)])
def test_probe_one_connection_one_read_only_query(row, expected):
    calls = []

    class Cursor:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def execute(self, query):
            calls.append(query)
        def fetchone(self):
            return row

    class Connection:
        def cursor(self):
            return Cursor()

    @contextmanager
    def connect(_):
        calls.append("connect")
        yield Connection()

    assert qa.probe("synthetic", connect)[0] is expected
    assert calls == ["connect", "SELECT 1"]


def test_provider_failure_never_exports_message_or_dsn(monkeypatch, tmp_path, capsys):
    def connect(_):
        raise RuntimeError("PRIVATE HOST OR CREDENTIAL")
    result = qa.probe("PRIVATE DSN", connect)
    assert result == (False, "private_database_unavailable")
    monkeypatch.setattr(qa, "probe", lambda _: result)
    monkeypatch.setenv("EVIDENCE_DATABASE_URL", "PRIVATE DSN")
    path = tmp_path / "outputs"
    monkeypatch.setenv("GITHUB_OUTPUT", str(path))
    assert qa.main() == 0  # terminal workflow gate, not false success
    output = path.read_text()
    assert output == "available=false\nreason=private_database_unavailable\n"
    assert "PRIVATE" not in output + capsys.readouterr().out


def test_workflow_gates_only_database_dependent_stages_and_retains_failure():
    workflow = (Path(__file__).resolve().parents[1] /
                ".github/workflows/transform-reviewed-captures.yml").read_text()
    def step(name):
        return workflow.split("      - name: " + name + "\n", 1)[1].split(
            "\n      - name: ", 1)[0].split("\n      #", 1)[0]

    for name in (
        "Recover and replay reviewed archive manifests",
        "Materialise exact reviewed Ascoli source snapshot (private only)",
        "Reconcile exact historical capture checks in PostgreSQL (source only)",
        "Interpret changed captures from verified archive objects",
        "Backfill bounded missing snapshots of exact approved archived inputs",
        "Retain consistent private database KPI checkpoint",
    ):
        assert "steps.db-preflight.outcome == 'success'" in step(name)
        assert "steps.db-preflight.outputs.available == 'true'" in step(name)
    for name in (
        "Audit archived Cagliari November pairs (source only)",
        "Verify Oristano December ODS successors (source only)",
        "Check exact Catania 13 November candidate originals (read-only)",
        "Stage immutable private Catania tail review packet",
        "Prepare bounded archived release-readiness metadata (no approval)",
        "Extract unbound archived candidates for private review",
    ):
        assert "db-preflight" not in step(name)
    successor = step("Verify Oristano December ODS successors (source only)")
    assert "steps.load-capture-index.outcome == 'success'" in successor
    assert "steps.transform-contracts.outcome == 'success'" in successor
    assert 'pin=00bc2f89347b9c59c87f027a4b02838af1281fe0' in successor
    assert 'git merge-base --is-ancestor "$pin" "$ROBOT_STATE_REVISION"' in successor
    assert 'git show "$pin:state.json"' in successor
    assert '--robot-revision "$pin"' in successor
    assert '--successor-state "${RUNNER_TEMP}/oristano-successor-state.json"' in successor
    preflight = step("Check private database availability without exposing provider details")
    assert "timeout --kill-after=5s 45s python -m " in preflight
    assert "timeout-minutes: 2" in preflight
    assert "continue-on-error: true" in preflight
    terminal = step("Surface blocked private database stages after independent work")
    assert "always()" in terminal and "exit 1" in terminal
    archive = step("Retain reviewed observations independently of PostgreSQL")
    assert "--archive-only" in archive and "EVIDENCE_DATABASE_URL: ''" in archive
    assert "db-preflight" not in archive and "db-transform" not in archive
    assert "steps.load-capture-index.outcome == 'success'" in archive
    assert "steps.transform-contracts.outcome == 'success'" in archive
    assert "steps.archive-transform" not in terminal and "db-preflight" not in terminal
    assert workflow.index(archive) < workflow.index(step("Interpret changed captures from verified archive objects"))
    for condition in ("steps.ascoli-write.outcome == 'failure'",
                      "steps.historical-write.outcome == 'failure'"):
        assert condition in terminal


def test_probe_is_shared_without_suppressing_independent_archive_work():
    workflow = (Path(__file__).resolve().parents[1] /
                ".github/workflows/transform-reviewed-captures.yml").read_text()
    probe, shards = workflow.split("\n  database-probe:\n", 1)[1].split("\n  transform:\n", 1)
    command = "python -m white_list_archive.acquisition.database_preflight"
    assert workflow.count(command) == 1 and command in probe
    assert "needs.freeze-inputs.outputs.code_revision" in probe
    assert "EVIDENCE_ACCESS_KEY_ID" not in probe
    assert "needs: [freeze-inputs, database-probe]" in shards
    assert "!cancelled() && needs.freeze-inputs.result == 'success'" in shards
    assert "needs.database-probe.result == 'success' && needs.database-probe.outputs.available == 'true'" in shards
    assert "echo 'available=false'" in shards
