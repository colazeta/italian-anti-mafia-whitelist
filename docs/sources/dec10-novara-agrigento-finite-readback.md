# 10 December finite archive-only continuation: Novara and Agrigento

## Scope and pins

The exact selected public release is `public-data-44159882124-1` (74/106 authorities).
Frozen discovery revision `robot-state@24c0389cc34b62fa62cc9a5e56fcbf68696a60fe`,
state blob `d4d8bbbb2c9a960a6670cb7240231df8123ccc05`.
Original-byte identities below were reconciled against capture metadata, not approved
as new editions. The selected Agrigento baseline remains 4 September for both
populations. The 4 December filename pair offers 91 potential days per population;
no realised reduction until a verified public release.

| Scope | SHA-256 | Bytes |
|---|---|---:|
| Agrigento landing | 2cd1379427733e5a9881e72d4b9564849f45e49935d5a34ef343831334be1a6f | 110650 |
| Agrigento listed PDF | d145d4cec01f4841d0375b7365d5d1c15475a74408b704ca0b37fa1cc9567df1 | 1315098 |
| Agrigento applicant PDF | 337963436892b531e6526e039fba15dfacfcb9d17351c5ebcddb75fff0470d21 | 422405 |
| Novara replacement landing (9 December observation) | 4f14277738fb6aeb0ea474a592957e7a8d6d597b754ab8a35112d6b6385eb924 | 105669 |

The [official Agrigento page](https://prefettura.interno.gov.it/it/prefetture/agrigento/evidenza/white-list)
indexed in independent research still describes 13 November with 332.39 and
856.3 KiB attachment labels; those dimensions match the older applicant/listed
metadata, not the December originals. Direct page read was unavailable. Neither
the page update time nor a filename certifies the edition. For Novara the four
attachment byte pins and original 8 December landing remain those of
[#491](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/491); the
replacement landing must be inspected separately, with the same four attachment
readbacks reused within this one diagnostic only.

## Existing execution path

The independent #490 PR holds the shared workflow file. Do not edit that file
or take over its branch. The existing main-only `new_authority_archive_probe`
already runs inside the existing protected transformer (shard 0), and its code
path already triggers the existing push acceptance. A finite continuation in that
module selects only the trusted main push whose first commit-message line is
exactly:

```text
Verify Dec10 exact Novara and Agrigento archive candidates
```

Use that exact commit title at serial integration after exact-head CI and
independent code review; check current main and active workers first. The event
repository/ref, push after/head SHA, runner SHA and checked-out HEAD must agree.
A later frozen main revision, different push, scheduled run or untrusted event
cannot execute the finite batch. No new workflow, schedule, permissions, external
provider request or writer. No repeated reads during ordinary subsequent runs.
If the frozen push no longer matches, the batch has not run: do not claim
acceptance from a successful unrelated worker. A retry is only appropriate on the
existing run after confirming that the finite lane did not execute.

The aggregate-only outputs are the #491 exact context diagnostic, the separately
pinned replacement Novara landing diagnostic (no second read of the four
attachments), and the Agrigento landing + independent bounded PDF table census.
Agrigento reads each of its three objects once, uses the existing finite
physical census with the Agrigento authority cue, and never turns physical
rows into approved observations. Errors and missing links are retained; the
independent second lane still runs. No source text, rows, locators or storage
credentials leave the protected review. All source/edition/date/privacy/publication
approval flags stay false. A completed diagnostic is not an approved record
census, parser binding, candidate release or public deploy.

Tests cover exact push selection and stale checkout rejection, tampered byte
failure, independent lane continuation, redaction and single-read semantics.
Protected acceptance still requires actual exact-run receipts and independent
review of date, population, contents, parser, status, sectors and privacy.
