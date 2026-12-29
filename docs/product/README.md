# Product documentation

This section documents user-facing surfaces built on top of the archive without changing the underlying evidence/canonical model.

Public portal

- [Controls and data access](public-portal.md) describes the published views and their limits.
- [Keyboard and accessibility checks](portal-accessibility.md) covers focus order, table names, narrow screens and failure states.
- [Registry performance](registry-performance.md) compares search and ordering against the same records.
- [Public statistics](public-statistics.md) explains the compact download and the fallback to historical data.

Internal product checkpoint

- [`data-explorer-checkpoint.md`](data-explorer-checkpoint.md) — the internal Cosenza-first Data Explorer used to review parsing, source observations, snapshot differences and provenance before national parser scale-out.

Product surfaces must preserve the same semantic boundaries as the database. In particular, a UI must never make a parsed source observation look like a canonical company, administrative registration/removal or legal-effect determination unless the relevant canonical layer has actually been populated and evidenced.
