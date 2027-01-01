# Per-authority completeness gap table · 1 January 2027

Refs [#380](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/380), [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759), [#760](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/760), [#762](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/762). Cadence work (#761 and the update-cycle parts of #225) is out of scope.

This ledger records, for each of the 106 territorial authorities, whether both White List populations are inventoried and published, the source/parser evidence state, whether the authority is in the selected historical release, consultable versus minimized presences, and the primary remaining blocker. It is refreshed against [scouting cycles 1–7](scouting-cycle-01-2027-01-01.md) on `main` `5c4781ce2dc6b485376a77f32891d0b6a9f77ea5`. It does **not** approve a source, parser, edition, privacy decision or publication. Certification of the 106 authorities remains 0/106.

## Evidence used

| Input | Identity |
|---|---|
| `main` | `5c4781ce2dc6b485376a77f32891d0b6a9f77ea5` |
| `robot-state` | `55c80f8afb5426ad6f620a1cc244f301fceb950b` (unchanged; pins not edited) |
| Pages `presenze.json` | SHA-256 `3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09` (rechecked 1 January 2027; matches the pinned national edition) |
| Pages `minime.json` | SHA-256 `ebe71e16884862ac684444798d49230ed39292aa2db022ce9cc382de6a784976` |
| Pages `companies.json` | SHA-256 `9979542168bc86255434b5813adc9afc1db81d6de8840666e505d1a68847f8fc` (used only to count cards; not stored) |
| Inventory / evidence | `source_series_inventory.csv`, `source_population_evidence.csv`, `pending_source_reviews.csv`, `prefecture_robots.json` |
| Scouting cycles 1–7 | `verified_current_documents.csv` (312 documents, status `verified_bytes_not_approved`) and `scouting_negative_results.csv` |
| Selected historical release | `data/publication/multi_prefecture_pilot.json` · 74 authorities / 142 sources |

Rebuild:

```bash
python scripts/authority_gap_table.py
pytest -q tests/test_authority_gap_table.py tests/test_repository_governance.py
```

### Refresh after a verified change

Use the three files from the same verified Pages capture in a private directory.
Set `CAPTURE_DAY` to the documented day of that check in Europe/Rome, in YYYY-MM-DD
format. Never substitute a source edition date, file timestamp or rebuild time.
For a preview replace `--write-snapshot` with `--output /private/path/preview.csv`
outside the repository data directory.

```bash
python scripts/authority_gap_table.py --presenze /path/presenze.json --minime /path/minime.json --companies /path/companies.json --captured-on "$CAPTURE_DAY" --write-snapshot
pytest -q tests/test_authority_gap_table.py tests/test_repository_governance.py
```

With no inputs the script rebuilds the CSV for the pinned capture day. A refresh
checks the territorial roster, series count, national and local partitions and
builds the whole ledger before replacing tracked files. A date-only change
leaves the previous capture in place. A later capture with new evidence keeps
the previous CSV under its dated catalog ID and moves `authority-gap-ledger`
to the new dated CSV. The previous JSON remains in Git history. Same-day
corrections use the same CSV path and require a new reviewed commit.

Run on a clean, dedicated branch with a single writer. Review the JSON, CSV
and catalog together in one PR, including any affected holds or pinned
expectations. If interrupted before commit, compare the three paths against
the base and restore the consistent set before retrying. Do not publish a
partial refresh. No workflow, release selector or approval is changed here.

The snapshot keeps only per-authority aggregates. Company names, identifiers and source rows are not stored.

## How to read completeness

A presence is a source-document observation, not a unique company. `published_complete_records` means both logical populations are published as distinct listed/applicant (or combined) roles, every published presence has a consultable card, coverage is `national`, and every inventoried scope has an approved robot pair. It is **not** #380 certification.

`partial` means at least one of those conditions fails. `missing` would mean zero published presences; none of the 106 authorities is in that state.

The national register still reports 32 `partial_authorities`. This table adds Ferrara (reconstruction applicant evidence incomplete) and Parma (`operational_mixed` roles unresolved), so 34 authorities are incomplete for the owner's completeness goal.

## National balance · 1 January 2027

| Measure | Value |
|---|---:|
| Authorities | 106 |
| Published presences | 85,088 |
| Consultable cards (index + list sheets) | 80,141 |
| Minimized presences | 4,947 |
| Authorities with published complete records | 72 |
| Partial authorities | 34 |
| Missing authorities | 0 |
| Certified authorities (#380) | 0 |
| Inventory covers both populations | 102 / 106 |
| Scouting verified current source | 106 / 106 |
| Scouting evidence of both populations | 102 / 106 |
| Unresolved applicant searches | 4 (Isernia, Nuoro, Rimini, Vercelli) |
| Approved robot pairs | 75 scopes / 73 authorities |
| Reviewed capture pairs awaiting approval | 10 |
| Inventory-only scopes | 20 |
| Partial document evidence | 1 (Ferrara reconstruction) |
| Selected historical release | 74 authorities / 77 registers |
| National register partial flag | 32 authorities |
| Authorities with zero consultable cards | 8 |

The 31 December transformer run [53047021492](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/53047021492) still found the private database unavailable (`private_database_read_available: false`) before the advertised 1 January 2027 00:00 UTC quota reset. Archive reads continued. Candidate extraction failed closed on parser refusals. SQL writes were skipped. Database recovery after the reset remains unverified in this snapshot.

## Why authorities are partial

| Primary blocker | Authorities | What it means |
|---|---:|---|
| `MAPPING_APPLICANT_UNRESOLVED` | 4 | Isernia, Nuoro, Rimini, Vercelli. Scouting cycles 1–7 verified a current listed source. The applicant search remains unresolved. This is not a finding that the Prefecture does not publish an applicant list. |
| `PUBLISHED_POPULATION_GAP` | 14 | Inventory may already name both roles, but the live register publishes only one. Largest current published volumes: Reggio Emilia 1,000 listed; Reggio Calabria 669 applicants; Terni 383 listed. |
| `SOURCE_PARSER_APPROVAL` | 7 | Both populations published; reviewed capture pair awaits owner approval. Venezia alone has 1,750 presences and 1,088 minimized. |
| `PARSER_EVIDENCE_OPEN` | 7 | Both populations published as documentary or mixed coverage; pair still inventory-only. Salerno already has 1,048 consultable cards. |
| `MIXED_SCOPE_ROLES` | 1 | Parma publishes 1,036 mixed operational rows. |
| `EDITION_OR_SCOPE_HOLD` | 6 | Ferrara reconstruction evidence; Brescia 22 December successor; Catania, Lodi, Milano quarantines; Taranto edition review. Current selected cards remain published. |
| `CERTIFICATION_OPEN` | 67 | Selected national records are complete and consultable; #380 certification is still open. |

Largest published volumes still incomplete, ordered by current presences: Venezia 1,750; Ferrara 1,583; Salerno 1,048; Parma 1,036; Reggio Emilia 1,000; Reggio Calabria 669; Savona 466; Rimini 426; Terni 383; Vicenza 360.

Robot-state on 31 December already holds candidate originals for several missing published roles, including Reggio Calabria listed sheets, Rieti listed workbooks, Teramo supplier lists, Treviso listed PDFs and Reggio Emilia comprehensive PDFs. Those files are discovery evidence only.

## Owner decisions required

Approvals remain with the owner. The following decisions unblock the rest:

1. Source/parser approval for the 10 reviewed capture pairs: La Spezia, Latina, Oristano, Reggio Calabria, Rovigo, Savona, Teramo, Treviso, Venezia, Vicenza.
2. Parser and privacy review for the 20 inventory-only scopes, starting with Salerno, Mantova, Monza, Novara, Ragusa, Sondrio, Vibo Valentia, then the single-population inventory-only authorities.
3. Applicant-source confirmation for Isernia, Nuoro, Rimini and Vercelli. Cycle 7 records these as unresolved searches. Absence from the current crawl is not evidence that the Prefecture publishes no applicant list. Cycle 7 proposed later classifications; those remain owner decisions and are not applied here.
4. Parma listed/applicant role split versus the published mixed table.
5. Ferrara reconstruction applicant treatment: keep the unified applicant PDF as a logical binding without duplicate public observations, or require a separate publication.
6. Brescia 22 December corporate projection, including the 621 denomination/form exclusions. Do not transfer the 15 December card authorization.
7. Catania, Lodi and Milano quarantine release or continued hold (#267).
8. Taranto new edition (#204) and the missing 7 September original (#217).
9. Reuse/privacy decisions for the 4,947 minimized presences, including Venezia 1,088, Terni 383, Savona 332, Vicenza 322 and the eight authorities with zero consultable cards.
10. Whether completed documentary authorities with full cards (Salerno, and the single-population authorities that already show every published presence) may enter the selected public release.
11. #380 certification criteria and the first authorities to certify. Publication of complete records is not certification.

## Per-authority table

The machine-readable ledger is [`data/monitoring/authority_gap_2027_01_01.csv`](../../data/monitoring/authority_gap_2027_01_01.csv). Blocker detail and the next owner decision are in that CSV.

| Authority | Inv. L/A | Scout L/A | Pub. L/A | Parser/source | Selected 74 | Coverage | Presences | Consultable | Minimized | Completeness | Primary blocker |
|---|---|---|---|---|---|---|---:|---:|---:|---|---|
| agrigento | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 1161 | 1161 | 0 | published_complete_records | CERTIFICATION_OPEN |
| alessandria | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 455 | 455 | 0 | published_complete_records | CERTIFICATION_OPEN |
| ancona | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 577 | 577 | 0 | published_complete_records | CERTIFICATION_OPEN |
| aosta | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 382 | 382 | 0 | published_complete_records | CERTIFICATION_OPEN |
| arezzo | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 364 | 364 | 0 | published_complete_records | CERTIFICATION_OPEN |
| ascoli-piceno | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 601 | 601 | 0 | published_complete_records | CERTIFICATION_OPEN |
| asti | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 301 | 301 | 0 | published_complete_records | CERTIFICATION_OPEN |
| avellino | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 627 | 627 | 0 | published_complete_records | CERTIFICATION_OPEN |
| bari | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 1670 | 1670 | 0 | published_complete_records | CERTIFICATION_OPEN |
| barletta-andria-trani | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 574 | 574 | 0 | published_complete_records | CERTIFICATION_OPEN |
| belluno | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 402 | 402 | 0 | published_complete_records | CERTIFICATION_OPEN |
| benevento | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 938 | 938 | 0 | published_complete_records | CERTIFICATION_OPEN |
| bergamo | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 2046 | 2046 | 0 | published_complete_records | CERTIFICATION_OPEN |
| biella | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 248 | 248 | 0 | published_complete_records | CERTIFICATION_OPEN |
| bologna | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 2365 | 2365 | 0 | published_complete_records | CERTIFICATION_OPEN |
| bolzano-bozen | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 1222 | 1222 | 0 | published_complete_records | CERTIFICATION_OPEN |
| brescia | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 3187 | 3187 | 0 | published_complete_records | EDITION_OR_SCOPE_HOLD |
| brindisi | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 448 | 448 | 0 | published_complete_records | CERTIFICATION_OPEN |
| cagliari | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 837 | 837 | 0 | published_complete_records | CERTIFICATION_OPEN |
| caltanissetta | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 806 | 806 | 0 | published_complete_records | CERTIFICATION_OPEN |
| campobasso | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 342 | 342 | 0 | published_complete_records | CERTIFICATION_OPEN |
| caserta | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 2158 | 2158 | 0 | published_complete_records | CERTIFICATION_OPEN |
| catania | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 2037 | 2037 | 0 | published_complete_records | EDITION_OR_SCOPE_HOLD |
| catanzaro | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 887 | 887 | 0 | published_complete_records | CERTIFICATION_OPEN |
| chieti | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 936 | 936 | 0 | published_complete_records | CERTIFICATION_OPEN |
| como | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 413 | 413 | 0 | published_complete_records | CERTIFICATION_OPEN |
| cosenza | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 1334 | 1334 | 0 | published_complete_records | CERTIFICATION_OPEN |
| cremona | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 187 | 187 | 0 | published_complete_records | CERTIFICATION_OPEN |
| crotone | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 505 | 505 | 0 | published_complete_records | CERTIFICATION_OPEN |
| cuneo | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 516 | 516 | 0 | published_complete_records | CERTIFICATION_OPEN |
| enna | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 515 | 515 | 0 | published_complete_records | CERTIFICATION_OPEN |
| fermo | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 249 | 249 | 0 | published_complete_records | CERTIFICATION_OPEN |
| ferrara | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR+PARTIAL_DOCUMENT_EVIDENCE | yes | national | 1583 | 1583 | 0 | partial | EDITION_OR_SCOPE_HOLD |
| firenze | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 664 | 664 | 0 | published_complete_records | CERTIFICATION_OPEN |
| foggia | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 958 | 958 | 0 | published_complete_records | CERTIFICATION_OPEN |
| forli-cesena | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 749 | 749 | 0 | published_complete_records | CERTIFICATION_OPEN |
| frosinone | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 1236 | 1236 | 0 | published_complete_records | CERTIFICATION_OPEN |
| genova | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 762 | 762 | 0 | published_complete_records | CERTIFICATION_OPEN |
| gorizia | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 127 | 127 | 0 | published_complete_records | CERTIFICATION_OPEN |
| grosseto | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 418 | 418 | 0 | published_complete_records | CERTIFICATION_OPEN |
| imperia | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 273 | 273 | 0 | published_complete_records | CERTIFICATION_OPEN |
| isernia | unmapped/unmapped | yes/unresolved | yes/no | UNMAPPED | no | documentary_only | 42 | 0 | 42 | partial | MAPPING_APPLICANT_UNRESOLVED |
| laquila | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 695 | 695 | 0 | published_complete_records | CERTIFICATION_OPEN |
| la-spezia | yes/yes | yes/yes | yes/yes | REVIEWED_CAPTURE_PAIR_NOT_APPROVED | no | documentary_only | 78 | 0 | 78 | partial | SOURCE_PARSER_APPROVAL |
| latina | yes/yes | yes/yes | yes/yes | REVIEWED_CAPTURE_PAIR_NOT_APPROVED | no | documentary_only | 243 | 49 | 194 | partial | SOURCE_PARSER_APPROVAL |
| lecce | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 915 | 915 | 0 | published_complete_records | CERTIFICATION_OPEN |
| lecco | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 256 | 256 | 0 | published_complete_records | CERTIFICATION_OPEN |
| livorno | yes/yes | yes/yes | yes/no | INVENTORY_ONLY | no | documentary_only | 155 | 155 | 0 | partial | PUBLISHED_POPULATION_GAP |
| lodi | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 175 | 175 | 0 | published_complete_records | EDITION_OR_SCOPE_HOLD |
| lucca | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 463 | 463 | 0 | published_complete_records | CERTIFICATION_OPEN |
| macerata | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 1358 | 1358 | 0 | published_complete_records | CERTIFICATION_OPEN |
| mantova | yes/yes | yes/yes | yes/yes | INVENTORY_ONLY | no | documentary_only | 266 | 24 | 242 | partial | PARSER_EVIDENCE_OPEN |
| massa-carrara | yes/yes | yes/yes | yes/no | INVENTORY_ONLY | no | documentary_only | 130 | 130 | 0 | partial | PUBLISHED_POPULATION_GAP |
| matera | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 338 | 338 | 0 | published_complete_records | CERTIFICATION_OPEN |
| messina | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 1034 | 1034 | 0 | published_complete_records | CERTIFICATION_OPEN |
| milano | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 2611 | 2611 | 0 | published_complete_records | EDITION_OR_SCOPE_HOLD |
| modena | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 3792 | 3792 | 0 | published_complete_records | CERTIFICATION_OPEN |
| monza-e-della-brianza | yes/yes | yes/yes | yes/yes | INVENTORY_ONLY | no | documentary_only | 165 | 30 | 135 | partial | PARSER_EVIDENCE_OPEN |
| napoli | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 4830 | 4830 | 0 | published_complete_records | CERTIFICATION_OPEN |
| novara | yes/yes | yes/yes | yes/yes | INVENTORY_ONLY | no | documentary_only | 254 | 0 | 254 | partial | PARSER_EVIDENCE_OPEN |
| nuoro | unmapped/unmapped | yes/unresolved | yes/no | UNMAPPED | no | documentary_only | 285 | 285 | 0 | partial | MAPPING_APPLICANT_UNRESOLVED |
| oristano | yes/yes | yes/yes | yes/yes | REVIEWED_CAPTURE_PAIR_NOT_APPROVED | no | documentary_only | 302 | 125 | 177 | partial | SOURCE_PARSER_APPROVAL |
| padova | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 1005 | 1005 | 0 | published_complete_records | CERTIFICATION_OPEN |
| palermo | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 1538 | 1538 | 0 | published_complete_records | CERTIFICATION_OPEN |
| parma | yes/yes | yes/yes | mixed/mixed | INVENTORY_ONLY | yes | national | 1036 | 1036 | 0 | partial | MIXED_SCOPE_ROLES |
| pavia | yes/yes | yes/yes | yes/no | INVENTORY_ONLY | no | documentary_only | 219 | 219 | 0 | partial | PUBLISHED_POPULATION_GAP |
| perugia | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 2263 | 2263 | 0 | published_complete_records | CERTIFICATION_OPEN |
| pesaro-e-urbino | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 484 | 484 | 0 | published_complete_records | CERTIFICATION_OPEN |
| pescara | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 642 | 642 | 0 | published_complete_records | CERTIFICATION_OPEN |
| piacenza | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 570 | 570 | 0 | published_complete_records | CERTIFICATION_OPEN |
| pisa | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 449 | 449 | 0 | published_complete_records | CERTIFICATION_OPEN |
| pistoia | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 317 | 317 | 0 | published_complete_records | CERTIFICATION_OPEN |
| pordenone | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 431 | 431 | 0 | published_complete_records | CERTIFICATION_OPEN |
| potenza | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 1063 | 1063 | 0 | published_complete_records | CERTIFICATION_OPEN |
| prato | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 160 | 160 | 0 | published_complete_records | CERTIFICATION_OPEN |
| ragusa | yes/yes | yes/yes | yes/yes | INVENTORY_ONLY | no | documentary_only | 251 | 50 | 201 | partial | PARSER_EVIDENCE_OPEN |
| ravenna | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 706 | 706 | 0 | published_complete_records | CERTIFICATION_OPEN |
| reggio-calabria | yes/yes | yes/yes | no/yes | REVIEWED_CAPTURE_PAIR_NOT_APPROVED | no | documentary_only | 669 | 669 | 0 | partial | PUBLISHED_POPULATION_GAP |
| reggio-emilia | yes/yes | yes/yes | yes/no | INVENTORY_ONLY | no | documentary_only | 1000 | 1000 | 0 | partial | PUBLISHED_POPULATION_GAP |
| rieti | yes/yes | yes/yes | no/yes | INVENTORY_ONLY | no | documentary_only | 277 | 0 | 277 | partial | PUBLISHED_POPULATION_GAP |
| rimini | unmapped/unmapped | yes/unresolved | yes/no | UNMAPPED | no | documentary_only | 426 | 426 | 0 | partial | MAPPING_APPLICANT_UNRESOLVED |
| roma | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 4428 | 4428 | 0 | published_complete_records | CERTIFICATION_OPEN |
| rovigo | yes/yes | yes/yes | yes/yes | REVIEWED_CAPTURE_PAIR_NOT_APPROVED | no | documentary_only | 327 | 31 | 296 | partial | SOURCE_PARSER_APPROVAL |
| salerno | yes/yes | yes/yes | yes/yes | INVENTORY_ONLY | no | documentary_only | 1048 | 1048 | 0 | partial | PARSER_EVIDENCE_OPEN |
| sassari | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 478 | 478 | 0 | published_complete_records | CERTIFICATION_OPEN |
| savona | yes/yes | yes/yes | yes/yes | REVIEWED_CAPTURE_PAIR_NOT_APPROVED | no | documentary_only | 466 | 134 | 332 | partial | SOURCE_PARSER_APPROVAL |
| siena | yes/yes | yes/yes | yes/no | INVENTORY_ONLY | no | documentary_only | 14 | 0 | 14 | partial | PUBLISHED_POPULATION_GAP |
| siracusa | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 419 | 419 | 0 | published_complete_records | CERTIFICATION_OPEN |
| sondrio | yes/yes | yes/yes | yes/yes | INVENTORY_ONLY | no | documentary_only | 159 | 28 | 131 | partial | PARSER_EVIDENCE_OPEN |
| taranto | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 628 | 628 | 0 | published_complete_records | EDITION_OR_SCOPE_HOLD |
| teramo | yes/yes | yes/yes | no/yes | REVIEWED_CAPTURE_PAIR_NOT_APPROVED | no | documentary_only | 282 | 282 | 0 | partial | PUBLISHED_POPULATION_GAP |
| terni | yes/yes | yes/yes | yes/no | INVENTORY_ONLY | no | documentary_only | 383 | 0 | 383 | partial | PUBLISHED_POPULATION_GAP |
| torino | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 1663 | 1663 | 0 | published_complete_records | CERTIFICATION_OPEN |
| trapani | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 555 | 555 | 0 | published_complete_records | CERTIFICATION_OPEN |
| trento | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 1464 | 1464 | 0 | published_complete_records | CERTIFICATION_OPEN |
| treviso | yes/yes | yes/yes | no/yes | REVIEWED_CAPTURE_PAIR_NOT_APPROVED | no | documentary_only | 57 | 57 | 0 | partial | PUBLISHED_POPULATION_GAP |
| trieste | yes/yes | yes/yes | yes/no | INVENTORY_ONLY | no | documentary_only | 39 | 0 | 39 | partial | PUBLISHED_POPULATION_GAP |
| udine | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 1450 | 1450 | 0 | published_complete_records | CERTIFICATION_OPEN |
| varese | yes/yes | yes/yes | yes/no | INVENTORY_ONLY | no | documentary_only | 199 | 43 | 156 | partial | PUBLISHED_POPULATION_GAP |
| venezia | yes/yes | yes/yes | yes/yes | REVIEWED_CAPTURE_PAIR_NOT_APPROVED | no | documentary_only | 1750 | 662 | 1088 | partial | SOURCE_PARSER_APPROVAL |
| verbano-cusio-ossola | yes/yes | yes/yes | no/yes | INVENTORY_ONLY | no | documentary_only | 73 | 0 | 73 | partial | PUBLISHED_POPULATION_GAP |
| vercelli | unmapped/unmapped | yes/unresolved | yes/no | UNMAPPED | no | documentary_only | 85 | 12 | 73 | partial | MAPPING_APPLICANT_UNRESOLVED |
| verona | yes/yes | yes/yes | no/yes | INVENTORY_ONLY | no | documentary_only | 214 | 53 | 161 | partial | PUBLISHED_POPULATION_GAP |
| vibo-valentia | yes/yes | yes/yes | yes/yes | INVENTORY_ONLY | no | documentary_only | 334 | 55 | 279 | partial | PARSER_EVIDENCE_OPEN |
| vicenza | yes/yes | yes/yes | yes/yes | REVIEWED_CAPTURE_PAIR_NOT_APPROVED | no | documentary_only | 360 | 38 | 322 | partial | SOURCE_PARSER_APPROVAL |
| viterbo | yes/yes | yes/yes | yes/yes | APPROVED_ROBOT_PAIR | yes | national | 260 | 260 | 0 | published_complete_records | CERTIFICATION_OPEN |

