# Parma · confronto privato delle due popolazioni

Per [#380](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/380) e
[#225](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225), mantenere il
[controllo di configurazione](../architecture/geography-and-population-coverage.md)
`MIXED_SCOPE_REQUIRES_POPULATION_REVIEW`. Le serie di inventario
`parma-listed` e `parma-applicants` appartengono allo stesso regime ordinario
`WL-REGIME-L190-2012`. La selezione storica contiene una sola tabella operativa
`parma-operational` con esiti per riga. Rimangono `INVENTORY_ONLY` e
`RESOLVE_EVIDENCE_CONFIGURATION` fino a una revisione delle prove distinte.

## Confronti ammessi

| Gruppo | Pagina e allegati | Domanda verificabile |
|---|---|---|
| Selezione del 5 settembre secondo il [descrittore](../../data/publication/multi_prefecture_pilot.json) | [Stato 44a68d9](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/44a68d9c0982a3f930c86a213d8ebb4d07534bde) del 27 settembre. Entrambi i PDF sono di 1.476.569 byte, con impronte diverse. | Il testo e le griglie concordano? Le due letture riproducono le stesse 1.893 righe di sezione e gli stessi 1.036 gruppi in ordine? |
| Coppia candidata | [Stato 506e681](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/506e681e4b7ac85ac57ede4c2845612c982216d1) del 29 dicembre. Pagina aggiornata, medesimi PDF di 1.004.579 e 1.366.119 byte della [prova precedente](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/47955023789/job/147102820095). | Persistono i due collegamenti con etichette distinte? Le colonne distinguono iscrizione e scadenza da domanda ed esito? Quali appartenenze coincidono letteralmente? |

La precedente verifica [#481](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/481)
ha confermato due etichette di ruolo su due. Nessuna etichetta né il titolo
precedente la griglia ha confermato la data del 13 novembre. Tale data resta
un’ipotesi da controllare. I nomi dei file, i tempi di acquisizione, le date
delle singole domande e l’aggiornamento della pagina non datano l’edizione.
Le 65 acquisizioni di ciascun PDF candidato riportate nello stato del 29
dicembre si riferiscono a una sola impronta per ruolo. Questi allegati sono
distinti dalla quarantena sul documento di tre pagine.

## Metodo e limiti

Usare [`fiscal_parma_population.run(store)`](../../scripts/fiscal_parma_population.py)
nel processo protetto già autorizzato, con `PYTHONPATH=src:scripts`. Sei
letture per impronta, 5.582.754 byte attesi in totale. Ciascun oggetto deve
superare il controllo di lunghezza e SHA-256. Nessuna nuova richiesta alle
fonti, scansione del deposito, connessione SQL o scrittura. Il risultato è
un dizionario aggregato. Nessun testo di cella, etichetta, identificativo
individuale o errore del fornitore deve finire nei log.

- Un ruolo richiede un solo collegamento all’URL esatto e un’etichetta
  leggibile, esplicita e univoca. Una data candidata deve comparire una
  sola volta con dicitura di aggiornamento o edizione. Il titolo del PDF
  richiede anche il riferimento alla Prefettura di Parma e due letture
  concordi della fascia sopra la prima tabella.
- `pdfplumber` individua le celle. PyMuPDF estrae indipendentemente i
  caratteri una volta per pagina e li confronta negli stessi rettangoli.
  La griglia geometrica proviene dal primo lettore. Non sono due stime
  indipendenti dei bordi. Rotazioni, disaccordi di pagina e limiti superati
  fermano il documento. Celle unite o disallineate, differenze di testo
  o spaziatura sospendono il confronto della riga tra ruoli.
- Il conteggio storico riproduce il criterio del
  [lettore originario](../../src/white_list_archive/parsers/multi_prefecture_tables.py).
  Raggruppa su denominazione, sede, campo fiscale grezzo, data della
  domanda ed esito, conservando le sezioni distinte in ordine. Il campo
  sede resta nella chiave anche quando è vuoto. `selected_projection_reproduced`
  verifica le appartenenze ordinate, i tre conteggi e l’impronta delle
  colonne selezionate. `selected_pair_crosschecked` aggiunge i due
  collegamenti, l’uguaglianza del testo e delle griglie, il doppio
  riscontro delle righe, l’assenza di pagine senza tabelle e di celle
  aggiuntive valorizzate nelle righe di sezione. I 1.036 gruppi entrano
  nel bilancio una volta sola. Le 1.886 sezioni distinte entro gruppo
  vanno confrontate con le 1.893 appartenenze fisiche.
- Il confronto tra ruoli opera esclusivamente entro ciascuna coppia.
  Richiede intestazioni locali confermate, celle concordi, date valide
  e chiave completa di sezione, denominazione, sede e campo fiscale
  letterale. `confirmed_memberships` indica il denominatore leggibile
  per documento. `shared_exact_sector_tuples` conta le chiavi comuni
  distinte e `shared_exact_memberships` le occorrenze comuni con la
  molteplicità minore. Se manca un denominatore, entrambi rimangono
  nulli. La coincidenza non dimostra l’identità di un’impresa.
  `separate_column_profiles` segnala la presenza dei due schemi attesi
  senza attestare completezza o sopprimere le righe incerte.

## Riproduzione e seguito

Per la [selezione storica](../../data/publication/public_snapshot.json) di
74.505 osservazioni, l’impronta di `registry.json` usata per la proiezione è
`c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7`.
Da una copia locale autorizzata, senza stampare righe, verificare la
proiezione della sola serie con Python 3.13.

```bash
PYTHONPATH=src:scripts python - "$REGISTRY" <<'PY'
import hashlib, json, pathlib, sys
from fiscal_parma_population import _SELECTED, _digest
data = pathlib.Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(data).hexdigest() == "c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7"
rows = [r for r in json.loads(data)["records"] if r["source_key"] == "parma-operational"]
rows.sort(key=lambda r: r["source_row_ordinal"])
fields = ("name", "registered_office", "identifier_field_raw", "application_date", "outcome_raw", "source_status")
projection = [[r[k] for k in fields] + [r["source_fields"]["sections"]] for r in rows]
assert (len(rows), sum(len(x[-1]) for x in projection), _digest(projection)) == _SELECTED[1:]
print(len(rows), sum(len(x[-1]) for x in projection))
PY
python -m pytest -q tests/test_fiscal_parma_population.py tests/test_parma_nov13_source.py tests/test_source_population_coverage.py
```

Il controllo su dati sintetici resta separato dall’esito sugli originali.
Alla prima esecuzione protetta verificare anche gli scarti per pagina,
la presenza dei due ruoli e la data documentata. Se la data manca
conservare il blocco e cercare una dicitura esplicita nell’edizione.
Un eventuale cambio di configurazione richiederà verifica separata del
saldo delle presenze, dello storico e della [mappa pubblica](../architecture/prefecture-robots.md)
secondo [#704](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/704)
e [#701](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/701).
L’eventuale ripristino rimuove il controllo senza intervenire sui dati.

## Confronto delle sei colonne per tabella

Il [job 162227469908](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52442121810/job/162227469908)
di #1030 ha confermato i due collegamenti per coppia, la stessa sequenza di
1.893 righe nei due PDF selezionati e i 1.036 gruppi contati una volta. Ha
lasciato sospesa la verifica completa della coppia. Nella coppia candidata
il profilo delle colonne sosteneva 57 righe delle iscritte e nessuna delle
domande. L'indice conteneva 21 intestazioni di iscrizione con geometria
o lettura non confermata e 1.766 righe delle domande senza intestazione
riconosciuta. Non c'era riscontro di una data d'edizione.

| Documento | Pagine | Tabelle | Righe di griglia | Righe di sezione con la forma attesa |
|---|---:|---:|---:|---:|
| Selezione, collegamento iscritte | 29 | 30 | 1.936 | 1.893 |
| Selezione, collegamento domande | 29 | 30 | 1.936 | 1.893 |
| Candidato, collegamento iscritte | 21 | 21 | 1.229 | 1.201 |
| Candidato, collegamento domande | 28 | 29 | 1.801 | 1.766 |

La [verifica delle colonne](../../scripts/fiscal_parma_columns.py) richiede
che l'impronta del rapporto precedente sia riprodotta integralmente.
Rilegge i quattro PDF in memoria, riusando i sei accessi precedenti con
l'osservatore facoltativo del lettore. Non importa celle da un'altra edizione.
Il profilo richiede sei etichette intere e concordi nella stessa tabella
per sezione, denominazione, sede, campo fiscale e le due colonne temporali
o di esito. Verifica le caselle in continuità orizzontale e le ascisse delle
righe entro mezzo punto. Una cella unita senza contenuto fuori dalle prime
sei colonne può essere una prosecuzione. Una differenza di testo, anche
nelle colonne residue valorizzate, sospende la riga. Restano distinti
l'allineamento e il controllo del contenuto. Non si eredita il profilo fra
tabelle o pagine. L'incertezza sulla provenienza di un titolo resta un veto.

La corrispondenza dei primi quattro campi fra ruoli è un conteggio con
molteplicità, limitato alla sola coppia candidata con schemi coerenti e
margini pubblicabili. L'informazione mancante resta nulla. Le colonne
successive, gli esiti e le date non sono trasferiti. Nessun aggiornamento
dell'inventario dei regimi, della pubblicazione o dello storico discende
dal confronto.

Usare il marcatore isolato `[parma-columns]` una volta nel push autorizzato
su main, nel job `review-914` con PyMuPDF 1.26.6. Evitare la concomitanza
con `[population-links]` che ripeterebbe le stesse letture. Richiedere
`inspected=4`, `failed=0`, sei oggetti verificati e nessuna scrittura o
pubblicazione. Una prova negativa interrompe il controllo. Conservare solo
il riepilogo `parma_columns`, SHA, esecuzione e job. Per l'esercizio locale
usare `pytest -q tests/test_fiscal_parma_columns.py tests/test_fiscal_parma_population.py`.
Il ripristino richiede solo una PR di codice, senza modifiche al deposito.
