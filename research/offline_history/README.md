# Offline edition history

This optional analysis reads only a local copy of the selected public `history.json` and its release manifest. It works without a database service, network connection or application credentials. Publication, approval and the private evidence archive are independent of this analysis.

## Run locally

Use Python 3.12 or later and the DuckDB Python package in a separate environment. The example uses a previously downloaded DuckDB 1.5.6 wheel. The commands run from the repository root. Replace the two input paths with your local copies. The default manifest is the current selection in `data/publication/public_snapshot.json`. To inspect an older release, supply the matching trusted selector from Git with `--manifest`.

```sh
python -m venv /tmp/wl-analysis
/tmp/wl-analysis/bin/python -m pip install --no-index --find-links /path/to/wheels duckdb==1.5.6
export PYTHONPATH=src
/tmp/wl-analysis/bin/python research/offline_history/edition_history.py \
    --history /path/to/release/history.json \
    --output-dir /tmp/wl-analysis/history --authority taranto
/tmp/wl-analysis/bin/python -m unittest discover -s research/offline_history -v
```

The program verifies the selected history length, SHA-256 and closed aggregate schema before writing anything. This check covers the local history file alone. Only the publisher can confirm all five deployed files. The program writes one Zstandard-compressed Parquet file per distinct history digest and emits CSV to standard output. It reopens every file, including an existing export, and compares its complete typed contents to the approved projection. A mismatch stops the analysis. Keep the output directory outside Git.

## Read the data

Each Parquet row represents a distinct edition in the public ledger. Scope, date, parser, edition key, whole-edition fingerprint, status totals and the number of recorded checks are retained. The export excludes individual records, identifiers of businesses and people, URLs, source text and evidence paths.

[The DuckDB query](versions.sql) groups document variants with identical scope, known date, parser and whole-edition fingerprint. It keeps different contents on the same day separate even if their totals match. Missing dates and fingerprints leave versions separate. It counts verification events independently of documentary presences. A status column records a count within an edition. A missing approved status within a fully reconciled edition contributes zero.

For example, the selector `public-data-49083785919-1` contains 280 aggregate editions and 4,410 checks from 142 series. Its Taranto sample yields the following totals after grouping.

| Reference date | Source | Presences | Document variants | Recorded checks |
|---|---|---:|---:|---:|
| 7 September 2026 | Applicants | 212 | 16 | 27 |
| 7 September 2026 | Listed and renewals | 388 | 16 | 27 |
| 6 November 2026 | Applicants | 226 | 1 | 1 |
| 6 November 2026 | Listed and renewals | 383 | 1 | 1 |

The November listed source contains 183 listed observations and 200 renewals or updates in progress. Sum only across compatible populations for a single edition. A total across dates or variants would count repeated appearances. The figures do not establish unique businesses, admissions, removals or administrative decisions.
