# Brescia empty worksheet and current Novara workbook review — 28 November 2026

Protected run 46151438534, job 140998786505, verified both Brescia original hashes and sizes (295547 and 111605 bytes), but both strict workbook scans failed with `empty_sheet`. This does not establish that auxiliary sheets are empty or that other sheets are complete. Reuse the existing bounded XML coordinate diagnostic on this exact-byte rejection, reporting all XML parts, without altering the strict acceptance check, limits, or review status. No raw cell content or worksheet names are emitted.

The same job verified the Nuoro listed PDF (84 pages, 91 tables, 959 physical rows, 934 unresolved multicell rows, one authority header clue and no population/header date clue). No logical census, date, privacy or completeness is approved; applicant remains unresolved.

Separate current Novara workbooks were identified in robot-state fc1de2663233ae3f6e119768fa1454c4ce43aa6b:
- listed: 6749d8c1b9e5f9ec5bcd6c15a7bbc7b84d17cc6502ff135e4447a37c88eee5b2, 37006 bytes;
- applicant: f1f0976ae3c10226cd4973eb7786e48070c1d63c6eb8a6483b42106434f5689d, 32214 bytes.

Audit both in addition to the existing frozen workbook/PDF inputs; do not infer dates or equivalence between formats from filenames. These are discovery pins, not approved bindings. The existing protected worker is the only executor; no new storage, DB writes, scheduler or public approval. Synthetic tests exercise the empty-sheet geometry diagnostic and separate Novara scope. Production acceptance still requires protected readback, full physical/logical reconciliation, edition attribution and privacy review.

## Protected diagnostic outcome and bounded continuation — 29 November

Run 46185559778, shard 0 job 141104592786: exact byte readback succeeded for both current Brescia and Novara XLSX pairs. The strict workbook scan remains rejected. Brescia has one populated XML part and two zero-cell/zero-row parts in each workbook; Novara current has declared width 1024 despite maximum encoded column 7 in the first part. Across those four originals the XML diagnostic reported zero out-of-policy cell elements. This is geometry evidence, not proof of logical completeness or worksheet attribution.

A separate shape-only scan now checks every encoded coordinate, aggregate rectangular extent and exact worksheet-to-XML mapping before resetting dimension hints. Truly empty encoded parts are explicitly reported, not silently dropped. Actual out-of-bound coordinates (even format-only), mismatched parts or observed extents still fail. The strict scan and its acceptance counters remain unchanged; the new diagnostic is attached only to a rejected exact-byte source and cannot approve a record census, date, population or privacy. Synthetic tests cover the alternate path, empty parts, redaction and format-only overflow. Production evidence must be obtained through the existing protected worker, not by adopting diagnostic counts as source rows.
