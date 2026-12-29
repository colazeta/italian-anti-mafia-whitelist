# Address normalisation and geocoding

## Design goal

Address normalisation is derived, provenance-aware enrichment. It must never rewrite or launder the address published by a source authority.

The common production contract is:

```text
source-supported canonical address
        ↓
versioned provider / linkage process
        ↓
standard normalised fields + candidate coordinates
        ↓
validation / optional acceptance
        ↓
statistical geography
```

`core.address` remains immutable source-supported evidence. Provider output is stored in `geo.address_geocode_result` and exposed through `mart.address_normalisation`. `mart.address_geography` remains accepted-only.

## Provider order for Italian addresses

The Cosenza experiments support an official-first operating order:

```text
Italian source address
        ↓
exact municipality prefix against versioned Istat crosswalk
        ↓
ANNCSU exact ODONIMO / typed-street linkage
        ↓
exact civic/access linkage when available
        ↓
ANNCSU candidate normalisation / coordinates
        ↓
unresolved remainder → optional configurable geocoder fallback
```

Addresses that cannot be placed in an Italian municipality, including foreign addresses, can go directly to the configurable geocoder layer.

This is a provider-order decision, not a schema fork: ANNCSU and Nominatim-compatible providers persist through the same provider-neutral result contract.

## Why ANNCSU is primary for Italian addresses

ANNCSU is the national reference for municipal street and address registers maintained by Istat and the Agenzia delle Entrate. Its open-data service provides bulk regional/national datasets, so national enrichment does not require one remote geocoder request per White List row.

Operational advantages include:

- official municipality-certified street/address identities;
- free bulk acquisition;
- reproducible regional inputs with SHA-256 identities;
- local linkage after acquisition;
- no public-geocoder one-request-per-second bottleneck;
- explicit separation between linkage quality and the coordinate method published by ANNCSU.

A run records the ANNCSU provider version and CSV hash, Istat crosswalk version and hash, provider endpoint and linkage configuration hash.

## Conservative municipality resolution

The municipality is resolved only when the canonical source string begins with an exact official Istat municipality name after token-level case, diacritic and punctuation folding.

Allowed normalisation is deliberately narrow:

- case folding;
- diacritic folding;
- punctuation/token boundary equivalence;
- validation and removal of an explicit parenthetical province marker such as `(CS)`.

There is no edit distance, fuzzy municipality matching or inferred abbreviation expansion. A conflicting province marker is rejected. The source address is never changed; the split is derived linkage input only.

On the frozen Cosenza corpus this exact-Istat rule resolves the municipality prefix for 1,258 of 1,298 canonical addresses (96.92%).

## Conservative ANNCSU street identity

The production linker uses **ANNCSU `ODONIMO` only** as the provider street identity and display field. `DIZIONE_LINGUA1/2` are separate metadata fields and are never indexed or displayed as an odonym.

Street matching is exact after a small deterministic normalisation of road-type spelling. Road type remains part of identity.

Examples:

```text
C/da Padula       → contrada|padula
CONTRADA PADULA   → contrada|padula
S.S. 18           → ss|18
STRADA STATALE 18 → ss|18
Via Roma          → via|roma
Piazza Roma       → piazza|roma
```

The last two keys remain different. A source `Via Petraro` cannot silently match ANNCSU `Contrada Petraro` merely because the name token is the same.

A normalised `(Comune, typed-street-key)` must identify exactly one ANNCSU `PROGRESSIVO_NAZIONALE`. If multiple official street identities collapse to the same key, the result is ambiguous and no candidate is emitted.

No fuzzy/edit-distance street matching is used in the exact production layer.

## Civic linkage

A civic number is extracted only when it is a confident terminal civic token. An optional exponent such as `33/A` is preserved; ranges such as `63/65` are not silently reduced to one civic.

`SNC`/`SN` is represented as explicitly lacking a standard civic. Route numbers such as `S.S. 18` are not treated as house numbers.

When a confident civic exists, ANNCSU linkage requires exact number and exponent. An access result is direct only when the surviving `PROGRESSIVO_ACCESSO` / coordinate / provider-method identity is unique.

## Coordinate precision

ANNCSU coordinates are never generically labelled `rooftop`.

### `civic_access`

