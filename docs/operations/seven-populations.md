# Posizioni nelle cinque coppie con griglia di dicembre

La [verifica di #993](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393971955/job/162065571803)
ha censito 6.266 righe fisiche in 12 PDF. La [ricognizione delle sostituzioni](changed-pins.md)
identifica anche i due allegati di Prato. Il confronto delle celle e degli indizi
di colonna di #990 e #1015 lascia aperta una domanda. È possibile collegare ogni
osservazione al proprio originale, all'intestazione, alla posizione e ai dati
effettivamente stampati senza riusare correzioni dell'edizione precedente?

| Coppia | Prima osservazione 2026 | Iscritte, pagine / righe | Domande, pagine / righe | Controllo specifico |
| --- | --- | ---: | ---: | --- |
| Messina | 18 dicembre | 9 / 862 | 4 / 213 | Date esterne alla griglia e tabella accessoria |
| Foggia | 22 dicembre | 24 / 488 | 42 / 852 | Iscritte a nove colonne e righe vuote nelle domande |
| Genova | 24 dicembre | 117 / 708 | 20 / 94 | Larghezze variabili e celle unite |
| Siracusa | 24 dicembre | 91 / 450 | 23 / 112 | Scadenze e possibili continuazioni nelle note |
| Catanzaro | 28 dicembre | 86 / 1.713 | 37 / 289 | Ripetizioni per settore e marcatori |
| **Totale** | | **327 / 4.221** | **126 / 1.560** | **453 pagine e 5.781 righe fisiche** |

Rimangono separati i due PDF di Cuneo su 151 pagine con 485 righe fisiche a una o due
colonne e gli allegati XLSX e DOC di Prato. Lì la griglia non delimita le
posizioni da leggere. Queste attese descrivono esclusivamente la struttura
degli originali di #993. Nessun numero di imprese o domande è implicito.

## Riproduzione

Nel job protetto `review-914` usare `python scripts/fiscal_seven_positions.py`
su push a `main` con il marcatore isolato `[seven-positions]` una volta sola,
dopo i consueti preliminari del job. Servono Poppler (`pdftotext`), le
dipendenze di pubblicazione, l'accesso in sola lettura alle ricevute e i due
oggetti git locali. Il comando verifica repository, evento, ramo e revisione.
Non acquisisce risorse in rete dalle prefetture.

1. Il catalogo e i vincoli di acquisizione provengono da
   `493953deba81b05bedb43168b60266f1772e3974`, l'indice robot da
   `2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a`. Per ogni ruolo si verificano
   l'originale sostituito, l'osservazione iniziale, il controllo completato
   il 28 dicembre, la scoperta e la ricevuta distinta della serie.
2. Si rilegge una volta per coppia ciascuna pagina ufficiale pertinente e
   una volta ciascun PDF, controllando URL, manifesti, ricevute, dimensioni e
   SHA-256. Gli allegati sostituiti servono solo come riferimenti del catalogo.
   Ogni processo di lettura riceve i dati su standard input senza ambiente
   del fornitore e con limiti di memoria, tempo e dimensione.
3. Per verificare `PAIRS.inputs` usare il digest di
   [fiscal_seven_positions.py](../../scripts/fiscal_seven_positions.py) sulla
   lista ordinata delle due tuple
   `[ruolo, pagina, bytePagina, shaPagina, URLprecedente, URLnuovo, bytePDF, shaPDF]`.
   Per `PAIRS.grids` usare lo stesso digest su
   `{ruolo: [rows_per_page, rows_by_columns]}` dai due `layout` di #993.
   Le larghezze sono chiavi testuali. Un'inversione di ruolo, una diversa
   ripartizione tra le pagine o una singola colonna in più fermano il confronto.
4. Registrare revisione del job, collegamento alla prova ed esiti di
   `seven_positions_review`. `index_hold`, `receipt_hold`, `reader_hold`
   e `grid_drift` indicano una prova incompleta e producono uscita non nulla.
   Un job riuscito può documentare blocchi di merito su tutte le fonti.

## Cosa si verifica su ciascuna posizione

[fiscal_seven_rows.py](../../scripts/fiscal_seven_rows.py) conserva in memoria
l'impronta dell'originale, la serie, il ruolo, pagina, tabella e riga da uno,
l'intestazione, i rettangoli, le celle testuali, gli identificativi in ordine
con ripetizioni e le eventuali date leggibili. La seconda lettura Poppler
estrae parole e coordinate dall'intera pagina. Per confrontare le celle
condivide le geometrie di pdfplumber. Il censimento dei possibili identificativi
parte anche dalle parole di entrambi i lettori sull'intera pagina e verifica
attribuzione e molteplicità per localizzatore. Uno scambio tra righe può
lasciare invariato il totale e fallire comunque la prova.

- `anchor` richiede un collegamento visibile univoco e coerente col ruolo.
  `title` descrive separatamente il titolo rilevabile nel PDF. `edition`
  confronta le indicazioni esplicite del collegamento e dei margini con la
  prima osservazione. L'unico segnale di margine già attestato è Foggia
  domande. `margin_not_reconfirmed` ne richiede il riesame. Per gli altri
  nove PDF la data ufficiale resta da accertare. Nessuna inferenza dal nome
  del file, dal giorno del controllo o da una data individuale.
- `partition` distingue assenza di posizioni leggibili, copertura parziale
  e ripartizione completa (`balanced`). Ogni riga ha un solo esito tra
  intestazione, vuoto, testo amministrativo riconoscibile, marcatore,
  sovrapposizione documentata, posizione o caso irrisolto. `header` segnala
  anche quale titolo manca o è ambiguo. Le intestazioni valgono nella sola
  tabella di provenienza. Le colonne accessorie sconosciute restano grezze.
  `cells` segnala discordanze tra le letture o campi senza destinazione.
- `identity` controlla denominazione, sede e campo identificativo. `identifiers`
  controlla il censimento di pagina e `formal` il singolo valore esplicito
  col relativo controllo formale. Nessuna classificazione fiscale implicita,
  correzione di cifre, fusione per nome o assegnazione di uno stato giuridico.
  `dates`, `activities` e `literal_status` restano controlli distinti.
- Per Messina domande `application_column` richiede un titolo di colonna e
  una data di calendario concorde nei due lettori, alla stessa altezza nella
  fascia di una sola riga e nelle celle di denominazione e sede. Non si
  procede per ordine o vicinanza. La tabella a due colonne può essere una
  sovrapposizione solo quando l'unico identificativo concorde ricade nella
  corrispondente cella di un'unica posizione della stessa pagina.
- `multiplicity` verifica ripetizioni senza accorpare le posizioni. Le
  ripetizioni settoriali richiedono settori distinti attestati da entrambi
  i lettori nell'intestazione di pagina e celle identiche. `role_separation`
  confronta le due popolazioni solo se entrambe riconciliate sui campi
  d'identità. Piccoli gruppi e complementi sotto `MIN_GROUP` confluiscono in
  `review`. Non si producono conteggi individuali, estratti, impronte di
  riga, locatori o allegati persistenti.

La sola prova locale si esegue con
`PYTHONPATH=src python -m pytest -q tests/test_fiscal_seven_positions.py`.
I PDF sono sintetici. Le prove locali non attestano la leggibilità degli
originali protetti. Nessun esito autorizza un aggiornamento di date, un
riuso, una scrittura d'archivio, una modifica delle quarantene o una pubblicazione.
