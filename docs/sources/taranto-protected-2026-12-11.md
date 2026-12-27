# Taranto · archived HTML review of 11 December 2026

The [protected readiness step](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48889756063/job/150353008014)
on [611f9d1](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/611f9d17becfbb7968f4f0365cd29cd50f964a0f)
verified the current originals and provenance. It also rebuilt the
[6 November selection](../../data/publication/archive_replay_requests/taranto-2026-11-06.json)
from both archived originals, matching the prior row counts, semantic and full
record digests. Both official pages explicitly show an update 35 days later.
This is a page date. It does not date an administrative event.

| Parser | Bytes | Original SHA-256 | Semantic SHA-256 | Full record SHA-256 |
|---|---:|---|---|---|
| `taranto_html_listed@1` | 152,926 | `96636cf44b68350d8683fd168d34de646d3cb591952ff38bdc678b42ba1d07b4` | `b1a9bf819a1135c40b297ee67e77da982e6da539c97933e35ae283ee549bafd2` | `cd8f554b4896437cc6333515a13030f90aaa90ae5798d94af87a67c94c62f5af` |
| `taranto_html_applicants@1` | 108,541 | `c947adc5ab277959c75629f4bfa7060991ce9f82516b57434855f68ccae6082b` | `7d0ef3262038c4c3982f4fa1dd8fa44864ff665728824913c9c5f00884d25bbc` | `e85c80c390d18df364acda95c2716636fc6c4ca00d4afec349dff33bb655ecda` |

| Population | 6 Nov | 11 Dec | Equal rows | Dec unmatched | Nov unmatched | Raw identifier only | 16-character identifier rows | New token occurrences |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Listed source | 383 | 401 | 344 | 57 | 39 | 6 | 59 | 4 |
| Applications | 226 | 220 | 203 | 17 | 23 | 2 | 25 | 3 |

The [independent field check](../../src/white_list_archive/acquisition/taranto_field_review.py)
reconciled all 621 physical rows with the complete public projection. The
listed page has 223 listed and 178 renewal or update observations. All 220
applications are pending. Every row has a name, office, identifier text and
sections. There were 10 and 9 distinct section numbers respectively, with
no duplicate sections within a row and no word-like residue.

Comparison preserves multiplicity within each series, excluding only capture
hash, page date, ordinal and locator. The 74 and 62 unmatched occurrences
include possible amendments. They cannot establish business entries or exits.
One listing and seven expiry dates remain malformed. Each anomalous cell
matches an earlier context. Keep the text and leave the normalised date empty.
Five plus one raw-only identifiers are short numeric strings. One application
has a new raw-only context. Never pad or infer an identifier.

The privacy screen counts 16-character alphanumeric shapes, without validating
a tax code or identifying a person. Three listed rows also have matches outside
the identifier field, all in earlier contexts. No email pattern was found.
Review the seven new token occurrences, the new raw-only context and the
permitted public fields privately. Only aggregate findings are recorded here.

The readiness step succeeded within a failed transformer job. Production
database access remains blocked. Require [committed capture and input checks](../operations/interpretation-reuse-boundary.md#committed-links-and-duplicate-transfers)
for both sources and a completed privacy review before requesting replay.
The [candidate](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48889756071)
reported `no_release_delta`. There is no approval, selector change or new edition.
