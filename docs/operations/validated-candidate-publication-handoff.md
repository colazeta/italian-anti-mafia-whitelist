# Validated candidate → governed publication handoff

`Public registry candidate` previously ended by storing five derivatives and
asking an operator to construct the selector PR. Its existing main-only
`preserve` job now prepares that handoff. It keeps its existing `contents: write`
and `actions: read` permissions; it cannot open/merge PRs or deploy Pages. No new
credential, environment, scheduler or publisher is added.

## States and continuation

| State | Meaning | Existing orchestrator action |
| --- | --- | --- |
| `no_release_delta` | The registry is already selected and there is no active reviewed change to the directory | Keep the selected release. Do not create a duplicate release, branch or PR. Archive/check history continues independently. |
| `review_intent_required` | The candidate passed build gates but its changed scopes have no committed finite publication intent | Preserve the candidate. Finish source review and merge its intent; never manufacture approval from candidate output. |
| `selector_proposal_ready` | Reviewed intent, source scopes, full observation digests, unchanged unrelated reports and byte identities agree | Read the release's `proposal.json`, verify current main/intent, open or resume the indicated selector PR, require its checks, then merge serially. |
| Failure | Missing/corrupt public asset, stale main/intent, incomplete populations, unexpected scope, conflicting proposal or changed reviewed values | Retain the selected release; record the exact gate and resume after correction. A successful preserve is not publication. |
| Selected → live verified | The selector PR is merged | Follow the existing sole `Public retro portal`; verify build, deployment and all five live hashes/sizes. Record evidence in #225. |

The scheduled orchestration already has authorised PR/merge access and must
prioritise unfinished validated selector proposals before starting another
source-review task. GitHub's job token does **not** start PR checks through its
own branch push; the orchestrator opens the PR through the existing connected
GitHub access. This is an explicit continuation boundary, not a new unattended
approval mechanism or a promise that a quarantined document will publish.

## Pre-merge review

### Ripresa automatica fino alla verifica online

Il coordinatore già abilitato controlla prima le consegne aperte. Usa una
sola PR di selezione alla volta e ricontrolla l'esecuzione di produzione
anche se il ciclo precedente si è interrotto. Una verifica dell'interfaccia
o una nuova bozza privata non bastano per contare un'edizione.

1. Leggere le ricevute più recenti di `White List operational queues`.
   Per `refresh_pending` seguire il numero indicato fino alla successiva
   coda. Verificare che `archive_refresh_run` o `transform_run` corrisponda
   alla revisione e al tentativo. Riprendere le prove verificate anche se
   la persistenza analitica ha un esito separato. Non mescolare esecuzioni.
2. Esaminare per prima ogni proposta già prodotta su `main` dal job
   `preserve` di `Public registry candidate`. Riconciliare il suo
   `proposal.json` con il risultato del job, la selezione corrente, le
   decisioni di riuso e il ramo verificato. Per `selector_proposal_ready`
   con `branch_state=verified`, aprire o riprendere la PR dal ramo indicato.
   Il commit della PR deve essere quello della ricevuta. Nessun nuovo ramo
   per una versione già selezionata. Rispettare le bozze e le chiusure.
3. Su `release/select-validated-*`, `Public retro portal` ricostruisce la
   proposta con la versione di partenza della PR e confronta i byte dei
   soli due file ammessi. Recuperare dal log del confronto
   `selector_pr_verified`, `base`, `proposal_identity` e `release_tag`.
   Devono coincidere con il commit proposto, il commit di base, l'identità
   della proposta preservata e l'edizione candidata. Se cambia la base
   verificare gli input interessati e ripetere il confronto sulla nuova
   base prima di procedere. Una discordanza sospende quella consegna.
4. Verificare tutti i controlli previsti sul commit esatto, compresi CI e
   portale. Verificare che la PR sia integrabile e che i rilievi siano
   risolti. Solo allora effettuare il merge con `expected_head_sha`.
   Riprendere automaticamente i controlli ancora attivi. Per i prodotti
   aggregati e societari seguire le rispettive PR di ammissione senza
   modificare la selezione dell'archivio.
5. Seguendo il commit di merge, verificare CI, il rilascio di
   `Public retro portal` e `deployment_readback` con `blocked=[]`.
   Richiedere i cinque file di archivio, entrambe le esportazioni nazionali
   e le ricevute del prodotto modificato. Se il rilascio è superato seguire
   il successore e verificare che includa ancora la modifica. Chiudere solo
   le richieste effettivamente soddisfatte. In assenza di variazioni
   registrare zero nuove edizioni.

Il controllo della PR ha accesso in lettura. Non attribuisce approvazioni
e non distribuisce file. Il coordinatore usa la connessione GitHub già
autorizzata per aprire e integrare le PR.

### Candidate verification

