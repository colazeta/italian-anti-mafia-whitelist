# Publication from the private archive

A hosted SQL lookup formerly decided whether original captures could enter national staging.
It could halt publication even when the archive already contained the originals, catalogue receipts
and sufficient evidence for a complete independent comparison. The protected stage now needs only
the existing evidence archive. Analytics may lag without changing the public selection.

## One bounded delivery

1. Choose a complete set of populations. Pin a reachable robot-state revision, URLs, source and member hashes,
   parser versions, dates, status totals and complete observation fingerprints. Use the
   [Taranto trial](../../data/publication/archive_trials/taranto-2026-12-11.json) as the schema.
   Review the national baseline and target configuration. For new authorities include the exact
   expansion_authorities list under trial. Submit only metadata and aggregate evidence through review.
2. On trusted main a new or changed trial file causes the existing candidate job to verify the private
   capture graph, original bytes and catalogue, replay the frozen sources, commit a temporary SQLite
   snapshot with foreign keys and re-open it independently. Immutable digest receipts and the private
   manifest remain in the archive. Temporary rows and the national trial bundle are destroyed.
   The worker checks the full national comparison before writing and re-reading its final trial receipt.
   A changed baseline, missing member or inconsistent proof requires review. A failed trial produces no bundle.
   For a transient failure rerun the same event. After a code fix, name the exact trial stem in the optional archive_trial input on main. A normal green run without a matching private_trial_verified receipt is insufficient.
3. For public rows, document the specific reuse decision separately under docs/sources. Include the
   canonical trial SHA-256, main trial commit and every records_sha256. Explain the controller and purpose,
   lawful basis, field necessity, reuse conditions, retention, rights and transparency arrangements.
   Record the following lines only for substantiated decisions. The markers bind the reviewed decision
   to the request. They convey no independent legal assurance.

```text
review.purpose=yes
review.legal_basis=yes
review.identifier_necessity=yes
review.retention=yes
review.transparency_and_rights=yes
review.distribution_approved=yes
```

4. In a separate reviewed request copy config, changes and parser_versions exactly. Use publication
   in place of trial with the new review_document. Include archive_delivery with schema_version 1,
   robot_revision, trial_revision, trial_file and review_sha256 (the exact review file bytes). Re-run every archive check and independently
   require the matching final receipt before generating a review bundle. Archived legacy requests
   remain immutable. A pending legacy request must be explicitly re-reviewed for this route.
5. Follow the [candidate and selector handoff](validated-candidate-publication-handoff.md).
   Only the five online file hashes and exact population checks close a row request.
   An aggregate update has its own verification and must never increment the registry or coverage counters.
   A deployment failure leaves delivery open. Restore an earlier reviewed selector through the same checks.
6. Only completed requests enter optional SQL reconciliation on the existing protected shard.
   Process at most two per run, use immutable completion evidence and verify capture links.
   Keep the existing free-budget guard and TLS checks. Changed interpretation code permits only
   verification of an equivalent committed interpretation. No SQL state can promote a publication.

No additional scheduler, service, external database credentials or paid tier is required.
For local longitudinal analysis of published editions see [offline history](../../research/offline_history/README.md).

## Automatic reuse evidence

A protected full rehearsal now produces a closed field inventory, a digest of that inventory
and measures of the distinctiveness of selected field combinations within each source.
The two tests group by documentary status and available listing, expiry and application dates,
then add the ordered activity list. An observation distinguished by this combination is not
necessarily identifiable. Low counts cannot establish anonymity either.
No source value, locator, individual fingerprint, signatory or contact enters the summary.

A new trial includes this step automatically. For a previously completed trial, add a matching
file under `data/publication/reuse_requests/` with the same basename. The [Taranto request](../../data/publication/reuse_requests/taranto-2026-12-11.json)
binds the earlier trial to its canonical digest and purpose. A simultaneous trial and request
produce one comparison. No database access, new worker, release, selector or row-level upload
is required for this step.

The first Taranto trial also supports one marginal by White List section across both pages.
A row can have several sections. The job withholds a count if either the group or its complement
has fewer than ten observations. This is a conservative reporting choice for the pilot.
Review the result for linkage and differencing before publishing any aggregate.
A request or a successful rehearsal cannot grant distribution authority.

## Rendering the reuse sheet and applying a standing decision

After a verified trial, the protected job writes a factual assessment to its summary. The coordinator
checks the trusted main job and its commit, then saves only the single JSON result containing
`private_trial_verified` to a temporary file. The job URL and JSON must be checked together.
The local importer validates the shape and hashes. It cannot authenticate an arbitrary job URL.

```sh
python -m white_list_archive.acquisition.reuse_sheet "$TRIAL" --summary "$SUMMARY" --job-url "$JOB_URL"
python -m white_list_archive.acquisition.reuse_sheet "$TRIAL" --check --propose-in "$NEW_TEMP_DIR"
```

