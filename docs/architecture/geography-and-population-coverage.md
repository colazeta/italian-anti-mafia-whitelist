# Geography enrichment and source-population completeness

This design is introduced before national parser scale-out because both geography and population completeness affect the meaning of the final dataset.

## 1. Address normalisation and geography are derived enrichment

A Prefecture publishes an address string. The archive preserves that source-supported value in the source/semantic/canonical address chain.

Routine address normalisation and stricter geographic enrichment are separate downstream layers:

```text
source address
   ↓
canonical address
   ↓
configurable geocoder
   ↓
geo.address_geocode_result
   ├─→ mart.address_normalisation
   └─→ accepted coordinate only
            ↓
      geo.address_geographic_unit
            ↓
      mart.address_geography
```

The source address remains unchanged even when a geocoder returns a cleaner address or a later official territorial crosswalk improves the classification.

The production normalisation design is documented in `docs/architecture/address-normalisation.md`.

## 2. Standard normalised and statistical geography fields

`mart.address_normalisation` is designed to expose the current provider-normalised form of an address, including where available:

- normalised address label;
- street name;
- house/civic number;
- postal code;
- locality;
- level-2 and level-1 administrative names;
- country name/code;
- candidate coordinates and precision;
- provider endpoint/version/data timestamp and attribution/licence.

`mart.address_geography` is deliberately stricter. It exposes coordinates only from an accepted result and can additionally expose:

- ISTAT municipality code + name;
- province / metropolitan-city / autonomous-province code + name + type;
- ISTAT region code + name;
- NUTS 1 code + name + version;
- NUTS 2 code + name + version;
- NUTS 3 code + name + version.

This separation allows routine normalisation to stay simple without weakening the evidential standard of the statistical geography layer.

## 3. Versioning of territorial classifications

Territorial classifications change and must be treated as versioned reference data.

For Italian administrative units the authoritative reference is ISTAT/SITUAS. The current project crosswalk uses the Istat state effective **21 February 2026** and retains current/historical municipality-code variants, Belfiore/cadastral code and NUTS 2021/2024 fields. Historical reconstruction can use SITUAS where the geography effective at an earlier observation date is required.

For European statistical geography the current reference is **NUTS 2024**. The archive stores NUTS level and version separately from Italian administrative codes.

## 4. Geocoding result model

`geo.address_geocode_result` is candidate-based rather than a single pair of columns on `core.address`.

Each result can record:

- provider, endpoint and version;
- provider data-update timestamp;
- provider result id when available;
- exact query text;
- candidate rank;
- accepted/candidate/rejected/not-found/error status;
- latitude/longitude;
- spatial precision (`address`, `rooftop`, `parcel`, `street`, `postal_code`, `locality`, `admin`, `centroid`, `unknown`);
- matched/normalised address fields;
- provider attribution/licence;
- original provider candidate payload;
- processing activity and system time.

Only one current `accepted` geocode may exist for an address. Candidate and rejected results remain auditable.

The archive does **not** assume that every address-level result is rooftop-level. For example, a Nominatim house/building result can be an address point or an object centroid and is therefore conservatively labelled `address`.

## 5. Administrative/statistical assignments

`geo.geographic_unit` stores versioned reference units using:

- `scheme_code` (for example `ISTAT_ADMIN`, `NUTS`);
- `scheme_version`;
- level;
- code;
- name;
- parent unit;
- effective period.

`geo.address_geographic_unit` then links an address to one or more units using an explicit assignment method:

- point-in-polygon;
- geocoding-provider response;
- official crosswalk;
- text match;
- manual review.

This supports both a spatial workflow and a deterministic official-code workflow.

## 6. Geocoding provider strategy and long-term feasibility

No provider is hard-coded into the ontology or database schema.

The first implementation is Nominatim-compatible because it provides free/open address search and a structured GeocodeJSON output. The endpoint is runtime configuration and can be switched between a public, managed or self-hosted Nominatim implementation without changing downstream tables.

The OSM Foundation public endpoint is **not** treated as recurring national infrastructure. It is allowed only through explicit opt-in for a deliberate small one-off pilot and the client enforces policy-aware throttling and persistent caching. Scheduled national operation must use a managed or self-hosted endpoint.

This means recurring geocoding costs and traffic scale mainly with new/changed canonical addresses rather than with the full historical archive.

ANNCSU and Istat remain optional downstream official validation/enrichment sources. Their availability does not block routine address normalisation.

## 7. Mandatory White List source populations

The second invariant is source completeness.

For the ordinary White List publication model we expect two logical populations:

1. `listed` — entities already represented in the White List publication;
2. `applicant` — entities that have submitted an application / are in the procedural population.

