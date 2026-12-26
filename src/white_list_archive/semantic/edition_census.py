"""Internal aggregate diagnostics per source edition and successful projection."""

from __future__ import annotations

# Pre-aggregate independent one-to-many paths to the entity observation.
# An edition is assigned by the explicit observation FK, never inferred from capture time.
_EDITION_AUDIT = """
WITH ids AS (
    SELECT entity_observation_id, count(*) AS n
    FROM semantic.identifier_observation GROUP BY 1
), sites AS (
    SELECT entity_observation_id, count(*) AS n
    FROM semantic.establishment_observation GROUP BY 1
), sectors AS (
    SELECT procedure_observation_id, count(*) AS n,
           count(*) FILTER (WHERE mapping_status_code = 'mapped') AS mapped
    FROM semantic.procedure_sector_observation GROUP BY 1
), procedures AS (
    SELECT relationship_observation_id, count(*) AS n,
           count(observed_decision_date) AS dated, sum(s.n) AS requested, sum(s.mapped) AS mapped
    FROM semantic.procedure_observation p
    LEFT JOIN sectors s USING (procedure_observation_id) GROUP BY 1
), relationships AS (
    SELECT r.entity_observation_id, r.projection_run_id, count(*) AS n,
           sum(p.n) AS procedures, sum(p.dated) AS dated,
           sum(p.requested) AS requested, sum(p.mapped) AS mapped
    FROM semantic.relationship_observation r
    LEFT JOIN procedures p USING (relationship_observation_id) GROUP BY 1, 2
), decisions AS (
    SELECT d.entity_observation_id, c.series_id, count(*) AS n,
           count(*) FILTER (WHERE d.decision_status_code = 'accepted'
                                    AND d.legal_entity_id IS NOT NULL) AS accepted
    FROM semantic.entity_projection_resolution d
    JOIN semantic.canonicalisation_run c USING (canonicalisation_run_id)
    WHERE c.status_code='succeeded' GROUP BY 1, 2
)
SELECT s.series_code, e.edition_code, pr.projection_run_code,
       count(*) AS observations, count(DISTINCT o.parsed_record_id) AS distinct_records,
       count(*) FILTER (WHERE rec.parse_run_id <> pr.parse_run_id) AS parse_mismatch,
       count(ids.n) AS with_identifier, coalesce(sum(ids.n),0)::bigint AS identifiers,
       count(sites.n) AS with_site, coalesce(sum(sites.n),0)::bigint AS sites,
       count(r.n) AS with_relationship, coalesce(sum(r.n),0)::bigint AS relationships,
       count(r.procedures) AS with_procedure,
       coalesce(sum(r.procedures),0)::bigint AS procedures,
       coalesce(sum(r.dated),0)::bigint AS dated_decisions,
       coalesce(sum(r.requested),0)::bigint AS requested_sectors,
       coalesce(sum(r.mapped),0)::bigint AS mapped_sectors,
       count(*) FILTER (WHERE d.n=1 AND d.accepted=1) AS one_accepted,
       count(*) FILTER (WHERE d.n=1 AND d.accepted=0) AS one_unresolved,
       count(*) FILTER (WHERE d.n>1) AS multiple_resolution_runs,
       count(*) FILTER (WHERE d.n IS NULL) AS no_resolution
FROM semantic.entity_observation o
JOIN semantic.projection_run pr USING (projection_run_id)
JOIN source.parsed_record rec USING (parsed_record_id)
JOIN source.source_edition e USING (edition_id)
JOIN source.source_series s USING (series_id)
LEFT JOIN ids USING (entity_observation_id)
LEFT JOIN sites USING (entity_observation_id)
LEFT JOIN relationships r USING (entity_observation_id, projection_run_id)
LEFT JOIN decisions d USING (entity_observation_id, series_id)
WHERE pr.status_code='succeeded'
GROUP BY s.series_id, e.edition_id, pr.projection_run_id
ORDER BY s.series_code, e.edition_code, pr.projection_run_code
"""


def edition_audit(conn):
    """Return one aggregate per explicit edition/projection, with no row locators."""
    from psycopg.rows import dict_row

    if conn.info.transaction_status != 0:
        raise ValueError("An idle connection is required")
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        cur.execute("SET LOCAL search_path TO pg_catalog")
        cur.execute("SET LOCAL statement_timeout = '60s'")
        cur.execute("SET LOCAL lock_timeout = '3s'")
        cur.execute(_EDITION_AUDIT)
        return cur.fetchall()


def check_pilot(objects, editions):
    """Require the frozen two-edition benchmark. Return only non-identifying totals."""
    if len(objects) != 40 or any(t["rows"] is None for t in objects):
        raise ValueError("Incomplete pilot catalogue")
    if len(editions) != 2 or any(
        e["series_code"] != "cosenza-combined" for e in editions
    ):
        raise ValueError("Unexpected pilot scope")
    observed = {e["edition_code"]: e["observations"] for e in editions}
    if observed != {"2026-06-28": 1327, "2026-08-03": 1334}:
        raise ValueError("Frozen edition denominators changed")
    tables = {t["table"]: t["rows"] for t in objects}
    for metric, name in (
        ("observations", "entity"),
        ("identifiers", "identifier"),
        ("sites", "establishment"),
        ("relationships", "relationship"),
        ("procedures", "procedure"),
        ("requested_sectors", "procedure_sector"),
    ):
        if sum(e[metric] for e in editions) != tables[f"semantic.{name}_observation"]:
            raise ValueError("Projection totals do not reconcile")
    for e in editions:
        if e["parse_mismatch"] or e["observations"] != e["distinct_records"]:
            raise ValueError("Unexpected pilot record multiplicity")
        if e["one_accepted"] + e["one_unresolved"] != e["observations"]:
            raise ValueError("Expected one decision per pilot observation")
    links = [k for obj in objects for k in obj["foreign_keys"]]
    if any(k["unmatched"] for k in links):
        raise ValueError("Unmatched pilot key")
    return {
        "objects": len(objects),
        "populated": sum(o["rows"] > 0 for o in objects),
        "empty_tables": sorted(o["table"] for o in objects if o["rows"] == 0),
        "attributes_with_values": sum(
            a["non_null"] > 0 for o in objects for a in o["attributes"].values()
        ),
        "attributes": sum(len(o["attributes"]) for o in objects),
        "declared_links": len(links),
        "links_in_scope": sum(k["target"] in tables for k in links),
        "links_with_matches": sum(k["check"] == "MEASURED" for k in links),
        "editions": [
            {k: v for k, v in e.items() if isinstance(v, int) or k == "edition_code"}
            for e in sorted(editions, key=lambda e: e["edition_code"])
        ],
    }
