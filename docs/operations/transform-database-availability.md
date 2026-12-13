# Protected transformer database availability boundary

The 6 December 2026 protected run [47630854485](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/47630854485) demonstrates a provider quota/connection failure independent of source-format QA. A failed Ascoli write on shard 0 also suppressed subsequent archive-only steps and the capture-index load. The original probe alone could not distinguish the exhausted allowance.

The existing protected transform matrix now performs one read-only availability probe per existing shard (at most four connections per run, no retries or additional job). The actual production client TLS check and constant SELECT 1 must succeed. The entire probe (including query and context exit) has a 45-second process deadline plus a five-second forced-kill grace period, backed by a two-minute step timeout. A timed-out/failed probe has no successful gate even if an output was partially emitted. The probe step can fail without suppressing independent work; the terminal gate retains failure. Only a fixed boolean and reason are logged; provider text, DSN, host and credentials are not emitted. A positive probe is not a verified write, database integrity result or recovery checkpoint.

When unavailable, legacy SQL replay and deferred analytics, Ascoli and historical capture writes, changed-source interpretation, approved snapshot backfill and database KPI collection are skipped explicitly. The source-only probes, existing candidate extraction, private archive QA and readiness metadata are not gated by PostgreSQL availability. A failed Ascoli or historical write also no longer suppresses otherwise independent steps; their real failure outcomes are retained by a terminal failure gate. The existing archive-replay terminal gate remains. The workflow must remain failed if the database probe failed/timed out or is unavailable/absent or one of those mandatory writes fails. No false zero KPI, changed cursor, archive deletion, retry loop, public promotion or permission change.

A connection can still fail after a successful probe. Existing write and readback checks remain authoritative. After provider recovery, independently verify persisted counts and checkpoint before resuming the existing backlog. This gate does not participate in [publication from the archive](archive-delivery.md). The historical and Cosenza SQL workflows retain their own controls. No new runner, credential, service or schedule.

## Free plan recovery and transfer controls

On 11 December 2026 UTC, the provider reported project network transfer above the [monthly Free allowance](https://neon.com/docs/introduction/plans), an HTTP 402 quota refusal and a reset scheduled for **1 January 2027 at 00:00 UTC**. The counters establish exhaustion. They cannot attribute each transferred byte to a particular job.

1. Keep the existing collection and private source review paths running. Preserve the last confirmed cursor, all intervening captures and the selected release. Do not retry failed jobs in a loop.
2. After the advertised reset, check the provider counters and one small read. The regular 04:17 UTC robot run triggers the protected transformer on completion. Its own TLS and SQL preflight still governs every write. Check the actual run and shard outcomes before considering any catch-up. A delayed or failed probe leaves database status unconfirmed.
3. Reconcile the [private production checkpoint](private-production-checkpoints.md) and its readback, committed capture links and interpretation counts with the last confirmed state. Inspect missing bindings, outstanding deferrals and quarantines separately. Check reuse on unchanged inputs and a full committed readback on a new input. A successful connection alone cannot close the incident.
4. Track provider transfer for the whole project alongside per-run counters. Keep optional heavy replays on hold if the monthly projection exceeds the allowance. Keep new input checks, curation and [publication gates](validated-candidate-publication-handoff.md) intact. A selected release still requires live verification of all five files.

### Existing approved snapshots

The previous four-source limit per shard applied to missing snapshots. It still allowed every existing approved result to be downloaded at every run. The protected lookup now rehashes the exact PostgreSQL serialisations of records and diagnostics in a read-only repeatable-read transaction. It also checks the run identities, stored digests, counts, lengths, configuration and complete labelled input hashes. A private conditional-write receipt binds all of this evidence to the verification code and a staggered 28-day period. A receipt contains no records, URLs or credentials. Changed evidence, code or period requires a full check. Repeated QA drift remains a failure. Missing, malformed or conflicting evidence cannot certify a result.

Each of the four shards can claim one 16,000,000-byte window per UTC day in the existing private store. The reader reserves bytes before transfer and cannot reclaim a failed or unused reservation on retry. One group larger than the window requires investigation. Otherwise a cold check that cannot fit waits for a later day. It earns no verification or publication credit. The next eligible run can still fill missing snapshots and verify new writes independently.

| Aggregate | Meaning |
|---|---|
| `recheck_body_bytes` | Bytes reserved for full historical JSON checks, including failed attempts |
| `recheck_full_sources` / `recheck_receipt_sources` | Full verifications / matching prior proofs with fresh server hashes |
| `recheck_receipt_bytes_avoided` | Distinct JSON bytes omitted through matching proofs |
| `recheck_budget_deferred` / `recheck_oversize` | Work waiting for capacity / groups requiring investigation |
| `recheck_repeated_qa_drift` | Unchanged, previously measured QA failures kept in quarantine |

This limits these bulk values to 64 MB a day and 1.984 GB in a 31-day month. Metadata, protocol overhead, fresh input processing, independent readbacks and other consumers also use transfer. The provider counter remains authoritative for the project.

A rollback-only PostgreSQL 18 TLS rehearsal used the five-file release's public rows for 139 routable sources at robot state `6cb8612` (70,689 presences), synthetic diagnostics and one interpretation per source. Counting returned SQL field values, the earlier lookup used 112,110,661 bytes. Day one verified 84 and deferred 55. A same-day restart downloaded no further bodies. Day two verified all 139, including two rotational rechecks. A subsequent unchanged pass returned 50,730 bytes. The exercise measures this lookup locally, excludes transport overhead and establishes no production totals.
