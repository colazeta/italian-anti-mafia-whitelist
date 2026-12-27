# Working on the White List Archive

Read [project rules](docs/project-rules.md), [contribution workflow](CONTRIBUTING.md) and [documentation index](docs/README.md). Check the operational roadmap there before selecting work. Use a focused branch and the [PR template](.github/pull_request_template.md).

Preserve source wording, raw evidence and prior parser results. Keep applications separate from listings. Never infer an administrative event from absence alone. Update the catalog and documentation with persistent data. Apply the release gates before distribution. A passing build cannot authorise publication of personal data.

## Reproduce validation

In an isolated Python 3.13 environment run `python -m pip install -e '.[dev,database,storage]'`, then `pytest -q` and `python -m unittest discover -s research/white_list_performance_pilot/tests -v`. Use [.github/workflows/ci.yml](.github/workflows/ci.yml) for the PostgreSQL and persistence suite against a disposable database. Do not reset a shared database. Require green PR CI and check main CI after merge.

## Handover between development tools

Start from current main. Read the issue and check open PRs for overlapping work before editing. If your tool does not discover this file, explicitly include it in the task. Keep durable decisions in the repository and link the relevant issue. A private conversation is not a prerequisite.

Use this handover in the PR and update it when the head changes:

- Goal, issue, acceptance test and exclusions.
- Base and tested head SHA, changed paths, decision and rationale.
- Commands actually run, outcomes, skipped checks and reasons. Link CI runs for this head. Never infer success from an empty run list.
- Remaining risk, rollback procedure and next action. For external jobs record trigger, time zone, inputs, outputs, required permission names and duplicate prevention. Never include secret values or private records.
- After merge record the integrated SHA and main CI link. For public changes verify the deployed revision and the affected user journey separately. Mark missing evidence as unverified. For regressions use a reviewed revert PR and assess any persistent side effects separately.

To rehearse a switch, give a second tool only the repository and issue in a clean workspace. Start read-only, reproduce a relevant test and compare the expected result before granting write access. Keep one active scheduler per job.
