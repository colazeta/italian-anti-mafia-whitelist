# Physical interpretation reuse and downstream publication tooling

The protected transformer verifies the genuine capture and all labelled byte
inputs before looking for an existing successful interpretation. Reuse requires
the same parser name, per-source configuration hash, complete labelled input
hashes and equivalent interpretation code. Every matching stored snapshot is
read and rehashed; conflicting or corrupt copies prevent reuse. Current QA flags
are recomputed from the verified stored output. A reused snapshot is not a new
administrative SourceEdition or a publication approval.

## Observed cause of repeated work

A direct production SELECT on 15 November 2026, following checkpoints at
15:16:20 and 16:57:51 UTC, found two post-checkpoint parse runs but only one
distinct complete snapshot/record payload for each of:

| SourceSeries | Records per identical payload |
| --- | ---: |
| `aosta-listed` | 236 |
| `aosta-applicants` | 148 |
| `taranto-listed` | 383 |
| `taranto-applicants` | 226 |
| `potenza-combined` | 1,057 |

That is five repeated revisions / 2,050 repeated record occurrences, not new
source facts, distinct firms or editions. Como's two versioned payloads differ
and are not classified as duplicates. All historical snapshots and their
processing provenance remain immutable and retained.

The previous equivalence key hashed the entire publishing directory as one Git
tree. Editing the downstream `como_review.py` or `publication_handoff.py`
therefore invalidated unrelated physical interpretations even though parser,
inputs and their per-source configuration had not changed. These changes can be
triggered indirectly by a later ordinary acquisition cycle, not only by the
commit that changed the release tooling.

## Conservative boundary

`acquisition.interpretation_code` now verifies all required footprint roots and
compares their complete recursive tracked Git objects, excluding exactly:

- `publishing/publication_handoff.py`: downstream finite intent/selector handling;
- `publishing/como_review.py`: downstream review of already parsed source output.

Physical parsing, normalisation and the retained interpretation modules do not
import either excluded module. An AST import-boundary regression guards that
separation, including literal dynamic module imports. If a retained module
starts depending on either tool, that exclusion must be reconsidered; it cannot
silently become an unhashed interpretation dependency.

Every physical parser, dispatcher, public record contract, national-index
dependency, runtime declaration and **other existing or new publishing object**
continues to invalidate reuse when changed. Unknown new helpers are included
automatically rather than assumed safe. Missing Git objects, incomplete roots,
an otherwise empty publishing tree or Git errors cannot prove equivalence.
The existing complete input/configuration, snapshot-integrity, provenance and
quality gates are unchanged. A real parser/configuration change still yields a
new versioned interpretation when appropriate.

Tests use real Git repositories and cover addition/edit/deletion of downstream
tools; parser/runtime/dispatcher/contract/unknown-helper changes; incomplete
trees; missing revisions; corrupt stored snapshots; and the import boundary.
Production acceptance must additionally show unchanged source inputs reused by
the ordinary protected workflow without new duplicate snapshots. Issue #225
records that observed result separately from unit-test or merge success.

## Committed links and duplicate transfers

For a new or reused interpretation, the separate post-commit connection now
checks every input label against its expected capture UUID, series, canonical
URL, timestamp, content object, SHA-256, byte count and durable status.
Earlier checks of the same original may coexist. An extra input or a missing
link for this attempt fails readback even if both endpoints exist. The full
committed snapshot is still rehashed independently.

When several revisions match, the reuse and approved backfill lookups group
up to eight IDs at a time by exact stored digest, count and the bytewise text
of **both** JSONB columns. Plain JSONB equality would conflate 1 and 1.0.
The client checks the complete ID multiset and rehashes each distinct body.
A missing, corrupt or divergent copy still blocks acceptance. Single matches
keep the direct read. There is no cross-transaction cache or deletion.

The backfill counters `identical_copies_verified` and
`duplicate_json_bytes_avoided` measure repeated copies and their UTF-8 JSON
body sizes within those batches. They measure neither the full transfer nor
the server work required to compare copies. A verified copy may still fail QA.

In an isolated PostgreSQL 18 rehearsal, the two selected 6 November Taranto
projections (609 observations) were loaded with synthetic capture metadata
and one, two or four identical code revisions per source. Each transaction
was rolled back. Summing libpq result value lengths for snapshot payload
queries during backfill lookup gave the following results.

| Revisions per source | Previous bytes | Grouped bytes |
|---:|---:|---:|
| 1 | 873,449 | 873,449 |
| 2 | 1,746,898 | 873,599 |
| 4 | 3,493,796 | 873,747 |

These figures exclude framing, TLS, other queries and the independent final
readback. Actual production traffic, compute time and quota impact remain
unmeasured. On recovery, inspect the protected backfill counters and verify
the committed graph on an ordinary unchanged capture before claiming reuse.
