# Reviewed capture-pair approval review · 1 January 2027

Owner instruction of 1 January 2027, 09:09 Europe/Rome: approve the reviewed list pairs if they have no critical issues. This review covers the 10 scopes still recorded as `REVIEWED_CAPTURE_PAIR_NOT_APPROVED`: La Spezia, Latina, Oristano, Reggio Calabria, Rovigo, Savona, Teramo, Treviso, Venezia and Vicenza.

The documented approval state is `APPROVED_ROBOT_PAIR`. That state requires `population_mapping_reviewed = true` and, for each role, a robot source with URL, parser and approved SHA-256. A reviewed capture binding alone is not approval. This review does not publish, change privacy or minimization, certify any authority, release a quarantine, or alter another authority.

Approval was withheld unless every check below was clear:

- the reviewed SHA-256 still matches the bound capture and is still the current edition in scouting cycles 1–8 (`verified_current_documents.csv`);
- parser output exists and the focused tests pass;
- listed and applicant row counts are plausible and consistent;
- no unresolved date anomaly, population-role ambiguity, duplicate or identifier conflict, quarantine, robots issue, or open review on that authority;
- no privacy concern beyond the already adopted minimization rules.

No pair met the zero-issue rule. `prefecture_robots.json`, `reviewed_capture_bindings.json` and the evidence ledger are unchanged. The 10 scopes remain `REVIEWED_CAPTURE_PAIR_NOT_APPROVED`.

Base revision: `main` `13fd186691f03127250f4a9c54714420ee6bb4f9`.

Focused tests run on that revision:

```bash
pytest -q tests/test_oristano_intake.py tests/test_oristano_ods_preflight.py tests/test_oristano_section_crosscheck.py tests/test_savona_intake.py tests/test_savona_successor_probe.py tests/test_savona_documentary_candidate.py tests/test_latina_observation.py tests/test_check_latina_observation.py tests/test_treviso_archive_preflight.py tests/test_treviso_edition_evidence.py tests/test_source_population_coverage.py
```

