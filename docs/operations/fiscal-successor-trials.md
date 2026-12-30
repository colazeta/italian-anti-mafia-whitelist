# Confronto riservato delle edizioni di Lucca e Brindisi

Il registro integrale, il registro delle presenze, le schede e i conteggi sono prodotti
distinti. Le prove e le decisioni si applicano al singolo prodotto e alla singola edizione.
Seguire [la procedura di archivio](archive-delivery.md) e le
[regole per le schede](../publication/societa/README.md).
Nessun passaggio descritto qui modifica una selezione o concede un’autorizzazione.

## Lucca, 15 dicembre 2026

Il [riscontro del 15 dicembre](edition-progress/lucca-2026-12-15.json) lega le schede e i
conteggi alla [PR 652](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/652).
Le 356 presenze del primo elenco e 107 domande sono già considerate nel registro delle
presenze. Per l’archivio integrale la
[prova originaria](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50874622713/job/157030133744)
riguardava una selezione precedente. Sul selettore `public-data-51875676598-1` sono cambiati
i due file di rubrica. Verificare sempre tutte e cinque le impronte del manifesto.

Per ripetere la sola prova riservata riusare `public-registry-review.yml`.
Conservare il [trial originario](../../data/publication/archive_trials/lucca-2026-12-15.json)
e tutte le decisioni associate. Una PR separata può presentare una copia con nome
`lucca-2026-12-15-baseline-fffb4094.json` nella stessa directory. L’unico valore diverso
è `trial.baseline_manifest_sha256`. Prima del merge su questa base si possono verificare
le impronte senza scrivere file né collegarsi al deposito.

```bash
PYTHONPATH=src python - <<'PY'
import json
from pathlib import Path
from white_list_archive.acquisition.replay_queue import pending
from white_list_archive.publishing.frozen_release import configuration_sha256 as digest

root = Path("data/publication")
trial = json.loads((root / "archive_trials/lucca-2026-12-15.json").read_bytes())
assert digest(trial) == "b5ab85243db42cfaa91d15c4935d2f05e6840fd1524df9b0fde1746d3f180a9e"
baseline = digest(json.loads((root / "public_snapshot.json").read_bytes()))
assert baseline == "fffb409401d0402a59a61b1684a9fd0390c25e020d571386f068949ccec6f9fa"
candidate = dict(trial, trial=dict(trial["trial"], baseline_manifest_sha256=baseline))
assert digest(candidate) == "3a622e9b666a3ff34a6b54aaa49f1e7929f79399282a0b2fd93a660598e1781c"
assert not pending()
PY
```

La coda ordinaria ha precedenza nel job. Se contiene richieste, coordinarle prima di un’esecuzione
isolata. Il push su main della nuova prova avvia già la verifica. Controllare il riferimento
`29ccf467cdfc82c31f10fc609cc1a5d355d444d3` di robot-state e attendere la ricevuta
`private_trial_verified` riferita esattamente alla nuova impronta e alle 463 osservazioni.
La configurazione attesa ha impronta
`b1dd722e6f009038686460de937c7cc4e6065ef4fa501ed8b183f5f39a451636`.
Verificare il profilo di riuso
`568274847f7a26d2412b5c32e0c73f50abba8395df81f4dd9e1487f7358d4dbe`.
Se la base o le prove cambiano, riesaminare i vincoli prima di ogni tentativo.
Solo in caso di correzione successiva al primo tentativo e a prova già integrata si può
richiamare il percorso documentato con
`gh workflow run public-registry-review.yml --ref main -f archive_trial=lucca-2026-12-15-baseline-fffb4094 -f coverage_census=false`.

## Brindisi, 23 dicembre 2026

La [prova 52338980422](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52338980422/job/161879960220)
copre [due PDF verificati](../sources/brindisi-2026-12-23-d37d5716b57cc29a.md).
La [decisione registrata](edition-progress/brindisi-2026-12-23.json) riguarda i conteggi.
La proiezione societaria originaria contiene 278 schede con 197 denominazioni su 450 presenze.
Per rigenerare il solo foglio istruttorio originario usare la sua ricevuta aggregata esatta e
una cartella nuova fuori dal repository.

```bash
PYTHONPATH=src python scripts/company_review.py brindisi-2026-12-23 \
  --summary "$SUMMARY" \
  --run-url https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52338980422 \
  --output "$NEW_TEMP_DIR"
```

Il confronto di interesse per un’eventuale decisione è diverso.

| Ruolo | Registro e schede del 18 dicembre | Presenze del 23 dicembre da riesaminare |
|---|---:|---:|
| Iscritte e rinnovi o aggiornamenti | 418 | 418 |
| Domande | 30 | 32 |
| Totale | 448 | 450 |

Le schede esistenti hanno tutte una denominazione. Una sostituzione con la sola proiezione
societaria originaria ridurrebbe la copertura. Il saldo documentale delle due date non misura
le nuove imprese o gli eventi amministrativi. Le 845 righe settoriali del primo elenco
contribuiscono a 418 osservazioni.

### Prerequisiti e confini della prova aggiuntiva

Un push di main con il marcatore esplicito `[brindisi-successor]` richiede
i controlli sotto indicati nel job `review-914` già esistente. Uno step
precede l'apertura del deposito. Il successivo invoca
`PYTHONPATH=src:scripts python scripts/fiscal_successor_trials.py`
e la funzione `run(store, path)` in sola lettura. Il comando esige repository,
evento, SHA e marcatore esatti e verifica le invarianti sul saldo. Le altre
coorti hanno marcatori separati. Nessun campo individuale nel riepilogo. Richiede il deposito di evidenze in lettura e un checkout con
la storia completa di main e robot-state. Per il controllo preliminare usare
`fetch-depth: 0` e verificare la disponibilità degli oggetti seguenti.

