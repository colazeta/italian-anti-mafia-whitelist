"""Private reconciliation of delivered archive reviews, without external services."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest

from test_archive_commit import pair
from white_list_archive.acquisition import archive_sync as sync
from white_list_archive.acquisition import archive_commit as commit, archive_delivery as delivery

ROOT = Path("data/publication")
REV = "a" * 40


class Missing(Exception):
    response = {"Error": {"Code": "NoSuchKey"}}


def _entry(request, job=77):
    return request, dict(request_sha256=sync._digest(request), selector_sha256="b"*64,
                         release_tag="public-data-123-1", verification_job=job)


def _outcome(job, **kwargs):
    return dict(source_key=job["source_key"], status="reused_private_interpretation", records=1,
                database_readback="verified", database_tls_verified=True, qa_flags=[],
                publication_approved=False)


@pytest.fixture
def case(tmp_path, monkeypatch, pair):
    base, manifest, registry, store = pair
    monkeypatch.chdir(tmp_path)
    trial = dict(base, trial={"review_document": "docs/sources/sample.md"}, robot_revision="d"*40)
    commit.commit_archive_review(trial, manifest, registry, store)
    proof = commit.read_archive_commit(trial, manifest, store)
    delivery.complete_trial(store, delivery._completion(trial, manifest, proof))
    trial_path = ROOT / "archive_trials/sample.json"
    trial_path.parent.mkdir(parents=True)
    frozen = commit._encode(trial)
    trial_path.write_bytes(frozen)
    doc = Path("docs/sources/approval.md")
    doc.parent.mkdir(parents=True)
    doc.write_text(" ".join([sync._digest(trial), REV, *(c["records_sha256"] for c in base["changes"].values())]))
    with doc.open("a") as out:
        for field in ("purpose", "legal_basis", "identifier_necessity", "retention",
                      "transparency_and_rights", "distribution_approved"):
            print(f"\nreview.{field}=yes", file=out)
    request = dict(base, publication={"review_document": str(doc)}, archive_delivery=dict(
        schema_version=1, review_sha256=hashlib.sha256(doc.read_bytes()).hexdigest(), trial_revision=REV, trial_file=str(trial_path), robot_revision=trial["robot_revision"]))
    monkeypatch.setattr(delivery, "_revision", lambda rev, ref: rev)
    monkeypatch.setattr(delivery.subprocess, "check_output", lambda *a, **kw: frozen)
    monkeypatch.setattr(delivery, "frozen_state", Mock(return_value={}))
    bindings = [{k: s[k] for k in ("source_key", "resources", "parser_revision", "projector_revision")}
                for s in manifest["sources"]]
    monkeypatch.setattr(sync, "select_archive_inputs", Mock(return_value=bindings))
    monkeypatch.setattr(sync.auto_transform, "transform_one", Mock(side_effect=_outcome))
    original = store.client.get_object

    def get(**kwargs):
        try:
            return original(**kwargs)
        except KeyError:
            raise Missing() from None

    monkeypatch.setattr(store.client, "get_object", get)
    return request, store, proof


def _markers(store):
    return [v for k, v in store.client.objects.items() if k.startswith(sync._PREFIX)]


def test_sync_consumes_only_delivered_requests(case, monkeypatch):
    request, store, proof = case
    folder = ROOT / "archive_replay_requests"
    folder.mkdir()
    ledger = ROOT / sync.replay_queue.LEDGER
    (folder / "legacy.json").write_text("{}")
    (folder / "pending.json").write_bytes(commit._encode(request))
    ledger.write_bytes(commit._encode({"legacy.json": _entry({})[1]}))
    monkeypatch.setattr(sync.StoreConfig, "from_env", lambda: pytest.fail("No archive access"))
    assert not sync.delivered() and sync.main() == 0
    ledger.write_bytes(commit._encode({"pending.json": _entry(request)[1]}))
    entries = sync.delivered()
    assert entries == [_entry(request)]
    report = sync.reconcile(entries, store, "test", REV)
    assert report == dict(delivered=1, previously_confirmed=0, verified_now=1, blocked=0,
                          deferred=0, publications=0)
    delivery.frozen_state.assert_called_once_with("d"*40)
    calls = sync.auto_transform.transform_one.call_args_list
    assert len(calls) == 2
    for call in calls:
        job = call.args[0]
        assert job["config"] in request["config"]["sources"]
        assert call.kwargs["code_revision"] == REV
        capture = job["captures"]["primary"]
        assert capture["url"] == capture["state"]["resource_url"]
        assert capture["state"]["sha256"] == job["config"]["sha256"]
    saved, = _markers(store)
    assert json.loads(saved)["verification"]["proof_sha256"] == sync._digest(proof)
    assert all(v not in saved for v in (b"example", b"resource_url", b"capture_id", b"taranto"))
    previous = sync.reconcile(entries, store, "test", REV)
    assert previous["previously_confirmed"] == 1 and previous["verified_now"] == 0
    assert sync.auto_transform.transform_one.call_count == 2 and sync.select_archive_inputs.call_count == 1
    (folder / "pending.json").write_text("{}")
    with pytest.raises(ValueError):
        sync.delivered()


@pytest.mark.parametrize("damage", ["proof", "trial", "change", "approval", "completion", "marker", "index"])
def test_missing_or_changed_identity_blocks_all_sql(case, damage):
    request, store, _ = case
    if damage == "proof":
        store.client.objects[next(k for k in store.client.objects if "/receipts/" in k)] = b"{}"
    elif damage == "trial":
        Path(request["archive_delivery"]["trial_file"]).write_text("{}")
    elif damage == "change":
        request["changes"]["taranto-listed"]["count"] += 1
    elif damage == "approval":
        Path(request["publication"]["review_document"]).write_text("")
    elif damage == "completion":
        store.client.objects[next(k for k in store.client.objects if "/trials/" in k)] = b"{}"
    elif damage == "marker":
        request["archive_delivery"]["schema_version"] = True
    else:
        request["archive_delivery"]["robot_revision"] = "0"*40
    assert sync.reconcile([_entry(request)], store, "test", REV)["blocked"] == 1
    sync.auto_transform.transform_one.assert_not_called()
    assert not _markers(store)


@pytest.mark.parametrize("bad", [dict(database_tls_verified=False), dict(database_readback="absent"),
                                 dict(records=99), dict(qa_flags=["unexpected"]), dict(publication_approved=True)])
def test_no_confirmation_of_partial_or_failed_sql_then_safe_retry(case, bad):
    request, store, _ = case
    entries = [_entry(request)]
    sync.auto_transform.transform_one.side_effect = lambda job, **kw: {
        **_outcome(job), **(bad if job["source_key"] == "taranto-listed" else {})}
    assert sync.reconcile(entries, store, "test", REV)["blocked"] == 1
    assert not _markers(store)
    sync.auto_transform.transform_one.side_effect = _outcome
    assert sync.reconcile(entries, store, "test", REV)["verified_now"] == 1


@pytest.mark.parametrize("complete", [True, False])
def test_changed_code_can_only_confirm_exact_historical_links(case, monkeypatch, complete):
    request, store, _ = case
    conn = MagicMock()
    monkeypatch.setattr(sync.auto_transform, "private_connection", lambda dsn: conn)
    monkeypatch.setattr(sync, "equivalent_revision", lambda before, after: before == after)
    versions = iter(s["parser_revision"] for s in sync.select_archive_inputs.return_value)
    conn.__enter__.return_value.execute.side_effect = lambda query, *a: (
        None if "READ ONLY" in query else Mock(fetchall=lambda: [("run", next(versions)+"+git."+REV)]))
    check = Mock(side_effect=None if complete else RuntimeError("Incorrect capture links"))
    monkeypatch.setattr(sync.auto_transform, "_check_committed_inputs", check)
    monkeypatch.setattr(sync.auto_transform, "read_snapshot_verified",
                        Mock(return_value=([{"source_status": "listed"}], {})))
    report = sync.reconcile([_entry(request)], store, "test", "f"*40)
    assert report["verified_now"] == int(complete)
    assert report["blocked"] == int(not complete)
    assert check.called and conn.__enter__.return_value.execute.call_args_list[0].args[0].endswith("READ ONLY")
    sync.auto_transform.transform_one.assert_not_called()
    if complete:
        assert json.loads(_markers(store)[0])["verification"]["mode"] == "read_only"
    else:
        assert not _markers(store)


def test_cli_redacts_provider_failure(case, monkeypatch, capsys):
    monkeypatch.setattr(sync, "delivered", lambda: [_entry(case[0])])
    monkeypatch.setattr(sync.StoreConfig, "from_env", Mock(side_effect=RuntimeError("postgresql://secret")))
    assert sync.main() == 1
    assert json.loads(capsys.readouterr().out) == {"archive_analytics": {"status": "blocked", "publications": 0}}


def test_bounded_work_and_constant_settled_ledger_read(case, monkeypatch):
    request, store, _ = case
    entries = [_entry(deepcopy(request), n) for n in (30, 20, 10)]
    first = sync.reconcile(entries, store, "test", REV)
    assert first["verified_now"] == 2 and first["deferred"] == 1
    assert sync.reconcile(entries, store, "test", REV)["verified_now"] == 1
    read = Mock(wraps=store.client.get_object)
    monkeypatch.setattr(store.client, "get_object", read)
    assert sync.reconcile(entries, store, "test", REV)["previously_confirmed"] == 3
    assert read.call_count == 1
    assert sync.auto_transform.transform_one.call_count == 6


def test_corrupt_confirmation_is_not_replayed_or_counted(case):
    request, store, _ = case
    entries = [_entry(request)]
    assert sync.reconcile(entries, store, "test", REV)["verified_now"] == 1
    key, = [k for k in store.client.objects if k.startswith(sync._PREFIX)]
    damaged = json.loads(store.client.objects[key])
    damaged["verification"]["proof_sha256"] = "0"*64
    store.client.objects[key] = commit._encode(damaged)
    report = sync.reconcile(entries, store, "test", REV)
    assert report["blocked"] == 1 and not report["previously_confirmed"]
    assert sync.auto_transform.transform_one.call_count == 2


def test_access_denied_is_not_absence(case, monkeypatch):
    request, store, _ = case
    monkeypatch.setattr(store.client, "get_object", Mock(side_effect=PermissionError("forbidden")))
    assert sync.reconcile([_entry(request)], store, "test", REV)["blocked"] == 1
    sync.auto_transform.transform_one.assert_not_called()


def test_general_notice_does_not_authorise_row_distribution(case):
    request, store, _ = case
    doc = Path(request['publication']['review_document'])
    doc.write_text(doc.read_text().replace('review.legal_basis=yes', 'General privacy policy'))
    with pytest.raises(ValueError, match='distribution decision'):
        delivery.reviewed_trial(request)
    assert sync.reconcile([_entry(request)], store, 'test', REV)['blocked'] == 1


def test_cached_release_refuses_revoked_and_contradictory_permissions(case):
    request, _, _ = case
    folder = ROOT / 'archive_replay_requests'
    folder.mkdir()
    doc = Path(request['publication']['review_document'])
    marker = folder / 'approved.json'
    intent = dict(request['publication'], changes=request['changes'])
    marker.write_bytes(commit._encode(request))
    delivery.check_active_review(intent)
    doc.write_text(doc.read_text()+'  review.distribution_approved=no\n')
    with pytest.raises(ValueError, match='Changed distribution'):
        delivery.check_active_review(intent)
    request['archive_delivery']['review_sha256'] = hashlib.sha256(doc.read_bytes()).hexdigest()
    marker.write_bytes(commit._encode(request))
    with pytest.raises(ValueError, match='distribution decision'):
        delivery.check_active_review(intent)
