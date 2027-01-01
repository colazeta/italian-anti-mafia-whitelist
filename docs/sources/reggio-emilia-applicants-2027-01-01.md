# Reggio Emilia · applicant originals · 1 January 2027

Refs [#380](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/380) and [#762](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/762). This note prepares evidence for owner review. It does not approve a source, parser, edition, privacy decision or publication.

The live national register publishes 1,000 listed observations for Reggio Emilia and no applicant observations. Inventory already names four series: ordinary listed/applicant and reconstruction listed/applicant. The published listed file is the comprehensive `elenco-completo_0.pdf`. The missing published population is the applicant side.

## Captured comprehensive applicant PDF

Robot-state `55c80f8afb5426ad6f620a1cc244f301fceb950b` already holds:

| Field | Value |
|---|---|
| Landing | [Elenco imprese richiedenti](https://prefettura.interno.gov.it/it/prefetture/reggio-emilia/white-list-elenco-imprese-richiedenti) |
| Resource | `https://prefettura.interno.gov.it/sites/default/files/0/2026-11/elenco-completo.pdf` |
| Bytes | 1,407,182 |
| SHA-256 | `e2779f5876c3523e32be3b456a8e34391190aac5bfc296ac55d2ebafc1699eba` |
| Role on the landing | Richiedenti Iscr WL UTG RE (Naz+Ricostruzione) |

A live re-read of those public bytes on 1 January 2027 matched the robot digest. The first page title is `Elenco Ditte richiedenti iscrizione`. The grid has 40 pages, one table per page, eight columns and one header per page.

| Physical count | Value |
|---|---:|
| Header rows | 40 |
| Data rows | 871 |
| Blank names | 0 |
| Blank identifiers | 0 |
| Blank application dates | 2 |
| Unparsed application dates | 2 |
| Parsed application dates | 867 |

The candidate reader is [`reggio_emilia_applicants.py`](../../src/white_list_archive/parsers/reggio_emilia_applicants.py). It refuses any other digest and returns only these aggregates. `publication_approved` stays false. `regime_split` stays false.

## Sector files are not interchangeable with the comprehensive PDF

The same 1 January live check downloaded the ordinary and reconstruction applicant sector PDFs linked from the two official applicant pages. Those sector files are **not** in the 31 December robot-state capture set. The hashes used for the identifier comparison are live-download identities, not robot receipts.

Scouting cycles 1–7 later recorded the comprehensive applicant PDF and the ordinary applicant sector PDFs in [`verified_current_documents.csv`](../../data/source_registry/verified_current_documents.csv) with status `verified_bytes_not_approved`. The comprehensive digest matches the robot-state pin above. The reconstruction applicant binding in that ledger is the same comprehensive PDF, not the separate reconstruction sector files used in the identifier comparison. That later inventory does not approve the candidate reader, split the regimes, or publish applicant observations.

Identifier overlap used SHA-256 of the raw identifier cell only. No name, identifier or row is stored in this repository.

| Group | Sector data rows | Distinct identifiers | Also in comprehensive | Only in sector files |
|---|---:|---:|---:|---:|
| Ordinary applicant sectors C–I-quater | 653 | 446 | 392 | 54 |
| Reconstruction applicant sectors h-bis a–g | 714 | 503 | 502 | 1 |

The comprehensive file therefore cannot stand in for either regime. 54 ordinary-sector identifiers and 1 reconstruction-sector identifier are absent from it. The landing label “Naz+Ricostruzione” is a clue, not a completed four-series reconciliation.

## What this does not establish

- No applicant observation is added to the 85,088-presence register.
- The 1,000 published listed observations stay listed-only and documentary.
- Ordinary and reconstruction applicant series remain separate completeness scopes.
- Dates in filenames or landing pages are not edition dates.
- A later robot capture of the sector files is still required before those hashes can be treated as archive receipts.

## Owner decision

1. Whether the comprehensive applicant PDF may be reviewed as a candidate source at all.
2. How to reconcile the 54 + 1 sector-only identifiers before any applicant publication.
3. Whether ordinary and reconstruction applicants must be published as two series or may share a physical file after an explicit regime split.
4. Privacy/reuse for any future applicant cards.

Until those decisions, Reggio Emilia remains partial: listed observations are published, applicant observations are not.