```bash
git merge-base --is-ancestor 9308846a85348474da45446aeff765d0373b1fb7 HEAD
git merge-base --is-ancestor 7e1e65672697d4ff6f20585d880abe6c689f4689 refs/remotes/origin/robot-state
git cat-file -e 7e1e65672697d4ff6f20585d880abe6c689f4689:state.json
```

Preparare prima del passo riservato i cinque file di
[public_snapshot.json](../../data/publication/public_snapshot.json) e i tre prodotti
`companies.json`, `presenze.json`, `minime.json` della
[verifica delle serie miste](mixed-access-review.md) nella stessa directory.
Passare come `path` il percorso del file `registry.json`. Le copie devono essere ordinarie,
con le dimensioni e le impronte esatte. Il programma blocca anche i cambiamenti di versione
dell’insieme dei tre prodotti. Non richiede connessioni alle fonti, credenziali SQL o
modifiche all’archivio. I file temporanei del lettore vengono eliminati al termine.
Le proposte restano in memoria. Non caricare file di lavoro, log interni o righe.

```python
from fiscal_successor_trials import run

report = run(store, path)
if report["status"] != "compared":
    raise SystemExit(report["status"])
```

Il riscontro controlla l’impronta del trial, la base nazionale, la configurazione obiettivo,
il filtro originario e la prova dei soli aggregati. Verifica le ricevute delle acquisizioni,
gli originali e il completamento storico. Ripete la lettura con parser dichiarato e revisione
di esecuzione, vincolando il profilo di riuso e l’intera proiezione societaria alle impronte
storiche. Una discrepanza sospende il confronto. Non viene creata una nuova ricevuta.

Il metodo ricostruisce le due serie esclusivamente dalle osservazioni del 23 dicembre.
Valida ruolo, data e ordinale. Mantiene la denominazione letterale e le eventuali qualifiche
riconosciute. Trattiene i campi misti, i riferimenti al rappresentante e le date non
riproducibili. Distingue i valori numerici di fonte, con etichetta e controllo formale,
dall’unico identificativo utilizzabile per confronti stretti. Nessuna scelta automatica
fra valori multipli, attribuzione di natura fiscale o integrazione per analogia.

Per le iscritte il lettore chiuso ha trasformato i dieci numeri romani in etichette numeriche.
La prova ne inverte la mappa solo sulla corrispondenza esatta dei due campi di attività e
riconcilia tutte le 845 occorrenze. Per le domande resta il lettore ordinario delle categorie.
Il testo libero non classificabile non diventa una categoria.

### Come leggere il risultato

* `held_products`, `held_receipt_or_replay`, `held_comparison` bloccano rispettivamente
  il controllo della base, la rilettura e il confronto. Non ricavare conteggi dagli errori.
* `compared` attesta il calcolo e il bilancio di 188 serie con 186 invariate. Ogni ruolo ha
  i propri denominatori `selected` e `trial`. `projected` conta le sole proposte tecniche.
  `rows_complete` indica se tutte le presenze hanno una proposta. Solo la coppia completa
  produce impronta e dimensione complessive in memoria.
* `observed_fields` contiene le marginali di presenza dei campi delle schede, prima e dopo.
  Le denominazioni letterali e quelle visualizzate sono distinte. `single_member` conta
  solo le qualifiche affermative. `source_sections` e `projected_sections` contano
  occorrenze settoriali. Un campo presente su entrambe le versioni può essere cambiato.
* `comparable` confronta per ruolo i valori dei campi già valorizzati nella serie precedente,
  con molteplicità e senza posizioni di edizioni diverse. Le aggiunte a colonne interamente
  vuote restano visibili nelle marginali. Le differenze si abbinano solo con lo stesso codice
  singolo formalmente valido e univoco nelle due popolazioni e la stessa denominazione
  letterale. `missing_in_pair` è un sottoinsieme di `changed_with_pair`. Segnala anche
  perdite di etichette, sezioni o dettagli dell’esito. `without_comparison` è il residuo
  sulle schede precedenti. `comparison_complete` richiede copertura delle nuove presenze,
  confrontabilità delle precedenti e assenza di tali perdite.
* `review` distingue omissioni di denominazione o data, campi letterali, identificativi
  da rivedere, attività non classificate, sovrapposizioni di numeri formalmente validi con
  altre serie e divergenze di denominazione o forma. Le segnalazioni si sovrappongono.
  Anche con `conflict_check_clear` l’identità rimane da verificare.
* `null` trattiene i conteggi positivi inferiori a dieci, i complementi e le differenze
  piccole, fino all’intero gruppo di misure quando necessario. Il confronto non emette
  totali nazionali delle proposte dai quali ricavare un ruolo sospeso.

Nessun esito cambia le decisioni o sostituisce una verifica di pubblicabilità.
Un eventuale intervento successivo richiede evidenza della proiezione esatta, decisione
distinta per prodotto e controllo di compatibilità con `presences._trial_baseline`.
La regola della transizione di rubrica riporta le prove selezionate alla base precedente.
Aggiungere direttamente questo trial alla selezione senza riesaminare la regola produrrebbe
una discordanza. Non sostituire le impronte delle prove storiche.

Per i controlli locali senza dati privati usare
`python -m pytest -q tests/test_fiscal_successor_trials.py`.
