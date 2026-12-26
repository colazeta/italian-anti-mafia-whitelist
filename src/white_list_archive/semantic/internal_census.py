"""Private structural audit. No automatic connection or export, no values from data rows."""

from collections import defaultdict
from datetime import UTC, datetime

# Keep absent objects in the denominator. The caller must see the whole table.
_TABLES = """
SELECT n.nspname || '.' || c.relname,
       has_schema_privilege(n.oid, 'USAGE') AND has_table_privilege(c.oid, 'SELECT')
       AND NOT row_security_active(c.oid),
       array_agg(a.attname::text ORDER BY a.attnum)
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
WHERE c.relkind IN ('r','p') AND n.nspname || '.' || c.relname = ANY(%s::text[])
GROUP BY n.oid,n.nspname,c.oid,c.relname
"""

# Zip both sides by ordinal, including foreign keys with a shared schema version.
_FOREIGN_KEYS = """
SELECT n.nspname || '.' || c.relname, f.conname, pn.nspname || '.' || p.relname,
       f.convalidated, f.conenforced, f.confmatchtype::text,
       array_agg(a.attname::text ORDER BY k.i),
       array_agg(b.attname::text ORDER BY k.i)
FROM pg_constraint f JOIN pg_class c ON c.oid=f.conrelid
JOIN pg_namespace n ON n.oid=c.relnamespace
JOIN pg_class p ON p.oid=f.confrelid JOIN pg_namespace pn ON pn.oid=p.relnamespace
CROSS JOIN LATERAL generate_subscripts(f.conkey,1) k(i)
JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum=f.conkey[k.i]
JOIN pg_attribute b ON b.attrelid=p.oid AND b.attnum=f.confkey[k.i]
WHERE f.contype='f' AND n.nspname || '.' || c.relname = ANY(%s::text[])
GROUP BY f.oid,n.nspname,c.relname,f.conname,pn.nspname,p.relname,
         f.convalidated,f.conenforced,f.confmatchtype
ORDER BY 1,2
"""


def _link_counts(total, complete, absent, matched):
    partial = total - complete - absent
    if min(complete, absent, partial) < 0 or (
        matched is not None and not 0 <= matched <= complete
    ):
        raise ValueError("Invalid foreign key denominators")
    return {
        "complete": complete,
        "all_null": absent,
        "partial_null": partial,
        "matched": matched,
        "unmatched": None if matched is None else complete - matched,
    }


def _measure(cur, table, columns, keys, readable):
    from psycopg.sql import SQL, Identifier

    # One aggregate row per table. No joins between sibling observations.
    def relation(name):
        return Identifier(*name.split("."))

    counts = [SQL("count(*)")]
    counts.extend(SQL("count({})").format(Identifier("c", col)) for col in columns)
    links = []
    for name, parent, valid, enforced, match, local, remote in keys:
        left = [Identifier("c", col) for col in local]
        complete = SQL(" AND ").join(SQL("{} IS NOT NULL").format(col) for col in left)
        absent = SQL(" AND ").join(SQL("{} IS NULL").format(col) for col in left)
        counts.extend(
            SQL("count(*) FILTER (WHERE {})").format(test)
            for test in (complete, absent)
        )
        if parent in readable:
            condition = SQL(" AND ").join(
                SQL("{} = {}").format(Identifier("p", target), col)
                for col, target in zip(left, remote, strict=True)
            )
            counts.append(
                SQL(
                    "count(*) FILTER (WHERE {} AND EXISTS (SELECT 1 FROM {} p WHERE {}))"
                ).format(complete, relation(parent), condition)
            )
        else:
            counts.append(SQL("NULL::bigint"))
        links.append(
            {
                "constraint": name,
                "target": parent,
                "columns": local,
                "target_columns": remote,
                "validated": valid,
                "enforced": enforced,
                "match": match,
            }
        )
    cur.execute(
        SQL("SELECT {} FROM {} c").format(SQL(", ").join(counts), relation(table))
    )
    result = iter(cur.fetchone())
    total = next(result)
    attributes = {}
    for col in columns:
        populated = next(result)
        attributes[col] = {"non_null": populated, "null": total - populated}
    for link in links:
        numbers = _link_counts(total, next(result), next(result), next(result))
        link.update(numbers)
        if not numbers["complete"]:
            link["check"] = "NO_COMPLETE_KEY"
        elif numbers["matched"] is None:
            link["check"] = "TARGET_UNAVAILABLE"
        else:
            link["check"] = "MEASURED"
    return {
        "status": "MEASURED" if total else "EMPTY",
        "rows": total,
        "attributes": attributes,
        "foreign_keys": links,
        "foreign_key_scope": "DECLARED" if links else "NO_DECLARED_FK",
    }


def audit(conn):
    """Use a fresh psycopg 3 connection and one consistent PostgreSQL 18 snapshot.

    Read only allowlisted tables and FK metadata. No assumed scope, source or
    interpretation of an empty table. An incomplete key is not an orphan.
    """
    from white_list_archive.publishing.model_population import OBJECTS

    if conn.info.transaction_status != 0:
        raise ValueError("An idle connection is required")
    tables = [entry[2] for entry in OBJECTS]
    if len(set(tables)) != len(tables):
        raise ValueError("Duplicate object in model population catalogue")
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        cur.execute("SET LOCAL search_path TO pg_catalog")
        cur.execute("SET LOCAL statement_timeout = '60s'")
        cur.execute("SET LOCAL lock_timeout = '3s'")
        cur.execute(_TABLES, (tables,))
        catalogue = {
            table: (visible, columns) for table, visible, columns in cur.fetchall()
        }
        readable = {table for table, (visible, _) in catalogue.items() if visible}
        cur.execute(_FOREIGN_KEYS, (tables,))
        keys = defaultdict(list)
        for table, *key in cur.fetchall():
            keys[table].append(key)
        objects = []
        for code, _, table, layer, _ in OBJECTS:
            item = {"object_code": code, "table": table, "layer": layer}
            if table not in readable:
                item.update(
                    status="MISSING" if table not in catalogue else "RESTRICTED",
                    rows=None,
                    attributes=None,
                    foreign_keys=None,
                    foreign_key_scope=None,
                )
            else:
                item.update(
                    _measure(cur, table, catalogue[table][1], keys[table], readable)
                )
            objects.append(item)
    return {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "scope": "DATABASE_SNAPSHOT",
        "objects": objects,
    }
