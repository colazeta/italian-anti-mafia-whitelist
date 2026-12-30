# Cuneo · Posizioni e settori dei due originali del 23 dicembre

Il [job 162065571803](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393971955/job/162065571803)
della [PR #993](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/993)
ha lasciato aperta la lettura delle due serie di Cuneo. Per il contesto
delle acquisizioni vedere [le sette coppie del 28 dicembre](changed-pins.md).
Le griglie a una o due colonne sono accessorie. Per esempio, un'intestazione
può introdurre una sola posizione seguita da più attività, ciascuna con la
propria data. Il controllo [#990](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/990)
cerca intestazioni e date entro fasce storiche. Qui si confrontano le singole
attribuzioni e si conserva in memoria la provenienza di ogni valore.

| Serie | Byte PDF | Pagine | Righe a una colonna | Righe a due colonne |
| --- | ---: | ---: | ---: | ---: |
| Iscritte | 680.744 | 146 | 2 | 441 |
| Domande | 211.633 | 5 | 37 | 5 |

Le 485 righe fisiche servono a verificare la versione della struttura.
Il numero di posizioni della nuova coppia rimane da misurare sul deposito
protetto. Le eccezioni di [settembre](../sources/cuneo-operational-check-2026-09-19.md)
restano circoscritte alla versione precedente.

## Riproduzione

Nel job protetto `review-914` usare una sola volta il marcatore isolato
`[cuneo-roles]` su push a `main`, con repository, evento, ramo e revisione
controllati. Servono il checkout con la storia completa, gli extra
`publication,storage,database`, Poppler (`pdftotext`) e il consueto accesso in
sola lettura all'archivio. Usare l'ambiente esistente `evidence-archive`.

```sh
PYTHONPATH=src:scripts python scripts/fiscal_cuneo_roles.py
```

1. [Il comando](../../scripts/fiscal_cuneo_roles.py) rilegge le due associazioni
   e la selezione del catalogo al commit `493953deba81b05bedb43168b60266f1772e3974`.
   Usa il solo indice robot `2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a`.
   Per riprodurre `INDEX` calcolare `digest([bindings, selected, report])` sulle
   voci Cuneo nell'ordine dei file e sull'intera voce del robot.
2. Verificare la prima osservazione del 23 dicembre, la rilettura completata
   il 28 dicembre e cinque ricevute distinte nell'indice. I tre originali
   necessari sono la pagina comune e i due allegati associati alle serie.
   Si controllano URL esatti, ruoli, manifesti, ricevute, dimensioni e SHA-256.
   Nessun contatto con le prefetture, recupero dei predecessori o nuovo tentativo
   con una ricevuta diversa.
3. I tre originali passano su standard input al processo isolato con limiti
   di memoria, tempo e dimensione, senza ambiente del deposito. Per ogni ruolo
   riprodurre `GRIDS` con `digest([rows_per_page, rows_by_columns])` dai valori
   di `layout` del job #993. Le chiavi delle larghezze sono testuali. Anche
   una singola pagina con la stessa somma ma distribuzione diversa richiede
   il riesame della prova se cambia una delle due misure.
4. Registrare SHA dell'esecuzione, tentativo e voce `cuneo_roles_review`.
   Con `index_hold`, `receipt_hold`, `reader_hold` o `grid_drift` il comando
   termina con errore. Verificare rispettivamente indice, ricevute, lettori
   o griglie prima di riprendere. Un job riuscito può lasciare entrambe le
   popolazioni in esame.

## Che cosa dimostra ogni controllo

[Le due letture](../../scripts/fiscal_cuneo_fields.py) usano le parole e le
coordinate di pdfplumber e di Poppler in modo indipendente. Ciascuna
ricostruisce le righe dalla propria pagina. Si confrontano rettangoli con
corrispondenza univoca in entrambe le direzioni entro tre punti. Restano
disponibili solo nel processo l'impronta del PDF, il ruolo, la pagina,
l'intestazione e le parole con le coordinate di posizione e settore.

| Esito | Interpretazione |
| --- | --- |
| `anchor`, `title` | Collegamento visibile univoco e titolo concorde nel PDF, verificati separatamente. |
| `headers`, `sector_heading`, `fiscal_heading` | Segnali di intestazione. Nelle domande la dicitura della data può trovarsi sulla stessa riga dell'identità. Ogni cella richiede un confronto proprio. |
| `partition`, `residue` | Ripartizione completa, parziale o illeggibile. Il primo residuo distingue pagina senza testo, altro ruolo, intestazione assente o discorde, continuazione, settore, corpo, identificativo o data. |
| `sector_anchors`, `ownership` | Allineamento delle righe di attività e appartenenza a un unico blocco. Una continuazione di pagina priva di intestazione resta sospesa. |
| `name`, `office`, `fiscal_cell`, `name_code` | Lettura letterale di nome, sede, campo con identificativi e coppia nome con singolo codice. Una sede sconfinata resta nel testo grezzo. |
| `identifier_census`, `date_census` | Tutte le occorrenze riconosciute, comprese le ripetizioni, devono coincidere per pagina e posizione. Si controllano anche le coordinate delle singole parole. |
| `formal`, `distinct`, `role_separation` | Controllo formale, unicità entro la serie, eventuali sovrapposizioni fra ruoli. Si mantengono zeri, anomalie e omocodie. Ogni posizione conserva il proprio localizzatore. |
| `status`, `sector_text`, `notation` | Dicitura letterale riconosciuta nelle iscritte, testo delle attività e marcatori distinti nel blocco. Nessuna assegnazione automatica di stato giuridico o categoria canonica. |
| `sector_dates`, `expiry`, `uniform_dates` | Giorni di calendario letti nella fascia di ciascun settore. La scadenza delle iscritte può essere vuota. Si controlla separatamente che le date e le omissioni concordino fra tutti i settori. |
| `all_fields`, `raw_position` | Confronto del testo delle righe e riscontro del blocco completo di identità, attività e date letterali. Il testo può riportare giorni discordi o un codice formalmente errato. |
| `verified_position` | Richiede insieme la ripartizione completa, il collegamento, il titolo, il blocco letterale, il controllo formale e date uniformi nella posizione. Nessuna conclusione sulla titolarità del codice o sull'efficacia amministrativa. |

Gli indicatori di campo distinguono `checked`, `partial` e `review`. La soglia
di dieci si applica al gruppo parziale e al suo complemento. Per le domande
stato e scadenza sono `not_applicable`. Gli unici nuovi conteggi sono
`positions` e `sectors` quando la ripartizione è completa, le posizioni sono
almeno dieci e lo scarto fra i denominatori è zero o almeno dieci.
Riguardano la struttura, anche in presenza di attributi sospesi. Un valore
`null` non permette conclusioni sulla numerosità. Le sovrapposizioni piccole o
con complementi piccoli confluiscono in `review`. Nessun dato di riga,
localizzatore, impronta di persona o allegato lascia il lettore.

## Date e ripresa

`margin` distingue un giorno di stampa con giorno della settimana coerente,
una dicitura esplicita di aggiornamento, un'indicazione sul collegamento e
le loro combinazioni. `print_every_page` richiede il medesimo giorno su ogni
pagina in entrambi i motori. Anche questa ripetizione resta un indizio.
`day_relation` confronta il giorno con il 15 settembre della selezione e con la
prima osservazione del 23 dicembre. `role_dates` verifica l'uguaglianza fra
i due segnali. Se mancano elementi espliciti, la data ufficiale resta ignota.
Nessuna data proviene dal nome del file o dai valori individuali.

```sh
PYTHONPATH=src python -m pytest -q tests/test_fiscal_cuneo_roles.py tests/test_fiscal_pdf_dates.py tests/test_cuneo_parser_semantics.py
```

Le prove locali usano PDF sintetici con la distribuzione fisica di #993.
Prima di candidare una nuova edizione occorrono gli esiti sul commit
protetto, la verifica delle date e dei residui, il confronto nazionale e
le decisioni distinte per ciascun prodotto. Il comando mantiene a zero
assegnazioni, approvazioni, scritture, variazioni di quarantena e pubblicazioni.
Per sospenderlo omettere il marcatore. Un eventuale ripristino del codice
si esegue con una PR di revisione.