The existing candidate build also runs the identical five-file/full-record
intent gate with `--review-only` before browser and link acceptance. It reads the
exact checked-out PR tree and its SHA-pinned selected baseline; it performs no
Git operation, release creation, branch write, approval or deployment. It writes
only an aggregate temporary receipt outside the public build. A stale intent,
unexpected outside-scope observation/report, corrupt asset or missing source
review therefore fails before merge. The two execution modes are mutually
exclusive. After merge the protected preserver still independently revalidates
current main, all durable assets and branch consistency; PR success cannot
substitute for those production checks or live verification.

## Finite reviewed intent

A source-review PR may add/update
`data/publication/incremental_release_intent.json`, with a corresponding catalog
entry. Its closed fields are:

- `schema_version`: 1;
- `baseline_manifest_sha256`: canonical configuration SHA-256 of the exact
  selected `public_snapshot.json`;
- `source_config_sha256`: canonical configuration SHA-256 of the reviewed
  `multi_prefecture_pilot.json`;
- `review_document`: an existing `docs/sources/*.md` review;
- `changes`: exactly the changed SourceSeries keys, each pinning `count`,
  `statuses`, `reference_date`, `sha256`, `parser`, `records_sha256`.

`records_sha256` is `publication_handoff.records_digest` over every approved
public value, sorted by physical record locator. It includes original identity
and parser lineage; it is not a company identity or administrative event. The
values come from independently reviewed source QA, never automatic adoption of a
new candidate's unexpected output. An expansion intent also lists the sorted `expansion_authorities` that are
absent from the selected release. It pins every added source in `changes`.
The handoff rejects any existing source modification or removal and applies
the same exact-value, provenance and complete-population checks to new sources.

Both populations must exist for each changed register; an unchanged sibling may
satisfy its population. A combined source represents both without duplication.
Source dates cannot move backwards. All observations/status totals and full
digests must match the intent. Every unrelated observation and source report,
including its original verification time, must remain exact.

## Staging the first release for an authority

The [protected staging script](../../scripts/stage_reviewed_national_candidate.py) previously substituted existing keys only. A reviewed addition disappeared before the configuration digest check. The [synthetic regression](../../tests/test_stage_expansion.py) exercises the producer, the national validation gate, the two-file selector proposal and the five-file bundle reader with isolated private inputs.

1. Complete date, physical census, source binding and field-level privacy review. Complete the [private archive trial](archive-delivery.md) and independently verify the committed capture, input and catalogue receipts for each source. A discovery link alone does not authorise a replay.
2. Submit the finite request under `data/publication/archive_replay_requests/` and link its evidence. Put the exact sorted list of new monitored authorities in `publication.expansion_authorities`. Use the same keys in `config.sources`, `parser_versions` and `changes`. Retain the national envelope and require both populations for each register, combined or separate. Keep existing-authority refreshes separate.
3. Compute the candidate configuration hash over the national sources in their existing order followed by the reviewed additions in request order. Keep the actual national configuration and selector unchanged in this first PR. If the selector advances, re-review against the new baseline. A completed exact selection needs no further replay.
4. On trusted main the protected worker reconstructs the frozen manifest, replays the reviewed inputs and validates every old and new scope. Inspect the verified bundle and the proposed files in the existing `rebased-review-proposals-*` artifact. Check the intent hash, unchanged preserved keys and full reviewed configuration. An artifact confers no approval.
5. Apply those exact inputs only through the ordinary configuration PR and tested selector process. Once selected, rechecking the identical registry must return `no_release_delta`, zero approvals and no proposal. Enrol preservation only after the five live assets match. Record completion as described below. Keep the original request in place.

## Review the proposal and close the request

A successful private replay can return a proposal even if the selected baseline has not changed. Its directory is the canonical SHA-256 of the proposed intent. The sole coordinator checks that candidate against current main, reconciles conflicts and opens a configuration PR using these files together.

| Proposed files | Destination and checks |
|---|---|
| `incremental_release_intent.json`, `multi_prefecture_pilot.json`, `preserved_public_sources.json` | `data/publication/`. Check exact reviewed changes, composed national config and every unchanged key. An unrelated selector transition permits a refresh rebase only after the protected comparison against both baselines. Re-review a stale expansion. |
| `prefecture_robots.json` | `data/source_registry/`. Regenerate and compare. The bindings identify reviewed originals. A prospective addition must not enable an export before selection. |
| `unreviewed_official_pages.csv` when present | `data/source_registry/`. Confirm the only removed hints belong to the newly reviewed authorities. Source history and captures remain intact. |
| `catalog.csv` | `data/`. Confirm the changed units and counts. Check for intervening edits before application. |

After the selector PR, check the successful production deployment job and its five-file receipt. Save the aggregate receipt as JSON and obtain the exact registry bytes from that verified release in a temporary directory. Generate a proposed completion record using the following command.

