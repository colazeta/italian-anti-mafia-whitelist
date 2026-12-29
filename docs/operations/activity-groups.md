# Attività e attributi nelle sei serie ad accesso parziale

Per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764).
La [prova di #1037](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52451747047/job/162259293496)
su `7d56bad02f9d64ef0de95d0bf080e0a99c763081` ha distinto 483 occorrenze
per attività o sezione tra le 521 ripetizioni delle sei serie. L'unità di
misura rimane la riga documentale. Una coppia letterale di denominazione
e campo numerico può comparire in più righe. Per riconoscere una posizione
amministrativa unica occorre una prova distinta del significato e della
stabilità dei riferimenti di pratica.

## Prova protetta

Usare insieme `[partial-sources]` e `[activity-groups]` sul push di
integrazione in `main` nel job `protected-pairs`. Riprodurre il
[controllo precedente](partial-sources.md) una sola volta. Dopo i saldi
e prima di eliminare le strutture in memoria chiamare
[`run(report, copies, targets, repeated, fields)`](../../scripts/fiscal_activity_groups.py).
Richiedere sia l'esito precedente completo sia `complete(activity)` sul
nuovo riepilogo. La funzione usa soltanto i byte già presenti in
`copies.cache`. Non dispone di un percorso di acquisizione o scrittura.

1. Verificare l'impronta delle sei serie di Oristano, Venezia e Savona
   e quella dell'intero riepilogo di #1037, inclusi i valori nulli.
   Restano 85.088 presenze nazionali, 2.518 nelle sei serie, 921 schede
   e 1.597 minimizzate. Conservare tutti i veti del
   [confronto nazionale](mixed-access-review.md). Esaminare soltanto
   i gruppi già classificati `activity`. Le 112 coppie isolate e gli altri
   esiti delle 521 ripetizioni restano fuori dal confronto.
2. Richiedere per ciascun gruppo una sola coppia letterale ripetuta
   nella medesima autorità, registro, serie, popolazione, edizione e copia.
   Verificare impronta, lettore e versione. Ricontrollare denominazione,
   numero, intestazione fiscale, attività e celle di calendario alla stessa
   coordinata fisica. Un disaccordo con la prima lettura ferma la misura.
3. Tenere separati gli attributi integrali e i collegamenti ad attività,
   posizione fisica e progressivo stampato quando riconoscibile. Riutilizzare
   in memoria un insieme di attributi solo se coincide integralmente, incluse
   intestazioni, celle accessorie e stato della proiezione. Ricomporre i
   collegamenti e verificare l'uguaglianza con ogni occorrenza originale.
   Nessuna riga viene rimossa, scelta come rappresentativa o completata
   con valori di un'altra riga.

### Vincoli per documento

- **Oristano, 9 dicembre.** Sui due ODS confrontare la lettura delle
  [sezioni](../sources/oristano-private-trial-2026-12-09.md) con una
  seconda percorrenza XML tramite lxml, rispettando righe e colonne
  ripetute, visibilità esplicita, celle utilizzabili, date memorizzate
  e testata diretta. Il secondo foglio delle iscritte resta escluso.
- **Venezia, 18 dicembre.** Ripetere il controllo di titolo, data,
  continuità della griglia e intestazione della prima pagina. Richiedere
  l'accordo fra pdfplumber e PDFium sull'intera riga e sulla testata.
  Conservare gli esiti della [partizione](../sources/selective-private-trial.md).
  Due date antecedenti all'edizione e le eventuali note non provano
  una cessazione, un rinnovo o un altro evento amministrativo.
- **Savona, 23 dicembre.** Solo per le iscritte esigere edizione, titolo,
  diciture, progressivi, testata e riga con riscontro PDFium. Le domande
  rimangono escluse. Il [supplemento](../publication/societa/supplements/savona-2026-12-23.md)
  riguarda esclusivamente il ripristino delle denominazioni già autorizzate.

## Come leggere il pilota

Richiedere `status=compared`, `previous_job=162259293496`, `repeated=521`,
`activity=483` e `round_trip=483`. Il saldo di ricomposizione verifica che
la trasformazione in memoria sia reversibile. `literal_pairs` conta gruppi
di coppie letterali, quando divulgabile. Ciascun gruppo ha almeno due righe.
Ogni voce di `outcomes` conta **occorrenze**. L'intero gruppo riceve la prima
causa applicabile in quest'ordine.

| Esito | Interpretazione |
|---|---|
| `heading_review` | Testata, visibilità o riscontro della seconda lettura da verificare. |
| `activity_review` | Attività non distinguibili con certezza. Grafie simili o numerazioni equivalenti possono solo sospendere il gruppo. |
| `outside_evidence` | Un segnale di nome, numero o riferimento compare anche fuori dal gruppo nello stesso documento. |
| `multiple_references` | Più riferimenti letterali in una colonna esplicita di protocollo o fascicolo. Conservare tutte le occorrenze. |
| `calendar_review`, `different_calendars` | Campi di calendario incompleti oppure testi diversi. |
| `different_attributes` | Ulteriori differenze nelle celle o negli stati. Vietato trasferire attributi fra righe. |
| `one_reference_*` | Un unico riferimento esplicito, nel formato documentato, e attributi coincidenti. |
| `same_attributes_*` | Attributi coincidenti senza un riferimento sufficientemente provato. |

Negli ultimi due esiti il suffisso `calendar_hold` conserva la sospensione
del lettore per calendario, `other_hold` conserva uno stato indeterminato e
`role` richiede uno stato già espresso e compatibile con il ruolo.
Un riferimento comune è un riscontro testuale da sottoporre a verifica
documentale. Un'attività libera rimane distinta da una sezione numerata.

Esporre una sola partizione aggregata. Richiedere almeno dieci coppie per
gruppo positivo divulgato e per il residuo non vuoto. Oscurare anche le
somme e i complementi che consentirebbero di ricavare piccole differenze
dai saldi pubblici precedenti. Il numero totale di coppie resta oscurato
anche se consentisse di isolare meno di dieci eccedenze sulle doppie
occorrenze. `null` indica una quantità oscurata o indeterminata.

Le [decisioni di riuso](../publication/societa/README.md) e il
[perimetro documentale](../publication/venezia-documentary-2026-12-18.md)
restano invariati. `administrative_positions`, `companies`,
`decision_only_cards` e `recoverable_cards` rimangono nulli,
`publication_approved=false` e `writes=approvals=publications=0`.
Nessun invio di dati individuali, coordinate, protocolli o impronte private.
Un esito `held_*` richiede di verificare la fase indicata e ripetere sullo
stesso perimetro. Per il ripristino omettere il secondo marcatore o ritirare
la chiamata tramite PR verificata.

Prove locali con soli documenti sintetici e metadati pubblici. Il PDF pilota
di 483 righe inventate verifica la ricomposizione e la permanenza dei veti.
La distribuzione sugli originali richiede il passaggio protetto.

```sh
PYTHONPATH=src python -m pytest -q tests/test_fiscal_activity_groups.py \
  tests/test_fiscal_partial_sources.py tests/test_fiscal_mixed_access.py \
  tests/test_fiscal_minimal_review.py tests/test_access_audit.py \
  tests/test_venezia_selective.py tests/test_oristano_intake.py tests/test_savona_intake.py
```
