# Archived input readiness for incremental publication

The existing protected transformer prepares a bounded first cohort of release
review metadata for Biella, Como and Taranto. These use existing HTML families
with already registered population scopes. It performs no live requests, database
writes, edition attribution, selection or public release.

The cohort requires a complete latest reviewed `listed` and `applicant` capture
pair, genuine immutable CaptureCatalogue manifests and full original SHA/size
readback. Both latest population inputs are selected even when one or both match
the approved bytes: byte change is not a completeness prerequisite. This opt-in
selection leaves the ordinary changed-source worker and approved-only backfill
unchanged; source/provenance checks still run on each selected input.

Source dates must be explicitly labelled `Ultimo aggiornamento` in the
original HTML, using the reviewed Italian day/month-name/four-digit-year format.
Every visible declaration must be interpretable and agree, including repetitions;
an unsupported second declaration cannot disappear from the date census. Partial
year tokens, ambiguous, absent, invalid and future dates fail closed. The
date is an official **page update**, not an administrative event, capture date or
assertion that every company entry was decided that day.

Parsing reuses the existing versioned family and public-contract validator. For
Biella an independent exhaustive census additionally classifies every nonempty
physical table row; widths silently skipped by the legacy parser are quarantined.
Grouped sector repetitions and applicant observations remain different units.
Old-edition count drift is recorded for review, never automatically approved.

Como has its own independent census using the existing v2 family's exact table,
title/header and source-counter structures. It classifies every nonempty row,
rejects unknown widths or unnamed nonempty rows, and reconciles physical rows
with both parser source_rows and complete observations. The page's source counter
may disagree with physical rows: retain both values and their discrepancy for
finite review instead of silently changing either. Blank source identifiers and
malformed source dates are counted and preserved, not invented or discarded.

Each authority and each population has its own result. One failure cannot prevent
the next cohort authority from reaching review. `review_metadata_ready` means
metadata for a human/agent source review exists; it is not release eligibility or
approval. Taranto now has an independent fail-closed physical row census for each population:
it reads the entire selected HTML evidence table rather than the parser's filtered
rows and rejects unexpected pre-header content, repeated or modified headers,
nonstandard widths, nameless or incomplete rows. The census count must match
both parser source_rows and complete public-contract observations. This is a
structural test, not an assertion that the November originals have passed in
production. The protected existing readiness workflow must still verify both
exact archived bytes, explicit page-update dates, statuses, sectors and the full
finite source review before any publication intent or candidate release. Como's
source-specific finite profile and publication intent still require review. The
private report is persisted/read back in the existing operations namespace. Console
output is a closed set of counts, dates and content identities; raw rows, names,
locators, exception messages and provider coordinates cannot expand its surface.

After source review the existing sequence remains: reviewed source config PR,
CI/source/contract/incremental/browser/link gates, immutable candidate release,
separate selector PR with regenerated monitoring, the sole **Public retro portal**
publisher, then all five live SHA/size checks. Previous selected public derivatives
are preserved for unrelated scopes and rollback. Candidate triage does not
replace any of these gates or imply completion of the canonical database.

## Taranto field and exception checks

The [field review](../../src/white_list_archive/acquisition/taranto_field_review.py)
compares each physical observation in the evidence table with its complete
projected record. It shares the HTML cell decoder with the production parser,
then checks the table independently of parser row filtering. It checks row
order, exact scope and lineage, raw fields, section and status mappings, and
calendar dates. A malformed supplied value must remain in the raw evidence,
with the corresponding normalised field empty. A mismatch prevents that
population from reaching review. Blank fields, unrecognised text alongside
section numbers, short identifiers, 16-character token shapes and possible
email addresses remain aggregate review flags. A shape cannot establish
identity, legal form, or permission to republish.

After a successful robot run the protected worker compares both Taranto populations
when the complete pair is present and at least one original differs from the selected
configuration. The exact trusted main title
`Reconcile Taranto archived fields and exception continuity` also triggers this
bounded check. The earlier review must be marked fulfilled and match the selected
monitor, manifest, scope, parser, date and original bytes. The worker verifies both
prior originals in private storage, checks their semantic and complete public
observation digests and keeps the detailed comparison private. A missing or
inconsistent baseline prevents comparison credit. This comparison never approves
a successor. A changed HTML wrapper alone is not a new edition.

Compare complete documentary observations as multisets, excluding only capture
hash, reference date, ordinal and locator. For exception counts, compare the
population, literal name and raw identifier with the malformed field and its
literal value where relevant. Other-field token counts retain the physical
column. A token is counted at most once per field per row. Comparison keys
exist only in memory. An unmatched observation is neither an entry nor an exit.
Ordinary source QA, privacy review, database persistence and publication
remain separate. No counts grant a publication decision.
