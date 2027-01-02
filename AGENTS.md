# Working on the White List Archive

Read the [standing Codex mandate](docs/operations/codex-mandate.md) at every restart. Since 28 December 2026 Codex is the sole operational coordinator. The former Work orchestration is paused. Work provides separate technical support. Before changing edition handling read the [backend audit](docs/operations/backend-audit.md), reserve paths in #808 and follow the 2 January mandate for Work publication of verified cards.

Read [project rules](docs/project-rules.md), [contribution workflow](CONTRIBUTING.md) and [documentation index](docs/README.md). Check the operational roadmap there before selecting work. Use a focused branch and the [PR template](.github/pull_request_template.md).

Preserve source wording, raw evidence and prior parser results. Keep applications separate from listings. Never infer an administrative event from absence alone. Update the catalog and documentation with persistent data. Apply the release gates before distribution. A passing build cannot authorise publication of personal data.

## Reproduce validation

With Poppler utilities (`pdftotext`, `pdftoppm`) on PATH, use an isolated Python 3.13 environment and run `python -m pip install -e '.[dev,database,storage]' -r tests/requirements-pdf.txt`, then `pytest -q` and `python -m unittest discover -s research/white_list_performance_pilot/tests -v`. Use [.github/workflows/ci.yml](.github/workflows/ci.yml) for the PostgreSQL and persistence suite against a disposable database. Do not reset a shared database. Require green PR CI and check main CI after merge.

## Handover between development tools

Read [operational continuity](docs/operations/continuity.md) before starting. Update its linked #808 log every iteration, including blocked or unchanged cycles. Record durable changes in the document as specified there.

Start from current main. Read the issue and check open PRs for overlapping work before editing. If your tool does not discover this file, explicitly include it in the task. Keep durable decisions in the repository and link the relevant issue. A private conversation is not a prerequisite.

Use this handover in the PR and update it when the head changes:

- Goal, issue, acceptance test and exclusions.
- Base and tested head SHA, changed paths, decision and rationale.
- Commands actually run, outcomes, skipped checks and reasons. Link CI runs for this head. Never infer success from an empty run list.
- Remaining risk, rollback procedure and next action. For external jobs record trigger, time zone, inputs, outputs, required permission names and duplicate prevention. Never include secret values or private records.
- After merge record the integrated SHA and main CI link. For public changes verify the deployed revision and the affected user journey separately. Mark missing evidence as unverified. For regressions use a reviewed revert PR and assess any persistent side effects separately.

To rehearse a switch, give a second tool only the repository and issue in a clean workspace. Start read-only, reproduce a relevant test and compare the expected result before granting write access. Keep one active scheduler per job.

## Pending history (issue #795)

At the beginning of each orchestration cycle list branches matching `history/pending-<run>-<attempt>` and open PRs. Old merged branches are not pending. Process oldest first. Check the matching Persist public edition history run and attempt on this repository, its approved upstream release and the exact branch SHA in the run summary. Treat missing proof or extra files as blockers. Never execute branch code. The only permitted diff is `data/history/public_history.json`.

For each verified delta, use a normal same-repository PR from the queued branch to main, with the run link and Refs #795. Use the connected GitHub identity to trigger CI. If stale, reconcile with current main using the trusted public_history module as in scripts/persist_public_history.sh, preserving both inputs. Never replace a newer ledger with an older one. If the union already equals main, record the no-op and skip. Require a successful static-and-db job and all other applicable checks on the exact head, then merge with the expected SHA. Verify main CI and the resulting union. Keep blocked branches for recovery and report them separately from live publication.

Set the repository variable HISTORY_VIA_PR=true before enforcing mandatory PRs. With the variable unset, legacy fast-forward updates continue and rejected pushes queue instead. A queued run is not proof of integration. To roll back leave the queue consumer active until all pending evidence is reconciled. Never disable branch protection to replay a release.