TRIAL is the filename without extension. Preserve the generated assessment, evidence and inactive
template under docs/publication/riuso in the review PR. Conflicting files stop generation.
An aggregate release requires review of small counts, linkage and overlapping editions.
Never commit individual lines, private contact strings or the full worker logs.

A controller may authorise a stable set of series, channels, fields and time limits. An independent
reviewer must verify authority, dates, source terms, the documented assessment for every processing
operation and any withdrawals. Only after explicit approval, in a separate reviewed change, put the
corresponding decision at `data/publication/reuse_policies/<source_scope_sha256>.json`.
Start from a copy of proposta.json. Complete the dates, status allowlist, thresholds and evidence
references. Every reference is a SHA-256 of a complete supporting document kept privately.
Never hash just a contact or name. Do not copy the evidence into Git. A digest cannot authenticate
its author or substantiate an unsupported decision. No active decision is shipped for Taranto.

For an applicable decision, the second command prepares a reviewed request and its exact Markdown
in the new temporary directory. Inspect these before proposing them together under
data/publication/archive_replay_requests and docs/sources. The worker rechecks the decision and
recomputes the field profile from the actual replay before exporting rows. Missing, changed or expired
decisions invalidate automatic requests and cached candidate checks. Withdraw by removing the active
policy through review and assess any already public copies separately. This does not recall past downloads.
No match leaves the draft and the original selection intact. Missing evidence is never a positive answer.

### Automatic checks across editions

Each protected census now includes `reuse_queue.states`. At each coordination cycle run
the same check from a full, current main checkout, including when a policy changes without
a new source. Use a fresh private destination outside the repository.

```sh
python -m white_list_archive.acquisition.reuse_queue --prepare-in "$NEW_TEMP_DIR"
```

The queue compares the dates of each population separately. An incomplete newer trial,
incomparable dates or conflicting latest trials cannot silently revive an older edition.
Check the protected job and its exact revision as above. Treat unexpected states as a hold.

For each current, verified profile, `--prepare-in` also writes a separate private
`impact/<authority>.json` before any manual handoff. Inspect the absolute changes,
increased shares and any changes of status sets. Compare the dates per series.
The baseline is the latest **documented profile** for the same recurring scope.
It can differ from the previous source capture. The report counts other trials
without a profile folder. Missing, ambiguous, incompatible or damaged evidence
does not yield a delta. Investigate gaps and any new risks, including linkage
across releases, corrections, new uses or recipients. Counts overlap and may
remain stable while individual observations change. Never copy these comparisons
into a policy, request, public log or release. They cannot grant approval.
Without a private destination the queue still emits only its fixed status report.

| State | Action |
| --- | --- |
| `controller_review` | A pending template is available in the private directory. Keep it inactive. Continue eligible company and aggregate work. |
| `proposal_for_review` | Inspect the paired Markdown and request, confirm the prior decision and protected evidence, then follow the reviewed replay and delivery route above. Recheck the selector after each delivery. |
| `replacement_for_review` | A request exists but differs from the currently valid proposal or its document. Review the differences and any prior delivery before a separate change. Never overwrite an earlier proof. |
| `assessment_required`, `replay_required` | Obtain the missing factual assessment or a fresh national replay on the selected baseline. |
| `variant_review` | Two or more distinct latest trials have exactly the same population dates and individually verified assessments. Inspect the private `variant_review/<authority>/variant-review.json` (aggregate profiles and whether each baseline matches the selector); no variant is selected and no request or policy is prepared. Resolve the documentary conflict and replay against the current selector before any separate distribution review. Missing proofs, identical duplicate trials and incomparable dates still fail closed. |
| `unverified`, `decision_review` | Resolve the evidence, scope, validity or limit issue for this authority only. |
| `request_exists`, `already_selected` | The request and its exact document still match the active decision, or the release has already been selected. Check delivery and review past copies separately. |

Schema 2 is an **optional new decision** for the complete ordinary series of Biella, Como,
Potenza or Taranto, separately. It leaves all v1 templates and decisions intact. The proposed
ceilings describe one observation. Set justified upper bounds explicitly, including the
physical rows per Biella series in `max_sector_rows`. Potenza accepts only the dated formula
for two independently archived responses matching the exact observation day. This date has
no administrative meaning. Each trial still binds the original bytes, dates and row hashes.
Source URLs, authorities, roles, parsers, field contract, status allowlists and channels remain
bound. Overlapping v1 and v2 decisions stop processing. Never copy a decision between territories.

The full public contract covers consultation, both bulk formats and historical copies.
Before activating it, document the need for **each** form of disclosure, including identifiable
rows and free text. An internal research linkage or an approval for companies alone cannot
activate this contract. The queue performs no external linkage, release selection or export.
Only register a prior decision through the separate reviewed route. Continue all independent work.

## Company-only review for each authority

The national company index is rebuilt from the selected public release on every Pages build.
For an earlier update to an individual pair, use the same successful protected main run and
single JSON result as the factual reuse sheet. Verify the actual job, revision, receipt and source
scope. Save the aggregate result only. With the full Git history available, generate both files
in a new temporary directory outside the site and active decisions.

