# Automation ownership and recovery • #808

Use #765 for progress and #795 for history delivery. Codex owns reconciliation and PR follow-up while the former Work cycle is paused. Follow AGENTS.md first for pending history. Check the exact attempt and upstream job before treating a skipped step as a no-op. Never merge a queued branch on name alone.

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

## Preparazione dopo un aggiornamento delle fonti (#225, #808)

Quando cambiano i collegamenti in `reviewed_capture_bindings.json` insieme
al catalogo e alle due copie di `source_population_evidence`, attendere
`Prefecture robots`. Il suo completamento positivo avvia la preparazione
delle edizioni e la trasformazione. Il cambio dei collegamenti impedisce
il riuso del censimento precedente. Qualsiasi modifica concomitante a un
lettore, al selettore o a un altro ingresso della preparazione mantiene
anche il ricalcolo su push.

Il catalogo serve alle proposte di distribuzione. La prova privata del
censimento termina prima di produrle. La CI verifica il catalogo e i due
riepiloghi. La coda legge il riepilogo JSON corrente. I controlli storici
e fiscali autonomi mantengono i propri workflow. Verificare insieme gli
elenchi puntuali di [preparazione](../../.github/workflows/reviewed-successors.yml)
e [riuso](../../scripts/operational_queues.py) con
`pytest -q tests/test_refresh_recovery.py tests/test_queue_turnaround.py`.
Se un modulo diventa condiviso, toglierlo da entrambi gli elenchi.

Il controllo segue gli import anche dentro le funzioni. Per ogni modulo
Python presente fra le esclusioni puntuali verifica che lo stesso audit
nazionale copra sia la PR sia il push su main. Questo vale anche per le
riletture private delle ricevute, dei moduli Word, dei documenti immagine,
delle coordinate e dei campi fiscali. I relativi marcatori continuano a
limitare i confronti protetti. Un modulo diverso, anche con un nome simile,
mantiene la preparazione. Anche `semantic/fiscal_audit.py` resta un ingresso
perché è importato dalla catena del censimento. Le prove su main di
[#995](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52417008283)
e [#999](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52416560852)
mostrano i due audit dedicati a parità di stato del robot.

Esempio di recupero per #993, revisione `493953d`. La raccolta ha aggiornato
`robot-state` tra il congelamento e il nuovo checkout. Il controllo della
revisione ha fermato la [preparazione su push](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393321583)
e la [coda](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52394212936)
ha rifiutato il risultato incompleto. Prima di rilanciare, verificare la
[preparazione successiva alla raccolta](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393971955)
e il [riscontro della coda](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52395802211).
In questo caso le sette coppie richiedevano ancora revisione del tracciato.
Nessun credito di pubblicazione. Conservare il controllo della revisione
anche in caso di modifiche miste o di raccolte concomitanti.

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

## Acquisizioni del pilota storico di Cosenza

Il [pilota](../../.github/workflows/cosenza-content-capture.yml) acquisisce
le medesime edizioni del 28 giugno e del 3 agosto 2026 anche quando cambia
soltanto un lettore diagnostico nazionale. Tra il 28 dicembre alle
23:43:59 UTC e [#1054](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52477773593)
ci sono stati 15 push a main con esito positivo di questo workflow.

Il confronto fra primo genitore e commit di ciascun push individua
dieci esecuzioni su quindici avviate esclusivamente per le riletture
indipendenti. Il tempo fra `run_started_at` e `updated_at` ammonta a
1.140 secondi su dieci esecuzioni, mediana 121,5 secondi, 95° percentile
132 secondi a rango superiore. È un confronto retrospettivo. Il tempo
comprende le attese e non misura minuti fatturati o risparmi effettivi.

Il filtro del solo push esclude i percorsi esatti dei quattro moduli
`archived_positions`, `brescia_replay`, `identity_panel` e `legacy_positions`
sotto `src/white_list_archive/semantic`. Gli altri cinque push della
prova mantengono almeno un ingresso del pilota. Rimangono attivi gli
audit dedicati, la CI, i controlli previsti sulle PR e il comando manuale.
La modifica stessa al workflow richiede il pilota sia sulla PR sia su main.

Ripetere il confronto sui push del periodo con la cronologia Actions
di `cosenza-content-capture.yml`, evento `push`, ramo `main`, primo
tentativo. Per ogni SHA usare `git diff --name-only SHA^ SHA`. Applicare
le regole `paths` nell'ordine del workflow originale di `3f548fc`
e di quello corrente. Conservare il trigger se anche un solo percorso
rimane incluso. Controllare i limiti di GitHub sul numero di file
modificati e le eventuali modifiche del workflow nel periodo.

La [prova sugli ingressi](../../tests/test_refresh_recovery.py) segue
gli import locali dei comandi installati, i programmi Python incorporati,
i moduli dei profili semantici e i due caricamenti dinamici conosciuti.
Un nuovo caricamento dinamico va esaminato prima del merge. Se un lettore
diventa necessario al pilota rimuovere l'esclusione corrispondente e
aggiornare il controllo. Per il ripristino completo ripristinare insieme
il filtro originario e i controlli coerenti con una PR verificata.
