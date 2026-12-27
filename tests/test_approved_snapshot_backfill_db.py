"""Exercise lookup SQL against the applied CI PostgreSQL schema."""
import os

import pytest

from white_list_archive.acquisition.approved_snapshot_backfill import existing_snapshot


@pytest.mark.skipif(not os.environ.get('BACKFILL_TEST_DSN'), reason='Requires applied CI PostgreSQL schema')
def test_lookup_on_real_schema_disambiguates_both_content_object_columns():
    import psycopg
    job = {'config': {'parser': 'nonexistent-regression-parser', 'source_key': 'regression-only'},
           'captures': {'primary': {'state': {'sha256': '0'*64}}}}
    with psycopg.connect(os.environ['BACKFILL_TEST_DSN']) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        assert existing_snapshot(conn, job) is False
        from white_list_archive.acquisition.auto_transform import _reuse_existing_snapshot
        assert _reuse_existing_snapshot(
            conn, parser_name='nonexistent-regression-parser', code_revision='0'*40,
            configuration_hash='0'*64, capture_inputs=[], input_hashes={'primary': '0'*64},
        ) is False


@pytest.mark.skipif(not os.environ.get('BACKFILL_TEST_DSN'), reason='Requires CI PostgreSQL')
def test_snapshot_counter_hash_survives_actual_postgresql_jsonb_roundtrip():
    import json
    import psycopg
    from white_list_archive.persistence.parse_snapshot import snapshot_sha256
    records = [{'source_status': 'listed'}]
    diagnostics = {'parser': 'grosseto_listed', 'section_counts': {n: n+2 for n in range(1, 11)}}
    with psycopg.connect(os.environ['BACKFILL_TEST_DSN']) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        stored = conn.execute('SELECT %s::jsonb', (json.dumps({'records': records, 'diagnostics': diagnostics}),)).fetchone()[0]
    assert snapshot_sha256(records, diagnostics) == snapshot_sha256(stored['records'], stored['diagnostics'])


