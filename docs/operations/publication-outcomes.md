# What reached the public archive

## 18 December 2026 · Taranto reached the company index

The [national comparison](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50352139834/job/155331909499) replayed 400 listed observations from the 16 December page and 227 applications from the 18 December page. All 140 other series were preserved. The dates belong to the respective pages. They do not date a change in a firm's status.

| Verified online | Before | After |
| --- | ---: | ---: |
| Taranto listed corporate observations | 293 | 293 |
| Taranto corporate applications | 172 | 177 |
| National corporate observations | 46,915 | 46,920 |
| Authorities contributing to the company index | 76 | 76 |
| Authorities in the full register | 74 | 74 |

The [portal readback](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50353509727/job/155338986416) confirmed the index and all five selected assets. The full register retains 74,505 observations in 142 series. Its selector is unchanged. The separate decision on reuse of all fields remains open. Eleven additional authorities in the full register are needed for 85.

### Avoid repeating the same comparison

The comparison dates for Biella, Como and Taranto were frozen at 4, 1 and 11 December. On [18 December](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50280747089/job/155086252725), five of the six HTML sources still matched the counts, dates and semantic digests of the latest reviewed corporate pairs. Only Taranto applications advanced. Use the paired decision bound by the company filter and proof as a comparison baseline only. A changed HTML wrapper alone earns zero updates. The two-receipt Potenza comparison retains its specific earlier boundary.

Use the protected census and readiness logs for one frozen robot revision. Keep their aggregate JSON lines, the readiness worker's original ROBOT_STATE_REVISION line and no private source material. Fetch origin/robot-state first. Run from the repository root with the package installed.

```sh
python scripts/prepare_refresh_trial.py /tmp/census.log /tmp/readiness.log
python scripts/prepare_refresh_trial.py /tmp/census.log /tmp/readiness.log --authority taranto --output /tmp/draft.json
```

The first invocation lists the three outcomes. Use the second only for a pair marked `private_draft_for_review`. Check the status mix, sector counts, missing fields, declared totals, conflicting dates and identifier anomalies against the originals. Record the documentary review, keep previous trials unchanged and use the [private replay procedure](archive-delivery.md). A local digest cannot replace the protected national replay. For `already_compared`, resume any missing publication step on the existing evidence. For `hold_for_review`, resolve the failed check or incomplete pair first.

### New sources need separate acquisition receipts

[The 18 December run](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50354295382) created fresh series receipts for both roles in Savona, Teramo and Treviso. The new Latina links pointed to two different Word originals. Preserve the earlier observations. Recheck both new links and byte identities in the protected census before changing the capture bindings. Physical checks cover the table and non-table margins in the PDFs and compare native and converted Word cells. The Teramo text surplus distinguishes 16-letter words, tokens embedded in cells and unlocated occurrences, with multiplicity on each page. None of these diagnostics assigns a date, an identity or a legal status.


**13 December 2026 · Audit baseline** [main 7607664](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/76076640b1d618de4678eeb2bcd9e03a052aca34), [robot-state 00bc2f8](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/00bc2f89347b9c59c87f027a4b02838af1281fe0). Read the [current selector](../../data/publication/public_snapshot.json) before using any counts.

