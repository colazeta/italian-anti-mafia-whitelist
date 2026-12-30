"""Synthetic evidence and transport failures only. No live access or raw observations."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import Mock

from botocore.exceptions import ClientError, EndpointConnectionError
import pytest


@pytest.fixture
def q(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_milano_recovery
    return fiscal_milano_recovery


def client_error(status, code, operation="GetObject"):
    return ClientError({"Error": {"Code": code, "Message": "private text"},
                        "ResponseMetadata": {"HTTPStatusCode": status}}, operation)


@pytest.mark.parametrize(("exc", "result"), [
    (client_error(404, "NoSuchKey"), "key_not_found"),
    (client_error(404, "NotFound"), "unavailable"),
    (client_error(404, "NoSuchBucket"), "unavailable"),
    (client_error("404", "NoSuchKey"), "unavailable"),
    (client_error(404, "NoSuchKey", "HeadObject"), "unavailable"),
    (client_error(403, "NoSuchKey"), "unavailable"),
    (client_error(403, "AccessDenied"), "access_denied"),
    (client_error(500, "AccessDenied"), "unavailable"),
    (ClientError({}, "GetObject"), "unavailable"),
    (ValueError("private details"), "integrity_hold"),
    (TimeoutError("private details"), "transport"),
    (EndpointConnectionError(endpoint_url="https://invalid.invalid"), "transport"),
    (Exception("NoSuchKey 404"), "unavailable"),
])
def test_read_classifies_only_explicit_errors(q, exc, result, capsys):
    store = Mock()
    store.read_verified.side_effect = exc
    assert q._read(store, "selected") == (result, None)
    store.read_verified.assert_called_once_with(dict(sha256=q.PINS["selected"][1], byte_size=968796))
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("body", [b"copy", b"copy1", b"copy ", b"miss", b"", bytearray(b"copy"), None, "copy"])
def test_verify_the_returned_bytes(q, monkeypatch, body):
    monkeypatch.setitem(q.PINS, "selected", (4, sha256(b"copy").hexdigest()))
    store = Mock()
    store.read_verified.return_value = body
    state = q._read(store, "selected")
    if type(body) is bytes and body == b"copy":
        assert state == ("verified", b"copy")
    else:
        assert state == ("integrity_hold", None)


@pytest.mark.parametrize("error", ["none", "legacy", "capture_id", "source_key", "url", "resolved",
                                  "size", "sha256", "clock", "response", "content", "receipt", "denied"])
def test_require_receipt_and_full_manifest(q, monkeypatch, error):
    key = "sep27" if error == "legacy" else "current"
    size, digest = q.PINS[key]
    base = dict(source_key=q.KEY, capture_id="capture", byte_size=size, sha256=digest)
    receipt = dict(base)
    target = dict(base, captured_at="2026-12-29T00:49:05Z", http_status=200,
                  content_type="text/html", reference_date=None)
    manifest = dict(target, resolved_url=q.URL, resource_url=q.URL)
    if error == "legacy":
        for name in ("captured_at", "http_status", "byte_size", "content_type"):
            target[name] = None
    if error == "receipt":
        receipt["capture_id"] = "elsewhere"
    elif error not in {"none", "legacy", "denied"}:
        manifest[dict(url="resource_url", resolved="resolved_url", size="byte_size", clock="captured_at",
                      response="http_status", content="content_type").get(error, error)] = "other"
    lookup = Mock(return_value=(manifest, receipt))
    if error == "denied":
        lookup.side_effect = client_error(403, "AccessDenied")
    monkeypatch.setattr(q, "load_catalogued_capture", lookup)
    state = q._catalogue(Mock(), key, target)
    expected = {"none": "verified", "legacy": "verified", "denied": "access_denied"}
    assert state == expected.get(error, "integrity_hold")
    assert lookup.call_args.kwargs == dict(source_key=q.KEY, capture_id="capture")


def test_frozen_plan_and_observation_boundary(q, monkeypatch):
    assert q._fingerprint(q.PINS) == q.PLAN
    size, digest = q.PINS["selected"]
    assert q.national.LEGACY[q.KEY] == (digest, size)
    common = dict(authority_key="milano", source_key=q.KEY, population_scope="listed_and_applicant",
                  sha256=digest, reference_date="2026-09-21")
    row = dict(common, date_basis="observation", digest_basis="raw", presences=2611)
    config = dict(common, expected_source_rows=2611, expected_sector_rows=4205, resource_url=q.URL)
    history = [dict(sha256=q.PINS[k][1], capture_id=k, source_key=q.KEY) for k in ("sep27", "current")]
    source = dict(resolved_url=q.URL, capture_history=history)
    monkeypatch.setattr(q.national, "selection", lambda: {q.KEY: row})
    monkeypatch.setattr(q.national, "_configs", lambda: {q.KEY: config})
    monkeypatch.setattr(q.national, "_index", lambda: {"milano": {"resources": {q.URL: source}}})
    monkeypatch.setattr(q, "HISTORY", q._fingerprint(history))
    assert q._targets() == {"sep27": history[0], "current": history[1]}
    for obj, key in [(row, "date_basis"), (row, "presences"), (row, "sha256"), (row, "authority_key"),
                     (config, "population_scope"), (config, "reference_date"), (config, "expected_sector_rows"),
                     (config, "resource_url"), (source, "resolved_url"), (history[0], "capture_id"),
                     (history[1], "source_key"), (q.PINS, "registered")]:
        with monkeypatch.context() as ctx, pytest.raises(ValueError):
            ctx.setitem(obj, key, "changed")
            q._targets()


def test_only_verified_bytes_reach_isolated_reader(q, monkeypatch, tmp_path):
    inputs = {k: ("example-" + k).encode() for k in q.PINS}
    for key, raw in inputs.items():
        monkeypatch.setitem(q.PINS, key, (len(raw), sha256(raw).hexdigest()))
    monkeypatch.setattr(q, "_targets", lambda: dict.fromkeys(q.TARGETS, {}))
    monkeypatch.setattr(q, "_catalogue", lambda *args: "verified")
    store = Mock()
    store.read_verified.side_effect = [client_error(404, "NoSuchKey"), client_error(403, "AccessDenied"),
                                       inputs["selected"], inputs["sep27"], inputs["current"]]
    inspected = []

    def offline(command, folder):
        assert command == [q.__file__, "--compare", str(folder), str(tmp_path / "registry.json")]
        inspected.append(folder)
        assert {file.name: file.read_bytes() for file in folder.iterdir()} == {
            k: inputs[k] for k in ("sep27", "current")}
        return {"operator": "sensitive details"}

    monkeypatch.setattr(q.national, "_offline", offline)
    result = q.run(store, tmp_path / "registry.json")
    assert store.read_verified.call_count == 5
    assert len(inspected) == 1 and not inspected[0].exists()
    assert result["objects"] == dict(selected="key_not_found", registered="access_denied",
                                     sep22="integrity_hold", sep27="verified", current="verified")
    assert result["review"] is None and not q.complete(result)
    assert q._safe(result) and "sensitive" not in json.dumps(result)
    assert not q.national.complete(result)


@pytest.fixture
def aggregate(q, monkeypatch):
    # Exercise the parent contract independently of the exhaustive reader fixtures.
    monkeypatch.setattr(q.changes, "safe_for_log", lambda report: report.get("valid") is True)
    monkeypatch.setattr(q.changes, "complete", lambda report: report.get("validated") is True)
    objects = {k: "verified" if k in q.TARGETS else "key_not_found" for k in q.PINS}
    versions = {k: {"state": "checked" if k in q.TARGETS else "missing"} for k in q.PINS}
    return dict(q.FIXED, objects=objects, receipts=dict.fromkeys(q.TARGETS, "verified"),
                review=dict(registry="verified", versions=versions, valid=True, validated=True))


def test_diagnostic_never_substitutes_for_the_national_proof(q, aggregate):
    assert q._safe(aggregate) and q.complete(aggregate)
    assert q.national.complete(aggregate) is False
    for target in ("receipts", "objects"):
        for key in aggregate[target]:
            for state in q.ERRORS:
                if target == "objects" and key not in q.TARGETS and state == "key_not_found":
                    continue
                changed = deepcopy(aggregate)
                changed[target][key] = state
                assert not q.complete(changed)
    for field in ("registry", "valid", "validated"):
        changed = deepcopy(aggregate)
        changed["review"][field] = False
        assert not q.complete(changed)
    aggregate["objects"]["selected"] = "verified"
    assert not q._safe(aggregate)
    aggregate["review"]["versions"]["selected"]["state"] = "checked"
    assert q._safe(aggregate) and q.complete(aggregate)


def test_validate_all_outbound_fields(q, aggregate):
    for changed in [dict(aggregate, plan="other"), dict(aggregate, extra="info"), dict(aggregate, writes=False),
                    dict(aggregate, review={}), dict(aggregate, objects={}), dict(aggregate, receipts={}),
                    dict(aggregate, receipts=dict(aggregate["receipts"], current="details")),
                    dict(aggregate, objects=dict(aggregate["objects"], new="verified")),
                    None, 1, [], {}]:
        assert not q._safe(changed) and not q.complete(changed)


@pytest.mark.parametrize("drift", ["none", "revision", "ref", "repository", "event", "job", "owner",
                                    "actor_ref", "commit", "sha", "duplicate", "fragment", "other", "arg"])
def test_authorize_one_bound_marker_before_store(q, monkeypatch, tmp_path, capsys, drift):
    from white_list_archive.storage import evidence

    revision = "7" * 40
    bad = "8" * 40
    messages = {"duplicate": q.MARKER + " " + q.MARKER, "fragment": "pre" + q.MARKER,
                "other": q.MARKER + " " + q.national.MARKER}
    event = dict(head_commit=dict(id=bad if drift == "commit" else revision,
                                  message=messages.get(drift, "Review " + q.MARKER)),
                 repository=dict(full_name="different" if drift == "owner" else q.national.REPO),
                 ref="refs/heads/topic" if drift == "actor_ref" else "refs/heads/main",
                 after=bad if drift == "sha" else revision)
    (tmp_path / "event").write_text(json.dumps(event))
    (tmp_path / "selected").mkdir()
    (tmp_path / "selected/registry.json").write_bytes(b"ok")
    for key, value in dict(GITHUB_REPOSITORY="other" if drift == "repository" else q.national.REPO,
                           GITHUB_JOB="other" if drift == "job" else "review-914",
                           GITHUB_EVENT_NAME="pull_request" if drift == "event" else "push",
                           GITHUB_REF="refs/heads/test" if drift == "ref" else "refs/heads/main",
                           GITHUB_SHA=revision, GITHUB_EVENT_PATH=str(tmp_path / "event"),
                           RUNNER_TEMP=str(tmp_path)).items():
        monkeypatch.setenv(key, value)
    head = (bad if drift == "revision" else revision) + "\n"
    monkeypatch.setattr(q.subprocess, "check_output", Mock(return_value=head.encode()))
    monkeypatch.setattr(q.changes, "REGISTRY", (2, "frozen"))
    fail = Mock(side_effect=ValueError("private provider details"))
    monkeypatch.setattr(evidence.StoreConfig, "from_env", fail)
    assert q.main(["--other"] if drift == "arg" else []) == 1
    assert fail.call_count == int(drift == "none")
    stdout, stderr = capsys.readouterr()
    assert stdout in ("", "Milano diagnostic unavailable\n") and not stderr


def test_closed_output_even_on_error(q, monkeypatch, aggregate, tmp_path, capsys):
    from white_list_archive.storage import evidence

    (tmp_path / "selected").mkdir()
    (tmp_path / "selected/registry.json").write_bytes(b"ok")
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.setattr(q, "_trusted", lambda: True)
    monkeypatch.setattr(q.changes, "REGISTRY", (2, "frozen"))
    monkeypatch.setattr(evidence.StoreConfig, "from_env", Mock())
    monkeypatch.setattr(evidence, "client_for", Mock())
    for item, code in [(aggregate, 0), (dict(aggregate, review=None), 1),
                       (dict(aggregate, secret="private provider details"), 1)]:
        def run(*_args):
            print("private information")
            return item
        monkeypatch.setattr(q, "run", run)
        assert q.main([]) == code
        out, err = capsys.readouterr()
        assert "private" not in out and not err
        if "secret" in item:
            assert out == "Milano diagnostic unavailable\n"
        else:
            assert json.loads(out.removeprefix("Milano original ")) == item


def test_offline_worker_ignores_unrelated_inputs(q, tmp_path, monkeypatch, capsys):
    (tmp_path / "unrelated").write_bytes(b"private information")
    (tmp_path / "sep22").write_bytes(b"wrong")
    assert q.main(["--compare", str(tmp_path), str(tmp_path / "missing")]) == 0
    stdout, stderr = capsys.readouterr()
    assert not stderr and "private" not in stdout
    report = json.loads(stdout)
    assert report["registry"] == "unverified"
    assert report["versions"]["sep22"]["state"] == "input_hold"
    assert report["versions"]["selected"]["state"] == "missing"
    assert q.changes.safe_for_log(report) and not q.changes.complete(report)


def test_marked_restore_precedes_all_secret_reads_and_is_shared_once():
    workflow = Path(".github/workflows/national-fiscal-audit.yml").read_text()
    review = workflow.split("  review-914:", 1)[1].split("  replay-916:", 1)[0]
    step = review.split("      - name: Restore the previously verified public comparison", 1)[1].split(
        "      - name:", 1)[0]
    test = "contains(github.event.head_commit.message, '[{}]')"
    assert ("if: " + test.format("milano-recovery") + " && !" + test.format("brindisi-holds")
            + " && !" + test.format("brindisi-successor")) in step
    assert "506e681e4b7ac85ac57ede4c2845612c982216d1:state.json" in step
    assert 'public_snapshot restore --manifest data/publication/public_snapshot.json --data "$RUNNER_TEMP/selected"' in step
    assert review.index(step) < review.index("AWS_ACCESS_KEY_ID") < review.index("scripts/fiscal_milano_recovery.py")
    assert "secrets." not in step
    for name in ("milano_changes", "milano_recovery"):
        assert workflow.count(f"      - 'tests/test_fiscal_{name}.py'") == 2
        for other in ("scripts/operational_queues.py", ".github/workflows/reviewed-successors.yml"):
            assert f"scripts/fiscal_{name}.py" in Path(other).read_text()