A unique exact ANNCSU access with a coordinate pair is represented as:

```text
precision = civic_access
coordinate_derivation = provider_civic_access
```

This means the coordinate belongs to the official civic-access/entrance record. ANNCSU `METODO` is retained in `provider_payload`; it is provider evidence, not a fabricated confidence score.

### `street`

When an exact unique street is established but the requested civic cannot provide a usable point, a street-level candidate may be produced if that exact ANNCSU street contains coordinate-bearing accesses. Its deterministic point is the median latitude/longitude of coordinate-bearing accesses for that exact official street:

```text
precision = street
coordinate_derivation = median_of_anncsu_street_access_coordinates
```

The access count used for the derivation is stored in the payload. This result is explicitly street-level, never address/civic precision.

An exact street can also be represented without coordinates when ANNCSU contains no usable coordinate pair for that street. Such a candidate cannot enter accepted geography.

## Cosenza experiments

### Nominatim baseline

The full free-form Nominatim baseline attempted all 1,298 canonical Cosenza addresses without runtime errors but matched only 447 (34.44%). Of those matches, 435 were street-level and only six were address-level.

A paired 200-address experiment then compared raw free-form, Nominatim structured search and comma-recomposed free-form search. None materially improved validated coverage after municipality/street consistency checks. Query-syntax tuning was therefore stopped rather than adding increasingly opaque heuristics.

### Strict ANNCSU benchmark

A strict exact-only benchmark established that official bulk linkage was viable without fuzzy matching. It also exposed two important safeguards that were subsequently enforced in production:

- road type must remain part of street identity;
- only ANNCSU `ODONIMO`, not `DIZIONE_LINGUA1/2`, may define or label the street.

### Production smoke on frozen Cosenza inputs

The final production pipeline was executed end-to-end against:

- the frozen 1,298 Cosenza canonical addresses;
- Istat municipality crosswalk version `2026-02-21`;
- ANNCSU Calabria indirizzario version `2026-08-03`;
- hash-verified copies of both reference inputs.

Observed production results:

- canonical addresses attempted: **1,298 / 1,298**;
- ANNCSU candidates: **624 (48.07%)**;
- terminal provider-specific `not_found`: **674 (51.93%)**;
- runtime/provider errors: **0**;
- unprocessed: **0**;
- `civic_access` candidates: **309**;
- `street` candidates: **260**;
- exact normalised candidates without a coordinate precision: **55**;
- candidates with latitude/longitude: **534 / 624 (85.58%)**;
- candidates with a source-supported/exact house number retained: **364 / 624 (58.33%)**;
- automatically accepted ANNCSU results: **0**.

Among the 260 street-precision candidates, 225 carry the deterministic street median coordinate and 35 expose exact street normalisation without a coordinate. The 55 precision-null candidates correspond to an exact unique civic/access linkage for which ANNCSU does not provide a usable coordinate and the exact street has no usable coordinate fallback.

These figures are measurements, not hard-coded quality thresholds. They establish the baseline to validate manually before any acceptance policy or recall-oriented second stage is introduced.

## Candidate-by-default policy

Neither ANNCSU nor Nominatim output is promoted automatically to geographic truth.

Successful exact ANNCSU linkage is persisted as `candidate`. Every attempted non-candidate terminal outcome is persisted as provider-specific `not_found`, with the exact resolution reason in `provider_payload`.

Here `not_found` means **no usable ANNCSU candidate under the exact linkage policy**, not that the real-world address does not exist.

This gives complete accounting while preserving distinctions such as:

- exact candidate;
- ambiguous street or civic linkage;
- no exact street;
- municipality not exactly resolvable;
- address outside the regional input;
- other terminal reasons.

Candidate coordinates never leak into `mart.address_geography`.

## Standard fields and provenance

The provider-neutral result can expose:

```text
normalised address label
street name
house number
postal code
locality
administrative units
country name / code
latitude / longitude
coordinate precision
```

It also preserves:

```text
provider name / endpoint / version / data date
provider result identifier
query/source text
candidate rank
attribution / licence
provider / derivation payload
processing activity / configuration hash
```

ANNCSU identifiers, `METODO`, matching policy, coordinate derivation and Istat/cadastral linkage stay in provider payload rather than leaking into the canonical address schema.

