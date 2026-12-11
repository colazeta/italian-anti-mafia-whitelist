from io import BytesIO
from types import SimpleNamespace

import pytest

from white_list_archive.acquisition.auto_transform import (
    persist_operational_report, private_connection, read_snapshot_verified,
)
from white_list_archive.persistence.parse_snapshot import snapshot_sha256


def test_client_tls_is_required_even_if_database_connects(monkeypatch):
    import psycopg

    class Connection:
        pgconn = SimpleNamespace(ssl_in_use=False)
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass

    monkeypatch.setattr(psycopg, "connect", lambda *a, **kw: Connection())
    with pytest.raises(RuntimeError, match="requires a TLS"):
        with private_connection("not-disclosed"):
            pytest.fail("Unencrypted connection must not reach ingestion")


def test_tls_uses_the_installed_libpq_client_api(monkeypatch):
    import psycopg
    from unittest.mock import Mock

    # A spec tied to the real driver prevents imaginary ConnectionInfo or
    # PQsslAttribute accessors from passing mocked tests.
    pgconn = Mock(spec_set=psycopg.pq.PGconn)
    pgconn.ssl_in_use = True

    class Connection:
        def __init__(self):
            self.pgconn = pgconn
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass

    monkeypatch.setattr(psycopg, "connect", lambda *a, **kw: Connection())
    with private_connection("not-disclosed") as conn:
        assert conn.pgconn.ssl_in_use


def test_reuse_rehashes_committed_rows_rather_than_trusting_count():
    records = [{"source_status": "listed", "name": "Synthetic"}]
    diagnostics = {"dropped_date_rows": 0}

    class Cursor:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def execute(self, *args):
            pass
        def fetchone(self):
            return self.row

    cursor = Cursor()
    conn = SimpleNamespace(cursor=lambda: cursor)
    cursor.row = (snapshot_sha256(records, diagnostics), 1, records, diagnostics)
    assert read_snapshot_verified(conn, "run") == (records, diagnostics)
    cursor.row = ("0" * 64, 1, records, diagnostics)
    with pytest.raises(RuntimeError, match="integrity"):
        read_snapshot_verified(conn, "run")
    cursor.row = None
    with pytest.raises(RuntimeError, match="missing"):
        read_snapshot_verified(conn, "run")


def test_private_diagnostic_attempts_are_append_only_and_verified():
    class Client:
        objects = {}
        corrupt = False
        def put_object(self, **kwargs):
            assert kwargs["IfNoneMatch"] == "*"
            assert kwargs["Key"] not in self.objects
            self.objects[kwargs["Key"]] = kwargs["Body"]
        def get_object(self, **kwargs):
            body = self.objects[kwargs["Key"]]
            return {"Body": BytesIO(body + b"!" if self.corrupt else body)}

    client = Client()
    store = SimpleNamespace(client=client, config=SimpleNamespace(bucket="private"))
    report = {"outcomes": [{"stage": "parser_compatibility", "reason": "review"}]}
    persist_operational_report(store, report)
    persist_operational_report(store, report)
    assert len(client.objects) == 2
    client.corrupt = True
    with pytest.raises(RuntimeError, match="readback"):
        persist_operational_report(store, report)
    assert len(client.objects) == 3  # A failed readback never deletes prior evidence.


def test_snapshot_groups_require_every_identity_and_recheck_distinct_payloads():
    import json
    from white_list_archive.acquisition.auto_transform import verified_snapshot_groups
    records, diagnostics = [{"name": "Synthetic", "source_status": "listed"}], {"total": 1}
    sha = snapshot_sha256(records, diagnostics)
    a, b = json.dumps(records), json.dumps(diagnostics)
    calls = []

    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def execute(self, query, parameters):
            assert 'records_json::text COLLATE "C"' in query
            assert 'diagnostics_json::text COLLATE "C"' in query
            calls.append(parameters[0])
        def fetchall(self): return self.rows

    cursor = Cursor()
    conn = SimpleNamespace(cursor=lambda: cursor)
    ids = ["first", "second"]
    counters = dict(identical_copies_verified=0, duplicate_json_bytes_avoided=0)
    cursor.rows = [(ids[::-1], sha, 1, a, b)]
    assert list(verified_snapshot_groups(conn, ids, counters=counters)) == [(records, diagnostics)]
    assert counters == {"identical_copies_verified": 1, "duplicate_json_bytes_avoided": len(a) + len(b)}
    assert calls == [ids]
    with pytest.raises(RuntimeError, match="Duplicate"):
        list(verified_snapshot_groups(conn, ["first", "first"]))
    for wrong in (["first"], ["first", "first"], ["third", "first"], [*ids, "third"]):
        cursor.rows = [(wrong, sha, 1, a, b)]
        with pytest.raises(RuntimeError, match="identity"):
            list(verified_snapshot_groups(conn, ids))
    for payload in ((sha, 2, a, b), ("0"*64, 1, a, b), (sha, 1, a, "{}"),
                    (sha, 1, '[{"name":"different"}]', b)):
        cursor.rows = [(["first"], sha, 1, a, b), (["second"], *payload)]
        with pytest.raises(RuntimeError, match="integrity"):
            list(verified_snapshot_groups(conn, ids))


def test_snapshot_batches_limit_payloads_and_check_tail(monkeypatch):
    from white_list_archive.acquisition import auto_transform
    calls = []
    records, diagnostics = [{"source_status": "listed"}], {}
    digest = snapshot_sha256(records, diagnostics)

    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def execute(self, query, parameters):
            self.ids = parameters[0]
            calls.append(self.ids)
        def fetchall(self): return [(self.ids, digest, 1, '[{"source_status":"listed"}]', '{}')]

    cursor = Cursor()
    conn = SimpleNamespace(cursor=lambda: cursor)
    def single(conn, key):
        calls.append([key])
        return records, diagnostics
    monkeypatch.setattr(auto_transform, "read_snapshot_verified", single)
    ids = [str(i) for i in range(17)]
    assert len(list(auto_transform.verified_snapshot_groups(conn, ids))) == 3
    assert calls == [ids[:8], ids[8:16], ids[16:]]
