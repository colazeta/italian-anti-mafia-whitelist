# National recovery evidence reconciliation

## Purpose

The national temporal archive has three related but distinct evidence questions:

1. which source acquisitions have a stable archive-first capture identity and immutable capture/check provenance;
2. which historical byte versions are positively known from repository evidence even when no durable capture identity survives; and
3. which aggregate source scopes were part of an approved public release.

These layers must not be collapsed. A known hash does not retroactively create a `SourceCapture` or `SourceEdition`, and an aggregate public-history digest does not by itself prove possession of one raw `ContentObject`.

## Recovery denominator identity classes

The recovery denominator uses two raw-source identity classes:

- `capture`: an archive-first acquisition with a stable capture identifier, exact byte identity and immutable capture/check provenance;
- `known_version`: a historically observed byte identity supported by reviewed evidence but without a recoverable capture identity.

A `known_version` reconciliation key is an internal evidence key only. It is not an administrative edition identifier. Matching bytes in durable storage do not make a `known_version` `verified`, because the missing temporal capture provenance is still missing.

Recovery outcomes remain conservative:

- `verified`: exact durable bytes and immutable capture/check provenance both read back and verify;
- `recoverable_pending`: exact bytes are available in an explicitly supplied recovery package but have not yet been promoted as a verified governed capture;
- `missing`: byte size is known, durable absence is positively confirmed and the declared recovery search is complete;
- `not_verified`: every other unresolved condition, including incomplete searches, provider errors, unknown byte size, corruption or missing temporal provenance.

Repeated acquisitions/checks are evidence in their own right. Two monitoring checks with the same timestamp and the same bytes therefore retain separate evidence identities. Unchanged bytes may still point to one content-addressed object.

## Public history is a separate aggregate layer

`data/history/public_history.json` is an aggregate publication ledger. It records approved edition scopes, parser signatures, source/reference labels, successful verification checks and a `document_sha256`.

That digest must not be interpreted automatically as a raw `ContentObject` identity. The public-history builder accepts both scalar source capture identities and `bundle:<sha256>` identities, then stores only the resulting digest. The aggregate ledger therefore does not preserve enough information to prove whether a digest represents one raw source object or a bundle-derived publication identity.

Recovery reconciliation consequently imports public-history editions only as `published_release_scopes`. Each scope preserves:

- the stable public-history edition ID;
- authority and source keys;
- the aggregate document digest with explicit `public_history_document_digest` semantics;
- parser signature;
- declared reference date/raw label;
- successful history checks and their timestamps;
- repository evidence references.

`published_release_scopes` are counted separately from captures, known raw versions, distinct ContentObjects and durable originals. They never become `known_version` rows merely because a digest happens to match another evidence item.

This separation preserves the existing public-history IDs and avoids silently changing their meaning during the archive migration.

## Repository evidence reconciliation

The repository reconciler currently admits:

- timestamped monitoring checks that positively record a source SHA-256;
- legacy source-capture manifests with authority, SHA-256, byte size, capture time and resource URL;
- lower-specificity authority-level known hashes not already represented by stronger repository evidence;
- aggregate public-history editions as separate publication scopes.

Analytical diff/profile JSON files do not enter the raw-source denominator. Evidence paths are stored repository-relative, never as runner-local filesystem paths.

The repository reconciler does not inspect the governed object store and cannot assign final recovery outcomes by itself. Provider/catalogue verification, recovery-package inspection and any declaration that a search is complete remain separate operational steps.

## Private operational materialisation

`white-list-recovery-reconcile` bridges the repository-supported denominator to those operational checks without making object-store discovery the denominator. It takes a private, operator-reviewed recovery plan and then performs exact readback verification through the existing `EvidenceStore` and `CaptureCatalogue` contracts.