## Licensing

ANNCSU public data are published under **CC-BY 4.0**. ANNCSU provider attribution and licence are stored with derived results and must be retained in downstream publication.

Nominatim/OpenStreetMap-derived output continues to carry the applicable OpenStreetMap/ODbL attribution and licensing requirements when that provider is used.

## Long-term feasibility

The official-first design removes the need for a national per-row public-geocoder batch.

For Italian addresses the scalable path is:

1. acquire each required ANNCSU regional bulk file once per provider version;
2. acquire/version the Istat municipality crosswalk;
3. link locally with deterministic exact rules;
4. cache provider-version results in PostgreSQL;
5. validate candidates before acceptance;
6. send only unresolved/foreign cases to a configurable fallback when justified;
7. benchmark any future normalising/fuzzy stage against a frozen manual validation set before adoption.

National growth therefore scales primarily with bulk regional file acquisition and local processing, rather than the number of geocoder API calls.

The public OSMF Nominatim service remains appropriate only for controlled small experiments. If a recurring fallback geocoder becomes material, the same database contract can use a managed or self-hosted endpoint.

## National office candidates for private research

The frozen Cosenza benchmark and its acceptance gates stay in force. The
separate `istat-office-candidates-v1` pass compares both name orders on the
selected **five-file archive**. Its unit is one registered-office observation
per archive row, including blanks and repeated addresses. The national
register can include other series and newer editions.

To rerun from the repository root with the package installed, use the local
`registry.csv` restored from the selected snapshot and the verified
[Istat crosswalk](../sources/istat-municipalities.md).

```sh
python scripts/audit_address_enrichment.py \
    --registry public-site/data/registry.csv \
    --istat-csv artifacts/istat/municipalities/istat-municipalities-2026-02-21.csv \
    --istat-manifest artifacts/istat/municipalities/istat-municipalities-2026-02-21.manifest.json
```

The audit checks both files against their manifests, works offline and prints
only aggregate counts and input identities. The per-row research interface
is private. Instantiate `OfficeMatcher(istat_csv, istat_manifest)` from
`white_list_archive.geocoding.municipality_candidates` once. Pass it to
`scripts/national_research.py` via
`research_office_candidates(source_key, matcher, historical)`. The existing
selector still controls the observations that can be read. Each returned pair
holds the original observation and a separate in-memory candidate. A missing
address stays blank. Never export these pairs to Pages or log them.

Candidates preserve the reference date and hash, municipality and cadastral
codes, province plate, region and NUTS 3 (2024). These describe the reference
vintage. Historical assignments require a dated crosswalk. Where supplied,
a foreign source country prevents an Italian assignment. The matcher uses
the longest exact official name after token folding and a matching province
plate to break ties. A conflicting plate blocks the match. A CAP can mark a
boundary but supplies no territorial evidence. A trailing municipality needs
a typed street and a clear boundary supported by a civic, an explicit lack of
a civic, a separated postal code or a matching plate. The matcher checks
`Viale` and `Contrada` as possible road types before using either as a town.
The derived street key strips explicit number markers, preserves road type
and retains civic exponents. A town-only candidate has no street key.

### Private access to the four partial series

The research view of the [Oristano pair](../publication/societa/editions/oristano-2026-12-09.md)
and [Venezia pair](../publication/societa/editions/venezia-2026-12-18.md) uses
the exact national company index bound to the [active supplement](../operations/savona-supplement.md).
The supplement identifies the national file and selection. Its Savona rows
remain outside this research route. No quarantined series or historical file
can substitute for a missing decision, changed selector or failed download.

On 29 December 2026 the obsolete limit of 7,704,566 bytes prevented all four
reads against the approved 22,238,078-byte file. The reader now uses the size
and SHA-256 from the verified decision. It checks both population roles against
their documentary sources, including URL, date, status, physical total and
the exact approved number of cards. On a separate copy it reverses only
same-edition name completions and checks the original pair against its
approved bytes and trial. Both roles must pass even when requesting only one.

| Edition and role | Documentary observations | Cards available to this reader |
|---|---:|---:|
| Oristano, listed | 283 | 117 |
| Oristano, applicants | 19 | 8 |
| Venezia, listed | 1,499 | 496 |
| Venezia, applicants | 251 | 166 |

