# Inventario e riscontro delle esecuzioni GitHub Actions

Per il ciclo corrente resta valido il [controllo delle ultime tre finestre](schedule-health.md).
Per ricostruire periodi più lunghi o confrontare due rilevazioni usare questo
riscontro locale. Non richiede accesso SQL, originali, log, permessi di
scrittura, nuovi calendari o nuove dipendenze Python. Non avvia workflow.

## Riproduzione senza rete

Nella radice di un checkout fidato, con Python 3.13, dare il percorso dei
metadati conservati e una cartella nuova esterna al repository. Omettere
`--jobs` se mancano le prove dei tentativi. I tempi di esecuzione restano n.d.

```sh
python research/workflow_readback.py ../audit/input.json ../audit/report --jobs ../audit/jobs.json
python -m pytest -q tests/test_workflow_readback.py tests/test_schedule_health.py
```

Il comando usa gli oggetti Git locali della revisione `checkout` nell'ingresso.
Legge lo YAML come testo, senza checkout o esecuzione del codice storico.
Conservare insieme ai materiali lo SHA del codice di analisi. Nella cartella nuova
si trovano i seguenti file.

* **report.json** contiene revisioni, orari UTC di inizio e fine, impronte degli
  ingressi, definizioni, metadati dei run, esiti dei tentativi e aggregati.
* **workflows.csv** contiene una riga per file alla revisione indicata, eventi,
  input dichiarati, dipendenze da workflow, concorrenza, ultime esecuzioni e tempi.
* **windows.csv** contiene una riga per finestra ricostruibile, anche vuota,
  con gli ID osservati. Se nessun calendario è supportato il file è assente.

Un ingresso in contraddizione con il registro, una revisione mancante, doppie
chiavi, pagine incomplete rispetto ai totali o un tentativo non pertinente
fermano il rapporto. Una directory già presente resta intatta. Per confronti
tra revisioni isolare stesso percorso, evento, calendario e intervallo chiuso.
Calcolare le variazioni degli esiti sullo stesso insieme di ID e tenere separati
nuovi ingressi, cambi di tentativo e modifiche ai file. L'impronta di ogni
definizione è in `file_sha256`.

## Recupero manuale facoltativo

Riutilizzare prima le rilevazioni già disponibili. Per raccogliere un nuovo
ingresso usare un checkout pulito allineato a `main` e un'identità già abilitata
alla lettura di contenuti e Actions del repository. L'esempio richiede `gh`
autenticato. Raccoglie esclusivamente metadati pubblici. I testi di passi,
messaggi, valori degli input, log, utenti e variabili restano fuori dai file.
Riservare una cartella per rilevazione e non pubblicare automaticamente i file.

```sh
umask 077
PYTHONPATH=research python - <<'PY'
import json
from pathlib import Path
import subprocess
from workflow_snapshot import REPOSITORY, attempts, collect

def get(route):
    raw = subprocess.check_output(
        ["gh", "api", "--method", "GET", f"repos/{REPOSITORY}/{route}"],
        timeout=90, stderr=subprocess.DEVNULL)
    return json.loads(raw)

root = Path("../audit")
root.mkdir()
data = collect(get)
with (root / "input.json").open("x", encoding="utf-8") as target:
    json.dump(data, target, sort_keys=True)

# Facoltativo. Controllare prima la quota API e il numero di run conclusi.
jobs = attempts(get, data)
with (root / "jobs.json").open("x", encoding="utf-8") as target:
    json.dump(jobs, target, sort_keys=True)
PY
```

`collect` verifica `main` all'inizio e alla fine, legge `robot-state` come
riferimento puntuale e pagina il registro. Il registro può includere file
storici. Il denominatore è l'insieme dei file della revisione in esame.
Controlla il totale delle esecuzioni programmate per file anche con una
seconda lettura. Sono ammessi al massimo 100 pagine da 100 elementi per
elenco. Un limite API più basso può impedire il completamento. Se cambia il
totale o se GitHub tronca una pagina, conservare l'ultima prova valida.
Le richieste sono successive e una rilevazione non è una transazione atomica.

`attempts` interroga una sola volta ciascun tentativo concluso, con eventuali
pagine ulteriori. Per risparmiare richieste passare `cache=` con il dizionario
della rilevazione precedente già verificata. Il riuso richiede stesso run,
tentativo, SHA e totale dei job. Escludere dalla cache i casi incoerenti
da riesaminare. Se mancano i dettagli analizzare intanto `input.json` da solo.
Un vecchio ingresso privo di `head_branch` presuppone che la raccolta abbia
usato il filtro `branch=main`. Verificare lo script di origine prima del riuso.

## Quali numeri confrontare

