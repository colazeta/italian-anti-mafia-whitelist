# Salerno: source-only check of the two linked web lists

Scope: #380 and #225, discovery for an uncovered authority. This is not a
parser binding, a protected archive capture, an edition, or an approval.
No source, host configuration, request budget, schedule, or selector changes.

The [Ministry landing](https://prefettura.interno.gov.it/it/prefetture/salerno/evidenza/white-list)
was archived by the existing discovery robot on 7 December 2026 at 15:58 UTC
(frozen state `b78d66562504a2907a221a39eaf475c12e708799`, landing SHA-256
`d0310b78ea782cffd1a28fc1f61b716c33dbcd4aa324e7a78a711f0258341487`, 132,848 bytes).
Its two external links are distinct. The decree, circular and unrelated PNRR
spreadsheet discovered in the same crawl are not list originals.

Bounded read-only HTTP 200 samples, 8 December 2026 at 06:32–06:34 UTC:

| Surface | Bytes | SHA-256 | Aggregate observed |
| --- | ---: | --- | --- |
| [Listed sector index](https://www.utgsa.it/whitelist/elencosettori.php) | 5,698 | `7bdbef50b5a5774b1aed85a54c186b45adc9de326bc94aab254e699e43c02e5a` | Ten distinct linked sectors; no record table on the index |
| [Listed sector 3](https://www.utgsa.it/whitelist/elencoditteiscritte.php?action=getfirms&settore=3) | 96,553 | `7e8dfb369da16d077e8faf5345d4e45d9c92236820b6e77dc6926dcfce3481ae` | One table, 489 physical rows, matches the count this page reports |
| [Applicant first page](https://www.utgsa.it/whitelist/elencorichiedenti.php) | 22,958 | `b0f5c1031244119843cf6d68f164f76d599a187b07da7f3e520783a6a9066983` | 40 physical rows; 2,115 rows advertised across 53 pages |
| [Applicant last page](https://www.utgsa.it/whitelist/elencorichiedenti.php?action=getfirms&page=53) | 17,949 | `9fc27f17e1a5a294e6fb0eba937e66e490c86ec14a97479502fe0a3cabc5d464` | 35 physical rows, same advertised total and page count |

Do not infer that the advertised total is a count of pending cases or
distinct organisations. The first and last pages contain a mix of blank
fields, update wording, and listed-through wording. One listed-through
field on the first page displays an epoch-like expiry. This is not an
edition date or verified expiry. The literal marker in the listed sector
table is counted separately and not translated into an administrative status.
Data values, raw pages and identifiers are not included here.

The source is a mutable web application, not a dated snapshot. The next
gate is a reviewed protected collection plan that preserves all observed
sectors and all applicant pages within one documented observation window,
checks page/sector scope, consistent totals and change between bookends, and
keeps physical occurrences separate from identities and statuses. The
existing robot's origin and request/depth/time budgets are unchanged. The
two sample page counts and the index alone do not satisfy that gate.