The physical publication can represent them in different ways:

```text
A) listed.pdf      + applicants.pdf
B) listed HTML     + applicants HTML
C) one combined PDF/table containing both
D) comprehensive listed list + sector files + applicant list
```

Physical separation does not change the logical requirement.

## 8. The two-target completeness ledger

`white-list-source-population-coverage` builds a coverage ledger from:

- `verified_primary_pages.csv`;
- `source_series_inventory.csv`.

For every verified authority/register scope it creates exactly two mandatory target rows:

```text
listed
applicant
```

Coverage status can be:

- `COVERED_SEPARATE_SERIES`;
- `COVERED_COMBINED_SERIES`;
- `UNRESOLVED_REQUIRES_REVIEW`.

A register scope is `source_population_complete = true` **only when both target populations are covered**.

This means that finding the listed-company PDF never allows the discovery workflow to declare the Prefecture complete if the applicant population has not also been accounted for.

`source_population_complete` is deliberately an **inventory** flag. It does not prove that original documents were captured, that a parser was approved, or that a public release contains the scope. Calling it without evidence inputs preserves this legacy behaviour and output shape.

Missing population evidence prevents a completeness claim and automatic promotion of that scope; it does not prevent manually reviewed acquisition, capture or parser research for the population already found. Such partial work retains the unresolved target and cannot be represented as a complete pair. Ambiguous configuration still triggers the separate global `automation_routing_complete` stop described below.

### Evidence-aware scope status

Supplying both optional inputs adds a separate reconciliation without redefining the inventory flag:

- `prefecture_robots.json` (`robots`);
- `reviewed_capture_bindings.json` (`bindings`).

Every evidence entry must reconcile to an inventory `source_series_key` with the same authority and population role. Approved robot evidence additionally requires `population_mapping_reviewed = true`, a URL, a parser and a valid approved SHA-256. Reviewed capture evidence requires the landing/source URLs, capture SHA-256, positive byte size and review URL. Missing or invalid fields do not count as evidence. Unmatched keys and invalid entries remain explicit configuration issues; authority/role conflicts block the affected scope rather than being silently ignored.

The optional `--publication-config` provides the frozen descriptor for one exact comparison. The [Ascoli Piceno check](../sources/ascoli-piceno-operational-check-2026-09-10.md) identifies the registered-company input as the comprehensive PDF for 11 August. The [protected check](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51864901770/job/160348362309) on 25 December at 23:37:31 UTC confirms its immutable provenance, SHA-256 and 544 source observations. The same run reports zero publication or database writes for this check.

The ledger records `coverage_key_match` only for `ascoli-piceno-listed` against `ascoli-piceno-listed-comprehensive`. It checks the unique robot source, registered scope and selected descriptor against the pinned authority, URLs, parser, role, date, digest and row count. The ten sector files remain outside this match. Missing publication input, conflicting keys, duplicates or changed descriptors prevent this match. Both original keys remain intact. No binding, stored capture, parser snapshot or release is created or relabelled.

Each scope then receives one `evidence_status` and a rule-derived `next_gate`:

- `APPROVED_ROBOT_PAIR`: reviewed robot sources with approved parser/hash evidence cover both populations;
- `REVIEWED_CAPTURE_PAIR_NOT_APPROVED`: reviewed captures cover both populations, but an approved robot pair is not reconciled;
- `PARTIAL_DOCUMENT_EVIDENCE`: no complete approved robot or reviewed capture pair is reconciled; evidence is partial or split across inputs;
- `INVENTORY_ONLY`: the inventory accounts for both populations, but reconciled document evidence does not;
- `INVENTORY_INCOMPLETE`: the legacy inventory ledger itself remains incomplete;
- `EVIDENCE_CONFLICT_REQUIRES_REVIEW`: contradictory authority or population-role declarations require resolution.

These states measure source/document readiness only. An approved robot pair is a configuration/approval reconciliation, not a new durable-capture receipt; original-byte readback remains a separate gate. The states do not assert freshness, canonical entity coverage or public dissemination.

`next_gate` preserves the gate implied by the evidence state. `automation_next_gate` is the separate routing instruction for automation: role/authority conflicts keep their specific gate, while invalid or unmatched evidence receives `RESOLVE_EVIDENCE_CONFIGURATION` before any acquisition or approval work. This routing priority never rewrites `evidence_status`, an approved-pair count or a documentary approval. Per-scope `configuration_issues` include conflicts, invalid entries and unmatched entries, so their counts reconcile with the top-level totals.