Because governed `ContentObject` keys are derived from SHA-256 alone, materialisation may also test a repository-supported historical SHA-256 directly even when historical evidence did not retain byte size. This is an exact-key read, not a bucket listing: the full returned object is hashed and the provider-derived size is retained separately as recovery evidence. A successful digest-only readback proves only that those exact bytes are durably retrievable. It does not fill the historical `byte_size` field, mint a capture/check UUID, reconstruct temporal provenance or promote the `known_version` to `verified`; without immutable capture provenance its status remains `not_verified`. Provider failure likewise remains uncertainty and never establishes absence.

The private plan may supply only facts that repository evidence cannot establish safely:

- archive-first captures with their stable capture UUID, frozen capture manifest and immutable catalogue receipt;
- explicit recovery-package paths for an already-known historical version;
- a reviewed byte size when repository evidence did not retain it;
- positive durable-absence decisions for individual denominator items; and
- a global declaration that the recovery search is complete.

The plan cannot mint a historical `known_version`. Every historical recovery overlay must match an existing repository-supported authority + evidence-version key + SHA-256 identity. A reviewed byte size cannot replace a conflicting size already retained by repository evidence. Any operational size, recovery path or durable-absence assertion requires an operator evidence reference. This keeps the provenance of recovery decisions explicit without committing private package paths or provider coordinates to Git.

Archive-first captures are different because their capture UUID and immutable catalogue record are themselves positive acquisition identity. They may therefore enter the operational plan even when the public repository intentionally does not contain private capture records. A capture becomes `verified` only after both the selected ContentObject bytes and the selected catalogue record are read back from the governed provider and independently verified.

The command writes a new report with exclusive-create semantics and refuses to overwrite an earlier report. The report contains recovery identities, statuses and metrics but does not expose provider endpoint/bucket configuration or source bytes. The recovery plan and resulting operational report are private operator artefacts unless deliberately reviewed for another dissemination boundary.

A minimal operational plan has this shape:

```json
{
  "schema_version": 1,
  "generated_at": "2026-09-23T03:00:00+00:00",
  "recovery_search_complete": false,
  "captures": [],
  "known_version_recovery": []
}
```

`recovery_search_complete` defaults operationally to a reviewed decision, not to a successful command execution. It must remain `false` until the governed store/catalogue and all declared recovery locations in the selected denominator have actually been searched. Likewise, absence from a provider listing is never sufficient to set an item's `durable_absence_confirmed` flag.

## Compatibility

### Robot capture references (29 September 2026)

The protected `lane-a-recovery-inventory-proof.yml` now also reconciles the retained
`robot-state` history through `storage/robot_recovery.py`. It freezes an exact Git
head and reads every reachable `state.json` revision, rejecting shallow history.
This retains older capture IDs that were overwritten in the latest resource state
before append-only robot capture history was introduced in #213.

References are deduplicated by the existing `(source_key, capture_id)` identity,
never by URL or hash. Repeated checks of unchanged bytes remain separate captures.
The current reviewed SourceSeries registry determines authority ownership. Discovery
namespaces and references without a reviewed binding are counted separately and
excluded from this reviewed-source inventory; they are not silently promoted or
renamed. Their exclusion is an explicit coverage limitation, not evidence of loss.

Each selected ID is rehydrated from the immutable catalogue. Its locator and any
historically recorded hash, size, MIME type, capture/reference time or HTTP status
must agree. Missing legacy fields are obtained only from that exact catalogue
record, never from neighbouring checks or today's configuration. A provider error
stops the proof without silently dropping a selected ID or declaring it missing.
The existing materialiser then rereads original bytes and catalogue provenance.
Only that final result establishes `verified`; a Git report or successful catalogue
lookup alone does not.

The four previously verified control captures remain represented. Cosenza's two
recovered acquisitions still replace their exact legacy rows one-for-one. The
additional robot acquisitions expand the denominator because they are separately
evidenced checks; matching a historical hash does not consume another historical
acquisition whose capture identity is still unknown. Summary logs identify the
frozen robot head, included/excluded reference counts, and the separate recovery
metrics. Original bytes, full manifests and private reports are not uploaded.