* **Definizioni.** Il lettore riconosce le dichiarazioni a blocchi con
  rientri di due spazi del progetto. Legge eventi, filtri, conteggi dei percorsi,
  input con tipo e obbligatorietà, azioni, dipendenze, nomi degli output,
  permessi dichiarati, ambiente protetto richiesto, runner, matrici, limiti
  e concorrenza. I permessi mancanti sono ereditati o da verificare.
  `exact_main_guard` segnala solo la condizione letterale semplice. Per i
  gruppi dinamici si conserva l'impronta del modello. Verificare la chiave
  effettiva nella definizione prima di integrare. Un nuovo evento può sostituire
  un evento pendente anche con cancellazione del job attivo disabilitata.
* **Esecuzioni recenti.** `recent_main` riassume fino a cinque run per file
  filtrati su `main`. Un file privo di eventi può essere manuale o avere
  esecuzioni su altri rami. I controlli delle PR vanno verificati sullo SHA
  esatto. L'ultimo successo può essere più vecchio del campione. L'ultimo
  errore è limitato al campione. `transform_samples` distingue gli ultimi
  push e i completamenti a monte della trasformazione. `distinct_runs_timing`
  unisce campioni, ultimi successi e intere serie programmate per ID, senza
  sommare righe sovrapposte. Ogni ID conta una creazione con l'ultimo tentativo
  disponibile. I tentativi precedenti non contribuiscono ai tempi.
* **Tempi.** Per ciascuna popolazione sono indicati casi misurati, esclusi,
  mediana e 95° percentile, valore al rango arrotondato per eccesso. Tempi in
  secondi. `attempt_span_s` va dal primo avvio all'ultimo termine dei job del
  tentativo. `summed_job_s` somma gli intervalli anche in parallelo e serve
  solo come indicatore di consumo. Fatturazione, CPU e traffico restano n.d.
  Mancano le durate per run aperti, senza job, con soli job saltati, stati
  incoerenti o tempi incompleti sui job eseguiti. `first_job_latency_s` misura
  l'attesa dal momento della creazione per il primo tentativo. `first_start_s`
  usa invece il timestamp di avvio del run. `created_to_updated_s` può includere
  modifiche amministrative successive anche di mesi. Non usarlo per stimare
  occupazione dei runner o ritardi operativi.
* **Esiti.** Distinguere il successo del run da quello di tutti i job e
  dall'effettiva consegna. Per un run concluso un job ancora in corso rimane
  incoerente anche con esito valorizzato. Esaminare i job saltati e i loro
  requisiti prima di classificare la causa. Nessun credito a pubblicazioni,
  estrazioni o verifiche territoriali si deduce dal solo colore del run.

## Finestre programmate

Il calendario parte dalla prima scadenza UTC successiva all'introduzione di
ogni regola. Gli istanti di entrata in vigore sono i `merged_at` delle PR.

