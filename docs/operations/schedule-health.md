# Automation ownership and recovery • #808

Use #765 for progress and #795 for history delivery. The external three-hour cycle owns reconciliation and PR follow-up. Follow AGENTS.md first for pending history. Check the exact attempt and upstream job before treating a skipped step as a no-op. Never merge a queued branch on name alone.

Actions owns robot policy refresh and the weekly transform. Inspect schedule, dispatch and workflow_run separately. Do not dispatch another transform for an active input. Read operational-queues.md for the matching artifacts. Distinguish private database availability, extraction and public release. Preserve independent evidence while a failed stage remains visible. Check the live revision and ledger independently.

## Coordination between schedulers

Read the current main revision, the last checkpoint and all relevant open PRs before writing. Run `python3 scripts/schedule_health.py` from the repository root with authenticated gh, or supply the Actions runs JSON with `--stdin`. The report recognises the block-style triggers used here. It samples up to five runs per file from the last 100 scheduled events. Missing means unobserved, never healthy. Check individual runs for infrequent schedules. A declared concurrency group is not a cross-system lock.

1. Resume a pending review or failed delivery before starting equivalent work. Prioritise regressions and missing releases. Continue independent work when blocked.
2. Identify work by source, scope, revision or fingerprint, and destination. Compare open PR files, active runs and the last integrated revision. Reuse an equivalent PR. Recheck immediately before publishing. Do not mix independent changes in one PR or overwrite another worker's branch.
3. For transient failures use at most one retry per unchanged input in a cycle after checking the upstream service. For refusal, ambiguous evidence or repeat failure, keep the last verified version and record the reason. Never clear a failed check to make a run green.
4. Record material changes on the existing tracker. Include UTC time, scope, last verified revision, run/PR link, next action and blocker. Distinguish no change, queued, failed, merged and verified live. Never paste source rows, secrets or private logs. Suppress duplicate notifications. Keep the existing head-specific merge and publication checks.

## Scheduled Actions at initial review

Cron expressions use UTC. Check current workflow files for changes.

- [prefecture-robots.yml](../../.github/workflows/prefecture-robots.yml) `17 4 * * 0`, `17 4 * * 1-6`, `17 16 * * *`
- [transform-reviewed-captures.yml](../../.github/workflows/transform-reviewed-captures.yml) `43 18 * * 0`

### Controllo delle riduzioni improvvise

Il riepilogo di ogni raccolta segnala le risorse ufficiali associate alla stessa serie e allo stesso URL che scendono al 20% o meno di due acquisizioni consecutive identiche di almeno 10.000 byte. Controlla ricevute, dimensioni e ordine cronologico. Una riduzione può dipendere da una pagina incompleta anche con HTTP 200. La verifica riguarda i byte e non stima il numero di imprese. Il controllo esamina le ultime dieci acquisizioni riuscite. Le versioni storiche e i controlli del lettore restano obbligatori.

Quando cambia il solo criterio di misura in `scripts/source_contractions.py`, senza modifiche al catalogo o ai lettori, il processo esistente ricontrolla le autorità al primo calo. In assenza di tali casi rimane il piano ordinario. La persistenza dello stesso segnale su due letture esclude ulteriori tentativi mirati. Nessun nuovo calendario o credito di pubblicazione.

## Finestre di osservazione del coordinatore

A ogni ciclo Codex eseguire `python3 scripts/schedule_health.py --windows`
con gh autenticato nella radice del repository. Il comando è di sola lettura.
Per ogni calendario UTC supportato mostra le ultime tre finestre dall'orario
atteso fino al successivo, escluso. L'ultima è aperta. I secondi misurano il
tempo fino alla prima creazione osservata nella finestra. Un evento ritardato
può cadere nella finestra successiva. Non si può attribuirlo con certezza a un
singolo cron. I push mirati e i rilanci manuali non contano come schedule.

Una lista di ID vuota indica assenza nel campione. Una finestra aperta senza
eventi richiede monitoraggio, specialmente se l'ultimo esito appare verde.
Per finestre chiuse vuote controllare la cronologia per singolo workflow,
le modifiche al calendario, gli eventi in coda, lo stato dei robot e la
copertura reale prima di valutare un recupero. Mai rilanciare in base al solo
conteggio. Con più ID verificare tentativi e sovrapposizioni. La misura
usa il calendario del checkout anche per il passato. Cron non supportati
restituiscono null. Con --stdin usare una risposta Actions recente.
