# Project rules

These rules make the archive readable, reproducible and safe to extend. They are normative for repository changes.

## 1. One concept, one layer

Never conflate:

1. source discovery;
2. source capture;
3. parsed source observations;
4. semantic projection;
5. resolution/canonical administrative data;
6. geography and other derived enrichment;
7. derived longitudinal/analytical data;
8. release data.

A file/table has one primary role. Product surfaces must show the layer explicitly.

## 2. Repository placement

```text
README.md                   project entry point
CONTRIBUTING.md             contribution workflow
docs/                       human documentation and durable design decisions
data/catalog.csv             machine-readable persistent-data inventory
data/source_registry/        source/parser/binding/semantic registries
data/captures/               immutable capture manifests + safe diagnostics
data/releases/               deliberately reviewed release products
db/                          PostgreSQL schema, seeds and database tests
src/white_list_archive/      acquisition/parsing/persistence/semantic/resolution/export code
explorer/                    versioned Dataset Explorer templates
tests/                       Python/static governance tests
.github/workflows/           CI and live ingestion workflows
```

Raw source bytes and row-level working extracts are not committed to Git by default. Original bytes belong in bounded evidence packages or dedicated durable content-addressed storage.

## 3. Source facts and evidence are immutable

- Never overwrite raw source values to fit the ontology.
- Byte identity is SHA-256-addressed.
- A new parser version creates a new parse run.
- Capture time and available HTTP metadata are retained.
- URL is not document identity.
- Exact original bytes used by a production parser should be preserved when legally/operationally permitted.
- Durable storage status is set only after successful durable persistence and integrity verification.
- GitHub Actions artifacts are bounded review evidence, not permanent archival storage.
- Parser output should retain a reliable physical source locator such as PDF page/table/row/bbox; never invent greater precision.

See [`architecture/source-evidence-archive.md`](architecture/source-evidence-archive.md).

## 4. Parser-family and semantic-projection rules

- Do not create a parser merely because a URL differs.
- Do not use an unversioned universal parser for incompatible layouts.
- Physical extraction is organised as reusable **parser families**.
- A family may cover multiple source series only after compatibility validation.
- Explicit `SourceSeries → ParserFamily` binding wins; an exact validated fingerprint may permit reuse; otherwise selection fails rather than guesses.
- Each production family declares a versioned record contract and field-locator namespace.
- Physical parsers do not write canonical ontology tables directly.
- A versioned semantic projector maps record contracts to typed observations.
- Equivalent semantics may reuse one projector across different physical parsers.
- Unmappable concepts become explicit review items; the parser never silently changes the ontology.
- Conservatism applies to inference, not ontology population: safely typed source facts should reach the semantic layer automatically.
- Candidate parsers may be developed in an isolated review environment against synthetic fixtures or reviewed captures. They remain unbound and unavailable to production routing until family compatibility, record contract, fingerprints and semantic profile are validated.

## 5. Mandatory listed/applicant source completeness

For every verified White List authority/register/regime scope, source discovery must explicitly account for two logical populations:

```text
listed
applicant
```

Rules:

- separate physical listed/applicant sources may satisfy the two targets separately;
- one `listed_and_applicant` combined series may satisfy both without creating fake duplicate sources;
- finding only the listed population never makes the scope complete;
- finding only the applicant population never makes the scope complete;
- an undiscovered target is `UNRESOLVED_REQUIRES_REVIEW`, not `NOT_PUBLISHED`;
- absence from our registry is never evidence of source absence;
- completeness is assessed per register/regime, not merely per authority;
- special regimes such as Bologna post-sisma remain separate completeness scopes;
- source-discovery progress metrics must report complete and unresolved scopes separately.

Missing population evidence blocks a completeness claim and automatic promotion of the affected scope, but does not block manually reviewed acquisition, capture or parser research for the population already identified. Partial work retains the unresolved target and does not become a complete pair. The separate `automation_routing_complete` safeguard below still applies whenever configuration is ambiguous.

The CI-tested coverage ledger is generated by `white-list-source-population-coverage`.

Its optional robot/capture-binding inputs add an evidence-aware status without redefining `source_population_complete`, which remains an inventory flag. Exact source-key, authority and population-role reconciliation is mandatory. Unmatched keys, missing approval fields and invalid hashes never count as evidence; role conflicts block the affected scope. A reviewed capture pair is not an approved robot pair, and neither state is a freshness or public-release assertion.

Automation must consume `automation_next_gate` and `automation_routing_complete`, not `next_gate` alone. Configuration defects receive routing priority without rewriting the evidence state. An unmatched key may be assigned only to one unambiguous, resolved authority/register scope; missing keys, ambiguous or unresolved assignments, and entries without an exact inventory scope remain unscoped and set `automation_routing_complete = false`. The flag is repeated on every scope and CSV row and blocks all unattended routing when false. No routing rule may approve a source, parser, date, privacy decision or release.

See [`architecture/geography-and-population-coverage.md`](architecture/geography-and-population-coverage.md).

## 6. No inferred administrative event without evidence

- Absence from one edition is not removal.
- Nominal expiry is not automatic loss of legal effect.
- A source `Esito` is not automatically a canonical legal-effect status.
- Changes between editions are observational first.
- Unknown dates remain unknown.
- A listing date predating a later application must not become that later procedure's decision date.

## 7. Identity rules