```sh
python scripts/company_review.py "$TRIAL" --summary "$SUMMARY" --run-url "$RUN_URL" --output "$NEW_TEMP_DIR"
```

Use the main run URL ending in its numeric run ID. For an older trial without
`corporate_projection`, follow the [recheck procedure](../publication/societa/README.md).
The command compares source and filter Git blobs with that revision, verifies the trial and
counts, then renders the sources, edition dates, retained fields, exclusions, digest and a
machine-readable draft. The local command cannot authenticate a run URL. It never writes
a distribution decision. In particular `pending_company_review` will fail the publisher.

After verifying eligibility under the controller’s instructions, document the actual source
terms, necessity, role of the identifiers, name ambiguity, date anomalies, corrections and
retention. For a qualified company-only decision, set the review SHA-256 to the final Markdown
bytes and the scope to `company_index_only` in the review PR. Store both files in
`docs/publication/societa/editions/`. Keep the full-register decision separate. A publication
counts only after Pages verifies the interface and both datasets online. Compare each edition
to its own previous version and report the two changes separately.


## Private longitudinal follow-up

When verified national selections or company editions change, check the
[private research protocol](../research/company-panel.md) for corrections or withdrawals.
In an authorised private environment with the existing study key, rebuild from the complete
trusted history. Check that the study fingerprint matches the preceding manifest and compare
distinct dates, repeated series and exclusions. Retain the verified replacement privately.
If the key or inputs are missing, leave the last build intact and report the gap privately.
Never regenerate a key during refresh. This step is separate from public delivery, never blocks
the live corporate index and must not run in Actions. No personal linkage or new public output.

### Exact replay after a directory-only selection

An unchanged pair may require a new national replay when only the selector has
advanced. Preserve the earlier trial and receipt. Deposit a distinct trial file
that differs **only** in `trial.baseline_manifest_sha256` after independently
checking the previous protected receipt, all frozen source and record digests,
the unchanged target national configuration, and the five selected manifest
pins. A new national baseline is not a new source edition. Do not fetch a
different HTML wrapper or change the source dates, configuration, review
document, parser versions or robot revision to manufacture a difference.

The queue recognises these exact copies only when each selector digest is
distinct, all stale predecessors have independently pinned assessment products,
and at most one copy matches the current selector. The current copy still
requires its own protected national trial and assessment; no earlier receipt or
approval is transferred. Equivalent receipts must agree on the complete reuse
evidence digest. A same-baseline duplicate remains an error. A changed frozen
source context or configuration is not this exception. Group exact verified
replays within each documentary variant before reporting distinct same-date
variants; prefer a current-baseline representative only for the private report,
not for distribution. The same normalisation applies to the most recent
documented historical profile in the impact comparison. A damaged or divergent
receipt or genuinely competing editions remain a hold. No public request is
created without a separate applicable decision.

For Biella, the [14 December trial](../../data/publication/archive_trials/biella-2026-12-14.json)
and its [protected receipt](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/49868998091/job/153673823028)
bind 133 listed-series and 115 applicant-series observations. On 20 December,
the current selector's three registry/history assets match the earlier
manifest exactly; only the two directory assets differ. The recomposed national
configuration digest also matches the original trial. The [baseline-only
rehearsal request](../../data/publication/archive_trials/biella-2026-12-14-baseline-ed46578a.json)
retains every documentary pin. It is not a new edition, a fresh proof, a
distribution decision or a change to the selected registry. Require its own
successful protected receipt before any further assessment.

### Lucca · 15 December 2026

The [earlier protected job](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50874622713/job/157030133744)
verified 356 listed or renewal observations and 107 applications. The
[original assessment](../publication/riuso/lucca-2026-12-15/scheda.md)
is bound to the earlier national baseline. The proposal stays pending.
The review document, trial, parser pins, target configuration, projection
code and the registry and history file digests were unchanged at the
29 December comparison. Both directory files changed. The selector with
digest `fffb409401d0402a59a61b1684a9fd0390c25e020d571386f068949ccec6f9fa`
passed an independent readback of its five files.

The [separate trial](../../data/publication/archive_trials/lucca-2026-12-15-baseline-fffb4094.json)
changes only the national baseline. Check the trusted main push once.
In the stage-reviewed job require trial digest
`3a622e9b666a3ff34a6b54aaa49f1e7929f79399282a0b2fd93a660598e1781c`,
the same two source hashes, record digests and 463 observations, 140
unchanged series, a successful private readback and reuse digest
`568274847f7a26d2412b5c32e0c73f50abba8395df81f4dd9e1487f7358d4dbe`.
Verify the absence of an approved distribution or change to the live
selector. Retain the previous assessment and render any new one from
its own receipt. Keep the two trials separate from the already delivered
aggregates and company index. Lucca has no recurring approval in this review.
