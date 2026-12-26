"""Synthetic tests only. No documents, registrations or network."""
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest


@pytest.fixture
def worker(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import review_external_observations as worker
    return worker


@pytest.mark.parametrize("change", ["none", "payload", "url", "catalogue", "archive", "size"])
def test_survey_recovery(worker, tmp_path, monkeypatch, change):
    m = worker
    direct = tmp_path / "direct"
    direct.mkdir()
    (tmp_path / "archive").mkdir()
    urls = [f"https://example.invalid/{i}" for i in range(6)]
    entries = []
    objects = {}
    for i, url in enumerate(urls):
        data = b"private" + bytes([i])
        entries.append(dict(url_sha256=m.tables._hash(url.encode()), sha256=m.tables._hash(data),
                            pdf=False, bytes=len(data), utc="2026-12-26T01:00:00+00:00"))
        (direct / f"{i:03d}.bin").write_bytes(data)
    expected = [(row["url_sha256"], False) for row in entries]
    monkeypatch.setattr(m, "plan", lambda key: expected)
    if change == "size":
        entries[0]["bytes"] += 1
    if change == "url":
        urls.reverse()
    if change == "payload":
        (direct / "001.bin").write_bytes(b"private!")
    raw = json.dumps(dict(entries=entries)).encode()
    (direct / "manifest.json").write_bytes(raw)
    (tmp_path / "urls.json").write_text(json.dumps(urls))

    def capture(**kw):
        ident = str(uuid4())
        body = kw["data"]
        objects[ident] = body
        manifest = dict(capture_id=ident, source_key=kw["source_key"], sha256=m.tables._hash(body),
                        captured_at=kw["captured_at"].isoformat(), byte_size=len(body))
        return SimpleNamespace(manifest=manifest, catalogue_receipt=dict(catalogue_record_sha256="b"*64))

    def verify(*args):
        if change == "catalogue":
            raise ValueError()

    monkeypatch.setattr(m, "archive_payload", capture)
    monkeypatch.setattr(m, "CaptureCatalogue", lambda _: SimpleNamespace(verify_receipt=verify))
    store = SimpleNamespace(read_verified=lambda row: b"bad" if change == "archive" else objects[row["capture_id"]])
    survey = dict(files=6, receipt=m.tables._hash(raw))
    if change == "none":
        result = m.archive_survey(store, "sondrio", tmp_path, survey)
        assert len(result) == len(objects) == 6 and "private" not in str(result)
        assert all(r["source_key"] == "sondrio-robot-discovery" for r in result)
    else:
        with pytest.raises(ValueError):
            m.archive_survey(store, "sondrio", tmp_path, survey)


@pytest.mark.parametrize("change", ["none", "url", "identity", "bytes"])
def test_salerno_pinned_pair(worker, monkeypatch, tmp_path, change):
    m = worker
    data = b"a"*96812
    monkeypatch.setattr(m, "SA_SHA", m.tables._hash(data))

    def load(_, source_key, capture_id):
        role, cid, digest = m.SALERNO[int(source_key == "salerno-listed-by-sector")]
        assert (role, cid) == (source_key, capture_id)
        return (dict(resource_url=m.SA_URL if change != "url" else "other", resolved_url=m.SA_URL,
                     sha256=m.SA_SHA, byte_size=len(data), capture_id=cid, source_key=role,
                     captured_at="2026-12-26T10:00:00+00:00"),
                dict(catalogue_record_sha256=digest if change != "identity" else "0"*64))
    monkeypatch.setattr(m, "load_catalogued_capture", load)
    store = SimpleNamespace(read_verified=lambda _: data if change != "bytes" else b"b"*len(data))
    if change == "none":
        assert len(m.restore_salerno(store, tmp_path)) == 2
    else:
        with pytest.raises(ValueError):
            m.restore_salerno(store, tmp_path)


def test_require_minimum_and_project_only_document_metadata(worker):
    valid = dict(count=10, rows=12, sha256="d"*64)
    assert worker.safe_result(dict(valid, extra="private")) == valid
    for extra in (dict(count=9), dict(count=True), dict(count=13), dict(sha256="private")):
        with pytest.raises(ValueError):
            worker.safe_result({**valid, **extra})
    assert len(worker.plan("sondrio")) == 6 and len(worker.plan("varese")) == 24


def test_private_errors_never_escape(worker, monkeypatch, capsys):
    def fail(*args):
        print("private")
        raise ValueError("private")

    monkeypatch.setattr(worker, "run", fail)
    assert worker.main(["sondrio"]) == 1
    output = capsys.readouterr()
    assert "private" not in output.out + output.err
    assert json.loads(output.out)["status"] == "unverified"
