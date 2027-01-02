# Documentation index

This directory is the documentation entry point for the Open Italian Anti-Mafia White List Archive.

## Start here

| Need | Read |
|---|---|
| Resume interrupted work and log each iteration | [Operational continuity](operations/continuity.md) |
| Verify the handover against one robot cycle, local selection and Pages | [Codex transition check](operations/codex-transition.md) |
| Check national progress, remaining authorities, blockers and next acceptance tests | [Operational roadmap](operations/national-pipeline-state-and-next-actions.md) |
| Integrate documentary-scouting cycles 1–10 without changing approvals | [Scouting cycles 1–10](operations/scouting-cycle-01-2027-01-01.md) |
| See the 1 January 2027 per-authority completeness gap table | [Authority gap table](operations/authority-gap-2027-01-01.md) |
| Review Reggio Emilia applicant originals without publishing them | [Reggio Emilia applicants](sources/reggio-emilia-applicants-2027-01-01.md) |
| See why the 10 reviewed capture pairs were not approved on 1 January 2027 | [Reviewed-pair approval review](operations/reviewed-pair-approval-review-2027-01-01.md) |
| Fiscal audit of 85,088 positions, Matera comparisons and 18 outstanding authorities | [28 December follow-up](operations/audit-rimini-matera-2026-12-28.md) |
| Fiscal audit, version checks and publication across 106 authorities | [28 December measurements](operations/qualita-2026-12-28.md) |
| Timeliness and automation across 106 authorities | [27 December audit](operations/tempi-2026-12-27.md) |
| Check how old each published register is and what blocks its update | [Update debt at 22 December 2026](operations/update-debt-2026-12-22.md) |
| Understand the project in five minutes | [`../README.md`](../README.md) |
| Find the data that currently exist | [`data-access.md`](data-access.md) and [`../data/catalog.csv`](../data/catalog.csv) |
| Use the public portal on mobile or desktop | [Public portal controls and data access](product/public-portal.md) |
| Review the current Dataset Explorer checkpoint | [`product/data-explorer-checkpoint.md`](product/data-explorer-checkpoint.md) |
| Audit all 106 authorities, source scopes and historical field coverage | [National semantic census](research/national-semantic-census.md) |
| Rebuild the private longitudinal company panel and check its limits | [Research protocol](research/company-panel.md) |
| Understand why repeated captures are not new historical data editions | [`product/public-history-identity.md`](product/public-history-identity.md) |
| Understand how newly discovered Prefecture documents are extracted privately without automatic publication | [`operations/automatic-candidate-extraction.md`](operations/automatic-candidate-extraction.md) |
| Understand geography enrichment and the mandatory listed/applicant completeness rule | [`architecture/geography-and-population-coverage.md`](architecture/geography-and-population-coverage.md) |
| Understand original PDF retention and independent parser verification | [`architecture/source-evidence-archive.md`](architecture/source-evidence-archive.md) |
| Understand the independent evidence backup/restore gate | [`architecture/evidence-recovery.md`](architecture/evidence-recovery.md) |
| Understand what GitHub Actions may publish in this public repository | [`architecture/actions-artifact-boundary.md`](architecture/actions-artifact-boundary.md) |
| Regenerate a full source-backed address-review bundle without publishing it through Actions | [`validation/internal-review-handoff.md`](validation/internal-review-handoff.md) |
| Understand parser families and the automatic semantic/canonical pipeline | [`architecture/parser-families-and-semantic-pipeline.md`](architecture/parser-families-and-semantic-pipeline.md) |
| See the current source → semantic → canonical ERD | [`architecture/erd-v0.3-dev.md`](architecture/erd-v0.3-dev.md) |
| Understand the current Cosenza parser and its v1→v2 QA correction | [`architecture/cosenza-parser-v2.md`](architecture/cosenza-parser-v2.md) |
| Understand project rules and what belongs where | [`project-rules.md`](project-rules.md) |
| Understand the frozen/audited baseline ERD | [`architecture/erd-v0.2.md`](architecture/erd-v0.2.md) |
| Understand row-level source-observation persistence | [`architecture/parsed-record-persistence-0.1.1-dev.md`](architecture/parsed-record-persistence-0.1.1-dev.md) |
| Understand canonical fields | [`data-dictionary/canonical-fields.md`](data-dictionary/canonical-fields.md) |
| Understand source discovery and Prefecture heterogeneity | [`sources/`](sources/) |
| Check frozen releases and release notes | [`releases/`](releases/) |
| Contribute a change | [`../CONTRIBUTING.md`](../CONTRIBUTING.md) |

## Documentation structure

- `architecture/` — durable design decisions, ERDs, temporal/provenance models, geography, source-population completeness, original-source evidence storage and recovery, Actions/publication boundaries, parser-family routing, semantic projection, parser QA and architecture audits.
- `data-dictionary/` — canonical concepts, fields, controlled vocabularies and mapping semantics.
- `product/` — user-facing checkpoint/browser behaviour and product-level semantic guardrails.
- `sources/` — source-discovery methodology, source-specific research and parser/capture notes.
- `validation/` — review protocols, gold-standard interpretation and trusted regeneration/handoff procedures for internal evidence bundles.
- `releases/` — frozen release notes. Development-state notes must not be presented as released schema versions.
- `data-access.md` — the authoritative human-readable answer to “what data exist and where can I see them?”.
- `project-rules.md` — repository organisation, modelling invariants and change-control rules.

## Documentation maintenance rule

Documentation is part of the implementation contract. A change that alters a data layer, schema meaning, geography enrichment, source-population coverage, source-evidence storage, workflow semantics, parser-family binding, record contract, semantic projector, persisted artifact, workflow publication surface, public interface, privacy or release state must update the corresponding documentation in the same pull request. Only infrastructure-only or editorial changes that do not alter those meanings may use the proportional validation or follow-up path in [`project-rules.md`](project-rules.md#14-documentation-and-catalog-coupling); documentation for data, parser, semantic, geography, storage, privacy, public-interface or release changes is never deferred. The CI governance tests check that required entry-point documents exist, persistent CSV/JSON artifacts under `data/` are represented in the data catalog, and current Actions upload surfaces remain within the reviewed public-artifact allow-list.
