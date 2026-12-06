# Savona: compare printed dates on the exact archived pairs

Source-only continuation of #379 and the expansion ledger in #380 (7291059158 and 7295286341). The indexed official `whitelist-501.pdf` uses an “Aggiornato a” footer, but neither its date nor its content applies to the distinct 502 and 485 pairs. The two robot snapshots identify four exact originals; a capture date, URL suffix, later observation, or date in a row is not an edition.

The existing protected archive step reads the four originals by exact hash and byte length. It returns one bounded aggregate receipt, with title and footer evidence separated by role and exact pair. It reports a unanimous printed update date only when each page has the same labelled date, the first-page role and authority agree, and there is no invalid, conflicting or unresolved update label. No raw margins, cells, identifiers, private paths, or provider details leave the protected step. A missing or ambiguous date never inherits the date from the other role or the other pair.

This is not approval of any date or population binding, a completeness or status census, a publication decision, or a scheduler/workflow change. Stop on unresolved source semantics; do not drop applicant rows or select a pair based on printed evidence alone.
