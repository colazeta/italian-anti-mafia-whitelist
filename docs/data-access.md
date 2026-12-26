# Where to see the data

This page is the authoritative human-readable guide to the data currently available in the project.

## Short answer

Start with [`../data/catalog.csv`](../data/catalog.csv) for persistent repository artifacts and the private **Dataset Explorer** for the actual reconstructed database population, source evidence and source-coverage controls.

The current layers are:

1. [`../data/source_registry/`](../data/source_registry/) — national source discovery plus parser/binding/semantic-profile registries.
2. [`../data/captures/`](../data/captures/) — immutable capture manifests and safe diagnostics.
3. **PostgreSQL `source.*`** — capture, parse runs, parsed records and raw source values.
4. **PostgreSQL `semantic.*`** — typed ontology-level observations and review items.
5. **PostgreSQL `core.*` / `whitelist.*`** — guarded canonical entities, relationships, procedures and states.
6. **PostgreSQL `geo.*`** — derived geocoding candidates/results and versioned geographic-unit assignments.
7. **PostgreSQL `mart.*`** — curator/statistical read surfaces, including `mart.address_geography`.
8. **Dataset Explorer audit package** — private browser with per-table CSVs and preserved original source documents.
9. The [snapshot selector](../data/publication/public_snapshot.json) identifies the reviewed historical release by tag, filename, length and SHA-256. The [public portal](https://colazeta.github.io/italian-anti-mafia-whitelist/) builds the national register from the historical selection, reviewed replacements and partial series. A new national selection can therefore change the national totals while the historical files stay unchanged.

## National register and source evidence

The [national JSON](https://colazeta.github.io/italian-anti-mafia-whitelist/data/presenze.json)
and [national CSV](https://colazeta.github.io/italian-anti-mafia-whitelist/data/presenze.csv)
contain one row per selected series. A presence counts one observation in its
source. Counts can include the same business in several sources. Use
`source_key` to join series and keep `population_scope` and `register_key`
separate. A request alone establishes no enrolment.

| Field | Interpretation |
|---|---|
| `coverage` | `national` (default when absent in JSON) includes the full selected series. `corporate_only` includes only the approved company subset. `documentary_only` counts a reviewed partial cohort without identifying its individual members. |
| `source_url` | Official publication page for national and corporate series, or the reviewed public attachment link for documentary cohorts. Content at a URL can change. |
| `reference_date`, `date_basis` | `observation` marks a check or capture only. `source_reference` preserves the selected reference date, which can reflect a page update. Neither establishes the date of an administrative event. The national `latest` excludes observation-only dates. |
| `sha256`, `digest_basis` | `raw` identifies the approved original bytes. `bundle` identifies the SHA-256 of concatenated lowercase member digests in sorted label order. `semantic` identifies the approved parser projection. Verify a downloaded file directly against `raw` only. |

The [national projection](../src/white_list_archive/publishing/presences.py)
selects the approval key from the reviewed source configuration after replacing
superseded series. When reviewing a successor, record capture-only reference
dates against the exact series and date in `OBSERVED`. Documentary cohorts
always carry an observation date. Candidate previews built from unselected
registry rows omit the approval metadata. Before deployment the build checks
unique series, official URL scope, digest format and reconciliation of counts.

The [source directory](https://colazeta.github.io/italian-anti-mafia-whitelist/#method)
groups the current national selection by official link. It includes partial
coverage. To see the page and resource used for a historical observation, open
its detail in the [historical archive](https://colazeta.github.io/italian-anti-mafia-whitelist/#archive).
The directory loads independently of that large historical file.

The [company view](https://colazeta.github.io/italian-anti-mafia-whitelist/#societa)
uses the same date and partial-coverage labels as the national register when
the series, authority, register, population and reference date match. The
company view remains searchable if the national metadata are unavailable.
For a partial company series, the numerator counts public cards and the
denominator counts source rows. Zero cards can coexist with recorded requests.

## National source and parser registry

The [operational roadmap](operations/national-pipeline-state-and-next-actions.md) separates inventories, checks, current production evidence and release totals. The [registry](../data/source_registry/) also holds versioned parser and semantic profiles and 11 dated Cosenza editions identified for historical recovery.

### Mandatory two-population coverage

Source discovery now has a separate completeness invariant. For every verified authority/register scope the project requires two logical populations:

```text
listed
applicant
```

They may be physically separate or represented by one combined `listed_and_applicant` source.

The command:

```bash
white-list-source-population-coverage
```

builds a deterministic ledger with statuses such as:

- `COVERED_SEPARATE_SERIES`;
- `COVERED_COMBINED_SERIES`;
- `UNRESOLVED_REQUIRES_REVIEW`.

The [public directory](https://colazeta.github.io/italian-anti-mafia-whitelist/#prefectures) covers all 106 authorities. On 26 December 2026 the verified inventory accounts for 195 series across 99 authorities and 103 register scopes. Seven additional authorities have links for listed businesses and require a current source for first applications. Bologna, Ferrara, Modena and Reggio Emilia each have two registers. This gives 110 scopes in the full directory. A missing application series is an unresolved question, never a count of zero.

Use **Fonti da completare** to find open cases even where the public register already contains some observations. Search by authority or region. **CSV fonti** downloads the filtered selection for all pages, one row per authority and regime, UTF-8 with a BOM and semicolon separators. The coverage column is territorial. The two population columns and the most recent source check refer to the specific regime.

The public build projects only reviewed link fields from the two inventory CSVs into the existing robot directory. Each [open review](../data/source_registry/pending_source_reviews.csv) supplies an official listed page, a check date and the next question. Where available, the attachment and its recorded SHA-256 form a pair. The [evidence note](sources/pending-source-reviews-2026-12-26.md) identifies the check. The verified inventory takes precedence as soon as both roles are resolved. Neither a shared page nor a dated filename is evidence of a combined series. No review row grants a publication, parsing or capture permission.

The **Copertura nazionale** tab of the internal Explorer shows this matrix directly.

## Cosenza source/semantic/canonical population

The reproducible Cosenza benchmark for the two frozen inputs records:

- 1,327 source observations on 28 June 2026;
- 1,334 on 3 August 2026;
- 2,661 v2 parsed observations;
- 18,627 v2 `SourceFieldValue` rows;
- 913 observed listing dates;
- 428 observed nominal expiry dates.

The benchmark materialises:

- 2,661 entity observations;
- 3,258 identifier observations;
- 2,663 establishment observations;
- 3,226 procedure observations;
- 8,710 requested procedure-sector observations;
- 600 explicit semantic QA/review issues;
- 1,343 `core.legal_entity` rows;
- 1,298 distinct source-supported address objects;
- 1,343 White List relationships;
- 1,368 canonical procedures;
- 3,614 requested `procedure_sector` links.

`whitelist.relationship_sector` is still zero by design because the current Cosenza combined source proves requested activities, not independently the sectors represented/listed on the relationship.

## Geography: what is modeled and what is actually populated

Geography is deliberately downstream from source/canonical address evidence. The project does **not** overwrite the source address with geocoder output.

The implemented model includes:

- `geo.geographic_unit` — versioned ISTAT administrative / NUTS reference units;
- `geo.address_geocode_result` — provider-specific candidates/results with latitude, longitude, precision, confidence and processing provenance;
- `geo.address_geographic_unit` — address assignments to municipality, province/metropolitan city/autonomous province, region and NUTS;
- `mart.address_geography` — wide statistical surface exposing source address, coordinates, geocoding metadata and versioned territorial classifications.

The intended fields include:

`latitude · longitude · precision · municipality code/name · province-level code/name/type · region code/name · NUTS1/2/3 code/name/version`

The preferred primary source for Italian civic coordinates is **ANNCSU**, with **ISTAT/SITUAS** for administrative units and versioned NUTS for European statistical geography. External geocoding is a labelled fallback.

The [Cosenza validation benchmark](../README.md#geography-strategy) found 624 candidates among 1,298 addresses. Keep candidate matches, accepted geocodes and the precision of the accepted locations separate. Read the populated production tables before describing national geographic coverage.

See [`architecture/geography-and-population-coverage.md`](architecture/geography-and-population-coverage.md).

## Dataset Explorer: inspecting actual tables

Every object in **Struttura dataset** can be opened in the internal audit build. The generic inspector shows:

- qualified PostgreSQL table name;
- actual row count;
- column names and SQL types;
- the first 50 deterministic rows;
- a complete internal CSV export.

This applies to source, semantic, canonical and geography objects, including zero-row objects with explicit reasons.

## Original source documents and independent verification

The Cosenza audit package contains the exact original PDFs used by parser v2. Before packaging, live bytes are verified against frozen SHA-256 identities.

For each edition the Explorer exposes:

- preserved PDF;
- SHA-256;
- page count;
- official resource URL;
- parser row → PDF-page locator.

Opening a Cosenza row provides **Verifica indipendente**, allowing a reviewer to compare parser output with the exact original document page.

See [`architecture/source-evidence-archive.md`](architecture/source-evidence-archive.md).

## Useful database/query surfaces

Raw Cosenza parser-v2 observations:

```sql
SELECT *
FROM mart.cosenza_source_observations_v2
ORDER BY edition_code, record_locator
LIMIT 50;
```

Statistical geography surface:

```sql
SELECT *
FROM mart.address_geography
LIMIT 50;
```

Current geography rows will be empty until the enrichment pipeline is run; that is an explicit state, not a hidden failure.

## Local reconstruction

```bash
cp .env.example .env
make db-up
make db-apply
make db-test
python -m pip install -e '.[database]'
```

Semantic/canonical ingestion:

```bash
white-list-semantic-pipeline \
  --dsn "$DATABASE_URL" \
  --series-code cosenza-combined
```

Source-population completeness:

```bash
white-list-source-population-coverage \
  --output-json source_population_coverage.json \
  --output-csv source_population_coverage.csv
```

Model population:

```bash
white-list-model-population \
  --dsn "$DATABASE_URL" \
  --output model_population.json
```

Internal table bundle:

```bash
white-list-table-bundle \
  --dsn "$DATABASE_URL" \
  --output-dir explorer-audit \
  --preview-limit 50
```

## Operational limits

The protected archive uses content-addressed R2 storage and a hosted PostgreSQL service. The [operational roadmap](operations/national-pipeline-state-and-next-actions.md) records the current database access limitation, evidence for individual originals and the outstanding independent recovery test. The internal Explorer remains private. Check the selected release and actual deployment separately before reporting public coverage.

## Interpretation warning

Do not infer administrative removal from disappearance between editions. Do not equate nominal expiry with loss of legal effect. Do not convert requested sectors into listed relationship sectors without independent source evidence. Do not treat an unresolved listed/applicant source target as evidence that the population is not published. Do not present a centroid/locality geocode as an exact civic coordinate.
