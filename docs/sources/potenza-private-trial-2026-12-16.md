# Potenza · source observed on 16 December 2026

The [Prefecture](https://prefettura.interno.gov.it/it/prefetture/potenza/white-list) refers users to the [combined list](https://www.utgpotenza.it/_whitelist.php). The [protected census on main 0911e78](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50032288787/job/154232888606) returned report_verified=true on the selected release and frozen robot revision `fbf313378d24738411f5a3fd6c0c9dfbe243384f`. It reconciled 1,063 physical rows, 1,063 extracted observations and 1,063 distinct source IDs; no malformed date cells, duplicate IDs, schema drift or unclassified rows were reported in the structural profile.

The same census verified two independent archive receipts (15 and 16 December) for the 450,312-byte original and emitted next_trial_signatures with parser potenza_combined@2, the semantic digest and the closed public-record digest. Its observation boundary is 16 December, not an official edition date. The ordinary [17 December sweep](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50037605293) still identifies the same original SHA. Keep the earlier frozen receipt and the later observation separately.

| Source status | Observations |
| --- | ---: |
| Listed | 271 |
| Renewal or update in progress | 411 |
| Application pending | 381 |
| Total | 1,063 |

The [13 December private trial](potenza-private-trial-2026-12-13.md) had 1,058 observations and remains immutable. The selected September series has 1,036 observations. Net differences of 5 and 27 are not counts of new firms or administrative events.

The [finite trial](../../data/publication/archive_trials/potenza-2026-12-16.json) pins both logical populations in the combined source, the verified observation boundary, parser revision and complete digests. The coordinator reproduced the configuration digest method against the selected baseline and previous trial before preparing this metadata. The protected worker must authenticate the archived capture graph again, reconstruct the complete comparison with the other 141 unchanged series, commit and independently read back the trial. No public selector, release intent, field scope, or approval changes. No SQL required. Review the company projection and reuse separately only after a matching private_trial_verified receipt. A successful structural profile or trial cannot authorise distribution.