The private view preserves current approved names and row multiplicity,
returning only the original eight corporate fields and series metadata.
These 787 cards carry no registered office. They add no geocoding candidates.
For a new national decision, recheck both independent pair digests before
reusing this path. A reviewed revert changes only the private reader.
Use the synthetic regression tests offline.

```sh
python -m pytest -q tests/test_national_research.py tests/test_replay_companies.py tests/test_municipality_candidates.py
```

### Read-only comparison on 26 December 2026

On `public-data-51869584251-1` with Istat 21 February 2026, the prefix
baseline returned 54,473 of 74,505 observations (73.11%), including 28,153
without a street. The new pass returned 61,295 (82.27%) across 4,298
municipalities in 20 regions. This includes 28,740 town-only observations,
20,450 prefixes with street text and 12,105 suffixes with street text.
The comparison accounts for every observation.

| Transition | Observations |
| --- | ---: |
| Same municipality candidate | 48,689 |
| Different municipality candidate | 1,031 |
| Newly matched | 11,575 |
| Previous match withheld | 4,753 |
| Unresolved in both | 8,457 |

The changed candidates all concern the ambiguity between road types and
place names (617 Viale and 414 Contrada). Review both changed and withheld
cases alongside a stratified sample of new matches before any promotion.
The net increase of 6,822 measures candidate coverage. Accuracy, accepted
geography and civic coordinates require independent validation. No source,
canonical address, geocoding result or public release changes in this pass.

### Withholding the reported province

Run the following offline from the project root using the selected registry
and a verified Istat crosswalk. The output contains totals and input pins only.

```sh
PYTHONPATH=src python -m white_list_archive.geocoding.province_holdout \
  --registry public-site/data/registry.csv \
  --istat-csv "$ISTAT_CSV" --istat-manifest "$ISTAT_MANIFEST"
```

On 26 December 2026 the input was `public-data-51873348473-1` with the
21 February 2026 Istat reference. Each eligible registered office contained
exactly one parenthesised two-letter marker found in the reference. Both
matchers received the address with that marker removed. The baseline keeps
its unambiguous town-only matches. The distinct view collapses case and
whitespace before masking, without linking firms or inferring identity.

| Unit | Eligible | Prefix agreement / proposed | Candidate agreement / proposed | Both proposed | Prefix agreed on both | Candidate agreed on both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Archive observations | 24,240 | 16,041 / 16,467 | 18,225 / 18,230 | 15,632 | 15,512 | 15,629 |
| Distinct normalised strings | 14,853 | 7,648 / 8,036 | 9,546 / 9,551 | 7,281 | 7,169 | 7,278 |

The comparison on the same 15,632 observations reduces province disagreements
from 120 to 3. Across the wider set of 18,230 new proposals, five disagree.
Abstentions remain visible through the eligible denominator. The marker may
itself be wrong, missing in specific layouts, or refer to a different
administrative vintage. Towns in one province share a marker. These results
cannot establish municipality, street or civic accuracy, or be extrapolated
to addresses without a marker. Keep all candidates private pending independent
validation against official address evidence.

### Running the three offline checks together

Run this from the repository root with the five-file selection and the
verified Istat reference already on disk. It emits aggregate counts only.

```sh
PYTHONPATH=src python scripts/audit_address_enrichment.py --validate \
  --registry public-site/data/registry.csv \
  --istat-csv "$ISTAT_CSV" --istat-manifest "$ISTAT_MANIFEST"
```

The [26 December selection](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51876857440/job/160388719210)
reproduced the 61,295 candidate observations and all counts in the masked
comparison above. The additional check restores the province only after
the blind comparison. Among the five disagreements on 18,230 proposals,
the matcher withheld all five with the original marker available. The
blind score still includes all five disagreements.

As a separate regression check, the matcher reproduced the reviewed town
name in all five [Pistoia cases](../../data/validation/pistoia/address-review-2026-09-09.metadata.json)
with and without the province marker. The reviewed CSV is pinned separately.
Only the five earlier successful matches have a reviewed town here. They
cannot measure the yield on the other 282 addresses or the national error
rate. The comparison does not assess coordinates, streets or civic numbers.
All geographic suggestions remain private.
