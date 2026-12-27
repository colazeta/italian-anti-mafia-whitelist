# Open Italian Anti-Mafia White List Archive

A national, standardised, longitudinal and provenance-aware data infrastructure for the Italian Prefectures' anti-mafia White Lists.

## Start here

- [Update debt at 22 December 2026](docs/operations/update-debt-2026-12-22.md) · [National roadmap, evidence and next decisions](docs/operations/national-pipeline-state-and-next-actions.md) · [selected snapshot](data/publication/public_snapshot.json) · [public archive](https://colazeta.github.io/italian-anti-mafia-whitelist/)

- **See what data/model objects exist:** [`docs/data-access.md`](docs/data-access.md) and [`data/catalog.csv`](data/catalog.csv).
- **Understand geography and listed/applicant source completeness:** [`docs/architecture/geography-and-population-coverage.md`](docs/architecture/geography-and-population-coverage.md).
- **Understand parser families and automatic ontology population:** [`docs/architecture/parser-families-and-semantic-pipeline.md`](docs/architecture/parser-families-and-semantic-pipeline.md).
- **Understand original-source/PDF auditability:** [`docs/architecture/source-evidence-archive.md`](docs/architecture/source-evidence-archive.md).
- **Review the Dataset Explorer checkpoint:** [`docs/product/data-explorer-checkpoint.md`](docs/product/data-explorer-checkpoint.md).
- **Read project rules:** [`docs/project-rules.md`](docs/project-rules.md).
- **Documentation map:** [`docs/README.md`](docs/README.md).

## Current architecture

The frozen database baseline is **schema 0.1.0**; the live development line is **0.1.1.dev0**.

```text
SourceSeries / SourceEdition
        ↓
Capture / ContentObject
        ↓
ParserFamily
        ↓
RecordContract
        ↓
SemanticProjector
        ↓
Resolution / guarded canonicalisation
        ↓
Canonical White List model
        ↓
Geography enrichment / derived history / marts
        ↓
Dataset Explorer / reviewed releases
```

The project currently contains:

- an audited PostgreSQL 18 schema with tri-temporal canonical state;
- immutable source capture, SHA-256 content identity and parser provenance;
- **106** territorial authorities in the national universe;
- **102** verified primary White List pages;
- **198** inventoried recurring source series across **106** register scopes;
- reusable parser families with deterministic source-series/fingerprint routing;
- stable parser record contracts and semantic profiles;
- automatic semantic projection and guarded canonicalisation;
- original-PDF evidence packaging with row→PDF-page locators in the current pilot;
- a live-verified private Cloudflare R2 content-addressed evidence backend for the frozen Cosenza source documents;
- a data-driven model-population manifest and dense table-first Dataset Explorer;
- a provenance-aware geography model for coordinates, ISTAT administrative geography and versioned NUTS;
- a mandatory source-population inventory ledger requiring **both `listed` and `applicant`** populations for every authority/register scope, plus a separate evidence-aware ledger for approved robot pairs and reviewed captures.

## Validated Cosenza pilot

This reproducible benchmark is separate from current production counts. It uses the frozen official editions **28 June 2026** and **3 August 2026**.

Parser v2 produces:

- **1,327 + 1,334 = 2,661** source observations;
- **18,627** parser-v2 `SourceFieldValue` rows;
- all seven observable source columns;
- **3,258** typed identifier observations;
- **2,663** establishment observations;
- **3,226** procedure observations;
- **8,710** requested-sector observations.

The semantic layer retains **600 explicit review/QA issues** rather than hiding uncertainty. In this benchmark, guarded canonicalisation materialises:

- **1,343** `LegalEntity` rows;
- **2,655** accepted entity resolutions and **6** unresolved observations;
- **3,248** ambiguity-safe canonical identifier observations;
- **1,298** distinct source-supported address objects;
- **2,657** establishments;
- **1,343** White List relationships;
- **2,655** relationship-state versions;
- **1,368** canonical procedures;
- **2,651** procedure versions;
- **3,614** requested procedure-sector links.

`whitelist.relationship_sector` remains empty by design because the combined Cosenza source proves requested activities, not independently the sectors represented on the relationship.

## Geography strategy

Source addresses remain immutable evidence. Geography is a downstream enrichment layer:

```text
source/canonical address
        ↓
geo.address_geocode_result
        ↓
geo.address_geographic_unit
        ↓
mart.address_geography
```

The statistical mart is designed to expose, where supported:

`latitude · longitude · coordinate precision · municipality · province/metropolitan city/autonomous province · region · NUTS1 · NUTS2 · NUTS3 · classification versions · provenance`

The preferred Italian source strategy is **ANNCSU** for official address/civic matching and coordinates when available, **ISTAT/SITUAS** for versioned administrative units, and versioned **NUTS** for European statistical geography. External geocoding is a labelled fallback, not the default truth source.

The Cosenza population has now been processed through the exact ISTAT + ANNCSU validation path. Against **1,298** canonical addresses, the frozen current baseline contains **624 candidates (48.07%)** and **674 `not_found` (51.93%)**. The reviewed candidate precision estimate is **82.49%** overall; `civic_access` was **36/36 correct** in the frozen review, but no ANNCSU class is automatically promoted to accepted geography from Cosenza evidence alone. National scale-out and multi-region replication remain explicit open work.

## Source completeness: never forget applicants

A White List publication can expose two logical populations physically in different ways:

- separate listed + applicant PDFs/tables;
- one combined source containing both;
- comprehensive + sector-specific listed files plus a separate applicant source.

The archive therefore requires exactly two logical source targets per authority/register scope:

```text
listed
applicant
```

A combined `listed_and_applicant` source satisfies both without creating fake duplicate source series. If only one population has been discovered, the other remains `UNRESOLVED_REQUIRES_REVIEW`; it is **never** interpreted as “not published”. Completeness is assessed per register/regime, so special registers such as Bologna post-sisma remain separate.

The 26 December 2026 reviews of [Massa-Carrara](docs/sources/massa-carrara-directory-2026-12-26.md), [Livorno and Pavia](docs/sources/livorno-pavia-directory-2026-12-26.md), [Terni](docs/sources/terni-directory-2026-12-26.md) and [Mantova and Monza e della Brianza](docs/sources/mantova-monza-directory-2026-12-26.md) bring coverage of both populations to **106 register scopes across 102 of 106 authorities**. Four authorities still need population evidence. The inventory includes combined sources and remains independent of parser approval and public release.

The reconciliation finds **75 approved robot pairs in 73 authorities**, **10 reviewed capture pairs awaiting approval**, **one scope with partial document evidence** and **20 inventory-only scopes**. Of the 106 scopes, 31 still require evidence work. The exact Ascoli Piceno comprehensive PDF reconciles for this edition only. Parma’s mixed table remains under `RESOLVE_EVIDENCE_CONFIGURATION` pending separate role evidence. Missing, ambiguous or unresolved assignments set `automation_routing_complete = false` on every row and block unattended routing. See the [evidence report](data/monitoring/source_population_evidence.json), the [scope ledger](data/monitoring/source_population_evidence.csv) and the [generation rule](docs/architecture/geography-and-population-coverage.md#evidence-aware-scope-status). Missing evidence leaves the relevant population unresolved.

The [selected historical release](data/publication/public_snapshot.json) covers 74 authorities, 77 registers and 142 sources. The national register covers **106 authorities including 32 with partial observations**, with **83,268 observations across 185 series**. A company can appear in more than one observation. The 32 partial authorities comprise three with company records only and 29 with documentary counts only.

The [26 December review](docs/operations/documentary-depth-2026-12-26.md) reconciles repeated sections and checks for overlap between applications and listings. It replaces the original section counts for Salerno and Varese and retains the previously verified applications. The [Monza review](docs/operations/monza-listings-2026-12-27.md) extends the same observation to the listing role. Eight of the 29 documentary authorities have selected observations for both roles. Four authorities still require evidence for first applications. No historical edition was added.

Other [documentary checks](docs/operations/verify-first-observations.md) cover 14 reported listings in [Siena](docs/operations/siena-listings-2026-12-26.md), 214 applications in [Verona](docs/operations/verona-first-observation-2026-12-26.md), 39 listings in [Trieste, section I](docs/operations/trieste-section-i-2026-12-26.md) and 73 applications in [Verbano Cusio Ossola](docs/operations/verbano-applications-2026-12-26.md). The observation date records the check. It does not establish current status.

Earlier checks cover [Latina](docs/operations/latina-applications-2026-12-25.md), [Vibo Valentia](docs/operations/observations-2026-12-26.md), [La Spezia](docs/operations/la-spezia-applications-2026-12-26.md), [Isernia and Rovigo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51875676598/job/160382935474), [Mantova](docs/operations/mantova-applications-2026-12-26.md), [Vercelli](docs/operations/vercelli-listings-2026-12-26.md) and [Monza e della Brianza](docs/operations/monza-applications-2026-12-26.md).

At the [22 December review](docs/operations/update-debt-2026-12-22.md), 66 of the 77 historical registers had an edition from September or earlier. Run `white-list-source-population-coverage` without optional inputs for the legacy inventory totals.

## Parser-family strategy

The project uses neither one parser per URL nor one universal parser. A parser implementation represents a reusable physical **source family**. Selection is deterministic:

1. explicit validated `SourceSeries → ParserFamily` binding;
2. otherwise one exact validated schema-fingerprint match;
3. multiple matches require an explicit binding;
4. no match produces a controlled new-family review.

Different physical parsers can emit the same record contract and reuse the same semantic projector.

## Where the data are

```text
data/catalog.csv             persistent repository data inventory
data/source_registry/        source discovery + parser/binding/semantic registries
data/captures/               immutable capture manifests + safe diagnostics
PostgreSQL source.*          capture/parse/source observations
PostgreSQL semantic.*        typed semantic observations and review items
PostgreSQL core/whitelist    guarded canonical White List model
PostgreSQL geo.*             derived geocoding and versioned territorial assignments
PostgreSQL provenance.*      transformation/resolution/evidence lineage
PostgreSQL mart.*            curator/statistical read surfaces
Explorer workflow artifact  private auditable curator browser + table CSVs + source PDFs
data/releases/               deliberately reviewed release products
```

Raw/source evidence, internal row-level data and public releases are separate dissemination layers.

## Core invariants

1. Raw/source field values are append-only and never overwritten.
2. Parser versions never rewrite earlier parse runs.
3. Absence from an edition is not administrative removal.
4. Nominal expiry is not automatic loss of legal effect.
5. Sector notation is meaningful only inside its scheme version.
6. Requested sectors belong to procedures; relationship sectors require separate evidence.
7. Canonical facts can have multiple supporting/contradicting evidence items.
8. Canonical corrections preserve prior system-time versions.
9. Unknown dates remain unknown.
10. Internal archive and public release are separate products.
11. Territorial source URLs are verified/discovered, never guessed.
12. Unknown physical source schemas never fall back to a guessed parser.
13. Physical parsers emit record contracts; they do not write the ontology directly.
14. Safely typed source facts automatically reach the semantic layer.
15. Ambiguous identity evidence remains first-class reviewable data.
16. Ambiguous identifiers are not promoted merely because another identifier resolves the row.
17. Chronologically incompatible dates are not silently promoted into procedure decisions.
18. Original bytes used by a production parser should be preserved and hash-verifiable when permitted.
19. Geography enrichment never rewrites the source-supported address and always carries method/version/provenance.
20. Administrative and NUTS geography are versioned reference systems, not timeless labels.
21. Every verified authority/register scope must explicitly account for **listed + applicant** before inventory completeness can be true.
22. Missing applicant/listed discovery means unresolved, never automatically “not published”.
23. Persistent repository data must be represented in the machine-readable catalog.
24. Product surfaces distinguish source, semantic, canonical, geography and release layers.
25. Inventory completeness, reviewed capture pairs, approved robot pairs and public releases are separate states; none may be silently promoted into another.

## Repository layout

```text
docs/                       documentation, rules, architecture, product and sources
data/                       catalogued registry/capture/release artifacts
db/                         PostgreSQL schema, seeds and integrity tests
explorer/                   minimal Dataset Explorer templates
src/white_list_archive/
  acquisition/              source discovery/capture + population completeness
  parsers/                  reusable physical parser families
  persistence/              immutable source persistence
  semantic/                 semantic projection + guarded canonicalisation
  resolution/               reusable resolution components
  publishing/               model/table/evidence/Explorer exporters
.github/workflows/          CI and end-to-end live workflows
```

The public portal and its JSON/CSV downloads contain reviewed source observations. The project still lacks complete national source coverage, a designated operational hosted database, complete national geography enrichment and a verified full national original-source replay. Published observations are not a nationally deduplicated canonical company register.

## Tempi elettorali (modulo territoriale)

Il portale pubblico include una [scheda sui tempi di aggiornamento degli scrutini](docs/product/electoral-update-times.md) con **cinque tornate, ciascuna presente una sola volta**: europee 2024, politiche 2022 (Camera e Senato riuniti), referendum costituzionali 2020 e 2026 e referendum nazionali 2022 (cinque quesiti riuniti). La classifica complessiva assegna lo stesso peso alle cinque tornate; sono disponibili anche le classifiche per tornata e gli indicatori ponderati per numero di sezioni. A parità di valore il rank è uguale; i dati incompleti restano fuori classifica. I nuovi ambiti della Sardegna non sono equiparati automaticamente al precedente Sud Sardegna. Dataset, metodo e script sono versionati qui. I timestamp comunali non identificano il tempo di lavoro o le risorse delle Prefetture.


## Updating the public portal

- [Publication from the private archive](docs/operations/archive-delivery.md) verifies a bounded source set and the national comparison without a Neon connection. Only confirmed row deliveries enter the optional analytics queue.
- [Taranto documentary comparison](https://colazeta.github.io/italian-anti-mafia-whitelist/#taranto) · [Privacy principles](https://colazeta.github.io/italian-anti-mafia-whitelist/#privacy) · [Reuse assessment](docs/publication/valutazione-riuso.md). Aggregate updates and coverage are measured separately.
- `Public retro portal` is the sole Pages publisher. It restores five approved public derivatives from the exact GitHub release selected by `data/publication/public_snapshot.json`, then validates data and desktop/mobile behaviour. UI changes do not reacquire the national register.
- `Public registry candidate` composes explicitly preserved editions from `data/publication/preserved_public_sources.json` with separately checked source updates. To update a preserved scope, remove its key from that reviewed list and review its source configuration/parser/acceptance evidence together. Old reference/check times remain unchanged for preserved editions.
- A validated main candidate with a release delta is saved in a new immutable public-data release. Review its `manifest.json` in a separate PR before selecting it for Pages; never overwrite a selected release asset.
- Original bytes, immutable capture provenance, full internal observations and independent recovery remain distinct from public derivative preservation. The protected archive workflow reports object readback and relational persistence separately.

See the [27 September audit and evidence](docs/architecture/project-audit-2026-09-27.md) for fixes, verified operation and remaining dependencies.

## Robot per Prefettura

Ogni autorità ha un [robot dedicato di acquisizione](docs/architecture/prefecture-robots.md), eseguibile singolarmente o nel controllo nazionale giornaliero. La scheda **Robot** del portale mostra configurazione ed esiti; il workflow **Prefecture robots** controlla aggiornamenti e conserva le versioni acquisite. Ci sono 74 profili con mapping delle popolazioni revisionato; dopo la riconciliazione con l'inventario, le coppie approvate complete coprono **75 registri in 73 autorità**. Per gli altri 32 profili il mapping non è revisionato. Il [ledger evidence-aware](data/monitoring/source_population_evidence.csv) separa le coppie approvate, le acquisizioni revisionate non ancora approvate e i registri ancora privi di evidenze riconciliate.

## Trasformazione automatica delle acquisizioni revisionate

Dopo ogni controllo nazionale dei robot concluso con successo, un [workflow di interpretazione privata](docs/architecture/automatic-reviewed-capture-transformation.md) elabora i nuovi contenuti già associati a fonti/parser revisionati, verificando originali e provenienza nell'archivio e persistendo le osservazioni nel database privato. I documenti modificati restano candidati da validare: questa automazione non approva nuove edizioni né modifica autonomamente il dataset pubblico.