Those tests passed. Passing tests do not clear the residual issues recorded below. None of the 10 robot profiles currently has an approved source pin. Their allowed host is `prefettura.interno.gov.it`. None of these authorities is in the Catania, Lodi or Milano quarantine (#267). `quality_anomalies_2027-01-01.csv` has no row for these 10 authorities. Open draft PR [#219](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/219) still concerns an older Reggio Calabria pair and is an additional reason not to approve that authority.

## Per-pair result

| Authority | Reviewed listed SHA-256 | Reviewed applicant SHA-256 | Current scouting match | Decision | Precise reason |
|---|---|---|---|---|---|
| La Spezia | `6ab4bdba19b186db5371a7827f4b12b4ace4d30f1437c2dbacccec3d00d8620a` | `513d1d126cb538e693239d9f38fb85cf016f4acc767b041cb110e908b31e179e` | No. Current listed `5b34437e6a426d642b1c275bbf2fc93af36242df366a00d8cf9859caf92e2c01`; applicant `0c35bc77355d3974a51efe2583f9e9416434edda1d0978665b8d97f96f279c60` | Not approved | Both bound captures are stale. Scouting recorded `same_url_new_bytes`. The 26 December documentary subset also left 246 listed rows excluded and 38 repeated occurrences. |
| Latina | `d9adc0f12df6ae0426b59768548bba1d7a7c9be976472393dfe9d94eee957d64` | `46d88a802bac3664f30bcff6f714f02420cdd987523db03517a480561ca9f764` | Yes, both roles | Not approved | Hashes are current, but the 25 December review confirmed only 202 applicant observations. The two readings agreed on 233 of 243 physical rows, doubtful rows were excluded, and that review excluded the listed list. No edition date is authenticated. |
| Oristano | `ba2ff1df3201e92d3785a6d85815af4bacfe20fead56bd80ffb0c368a3e46880` | `ae36c6de4d7aff793955996d1ccec36444c285373be787d42ea11edada9d0e36` | Yes, both roles | Not approved | Hashes are current and dated 9 December 2026, but 70 listed occurrences lack a reliable header. Of those, 1 conflicted, 10 had incomplete evidence and 6 lacked an exact match. The listed reading does not reconcile the whole list. |
| Reggio Calabria | `d6aa0d7d80edca1f0bdb0b1783d39c0f7a8aae3003079e310fcef2800568beab` | `4268aaaeb290cdd78e807b17ce4f32c62ae9c0e435c880fb64ddaf2cb830b791` | No. Current listed `62b3d470391b9506ffd7a79b7b8294b3e5a8d583ec690183534c9bdb04eecb66`; applicant `3316800a7e9fa53a4a49622a41fdbae4360b0786142a6655b2a60800a6c27684` | Not approved | Both bound captures are the 16 December edition. Scouting cycles 1–8 record the 28 December edition as current. Draft PR #219 remains open on an older pair. |
| Rovigo | `35fe57e8f4da03f8d8cbcd9b1179054e53e791bed525f15c07acc7863eae289e` | `0988720bb88b16929362a4ed10e317cf386b079e6d5206430dd374d97331d2aa` | No. Current listed `3205d581a7621a8e5d565e7536dbc036be73127da8d02587ca970db868159ba9`; applicant `512ed4ab08806d4abc669305d5614c2e6c08a71d0f04d410a11b494bd0c51ef9` | Not approved | Both bound captures are stale (`new_edition_detected`). The earlier pair also left 5 applicant rows unclassified under the identifier rule. |
| Savona | `9c836659bdb172982f6f53225de69fd9c356890d1a31687241753af7ed095bfc` | `8aa6a54cf13ace64ae60a4a1376b966a8e8acd7500c8a04942fba824bfe21008` | Yes, both roles | Not approved | Hashes are current and the footer date is 23 December 2026, but one listed identifier/cell disagreement remains, the Prefettura name was not positively read in the margins, 20 listed positions were held for identity, and all 29 applicant outcomes remain unbound. |
| Teramo | `de0cc88bb21704dca4ba0fde3f0012483271377a3c23a02920f683f1cf4799b5` | `d497292647e2e7d70efe94362243daa1c5bf9624643773917f96f515879ae39e` | No. Current listed `f325fff6ce381e2c825c2ba8461157a3d913ef042d46cec7f5792226f8093faa`; applicant `f0295034194683720f5be80890435e1da5ddbab73066fa50ba6091e14a4fceee` | Not approved | Both bound captures are stale. The current files are `elenco-dei-fornitori_3.pdf` and `elenco-delle-imprese-richiedenti-l-iscriz-nelle-white-list_3.pdf`. |
| Treviso | `1668264de7b1b63284171388e95ecb49c6b7a616a900bf4ece9869afc4a4c78b` | `0c6a6caa39ea0d4f954d3855ea5ae4aff87be4e51f27aa87a07b490c530ab20d` | Yes, both roles | Not approved | Hashes are current, but the listed replay left 1 invalid date range, 1 invalid identifier shape and 3 unbound rows. Edition dates are not authenticated. The filename clues are 23 December for listed and 19 November for applicants. |
| Venezia | `c27afbd0209b87e69158c39c8119fecb5222e20083d86e29b14c2184ada9e87d` | `900b3aad8cca3ad4b3efa919f3d5a72b2bd9ac5bb8997763b1c07af4c25c6194` | Listed yes. Applicant no: current `5d499def111477287c040b733b99f3e937f82333eb4391a4b034641e40f35a69` | Not approved | The applicant binding is stale (`requestlist_3.pdf`). A pair cannot be approved while one role has a newer current edition. Venezia also still has 1,088 minimized presences under the existing publication rules; this review does not change that minimization. |
| Vicenza | `f30cb448c69fcb78c083230584136c28cb135fe74404703da3925d88b6bdf0f5` | `20fa6c78c683dc39d89005c944e99e60cb7b579500cbb485cd7538c714c68327` | No. Current listed `ead43ef339decb4cf98f6b4fe6829c89f98875f1d35f6e900f0455930b453a1f`; applicant `c17dda0c596eb99a07012cb0864c23de44821fe00da1be724f7d2176541cfc35` | Not approved | Both bound captures are stale. The 28 December observation already held listed repetitions and unresolved or discordant rows, and the bound hashes are no longer the current files. |

## What remains unchanged

- Approved robot pairs remain 75 scopes / 73 authorities.
- These 10 scopes remain `REVIEWED_CAPTURE_PAIR_NOT_APPROVED`.
- No robot pin, reviewed binding, publication selector, privacy rule, quarantine or certification was changed.
- A later approval still requires a fresh review of the then-current pair, including parser, dates, residuals and reuse.