This read-only reconciliation uses the existing archive and does not acquire live
sources, persist relational observations, select a release or execute an independent
restore. The workflow has no recurring schedule; its existence is not operational
evidence until the protected run succeeds.

The recovery-denominator schema remains version 1 while `published_release_scopes` is an optional extension. Existing callers that provide only captures and known versions remain valid. New reconciler output includes the field explicitly.

Monitoring evidence keys now include the stable ledger check position in addition to observed time and content digest. This prevents equal-time repeated checks from colliding. No persisted national denominator used the earlier generated key form, so this is an implementation-key correction rather than a migration of established archive or administrative IDs.

## Non-claims

Repository reconciliation and operational materialisation tooling do not by themselves establish:

- national durable-byte coverage;
- successful real-provider readback until the command is actually run against the approved private backend;
- production historical-observation persistence;
- independent backup/restore;
- a complete frozen national release;
- or that a historical version is missing unless the explicit positive-absence and completed-search gates are satisfied.

Those claims require their own positive acceptance evidence under issue #163.

## Repeatable private inventory checkpoints

The existing protected inventory proof also supports explicit manual dispatch from
`main`; it has no new schedule. After every selected capture and the one-for-one
legacy migration have passed their integrity and denominator checks, it retains
the complete resulting inventory under a fresh
`operations/v1/recovery-inventory/<UUID>.json.gz` key in the existing private store.
The report pins the executing code and frozen robot-state revisions, retains all
item statuses and recovery evidence, and includes discovery/unbound exclusions.
It is conditionally created and fully read back before success is reported.
A failed readback fails the proof and leaves earlier reports untouched. Public
logs receive only the report digest and verification boolean alongside the
existing bounded metrics; the report is never uploaded as an Actions artifact.

This operations namespace has application-level conditional creation; it does not
claim the original-object namespace's Bucket Lock. A private checkpoint is an
inventory, not an independent backup or restore test, and its existence does not
close historical gaps or establish national replay. Positive-absence and
completed-search requirements for `missing` remain unchanged.

The full JSON report has a 50 MB uncompressed limit and a 10 MB gzip limit.
Compression preserves the complete denominator and repeated evidence references;
no items are truncated to fit. Both the compressed bytes and the decompressed JSON
are compared exactly after provider readback. The logged digest identifies the
uncompressed canonical JSON, and either size limit fails before storage writes.

Within a single inventory invocation, one successful SHA-256/size readback of an
immutable original may support multiple capture checks of the same byte identity.
Only successful original-byte checks are cached; mismatched sizes, provider
failures and catalogue results are never cached. Every capture/check still gets
its own independent immutable catalogue verification. The cache is discarded
when the invocation returns; the next run rereads the provider. Known historical
versions may reuse those same positive original-byte checks without becoming
verified captures when temporal provenance is missing. Catalogue hydration uses
at most four read-only workers and preserves deterministic reference order. Any
failed identity aborts hydration rather than returning a successful partial list.

Per-capture inventory verification likewise uses at most four read-only workers,
with at most four outstanding tasks and deterministic report order. A separate
lock for each validated SHA-256/byte-size pair lets simultaneous checks reuse only
one successful original-byte read. Failed original reads remain retryable by
another capture; catalogue checks remain individual and uncached. Counters are
computed from ordered completed rows after workers finish, avoiding shared counter
updates. Unexpected worker exceptions cancel outstanding queued work and prevent
a final inventory from being returned. These execution changes preserve the
existing per-item uncertainty, recovery and positive-absence rules.

## Bounded complete-denominator verification

The national proof runs as four deterministic robot-capture shards, with at most
two protected jobs active together. A read-only preparation job freezes the code
revision, exact retained robot-state head, checkpoint timestamp, full expected
identity count and SHA-256 of the complete expected denominator. All later jobs
check out that code and recompute the same denominator from those frozen inputs.
A moving `robot-state` branch cannot silently change a job's selected captures.