```sh
python -m white_list_archive.acquisition.replay_queue "$REQUEST" \
  --manifest data/publication/public_snapshot.json \
  --registry "$VERIFIED_REGISTRY" --live "$LIVE_RECEIPT" --job "$DEPLOY_JOB_ID"
```

Check the job ID and its aggregate output independently on GitHub. The command checks the supplied receipt against the manifest and the complete reviewed groups against the selected registry. It does not authenticate a job ID. Merge only the matching entry into [fulfilled_replays.json](../../data/publication/fulfilled_replays.json) in the reviewed preservation PR. Update its record count in `data/catalog.csv` and check for other pending work. Never commit the working registry. No editor or worker may close a request on the basis of a build, selector commit or failed deployment alone.

The [November delivery](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/44162122477/job/134319694108) supplies the first receipt. A directory-only release does not retire any new registry work. Repeated recovery skips the exact completed requests before opening SQL or fetching a national baseline. A mismatch fails closed. Keep all evidence, including each original request, in place. A later edition has its own request and review.

## Integrity, identity and retry

The preserver chooses the latest unexpired, unambiguous public build artifact
from **the same run**, so a preserve-only retry can use a successful earlier
build attempt. It verifies every candidate asset and restores/re-verifies the
selected baseline. Before a branch write it verifies all five **durable release
assets**, not merely the local pack or manifest.

The two-file proposal consists only of `public_snapshot.json` and monitoring
regenerated from the exact candidate registry bytes. Live deployment remains
unknown in that ledger. A stable proposal identity derives from baseline,
reviewed configuration and intent rather than run ID, attempt or generation time.
The existing proposal is re-read and revalidated, including its durable assets,
instead of force-pushed or replaced by a second proposal. Existing conflicting
or stale branches fail closed. The writer uses a separate Git index, appends a
branch commit and never writes `main` or changes the checked-out worktree.

Candidate code must remain an ancestor of current main and all approval inputs
(parser/publication code, source registry, configuration, public UI/contracts and
publication workflows) must remain identical. Unrelated documentation commits
may advance main; a newer selected release cannot be overwritten by an older
candidate. Ordinary required PR checks and source/privacy rules still apply.

`proposal.json` contains only source keys, aggregate identities, Git revisions,
state and the branch/commit to resume. Original bytes, private rows and provider
coordinates never enter this handoff. After a reviewed source-pair release has been selected and all five live assets
have passed SHA/size acceptance, the corresponding scopes can be added to the
explicit preserved-public-source set. In the fully preserved case, the builder
restores the exact selected five-file derivative, checks every scoped source
descriptor, report, parser and complete record identity, and reuses it without
refetching mutable official pages. It fails closed on a changed source descriptor
or any corrupt/missing selected asset; this is **not** approval of newer page
bytes or an alternative publisher. The next source-review PR removes only the
new pair from preservation and uses an intent bound to the newly selected base.

The previous selected immutable release
remains available for rollback throughout failure and recovery.


## Post-selection qualification of mutable Como pages

After the exact Como pair was approved, selected and five-file-live verified,
later updates to the mutable official HTML URLs correctly fail raw SHA checks.
The selected release must not be invalidated or silently repinned to those
new bytes. On main only, following the completed immutable registry replay,
the source-specific qualifier recognises **both** exact Como scopes explicitly
preserved and a historical (not current) Como intent, returning a non-approval
reuse state without refetching the live URLs. Partial preservation and current
release intents touching Como still fail closed or run the original source
review. Candidate Como PRs always run the original strict qualifier; a new
edition needs reviewed byte pins, census, date, status, sector, privacy and
new intent against the then-current selected baseline.


## Bounded mixed-source replay (implementation gate, not source approval)

The public registry builder can compose *explicitly selected* unchanged public
scopes from the five-file SHA-verified selected release with *only* the changed
source scopes from a frozen archive manifest. The frozen manifest is supplied
separately and must bind exactly the non-preserved source keys, their complete
reviewed source descriptors, immutable capture/catalogue receipts and byte
hashes. The existing replay validator also requires the exact code revision,
public projector revision and per-source parser revisions. Any incomplete,
corrupt or mismatched archived input terminates the build; there is no fallback
to a live Prefecture URL. The existing candidate workflow now passes
`--require-archived-changes`: if only some public scopes are preserved and no
frozen release manifest is supplied, the builder fails **before any source
request**. This is an explicit fail-closed diagnostic, not evidence of a
completed private replay or a passed publication candidate. Legacy stand-alone
builder calls remain available for existing migration tests and are not
mistaken for this protected release gate.

The [6 November Taranto pair](../../data/publication/archive_replay_requests/taranto-2026-11-06.json)
is already present in the selected public release. The [11 December staging
check](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/48884075393/job/150333064528)
confirmed exact reuse. The later Taranto observations still require a separate
source review, private provenance and a new intent. Unprivileged PR checks
receive only approved public derivatives. A failed protected replay leaves the
selected release unchanged. No administrative or canonical status follows from
a successful replay.