@pytest.mark.skipif(not os.environ.get('BACKFILL_TEST_DSN'), reason='Requires applied CI PostgreSQL schema')
def test_grouped_postgres_readback_preserves_distinct_full_payloads_and_rejects_bad_copies():
    """Exercise the actual query on a rollback-only, connection-local fixture."""
    from uuid import uuid4
    import hashlib
    import json
    import psycopg
    from white_list_archive.acquisition.auto_transform import verified_snapshot_groups
    from white_list_archive.persistence.parse_snapshot import snapshot_sha256

    # Use a temporary LIKE copy to inject corruption without disabling any
    # mutation guard, changing stored data or editing the production SQL.
    class FixtureCursor(psycopg.Cursor):
        def execute(self, query, params=None, **kwargs):
            if isinstance(query, str) and query.strip().startswith("SELECT array_agg"):
                query = query.replace("FROM source.parse_snapshot", "FROM pg_temp.snapshots")
            return super().execute(query, params, **kwargs)

    with psycopg.connect(os.environ['BACKFILL_TEST_DSN'], cursor_factory=FixtureCursor) as conn:
        conn.execute("CREATE TEMP TABLE snapshots (LIKE source.parse_snapshot INCLUDING DEFAULTS)")
        rows, diag = [{"name": "Città", "value": 1}], {"n": 1}
        digest = snapshot_sha256(rows, diag)
        def insert(records, diagnostics, sha=digest, count=1):
            identity = str(uuid4())
            conn.execute("""INSERT INTO pg_temp.snapshots
                (parse_run_id, snapshot_sha256, record_count, records_json, diagnostics_json)
                VALUES (%s, %s, %s, %s::jsonb, %s::jsonb)""",
                         (identity, sha, count, json.dumps(records), json.dumps(diagnostics)))
            return identity

        matches = [insert(rows, diag) for _ in range(4)]
        counters = dict(identical_copies_verified=0, duplicate_json_bytes_avoided=0)
        assert list(verified_snapshot_groups(conn, matches, counters=counters)) == [(rows, diag)]
        assert counters["identical_copies_verified"] == 3
        assert counters["duplicate_json_bytes_avoided"] > 0
        with pytest.raises(RuntimeError, match="identity"):
            list(verified_snapshot_groups(conn, [*matches, str(uuid4())]))
        # JSONB equality alone would merge 1 and 1.0, masking false hashes.
        decimal = [{"name": "Città", "value": 1.0}]
        assert snapshot_sha256(decimal, diag) != digest
        for bad in [insert(decimal, diag), insert(rows, {"n": 1.0}),
                    insert(rows, diag, count=2), insert(rows, diag, sha="0"*64)]:
            with pytest.raises(RuntimeError, match="integrity"):
                list(verified_snapshot_groups(conn, [*matches, bad]))
        different = insert(decimal, diag, sha=snapshot_sha256(decimal, diag))
        assert len(list(verified_snapshot_groups(conn, [*matches, different]))) == 2
        legacy = {"parser": "grosseto_listed", "section_counts": {i: i for i in range(1, 11)}}
        old_sha = hashlib.sha256(json.dumps({"records": rows, "diagnostics": legacy},
            sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        copies = [insert(rows, legacy, sha=old_sha) for _ in range(2)]
        assert len(list(verified_snapshot_groups(conn, copies))) == 1
        conn.rollback()


@pytest.mark.skipif(not os.environ.get('BACKFILL_TEST_DSN'), reason='Requires applied CI PostgreSQL schema')
def test_private_recheck_rehashes_bodies_without_rereading_rows_and_never_promotes_drift(monkeypatch):
    from datetime import datetime, timedelta, timezone
    import json
    from uuid import uuid4

    import psycopg
    from test_candidate_extract import _store
    from white_list_archive.acquisition import snapshot_recheck as check
    from white_list_archive.persistence.parse_snapshot import snapshot_sha256

    reads = []

    class LocalCursor(psycopg.Cursor):
        def execute(self, query, params=None, **kw):
            if isinstance(query, str) and "FROM source.parse_snapshot" in query:
                reads.append("bodies" if "SELECT records_json::text" in query else "hashes")
                query = query.replace("FROM source.parse_snapshot", "FROM pg_temp.snapshots")
            return super().execute(query, params, **kw)

    with psycopg.connect(os.environ['BACKFILL_TEST_DSN'], cursor_factory=LocalCursor) as conn:
        conn.execute("CREATE TEMP TABLE snapshots (LIKE source.parse_snapshot INCLUDING DEFAULTS)")
        now = datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc)
        store = _store()
        recheck = check.SnapshotRecheck(store, 0, now=lambda: now)
        cfg = {"source_key": "test-not-logged", "expected_source_rows": 1}
        inputs = {"primary": "c" * 64}
        row = [{"name": "PRIVATE Città", "source_status": "listed", "number": 1}]
        diagnostics = {"source_rows": 1, "notes": "PRIVATE"}
        sha = snapshot_sha256(row, diagnostics)

        def insert(records=row, diag=diagnostics, digest=sha, count=1):
            identity = str(uuid4())
            conn.execute("""INSERT INTO pg_temp.snapshots
                (parse_run_id, snapshot_sha256, record_count, records_json, diagnostics_json)
                VALUES (%s, %s, %s, %s::jsonb, %s::jsonb)""",
                         (identity, digest, count, json.dumps(records), json.dumps(diag)))
            return identity

        ids = [insert(), insert()]
        assert recheck.verify(conn, ids, cfg, inputs)
        assert reads == ["hashes", "bodies"]
        total = recheck.metrics["recheck_body_bytes"]
        assert total > 0 and recheck.metrics["duplicate_json_bytes_avoided"] == total
        assert all(b"PRIVATE" not in v and b"test-not-logged" not in v for v in store.client.objects.values())
        fresh = check.SnapshotRecheck(store, 0, now=lambda: now)
        assert fresh.verify(conn, ids[::-1], cfg, inputs)
        assert fresh.metrics["recheck_body_bytes"] == 0
        assert fresh.metrics["recheck_receipt_bytes_avoided"] == total
        assert reads == ["hashes", "bodies", "hashes"]
        # The second process cannot reuse the daily claim for new proof keys.
        for args in [(ids[:1], cfg, inputs), (ids, dict(cfg, other=0), inputs),
                     (ids, cfg, {"alternate": inputs["primary"]})]:
            with pytest.raises(check.RecheckDeferred):
                fresh.verify(conn, *args)
        assert reads.count("bodies") == 1
        with pytest.raises(RuntimeError, match="identity"):
            recheck.verify(conn, ids + [str(uuid4())], cfg, inputs)
        with pytest.raises(RuntimeError, match="identity"):
            recheck.verify(conn, ids + ids, cfg, inputs)
        with pytest.raises(RuntimeError, match="count"):
            recheck.verify(conn, [insert(count=0)], cfg, inputs)
        # Changing a payload while keeping the ID, stored hash and length
        # must force a fresh verification even after a valid old receipt.
        for column, corrupt in [("records_json", [dict(row[0], number=2)]),
                                ("diagnostics_json", dict(diagnostics, source_rows=2))]:
            conn.execute(f"UPDATE pg_temp.snapshots SET {column}=%s::jsonb WHERE parse_run_id=%s",
                         [json.dumps(corrupt), ids[1]])
            with pytest.raises(RuntimeError, match="integrity"):
                recheck.verify(conn, ids, cfg, inputs)
            conn.execute(f"UPDATE pg_temp.snapshots SET {column}=%s::jsonb WHERE parse_run_id=%s",
                         [json.dumps(row if column == "records_json" else diagnostics), ids[1]])
        with pytest.raises(RuntimeError, match="integrity"):
            recheck.verify(conn, [insert(digest="0"*64)], cfg, inputs)
        changed = [dict(row[0], number=1.0)]
        with pytest.raises(ValueError, match="Conflicting"):
            recheck.verify(conn, [ids[0], insert(changed, digest=snapshot_sha256(changed, diagnostics))],
                           cfg, inputs)
        bad_cfg = dict(cfg, expected_source_rows=2)
        for _ in range(2):
            with pytest.raises(ValueError, match="QA drift"):
                recheck.verify(conn, ids, bad_cfg, inputs)
        assert recheck.metrics["recheck_repeated_qa_drift"] == 1
        now += timedelta(days=28)
        assert fresh.verify(conn, ids, cfg, inputs)
        assert fresh.metrics["recheck_body_bytes"] == total
        monkeypatch.setattr(check, "_policy", lambda: "d"*64)
        assert fresh.verify(conn, ids, cfg, inputs)
        assert fresh.metrics["recheck_body_bytes"] == 2 * total
        for key in list(store.client.objects):
            if "/proof/" in key:
                store.client.objects[key] = b"wrong"
        with pytest.raises(RuntimeError, match="Conflicting"):
            fresh.verify(conn, ids, cfg, inputs)
        conn.rollback()