Each shard independently rehydrates its assigned capture identities and verifies
both their original bytes and their individual immutable catalogue provenance.
The existing two live controls, two recovered Cosenza controls and repository
known-version baseline are shared control scopes, rechecked by every shard.
Cosenza's two legacy versions are replaced one-for-one as before. A shard writes
its full private result only after all its selected captures have passed. It is
explicitly labelled `complete_denominator: false` and `shard_complete: true`.
Its create-only, bounded gzip checkpoint is retained within the existing private
operations namespace, under a key specific to the GitHub run and attempt.
Private shard reports, source rows and storage keys are never uploaded as Actions
artifacts or returned as public job outputs.

The final protected reducer reads all four private checkpoints independently. It
rejects absent shards, results from another run/attempt, revision or timestamp,
duplicate or unexpected identities, missing expected identities, captures lacking
either original or provenance verification, and conflicting evidence in the shared
controls. It reconstructs counters from the exact union instead of summing shard
counters or double-counting shared controls. Only this successful reduction emits
the existing complete private national inventory checkpoint and full metrics.
A successful shard or a failed/partial workflow is never national completion.

Every run attempt performs current provider readback. No successful or failed
original-byte cache is shared between runs. To retry a failed cycle, start a new
run or rerun **all** jobs; rerunning only failed jobs may leave an incomplete new
attempt and will fail closed rather than reuse checkpoints from another attempt.
Earlier partial checkpoints remain preserved as bounded operational evidence.
The workflow has no new schedule and remains separate from interpretation,
normalisation, independent backup/restore and public release promotion.

## Lossless indexing of repeated inventory evidence

The [22 December reducer](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51100660258/job/157825124966)
reported a `ValueError` without identifying the failed check. The four shard
logs share a frozen denominator of 16,131 items. Collecting public references at
[the frozen robot revision](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/81508d37038e71d3f59f234dac6aeb0361303246)
with [the matching source registry](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/93ba497cf8d4d1b019936cf651875575e3fec506/data/source_registry/source_series_inventory.csv)
reproduces 977,693 references across 15,943 robot captures. The canonical JSON
arrays of these references alone require 76,509,497 bytes. This exceeds the
50,000,000-byte limit even if every preceding check succeeds. The public
evidence cannot establish which check failed first or prove provider readback.

The [inventory codec](../../src/white_list_archive/storage/inventory_encoding.py)
keeps reports within the limit unchanged. For an oversized final report it
indexes exact robot-state references in a sorted dictionary. Each occurrence
retains its position, authority and multiplicity. The version 2 envelope records
the original canonical length and SHA-256. Restoration checks both and must
reproduce the entire original report. The logical size is bounded by the four
input budgets and the indexed document remains subject to both storage limits.
The SHA-256 of the physical canonical JSON identifies the stored representation.

The writer prepares this representation only after exact four-shard reduction.
The four private shards retain their original format. To inspect an indexed
report, verify its physical canonical SHA-256 against the retained digest first,
then use `restore_inventory_report` with the same raw byte limit. The `report`
field in the indexed envelope contains the encoded data. Reading it directly
would lose the meaning of the evidence indices. Previous v1 documents need
no conversion. A current verification still requires full provider readback.
The historical attempt cannot be promoted or reused for it.

Run `python -m pytest tests/test_inventory_encoding.py tests/test_inventory_cycle.py tests/test_inventory_report.py`
with synthetic shards and an in-memory store. Changes to the codec trigger
the same protected proof as changes to the writer on main. The
[first shard on 22 December](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51100660258/job/157796216188)
logged over 19 minutes of work against a 20-minute limit. Only the shard
timeout increases to 30 minutes. Preparation and reduction remain at 10
minutes each and at most two shards run concurrently.