| PR | In vigore da UTC | Regola |
|---|---|---|
| [#207](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/207) | 27/09/2026 20:47:57 | Robot ogni giorno alle 04:17 |
| [#224](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/224) | 07/11/2026 11:14:04 | Trasformazione domenicale alle 18:43 |
| [#740](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/740) | 26/12/2026 14:32:11 | Robot alle 04:17 con domenica separata e ogni giorno alle 16:17 |

Il rapporto verifica i cron nei merge e nei primi genitori disponibili.
`documented_only` segnala oggetti storici mancanti in un clone limitato.
La ricostruzione assume la continuità fra i cambi censiti. Prima di aggiungere
un periodo verificare anche la storia intermedia e l'eventuale disabilitazione.
Una sintassi nuova, un fuso esplicito o una regola diversa impongono riesame
e lasciano n.d. le attese. Il confronto con `scripts/schedule_health.py`
copre fino a tre finestre recenti della stessa versione del calendario.

Ogni finestra va dall'ora attesa alla successiva esclusa. Conta soltanto
`event=schedule`, per data di creazione, entro `observed_at`. La finestra
più recente è aperta. `first_offset_s` misura i secondi al primo evento nella
finestra. Un evento ritardato può cadere nella finestra seguente. Un push,
un completamento a monte o un avvio manuale non colmano una lacuna.
`confirmed_empty_api_windows` contiene solo intervalli già chiusi all'inizio
della raccolta e vuoti nella serie paginata verificata. Con ingressi privi
di totali resta n.d. L'assenza nell'API non prova la mancata attivazione.
Controllare anche ritardi, cancellazioni, conservazione della cronologia,
stato dei robot e lavoro realmente scoperto.

## Ripresa per percorso

I nomi indicano i file in [workflows](../../.github/workflows) senza `.yml`.
Incrociare il prospetto con la definizione alla revisione esaminata. Le righe
indicano il prodotto da cercare e il primo controllo in caso di interruzione.
Le dipendenze indirette e i tentativi interni a uno script richiedono l'esame
del codice. Il rapporto non concede autorizzazioni al rilancio.

| Workflow | Risultato da cercare e primo controllo |
|---|---|
| `ci` | Verifiche statiche e PostgreSQL effimero. Confrontare head, merge proposto e revisione integrata |
| `prefecture-robots` | Ricevute e stato per autorità. Verificare piano, partizioni e conservazione dello stato precedente |
| `reviewed-successors` | Coppie e aggiornamenti. Verificare codice e stato del robot congelati, eventuale esito equivalente dopo la raccolta |
| `transform-reviewed-captures` | Preparazione e osservazioni. Controllare evento, quattro partizioni e disponibilità SQL separatamente |
| `transform-historical-captures` | Lotto storico. Rileggere cursore e ricevuta della stessa campagna prima di avanzare |
| `operational-queues` | Code di riesame. Confrontare versioni degli ingressi, prove esistenti e blocco per prodotto |
| `public-registry-review` | Candidatura e selettore. Verificare richiesta, autorizzazioni e prova del derivato esatto |
| `public-pages` | Portale pubblico. Verificare build, distribuzione, cinque file, ricerca e revisione effettiva |
| `persist-public-history` | Storico. Verificare run a monte e delta pendenti secondo [#795](../../AGENTS.md) |
| `prefecture-history-checks` | Storico consultabile. Riprodurre differenze, interazioni e assenze con le fixture |
| `replay-frozen-release` | Osservazioni da archivio. Verificare manifest, codice ed eventuali scritture già avvenute |
| `promote-frozen-release` | Candidato congelato. Confrontare approvazione, impronte, prove browser e destinazione |
| `archive-source`, `archive-reviewed-sources` | Originali e ricevute. Controllare oggetto, versione e perimetro presso l'archivio designato |
| `lane-a-archive-proof` | Prove di Potenza e Aosta. Separare conservazione verificata e persistenza delle acquisizioni |
| `lane-a-recovery-inventory-proof` | Inventario. Verificare denominatore congelato, partizioni complete e rilettura finale |
| `evidence-store`, `evidence-recovery` | Conservazione e ripristino. Verificare oggetti unici, integrità e destinazioni distinte |
| `postgres-recovery` | Prova di ripristino. Separare prova sintetica e verifica privata su istanza pulita |
| `discover-national-index`, `cosenza-snapshot-discovery` | Scoperta manuale. Verificare ramo, indice e collegamenti ufficiali già noti |
| `external-source-review` | Prove esterne. Verificare serie, ricevute, diritti e limiti di accesso per fonte |
| `cosenza-content-capture` | Due edizioni e lettori. Verificare byte e testo prima della riconciliazione |
| `cosenza-rich-preflight` | Richiesta privata. Rileggere autorizzazione, modalità e coda prima di qualsiasi persistenza |
| `reconcile-frozen-cosenza` | Riconciliazione su copia. Verificare stabilità della doppia elaborazione e ricevute |
| `national-fiscal-audit` | Conteggi fiscali. Controllare marcatori, lettori e coorte ammessa alla verifica protetta |
| `national-semantic-census` | Campi e localizzazioni. Verificare edizioni, impronte e denominatori per ruolo |
| `identity-history`, `temporal-evidence` | Legami e sequenze. Verificare edizioni e prove documentali senza dedurre eventi dalle assenze |
| `ferrara-sections`, `taranto-archive-date` | Sezioni e date. Verificare l'originale pertinente e il riferimento fisico |
| `anncsu-national-validation`, `fallback-geocoding-validation` | Indirizzi. Distinguere riferimenti ufficiali e servizio simulato, verificare ambiente e vincoli |
| `cosenza-address-validation`, `pistoia-address-replication` | Prove territoriali. Controllare versioni dei riferimenti, revisione e risultati aggregati |
| `research-performance-pilot` | [Studio sperimentale](../../research/white_list_performance_pilot/README.md) manuale su main. Verificare integrità degli ingressi e soli risultati ammessi |

Per un errore temporaneo, al massimo un nuovo tentativo per lo stesso ingresso
nel ciclo dopo il controllo a monte, nei limiti del [protocollo](schedule-health.md).
Prima conservare i risultati pendenti e verificare l'assenza di un lavoro
equivalente. Per i blocchi SQL applicare lo [stop](transform-database-availability.md).
Rispettare [coda Cosenza](../architecture/cosenza-owner-request-queue.md),
[vincoli dell'archivio](../architecture/national-recovery-evidence.md),
[code operative](operational-queues.md) e [consegna](archive-delivery.md).
Registrare in #808 l'esito, le prove mancanti e la prima azione ammessa.