Conflicts and invalid entries reconciled to an inventory row have an exact scope. An unmatched source key is assigned to a scope only when its authority has exactly one resolved register/regime scope. A missing source key, an invalid entry without an exact inventory scope, an authority outside coverage, multiple regimes, or only `UNRESOLVED_REGISTER` leaves the issue in top-level `unscoped_configuration_issues` and sets `automation_routing_complete` to `false`. The flag is repeated on every scope and CSV row: unattended routing must stop rather than guess a regime, even when the consumer reads only the ledger. `scoped_configuration_issue_count + unscoped_configuration_issue_count` always reconciles to `configuration_issue_count`, and the sum of per-scope issue counts equals the scoped total.

Generate the deterministic report and scope ledger with:

```bash
PYTHONPATH=src python -m white_list_archive.acquisition.source_population_coverage \
  --robot-profiles data/source_registry/prefecture_robots.json \
  --reviewed-capture-bindings data/source_registry/reviewed_capture_bindings.json \
  --publication-config data/publication/multi_prefecture_pilot.json \
  --output-json data/monitoring/source_population_evidence.json \
  --output-scope-csv data/monitoring/source_population_evidence.csv
```

## 9. Combined publications

A source series with `population_scope = listed_and_applicant` satisfies both logical targets.

Example: the current Cosenza combined source is one physical series but covers both logical populations. It must not be duplicated into two fake physical sources.

## 10. Missing is not “not published”

If the registry currently knows only a listed series, the applicant target becomes:

`UNRESOLVED_REQUIRES_REVIEW`

It does **not** become `NOT_PUBLISHED`.

That distinction is essential: failure to discover a source is not evidence that the authority does not publish the population.

An explicit `NOT_PUBLISHED_CONFIRMED` state should only be introduced later if supported by evidence and a defined review rule.

## 11. Multiple registers/regimes

Completeness is assessed per register/regime, not merely per authority.

Bologna demonstrates why: the ordinary provincial White List and the post-earthquake regime are distinct scopes. Discovering both populations for the ordinary register cannot silently satisfy the special-register coverage requirement.

## 12. Current baseline at 26 December 2026

The 102 verified authority pages and 198 inventoried source series cover **106 register/regime scopes**. Each scope accounts for `listed` and `applicant`. Four of the 106 authorities still require discovery. The reviews of [Massa-Carrara](../sources/massa-carrara-directory-2026-12-26.md), [Livorno and Pavia](../sources/livorno-pavia-directory-2026-12-26.md), [Terni](../sources/terni-directory-2026-12-26.md) and [Mantova and Monza e della Brianza](../sources/mantova-monza-directory-2026-12-26.md) identify six combined series.

The [evidence report](../../data/monitoring/source_population_evidence.json) identifies 75 approved robot pairs in 73 authorities. The other 31 scopes comprise 10 reviewed capture pairs awaiting approval, one scope with partial evidence (Ferrara reconstruction) and 20 with inventory only.

The sole remaining configuration issue concerns `parma-operational`. The [selected descriptor](../../data/publication/multi_prefecture_pilot.json) records two PDFs with distinct byte digests but identical extracted text. The one operational table uses row outcomes. Its `operational_mixed` scope cannot satisfy either source role by itself. Parma retains `INVENTORY_ONLY` and the `RESOLVE_EVIDENCE_CONFIGURATION` gate with reason `MIXED_SCOPE_REQUIRES_POPULATION_REVIEW`. Compare the two labelled inputs and reconcile the populations without duplicating observations. One scoped issue and zero unscoped issues leave `automation_routing_complete = true`.

The [JSON report](../../data/monitoring/source_population_evidence.json) retains the full issues and per-population details; the [CSV ledger](../../data/monitoring/source_population_evidence.csv) provides the 106-scope queue, evidence gates and automation gates.

These numbers are discovery/evidence-progress metrics, not statements that applicants are absent, that editions are current, or that scopes have been published.

## 13. Scale-out rule

Before a source family is considered production-ready for a Prefecture/register:

1. resolve the relevant register/regime scope;
2. account for `listed`;
3. account for `applicant`;
4. identify whether they are separate or combined;
5. inventory all physical source series;
6. bind each series to a validated parser family;
7. validate that parser output preserves the population role;
8. reconcile exact source keys, authority/role mappings, original hashes and review evidence;
9. only then mark the scope `APPROVED_ROBOT_PAIR`, while preserving the separate inventory flag.

A reviewed capture pair remains `REVIEWED_CAPTURE_PAIR_NOT_APPROVED` until the source/parser approval gate is actually passed. These rules are enforced by tests so that national scale-out cannot regress into “we found one White List file, therefore this Prefecture is done” or “we captured two files, therefore both populations are approved”.
