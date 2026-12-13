-- One row per population, documented day, parser and verified substantive version.
-- Preserve separate versions if the publication date or fingerprint is missing.
WITH labelled AS (
    SELECT *,
        CASE WHEN reference_date IS NULL OR data_fingerprint IS NULL
             THEN 'edition:' || edition_id
             ELSE 'content:' || data_fingerprint
        END AS version_key
    FROM edition_history
    WHERE authority_key = ?
)
SELECT authority_key, register_key, source_key, population_scope,
       reference_date, parser_signature, version_key,
       presences, listed, renewal_update_in_progress, pending, renewal_requested,
       expired_observed, rejected_or_denied, cancellation_related, other_or_unknown,
       count(*) AS document_variants, sum(checks) AS recorded_checks
FROM labelled
GROUP BY ALL
ORDER BY register_key, reference_date NULLS LAST, source_key, parser_signature, version_key;
