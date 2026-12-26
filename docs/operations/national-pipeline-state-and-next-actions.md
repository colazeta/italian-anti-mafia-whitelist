# National pipeline and research roadmap

**26 December 2026 · [National register, source map and next checks by authority](registry-review-2026-12-26.md)**. The live register covers 99 authorities including 25 with partial observations. The seven with no observations and the four with an outstanding source role are separate groups. Recompute both from the latest verified national review.

**26 December 2026 · [Massa-Carrara](../sources/massa-carrara-directory-2026-12-26.md), [Livorno and Pavia](../sources/livorno-pavia-directory-2026-12-26.md), [Terni](../sources/terni-directory-2026-12-26.md), [Mantova and Monza e della Brianza](../sources/mantova-monza-directory-2026-12-26.md)**. The inventory covers 102 of 106 authorities, 198 series and 106 register scopes. The [scope ledger](../../data/monitoring/source_population_evidence.csv) includes all six newly documented combined series. The separate [Ascoli Piceno reconciliation](../architecture/geography-and-population-coverage.md#evidence-aware-scope-status) brings approved robot pairs to 75. A further 10 reviewed capture pairs await approval. Ferrara reconstruction has partial evidence and 20 scopes have inventory only. Resolve Parma’s mixed-table roles before considering another acquisition. The earlier checkpoints below retain their original counts.

**22 December 2026 · [Update debt by register](update-debt-2026-12-22.md)**. The national presence register covers 91 authorities, 17 of them partially. The paragraphs below are earlier checkpoints.

**22 December 2026 · Evidence-aware source checkpoint.** The legacy inventory ledger accounts for both populations in 100/100 known scopes, but the reconciled [evidence report](../../data/monitoring/source_population_evidence.json) records 74 approved robot pairs, 10 reviewed capture pairs not approved, 2 partial-evidence scopes and 14 inventory-only scopes. The [scope ledger](../../data/monitoring/source_population_evidence.csv) is the working queue for the remaining 26: source/parser approval for the 10 captured pairs, missing-population/configuration resolution for the 2 partial scopes, then acquisition and review for the 14 inventory-only scopes. Do not rescan the 10 frozen pairs merely to improve the metric. The unmatched robot keys `ascoli-piceno-listed` and `parma-operational` require configuration reconciliation and count as no evidence. Their `automation_next_gate` is `RESOLVE_EVIDENCE_CONFIGURATION`, preventing an automatic acquisition response; the baseline has two scoped issues, zero unscoped issues and complete routing metadata. Missing, ambiguous or unresolved assignments would set `automation_routing_complete = false` on every scope and CSV row and stop unattended routing. This safeguard does not resolve the defects or reduce the 26 gaps. These states remain separate from the selected public release and from edition freshness.

**13 December 2026 · [Coverage queue for all 32 gaps](coverage-106-2026-12-13.md)**. The [live directory](https://colazeta.github.io/italian-anti-mafia-whitelist/#prefectures) has 95 mapped authorities out of 106. Published observations remain at 74 authorities. The latest [five-file readback](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/49120795885/job/151102544664) supersedes the [earlier audit checkpoint](publication-outcomes.md).

The [first archive-only rehearsal](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/49097433401/job/151027572057) successfully committed and re-read both Taranto populations and compared 621 observations against the national selection with 140 unchanged series. No hosted database or publication approval was involved. Check the [aggregate comparison](../publication/taranto-2026-12-11.json) separately from the row selection. Continue other eligible cases using the [archive delivery procedure](archive-delivery.md) while private SQL recovery remains pending.

For the current state use the [first-edition queue](first-edition-review.md)
on the latest frozen sweep. Match its selector and robot revision before acting.
Treat the counts below as dated checkpoints.

## Earlier audit checkpoint

**11 December 2026** · [Operations #225](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225) · [Coverage #380](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/380) · [Preservation #163](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/163)

## What is available

The [selected release](../../data/publication/public_snapshot.json) contains **74,505 source-document presences from 74 of 106 authorities**. Its 142 sources cover 77 register scopes. Reference dates range from 22 May to 12 November 2026. A national count of unique businesses cannot be inferred. The first target of 85 requires **11 additional authorities verified on the live portal**.

| Measure | Evidence at the checkpoint | Interpretation |
|---|---|---|
| Territorial monitoring | [106 configured robots](../../data/source_registry/prefecture_robots.json), [106 checks](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48874696887), 104 non-partial, 2 partial | Pistoia had two acquisition errors. Cosenza had 29 pending URLs. A changed page does not establish a new list. |
| Discovery | [Pages](../../data/source_registry/verified_primary_pages.csv) and [series](../../data/source_registry/source_series_inventory.csv) moved from 75 / 148 to **79 / 156** in this revision. Both populations mapped in 82 of 82 inventoried scopes. | The denominator excludes 27 authorities. Bologna, Ferrara and Modena have two regimes each. Five mapped authorities still lack a selected public release. |
| Selected and served | [17 November release](https://github.com/colazeta/italian-anti-mafia-whitelist/releases/tag/public-data-44159882124-1) and [portal](https://colazeta.github.io/italian-anti-mafia-whitelist/), checked 11 December at 21:37 UTC | Release manifest matched the selector. Each of five decompressed files equalled the served bytes, length and SHA-256. CSV and JSON both contained 74,505 rows. Regenerating the selected fields reproduced the [monitor](../../data/monitoring/national_coverage.json). |
| Later attachment clues | 426 groups, 434 links, 432 group/hash pairs in 31 of 74 comparable authorities, plus 1,037 unclassified clues | The [portal calculation](../../public-site/robots.js) uses filename dates and content hashes. HTML refreshes need separate date checks. Keep variants and 32 authorities without a baseline separate. |
| Processing at initial audit | [Robot-triggered transformer](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48878165429) failed on all four shards. 40 candidate quarantine outcomes had private readback, 0 extracted, 0 successful extraction reuses. | The 40 include reused quarantines. 1,288 routable candidates and 386 initial deferrals are a separate queue. The selector excludes authorities without reviewed publication mappings. |
| Production and recovery | Direct SQL returned HTTP 402 on 11 December. All four database probes were unavailable. [Cosenza preflight](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48878165534) failed. [Historical run](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48878165508) skipped both processing jobs. | Provider counters now confirm exhausted network transfer. The [bounded recovery procedure](transform-database-availability.md) applies. Current production row counts remain unknown. The 10 canonical validation flags and 3 durable evidence flags in the monitor are historical attestations. They do not measure current database population or national R2 completeness. |

This audit used [main fa55582](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/fa55582db3a304735f91b0a0e306eb9e00be3a69) and [robot-state 6cb8612](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/6cb8612c0bf754769e817a0e49f5b5cb0cf358ff). Keep the selected directory's 74 mapped authorities, the internal discovery inventory and the robot check feed separate. In particular, 65 old `NEVER_CHECKED` flags in the monitor do not describe the current robot run. The selector ledger deliberately leaves live verification null. Deployment evidence belongs to the [publisher](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48260224675) and dated readback.

The [first candidate build](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48882375887/job/150327042996) received HTTP 403 while rediscovering the national directory. For builds that preserve selected sources, use only the territorial identities and official links in the verified five-file restore. Require exact agreement with the 106-key seed after the [four alias joins](../../data/source_registry/national_index_authority_aliases.csv). Recompute mappings and publication flags from current reviewed inputs. A corrupt or incomplete directory stops the build. Live index discovery and link audits remain independent. An unavailable link is never a successful check. Review directory changes separately before adopting a different roster.

The [corrected PR build](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48883464463) reached 278/278 HTTP 200 responses. The [trusted build](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48884075393/job/150333359685) reconstructed 106 canonical keys, 79 mapped and 74 published. It recorded 277/278 HTTP 200 responses. The historical Cosenza landing URL had no HTTP status in this run. Recheck it through the ordinary audit without changing the historical citation. Local replay reproduced the selected registry JSON, CSV and history byte for byte.

## Decisions and acceptance tests

| Phase and priority | Evidence and dependency | Action and measurable exit |
|---|---|---|
| 0 · P0 · Audit | Baseline above. [#67](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/67) remains open. Main reported unprotected with no repository rulesets. | Refresh from exact revisions, inspect active runs and any pending selector first. Require passing checks on the reviewed head, serial merge and post-merge evidence. Review automated writers before changing server-side protection. |
| 1 · P0 · Restore the operating loop | [Database boundary](transform-database-availability.md). The [11 December candidate](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48884075393) returned `no_release_delta`. | Keep the free plan. Check availability after the 1 January 2027 reset, then measure transfer and separate deferred work from verified checks. Verify a committed [production checkpoint](private-production-checkpoints.md) and its readback. Advance one reviewed pair through persisted capture, interpretation, finite intent, unchanged unrelated rows/reports, proposal, selector and 5/5 live hashes and sizes. Repeat the same inputs with zero duplicate releases. |
| 2 · P0 · Expand coverage | 74 → 85 → 95 → 106. See the queue below. | Qualify both populations for each regime, including explicitly combined or shared sources. Require physical reconciliation, date and privacy decisions, versioned bindings and [publication handoff](validated-candidate-publication-handoff.md). Recount actual selected authorities after deployment. Keep exceptions in the 106 denominator. |
| 3 · P1 · Populate the relational model | [Parser and projection contracts](../architecture/parser-families-and-semantic-pipeline.md). Current production totals unavailable. | For each authority, join original, capture, labelled inputs, parse snapshot, attributed edition, semantic observation and resolution. Report counts, nulls, conflicting identifiers and unmatched links per layer. Require zero unexplained count or provenance mismatches and idempotent replay. Never merge by name alone. |
| 4 · P0 preservation, P1 history | [7 November recovery](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/42404767266) exercised a primary-provider restore. [Independent recovery](../architecture/evidence-recovery.md) remains open. | Reconcile every selected input including bundles against immutable bytes and receipts. Measure verified, missing and unknown separately. Restore a frozen sample and database graph on an authorised independent target, verify hashes and role coverage. Preserve intervening versions and distinguish observation from legal effect. |
| 5 · P2 · Geography and external links | [Cosenza benchmark](../../README.md#geography-strategy) found 624 candidates among 1,298 addresses. | Replicate against Pistoia, report accepted, ambiguous and unmatched shares by precision, version ISTAT/SITUAS and NUTS, retain originals. Require match provenance and a reviewed false-match sample before linking procurement data. |
| 6 · P1 · Public access and correction | Five static files. [#218](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/218) and [MCP PR #220](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/220) remain open. Full JSON is 113,124,950 bytes. | Reuse a single release manifest for scoped search, catalogue, dictionaries, API and MCP. Test low-bandwidth mobile access, keyboard use, identical scope totals and explicit dates. Keep elections separate. Before expanding exposed fields, review sole-trader exposure, retention and reuse, record private correction requests, verify affected derivatives and propagate corrections via a reviewed successor. |
| 7 · P2 · Research | [Research pilot](../../research/white_list_performance_pilot/README.md) has a separate experimental denominator. [#217](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/217) tracks date anomalies. | Reproduce descriptive counts with the selected tag, unit, period, denominator, missingness and exclusions. Compare only compatible cohorts and sector schemes. Publish a duration only with evidenced start and end dates. No risk ranking, automatic removal or legal-status inference. |
| 8 · P1 · Routine operation | One territorial scheduler, serial transformer and single publisher. Availability and persistent cost remain material constraints. | Track check age, error age, queue residence, fresh versus reused quarantines, storage growth, Actions minutes, database usage, restore results and bytes per lookup. Require an unattended refresh and a restore drill within documented limits before moving to routine operation. Keep external geocoding opt-in. |

## Ongoing coverage review

On a successful territorial sweep the existing protected readiness worker runs
[an archive-only review](../../src/white_list_archive/acquisition/rotating_coverage.py).
It uses the frozen robot revision and requires agreement between the selected
release tag, registry digest, monitor totals and robot roster. A stale monitor
leaves this review unconfirmed. The independent database and publication gates
still apply.

- Visit four authorities outside the selection in turn, including complex,
  partial or missing cases. With 32 stable gaps the base rotation spans eight
  consecutive daily check dates. The median UTC check date determines the
  starting point. A retry of the same sweep repeats the same selection.
- Visit up to three further gaps with two distinct eligible candidate hashes
  and one already selected authority with candidate material. These are
  scheduling clues. The counts do not measure confirmed new editions.
- Use only the protected catalogue and original bytes. Read up to three
  approved landing pages and two attachments per authority. A new page or
  attachment needs a unique discovery capture within 150 seconds of the check.
  For an unchanged page, match the current check, retained capture ID, URL,
  bytes and both digests before verifying the original. Preserve both times
  and count retained pages separately. Page and attachment limits are 250 kB
  and 2.5 MB.
  No live downloads, database connections or new timer are involved.
- Inspect the `rotating_coverage_review` summary on shard 1. Require
  `report_verified` and the private evidence before follow-up. Unverified
  objects, shared inputs, multiple links, partial checks, missing populations
  and additional pages require distinct follow-up. A single link never proves
  the absence of an applicant list. Check the actual register and regime.
- For `pair_for_review`, the worker found two different archived attachments
  under distinct human-readable population labels. Confirm the labels and
  dates in the originals, reconcile rows, review exceptions and privacy, then
  follow the [validated handoff](validated-candidate-publication-handoff.md).
  Only a verified deployment changes the public coverage count.

The initial marked main push also checks the Avellino and Livorno follow-ups.
Unrelated pushes and manual reruns outside the approved routes cannot create
additional territorial reviews. The protected worker records extraction
attempts and [reused quarantines](automatic-candidate-extraction.md) separately.

## Expansion queue

The [archived landing review](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48878165429/job/150312453588) independently rehashed the official pages and attachments. For Reggio Calabria, Vicenza and Rovigo each exact link had one human-readable population match and no conflict. [Savona](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48878165429/job/150312453581) met the same discovery test on two archived versions. The eight new inventory rows identify recurring series. No discovery capture is relabelled and no provisional digest becomes an approval.

| Authority | Listed evidence | Applicant evidence | Next decision |
|---|---|---|---|
| Reggio Calabria | 556 physical rows, one heading and one numbered placeholder, 554 provisional observations | 758 physical rows, 77 headings, 681 provisional observations | The [December profiles](../../src/white_list_archive/acquisition/dec03_projection_review.py) supersede the November candidate for current review. Resolve 30 + 2 unknown outcomes, 2 + 2 nonblank unparsed dates and 14 + 31 raw identifiers without structured tokens. Review 2 + 5 sixteen-character tokens for privacy. Neither exact anchor independently dates its PDF. |
| Savona | Pair 485 carries a 30 November printed update. Repeated identifiers need source-level disposition. | Companion PDF also carries the printed date. | Reconcile the [physical and logical census](../sources/savona-late-november-printed-dates.md) and compare later alternatives separately. |
| Rovigo | Role-labelled DOC | Separate role-labelled DOC | Recover table boundaries, continuation rows and explicit dates before rotating to newer URLs. |
| Vicenza | Role-labelled XLSX | Separate role-labelled XLSX | Verify sheet bounds, non-cell content and date evidence for each version before accepting a family. |
| Salerno | Ten linked sector pages | Paginated application list | [Bound a complete collection](../sources/salerno-linked-web-lists-2026-12-08.md) and compare opening and closing totals. Samples alone cannot establish completeness. |
| Rieti | Candidate XLSX | Candidate XLSX | The two exact links lack independent role labels. Resolve header roles, identifiers and dates before inventory promotion. |
| Novara | PDF and workbook alternatives | PDF and workbook alternatives | Use the [exact comparison](../sources/dec10-novara-campobasso-followup.md). Reconcile residual rows without concatenating formats. |
| Verona | Dedicated page and PDF | Dedicated page and PDF | Verify date and contents within each [role-specific input](verona-pdf-archive-preflight-2026-11-23.md). |
| La Spezia | Dedicated HTML | Dedicated HTML | Reconcile updated tables and [unlabelled rows](la-spezia-archived-html-source-review-2026-11-23.md). |
| Oristano | ODS | ODS | Verify worksheet roles and multiple identifiers against exact [landing evidence](dec04-chieti-oristano-current-review.md). |
| Trieste | Ten sector hypotheses | Separate candidate PDF | Reconcile memberships across sectors without counting repeated companies as new entities. |

These eleven form a working queue for 85. Other authorities can advance first when stronger evidence is available. For the other 21, both roles remain subject to individual verification in the [national ledger](../../data/monitoring/national_coverage.json) and #380.

| Remaining authorities | Evidence gap and action |
|---|---|
| Latina, Siena, Teramo, Venezia, Verbano-Cusio-Ossola | Reconcile the two candidate families independently, check dates and separate technical replacements from editions. |
| Ragusa, Vibo Valentia, Rimini | Reconstruct the listed sector denominator and check the applicant source separately. Do not equate a generic list with applications. |
| Reggio Emilia | Separate ordinary and reconstruction regimes for each population. Review any comprehensive-file overlap. |
| Isernia, Livorno, Massa-Carrara, Nuoro, Pavia, Terni, Vercelli | Establish applicant or combined coverage while verifying the listed candidates. Preserve unknowns and superseded dates. |
| Mantova, Monza e della Brianza, Sondrio, Varese | Check landing links and both roles. Exclude unrelated documents. Follow the [Sondrio origin review](sondrio-archived-landing-links-2026-12-07.md) before extending collection. |
| Treviso | Verify the [paired evidence](../sources/treviso-exact-current-pair-2026-12-07.md) against replacements. Keep distinct dates per population. |

### Capture provenance and the current edition queue

The [paired check](../../src/white_list_archive/acquisition/paired_discovery.py) reuses the protected readiness job for five exact windows, including Rieti as a separate unresolved case. The designated main push uses the exact subject `Verify paired discovery captures for the national coverage review`. It attempts one landing and two attachments per authority within the original robot budget. The immutable catalogue, check timestamp, URL, source, full content and both links must agree. Rieti can pass link verification while role verification remains false. The private report retains the proof. Only aggregate outcomes leave the worker. The [protected run on 2aab4e7](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48884075790/job/150333241586) recovered **15/15 originals**, including five landing pages, with five linked pairs and four independently labelled pairs. Rieti was the sole unconfirmed label pair. The readiness step succeeded and retained the private proof. The encompassing shard failed its candidate extraction and database gates. Scheduled runs do no additional work.

The [staging procedure](validated-candidate-publication-handoff.md#staging-the-first-release-for-an-authority) now handles an explicitly reviewed expansion before its configuration is on main. In an isolated test on the 142 selected sources, two synthetic inputs produced one proposed selector and no proposal on exact repeat. No real expansion has crossed the database, approval or live gates. The first operational proof must use a reviewed real pair and subsequent independent verification of all five live files.

[PR #323](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/323) reconciled the **16 November** Reggio candidate at 544 / 703. Retain its [dossier](../sources/reggio-calabria-candidate-review-2026-11-16.md) independently of the 554 / 681 December pair. Do not import the September draft #219. The review date in the inventory denotes this evidence check, never the official date of an edition.

For Reggio, the [comparison](../../src/white_list_archive/acquisition/reggio_december_comparison.py) runs inside the existing protected scan on a trusted main push with the subject `Compare the exact Reggio December margins and exception contexts`. It reuses the four archived PDFs and the verified December landing. Require both candidate digests per population and all pages. Keep dates above and below the table distinct from labelled updates and from text beside a single link. Record any missing match as unresolved. Compare row multisets without ordinals, then compare the same name, identifier, field and anomalous value within each population. Neither recurrence nor a printed footer clears an exception or establishes an edition. Record the observed counts in [#380](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/380).

**Taranto** is the first refresh case. The [11 December protected review](../sources/taranto-protected-2026-12-11.md) reconciled all 401 listed-source rows and 220 applications against the physical tables and reproduced the 6 November baseline. Of 621 observations, 547 match on substantive fields. The eight malformed date cells all have prior contexts. Review seven new 16-character token occurrences and one new raw-only identifier context privately. Use the [private archive trial](archive-delivery.md) for both capture graphs independently of hosted SQL. Review the [pinned recapture](../sources/taranto-private-trial-2026-12-11.md) before any row distribution. The 35 days per population are potential freshness gains. The [candidate](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48889756071) found no release delta.

Biella (4 December, 133 / 111) and Como (1 December, 400 / 14) follow. Reconcile Como's published counters with physical rows. No intent has been granted by these counts. Resume [#267](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/267) for the residual Catania provenance gap. Preserve the explicit hold on #495 and keep #490 independent.

### Updating this page

1. Recheck main, issue comments, open PRs and active writers. Pin robot-state separately. Read the selected manifest before using any counts. Resume an existing proposal before starting another.
2. Run `white-list-source-population-coverage` with temporary JSON and CSV destinations. Compare each authority's selected sources with the frozen robot report via `robotPublicationGap`. Track partial checks independently.
3. Use `python -m white_list_archive.publishing.public_snapshot verify-live --manifest data/publication/public_snapshot.json`. Check the five release assets as well. Regenerate selected monitoring on a temporary copy from the verified registry and compare the result. Preserve the last known good release on failure.
4. Record the exact run, denominator, change, unknowns, next gate and any open reservation in #225. Cross-link #380 for expansion. Update the table above when a gate changes. Keep archived observations and dated receipts intact.

## Historical implementation baseline

The November checkpoint below explains earlier decisions. The queue above supersedes its priority order.

Checkpoint: 15 November 2026. Runtime evidence belongs in issue #225 and the
existing private operational reports. The table maps actual stored/runtime states;
it does not introduce a second scheduler or a fictitious global status column.

| Boundary | Current evidence/state | Prerequisite for progression | Retry/recovery |
|---|---|---|---|
| discovery → acquisition | Existing `Prefecture robots`, trusted `robot-state` index; roles `source`/`candidate` and reviewed population mapping | Official locator, qualified SourceSeries/population or explicit unbound candidate | Existing per-authority request/time bounds and persisted pending queue; unrelated authorities continue |
| acquisition → durable original | SHA-256 ContentObject, immutable CaptureCatalogue manifest/receipt, full size/hash readback | Exact original and authentic provenance; object storage success is distinct from PostgreSQL materialisation | Conditional writes and exact readback; unchanged bytes reuse object while retaining separate capture checks |
| durable original → relational capture | `source.source_capture`/ContentObject linkage; independent committed readback | Genuine series/resource/origin/type metadata and existing registered scope | Idempotent existing writer; metadata/locator conflicts quarantine rather than relabel historical checks |
| capture → private interpretation | `parsed_private_review_required` / `reused_private_interpretation`, complete labelled ParseRun inputs and ParseSnapshot | Parser/configuration/code lineage and complete input set; TLS and full snapshot rehash | Bounded typed transient-I/O retries; equivalent interpretation-code objects permit reuse without changing original revision |
| source exception | Per-source `quarantined`, stage, error class and private first-observed receipt; `blocked` for unavailable global prerequisites | Changed relevant parser, binding, configuration or source evidence; an exception is not approval | Other sources continue. Terminal-quarantine attempt suppression remains unfinished; first-observation ageing alone does not suppress identical work |
| missing-history/backfill | Existing bounded worker: `existing_verified`, `materialised`, `deferred`, `quarantined`, missing capture bindings | Exact reviewed original/configuration, registered series and complete private readback | Existing shard/batch bounds; cursor/checkpoint history remains separate from latest-source processing |
| interpretation → source review | `archived-release-readiness`: independent authority/population outcomes, `review_metadata_ready` or explicit exception | Both populations, authentic original/provenance, explicit date, family/contract checks; exhaustive physical census still required | Existing protected worker prepares bounded cohort; no automatic approval or public row artifacts |
| source review → immutable public candidate | Reviewed source/profile PR + `Public registry candidate` build and preserved five-file release | Required CI, exact raw/semantic approval, privacy contract, incremental row/report audit, browser and link checks | Reuse individually approved unrelated public derivatives; missing/corrupt selected evidence fails the candidate. Previous live selection survives |
| candidate → selected release | Separate reviewed `public_snapshot.json` + monitoring synchronised from the actual SHA-verified registry | All five immutable asset hashes/sizes; exact candidate acceptance | Expected-head serial merge; no overwritten release or mutable latest fallback |
| selection → live verified publication | Sole `Public retro portal`; five-file live SHA/size readback | Successful build/deployment and actual origin bytes equal selected manifest | Existing bounded CDN retries; prior immutable selector remains rollback. A candidate tag or successful deploy start is not completion |

The current incremental composition reuses **public derivatives**, not original
national-source replay. It preserves old rows, parser versions, source/check dates
and reports exactly. The new source must independently verify its original. Full
national original-byte replay and genuinely independent original recovery remain
separate acceptance criteria. Issue #16's closed label is not evidence of the
independent-provider control: its latest substantive comments retain that limit.

### Persistent observation and metric definitions

- `production_checkpoint` retains transaction-consistent private PostgreSQL
  counts with source tables, timestamps and explicit structural/integrity limits.
- Transformer reports distinguish newly persisted interpretations, verified
  reuse, QA flags, quarantines, blocked/deferred work, TLS and committed readback.
- Readiness reports retain source-specific explicit dates, original identities,
  population denominators and source-review outcomes without public source rows.
- The selected-publication ledger is regenerated only from actual verified public
  registry bytes; prospective configuration never defines live freshness.
- The portal's documentary backlog is computed by `robotPublicationGap`. It counts
  acquired candidate documents with interpretable **filename dates** after their
  corresponding published scope; it excludes already selected hashes and keeps
  unknown/same-date/unbound cases separate. HTML page updates require the separate
  original-body date review. This counter is not an approved-edition count.
- Capture checks, distinct originals, records across parse revisions, public
  documentary presences, canonical businesses and administrative SourceEdition
  attributions are different denominators. Never add or substitute them.

Reconciliation on frozen `robot-state@5ae0fdc86988131c1dac59bceb0e3e252fa03299`
against selected `public-data-43524455108-1` gives **280** dated candidate documents
in **30/74** comparable published authorities, with **32** authorities lacking a
release baseline and **790** unclassified document candidates. The historical
278/30 checkpoint has therefore advanced by two documentary candidates under the
same portal algorithm. These are discovery-index results, not 280 independently
validated editions or a complete inventory of every historical ContentObject.

Direct Neon readback at **14:40:05 UTC** found **392/417** registered content objects
with interpretation inputs and **518/621** capture checks linked to an
interpretation. This covers registered source-layer inputs including discovery
material; it is not a publication-eligibility rate. At 14:32:35 UTC there were
745 snapshots / 233,123 record occurrences and zero administrative editions. The
Biella original's earliest authentic exact capture is **12:00:37.675 UTC**; elapsed
time to a verified live release must use the eventual actual verification time,
not infer an availability timestamp from the page's date alone.

The approved Biella source-config transition then materialised **two** exact
private snapshots (132 + 111 = **243** observations) with reviewed reference date
12 November. Independent SQL at 14:49:10 UTC found exactly one such snapshot per
physical parser for that original/configuration. Historical undated snapshots and
original capture dates were retained; this is not an administrative-edition or
canonical-entity attribution. Worker #43725882675, shard 2, separately verified
the two committed backfills. The full approved backfill becomes **124/142**
verified scopes: 122 reused + 2 new, 3 deferred, 8 quarantines, 7 missing index
bindings; those outcome counts reconcile to 142.

### Historical priorities after the Biella release

1. **Como 10 November, then Taranto 6 November:** original/provenance/date/parser
   metadata already verified by the bounded cohort. Add exhaustive physical-row
   census and finite full-source review, then follow the same two-population
   incremental candidate/selector/live checks. Their HTML dates do not reduce the
   filename-based backlog counter automatically.
2. **Expected terminal quarantines:** introduce attempt identity/checkpoint reuse
   tied to relevant parser/configuration/input evidence, retaining first-observed
   ageing and explicit exceptions. Do not treat the entire deployed commit as a
   reason to repeat physical extraction or re-review unchanged evidence.
3. **Approved backfill and bindings:** resolve the eight source-specific QA
   exceptions and nine missing index bindings recorded before the Biella update;
   read fresh denominators after new config processing. The exact Ascoli adapter
   is already materialised; do not repeat that old task or relabel its capture.
   Source resource-type conflicts are software/metadata compatibility defects,
   distinct from unknown official editions requiring source review.
4. **Catania / Lodi / Milano:** classify actual source rows/layout/status evidence.
   Catania's ten trailing rows and missing exact catalogue provenance remain real
   gates; no name-only deduplication or inferred status/date repairs. Retain the
   existing approved derivatives meanwhile.
5. **National history and recovery:** continue the existing bounded historical
   campaign from verified checkpoints, qualify the remaining 32 authorities and
   complete semantic/canonical attribution separately. Original-byte recovery to
   an independent target needs a genuinely authorised transfer/target; do not retry
   previously declined authentication or introduce paid infrastructure.

Further engineering: narrow the conservative interpretation-code footprint to
validated family dependencies; avoid a full robot sweep when only one reviewed
catalogue scope changes; replace opaque backfill error classes with closed
stage/reason codes; consolidate review metadata into an indexed private operational
view. None is permission to weaken source, privacy or publication gates.