- Never use name as canonical identity key.
- Source identifiers are evidence, not infallible primary keys.
- Composite CF/P.IVA fields preserve every source value and candidate scheme.
- Cross-name identifier ambiguity requires stronger resolution evidence.
- An entity may resolve through one safe identifier while another ambiguous identifier in the same row remains semantic-only.
- Entity/procedure resolution is explicit, versioned and auditable.
- Internal project codes are never presented as administrative identifiers.

## 8. Sector/taxonomy rules

- White List section notation is version-dependent.
- Stable sector concepts are distinct from section numbers.
- White List sectors are not NACE categories.
- Requested activities belong to procedures.
- `relationship_sector` requires independent evidence that a sector is represented/listed on the relationship.

## 9. Geography rules

Geography is derived enrichment and never rewrites the source-supported address.

- Preserve the source/canonical address independently of geocoder output.
- Coordinates belong to provider/version-specific `geo.address_geocode_result` records.
- Record coordinate precision explicitly (`rooftop`, `street`, `locality`, `centroid`, etc.).
- Never present a locality/centroid fallback as an exact civic coordinate.
- Retain candidate/rejected/not-found/error outcomes where relevant for auditability.
- Only one current accepted geocode may represent the address, while prior/candidate results remain traceable.
- Prefer official Italian address data (ANNCSU) for civic matching/coordinates when available; external geocoders are labelled fallbacks.
- Municipality/province-level/region classifications use versioned official ISTAT/SITUAS reference data.
- NUTS 1/2/3 assignments carry their NUTS version; NUTS is not a timeless label.
- Geographic-unit assignments carry method, confidence, processing activity and system time.
- Statistical access should use `mart.address_geography`, not denormalise unversioned geography into `core.address`.

See [`architecture/geography-and-population-coverage.md`](architecture/geography-and-population-coverage.md).

## 10. Temporal rules

Keep separate:

- `effective_time`;
- `source_reference_time`;
- `capture_time`;
- `observation_time`;
- `system_time`.

Reference classifications (sector schemes, ISTAT units, NUTS) are also versioned/effective-time objects. Uncertainty remains uncertainty.

## 11. Provenance rules

- Canonical facts can have multiple supporting/contradicting evidence items.
- Important facts do not use a single source FK as their entire provenance model.
- Transformations are attributable to processing activity/code revision.
- Parser family/version, schema fingerprint, record contract, semantic projector and resolver version are lineage.
- Document-backed facts should be traceable to exact `ContentObject` + physical locator.
- Geocoding/classification results retain source/provider/version/method lineage.
- Derived events carry rule/version and input lineage.

## 12. Data publication rules

Internal archive and public release are separate products.

- Source/parser research metadata may be persisted in repository registries.
- Capture manifests/safe diagnostics may be stored under `data/captures/`.
- Row-level source/semantic/canonical/geography data are not automatically public.
- Preserving original source bytes does not automatically authorize redistribution.
- `data/releases/` contains only deliberately approved products.
- Publication decisions account for personal data, sole traders, licensing and transformation needs.

## 13. Dataset Explorer rules

- Read actual database-population counts/status; do not hard-code whether a layer is populated.
- A zero-row object must explain why (`NOT_YET_PROCESSED`, `NOT_APPLICABLE...`, etc.).
- Every model object should be inspectable in the internal curator build with schema, real preview rows and complete export where practical.
- Row-level observations should expose original evidence + physical locator when available.
- Evidence identity includes SHA-256 rather than relying only on mutable URLs.
- The **Copertura nazionale** view must expose listed/applicant completeness separately and cannot mark incomplete scopes as complete.
- Geography objects must distinguish “schema ready” from “enrichment actually run”.
- Source, semantic, canonical, geography and release layers remain visibly distinct.
- Audit CSVs/PDFs are not automatically public releases.
- UI remains dense, table-first and intentionally retro/management-system-like unless explicitly redesigned.

## 14. Documentation and catalog coupling

A PR updates documentation in the same change whenever it alters semantics, geography, source-population coverage, storage, parser routing, record contracts, semantic mapping, workflow semantics, public interfaces, privacy or release state. Infrastructure-only changes with no effect on those meanings may instead link a follow-up documentation PR; the original PR must state the required update and the change is not complete until that follow-up lands. Editorial-only corrections that change no rule or meaning may use the documentation governance checks as their focused local suite; required CI still applies. Documentation for data, parser, semantic, geography, storage, privacy, public-interface or release changes is never deferred.

Every persistent CSV/JSON under `data/` is listed in `data/catalog.csv` except the catalog itself. Temporary diagnostics belong outside `data/`; committing one below `data/` makes it persistent and subject to cataloguing.

## 15. Change workflow and definition of done

Substantive changes follow:

`research/evidence → branch → implementation → tests → documentation → PR → CI → merge → post-merge verification`

Schema changes require documented semantic rationale and relational/constraint tests. A new parser family requires schema inventory, edge-case QA, record contract, registry/binding, semantic-profile compatibility and recall/precision review. A production evidence store requires content-addressed immutability and hash verification. A geography production pipeline requires input-version provenance, match-quality reporting and review of ambiguous/low-confidence matches.

A change is complete only when:

- relevant tests pass;
- provenance is preserved;
- unresolved assumptions remain explicit;
- data catalog/documentation are current;
- source-population completeness is not overstated;
- geography enrichment is not overstated;
- post-merge CI on `main` is green.