The last verified registry change at the baseline was [Taranto on 17 November](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225#issuecomment-6959521154). All five decoded release assets and all five Pages files matched the selected lengths and SHA-256 digests on 13 December. The registry contained 74,505 source presences in 142 series, 77 registers and 74 of 106 authorities. The same selector blob was present after 194 merged PRs from 18 November through #510. The first target of 85 still requires 11 new authorities with rows online.

## Verified delivery on 13 December 2026

[Candidate #511](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/511) → [immutable release](https://github.com/colazeta/italian-anti-mafia-whitelist/releases/tag/public-data-49083785919-1) → [selection #512](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/512) → [Pages verification at 08:00 UTC](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/49084568726/job/150987512032). All five decoded release assets matched their pins. The deployed bytes and SHA-256 matched the selector for all five files.

| Public measure | Before | After | Change |
|---|---:|---:|---:|
| Authorities with mapped sources | 74/106 | 79/106 | +5 |
| Authorities with published observations | 74/106 | 74/106 | 0 |
| Published series / registers | 142 / 77 | 142 / 77 | 0 / 0 |
| Source presences | 74,505 | 74,505 | 0 |
| Authorities without a mapped source | 32 | 27 | −5 |

The [portal](https://colazeta.github.io/italian-anti-mafia-whitelist/#prefectures) and its directory downloads now distinguish Reggio Calabria, Rovigo, Salerno, Savona and Vicenza as **Fonte individuata**. The official landing pages were already linked. The new status records verified population mappings. The two registry files and history remain byte-identical. The transition from `public-data-44159882124-1` to `public-data-49083785919-1` therefore has state `directory_only`, zero registry editions, zero days gained and zero losses. A repeat check must not be credited again.

## Ownership and the next delivery

The existing coordinator owns the gap between protected evidence, reviewed configuration, selection and live confirmation. A worker cannot grant itself publication approval. The first actionable reviewed proposal takes precedence over another diagnostic. The [request ledger](../../data/publication/fulfilled_replays.json) keeps completed requests out of ordinary replay without deleting them. Each new pair must retain its own review. The [handoff](validated-candidate-publication-handoff.md) also covers robot bindings, catalogue counts, closure and retries. The monitor follows selection even when the candidate configuration has already added an authority.

The immediate row target is Taranto, from 6 November to a possible 11 December. Review the current originals and exception contexts in private. Recheck reference dates, capture links and private persistence, then process the exact candidate. If the pair changes, reassess that pair. For an expansion, confirm both population dates and the physical census independently. Reggio Calabria's listed footer does not date the applicants. These conditions remain open at this checkpoint. The [December transfer incident](transform-database-availability.md) also prevents independent readback of new capture bindings. A calendar reset alone cannot establish recovery.

## Findings and disposition

| Boundary | Evidence | Consequence and corrective action |
|---|---|---|
| Discovery → capture | [Last recorded sweep](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225#issuecomment-7666625849) had 94 non-partial checks and 12 partial. 33 HTTP 403 responses affected 11 authorities. | Keep old originals and pending work. Separate inaccessible resources from negative evidence. Do not retry denied URLs through other identities. Review repeat errors by authority and resource. |
| Capture → interpretation | 24 new extraction attempts yielded two extractions and 22 new quarantines. 24 previous quarantines were reused. 1,626 items were deferred. These are attempts and candidate versions, not editions. | Stop spending cycles on identical quarantines. Prioritise the first complete version with an explicit date, both populations per register and recoverable provenance. A partial batch must not displace a ready pair. |
| Storage → replay | [November incident](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225#issuecomment-7052559601), [December recovery](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225#issuecomment-7297748041), [renewed outage](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225#issuecomment-7451995516). The public selection stayed put even during the recovery. | Continue archive-only review and reviewed directory changes during the outage. Keep the [free-tier recovery and transfer budget](transform-database-availability.md). Verify committed captures, labelled inputs and private readback before row replay. Test replay twice with no duplicate snapshot. Independent disaster recovery remains open under #163 and #16. |
| Interpretation → review | [Taranto](../sources/taranto-protected-2026-12-11.md) has 621 reconciled rows. The [13 December readback](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/49057967711/job/150902596604) found matching semantic values with different original bytes. | One private review must resolve seven new identifier patterns and one raw-only context against the exact version. Keep eight anomalous dates raw. A newer wrapper does not transfer approval. Biella needs a multiplicity check. Como has 400/14 observed against 397/9 declared. Do not infer removals. |
| Review → approved configuration | Only the earlier Taranto request was committed. A verified ordinary refresh on an unchanged baseline did not export the three proposed inputs. The following build could restore all 142 old sources. | Stage a matching configuration proposal with companion bindings after full private replay even at an unchanged baseline. Identical configurations do nothing, conflicting proposals fail. The coordinator must take up this artifact before opening new research. |
| Build → release | [15 main pushes](push-audit-496-510.csv) from #496 through #510 inclusive. 13 transform pushes failed. Nine green candidate runs returned no change and consumed 87,103,913 compressed artifact bytes in preservation alone. The transfer is on GitHub, separate from database traffic. | Remove readiness-only changes from candidate triggers. Finish browser and link checks, skip redundant public bundle upload and preservation on a no-op, refuse unreviewed output. Resume any matching branch with durable asset validation before minting another tag. Avoid cancelling an active main writer. |
| Directory → selector | The [candidate](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48884075393) reached 79 mapped, yet 74 were visible. The selector compared registry rows and reports only. | [Five reviewed mappings](../sources/directory-2026-12-13.md) can progress without changing either registry file or history. Keep one selector, one publisher and separate counters. |
| Deploy → result | [Portal success](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/49056551406) preceded the [new transformation](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/49057967711). A successful redeploy proves delivery of that selection. | Verify all five files, compare substantive editions and territorial sets, distinguish rechecks from updates. Never count another successful run of the same transition. |

## Operating order

1. Reconcile outstanding deployments with the last **live-verified** tag in [#225](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225). The automatic comparison uses the preceding Git selector. If an earlier deploy failed, run the command below against the actual last verified baseline. Use the ordered tag pair as the receipt key. Record an unavailable readback as unknown.
2. Resume a durable selector branch first. Otherwise take up the exact review proposal with its companion files, then the first complete refresh or expansion. Apply the [full review procedure](validated-candidate-publication-handoff.md). Independently verify regenerated robot bindings and catalogue counts for source changes. Keep exceptions source-specific. Never substitute publication of a directory for an eligible edition.
3. When only documented source mappings can advance, review the exact directory build and both populations. Pin the canonical current manifest and source configuration with publication_handoff._digest, all candidate directory rows with the same digest, and the CSV bytes with SHA-256 in [the directory intent](../../data/publication/directory_release_intent.json). Update the evidence note and catalogue. This path accepts only existing official links and complete unambiguous roles for each regime. It cannot change a registry row, report, history or publication flag. A different baseline renders the old intent inert. Apply the usual candidate and selector PRs.
4. Only the existing Public retro portal deploys. Record new authorities with public records, each changed source and its date gain, before/after presences, losses and mapped-only changes separately. A wrapper, fresh timestamp or new tag has zero registry yield. If no eligible change exists, state the precise constraint and next evidence needed. Avoid extra runs and empty PRs.
5. On a mismatch stop promotion, preserve prior release assets and inspect the failed step. If reverting a bad selection is necessary, restore the previous selector and synchronised monitor together through a reviewed PR. Treat that regression as an incident, never new coverage.

```sh
PYTHONPATH=src python scripts/verified_outcome.py \
  --previous /tmp/last-verified-public_snapshot.json \
  --manifest data/publication/public_snapshot.json
```

The comparison emits only aggregate data and source identities. Historical releases remain immutable. Administrative effects cannot be inferred from appearance, absence or expiry.

## Separate deployment changes from parser changes

The [first post-selection transform](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/49085285528) exposed a cache invalidation. The first verification implementation modified two files in the conservative physical interpretation footprint. Revisions 7607664 and 8306b6a therefore produced different implementation keys despite identical parsers. Moving the result calculation into the [delivery script](../../scripts/verified_outcome.py) restores the original Git objects. No key is forged and no reuse check is weakened. Receipts for other implementations remain intact.

The build checks all restored bytes, compares against the previous selector and rejects losses before upload. Only changed prior derivatives are downloaded. The comparison carries the exact selected manifest to the deployment job. It carries no publication credit. The deployment job confirms that selection against every file served by Pages. A missing comparison or a different manifest fails. The stand-alone command above restores the selected release and performs the same live readback.


## Bounded coordinator readback

The complete historical robot state is evidence, not a practical remote work queue.
The protected `coverage_census` job already reads the frozen state locally and
persists/re-reads its operational report before printing `report_verified=true`.
Use `selected_refresh.series_checks` in that receipt for one row per selected
source, including its selected edition date, check route, authority attempt and
last-success times, and the recorded exact-resource check time (null when not
attributable, including bundles). `selected_refresh.review_targets` gives the
ordered authorities with changed originals, not approved editions. Read the
paired `coverage_result` records for missing territories and
`delivery.next_action` on the same selector and robot revision. No separate
download of the historical state is needed to prioritise these two queues.
The old history remains immutable and available to the existing workers.
Neither a resource timestamp nor this bounded report replaces the five-file
live verification, source-specific evidence, or publication approval.

### Fogli condivisi di Lodi · [#225](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225)

L'esito `review_pinned_csv_redirect` attribuisce l'orario del controllo alla
risorsa di ciascun ruolo. Richiede entrambe le serie ordinarie nel catalogo,
un controllo completo e un reindirizzamento HTTPS ammesso dallo stesso robot,
con identificativo del foglio e query invariati. Ogni CSV deve corrispondere
per formato, dimensione e SHA-256 al proprio profilo privato
[`reviewed_mutable`](../../src/white_list_archive/parsers/reviewed_mutable.py).
L'indice deve contenere due ricevute distinte, una per ruolo, univoche
nella finestra del controllo. Le ripetizioni precedenti restano nello storico.
Se manca una prova, i reindirizzamenti restano in `check_redirect`.

Prima di valutare un aggiornamento controllare la pagina ufficiale, rileggere
ricevute e originali nel processo protetto e verificare separatamente date e
contenuto. La classificazione usa solo i metadati. Non apre la procedura degli
allegati sostitutivi, non attribuisce una nuova edizione e non modifica i
prodotti pubblici. Per riprodurre i conteggi della selezione di base sullo
stato congelato, con l'oggetto Git disponibile localmente, eseguire

```sh
git show 2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a:state.json | PYTHONPATH=src:scripts python -c '
import json, sys
from pathlib import Path
from refresh_queue import current
result = current(json.loads(Path("data/monitoring/national_coverage.json").read_bytes()), json.load(sys.stdin))
print(result["series"], result["checks"], result["updates_verified"])
print(sum(bool(s["resource_last_checked_at"]) for s in result["series_checks"]))
'
```

### Remaining changed URLs after the 18 December company update

The [protected comparison](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50356901244/job/155348513688) found seven changed originals requiring inspection at the selected URLs. The four Biella and Como pages reproduced the latest trial records. Check the two Aosta attachments and the Milano combined list separately in `selected_refresh.profiles`.

For Aosta the two PDF URLs are stable. Recheck the distinct 17 and 18 December receipts and original bytes for each role. Account for physical rows outside the production parser’s date filter, including impossible calendar dates and incomplete identities. Review any remaining headers, tableless pages, changes of layout and exceptional outcomes. Read the day as the observation of the undated attachment. The pair is held if either original lacks the exact evidence. The report contains no individual fields. A profile alone cannot approve a trial or change the registry.

For Milano, the 18 December body differs from the earlier diagnostic fixture. The protected reader requires its own exact byte length and digest. Distinguish an encoding failure from a structural failure, preserve the original bytes and keep all localisation and recovery counts diagnostic. Do not silently replace invalid text.

### Replacement attachments on the original pages

The fixed URL comparison only checks whether the selected file still exists with the same bytes. In the verified protected census, also read `replacements` for two-file registers where both URLs passed that check. The worker reads the current archived copy of each selected source page, checks visible link roles and verifies both replacement captures independently. Ambiguous labels, redirects, mixed registers, repeated or shared files and incomplete checks stay out of the review queue. Other scopes retain their dedicated checks. No external requests or SQL are needed.

For `review_replacement_pair`, recover the two original digests from the same frozen robot revision and check each source page, role, edition date, reader and physical totals. Keep discovery and series receipts separate. Include both roles in the national trial only after that review. The date of the sweep and dates in filenames do not qualify. A pair alone earns zero publications. A missing or unverified report leaves both the previous selection and the dedicated successor checks intact.

### Reading the evidence for a new attachment

For each role, `document_checks` compares the previously selected original with the current
attachment after verifying their archive receipts. The isolated reader examines visible link
labels and explicit update language in the first six and last four non-empty lines of a PDF
page, visible worksheet or document block. Missing text, merged lines and formulas can hide
evidence. The result is a clue for documentary review. Verify both documents directly.

- `concordant` indicates matching explicit dates on the link and in the document. Check
  `label_only` and `margin_only` against the original. Resolve conflicting dates before use.
  A candidate date must be later than that role's selection and no later than its frozen check.
- `different_tokens` marks a change in the set of isolated eleven-digit sequences in extracted
  text. Review these pairs first. `different_frequency` marks changed repetition only.
  `same_tokens` can still conceal changes to activities, names, personal identifiers or dates.
  Numeric strings may include unrelated values. No matching, identity or status is established.
- Fewer than ten distinct sequences on either side give `insufficient_tokens`. Missing text
  and failed comparisons are separate review states. In each case retain both discovery proofs.

The worker never outputs source text, token values, individual hashes or matches. It has no
role in selecting a release. Continue independent work even if one reader is unavailable.
