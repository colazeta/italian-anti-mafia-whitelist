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

## Continuazioni fra pagine

La [prova della PR #1051](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52467907917/job/162312285455),
sul commit `4a87231c871f8f7a1d6b9767b3d7a2109727c343`, ha confermato
in entrambe le serie le intestazioni e il censimento degli identificativi.
La ripartizione è rimasta parziale, con primo residuo `continuation`.
Anche i marcatori di settore e il censimento delle date sono in esame.
Le righe fisiche della tabella iniziale restano quindi un controllo della
versione. Il titolo delle iscritte risulta assente. Per entrambi gli allegati
il giorno di stampa precede l'osservazione e segue il 15 settembre.

[Il confronto aggiuntivo](../../scripts/fiscal_cuneo_continuations.py) usa
nel medesimo job un unico marcatore `[cuneo-continuations]` separato da
spazi, senza `[cuneo-roles]`. Sono compatibili i controlli di altri originali,
per esempio Parma e Prato. Valgono lo stesso evento, le stesse dipendenze
e gli stessi permessi della riproduzione precedente.

```sh
PYTHONPATH=src:scripts python scripts/fiscal_cuneo_continuations.py
```

Dopo un solo prelievo per originale si esegue il confronto precedente nel
processo isolato, conservando temporaneamente gli stessi due flussi di parole.
Si verifica `digest(cuneo_roles_review)` sul rapporto intero del job
`162312285455`, compresi i valori nulli e le azioni a zero. Il valore
atteso è `0b73b8dcb4d7f93d7fe841041a40923b21aeb69e8fc59cd3472f9dd1bf5eed11`.
Una differenza, una griglia difforme, un lettore indisponibile o una risposta
incompleta interrompono il comando senza diffondere risultati parziali.
Il rapporto `cuneo_continuations_review` conserva la prova in `previous`
e i nuovi riscontri in `results`, separati per ruolo.

### Localizzare la causa

Ogni stadio indica il primo controllo incompleto sulla propria popolazione.
`complete` vale solo per quel controllo.

| Indicatore | Verifica e possibili interruzioni |
| --- | --- |
| `date_stage` | Tutte le occorrenze rilevate, anche senza titolare. Si distinguono segmentazione delle parole, assenza, disaccordo sul testo o sul rettangolo, calendario, fasce e abbinamento per riga. Negli elenchi delle iscritte la seconda data è facoltativa. |
| `date_line` | Solo dopo il censimento fisico delle date, cercare il prefisso nelle parole a sinistra di ogni giorno primario. Con `left_intrusion` entrambi i lettori concordano su testo e rettangoli di tutta la riga, inclusa la fascia sinistra separata. La prima parola della fascia attività deve essere l’unico prefisso. Un disaccordo, un glifo incerto o una parola a cavallo del limite mantengono `intrusion`. Entrambi gli esiti sospendono l’attribuzione. Segnalare assenza di testo, intrusione da altra fascia, glifo irrisolto, prefisso mancante, ripetuto, spostato o discordante. `unread` sospende il controllo se manca il censimento. |
| `marker_stage` | Partendo invece dalle attività individuate da #1051, distinguere assenza in entrambi i lettori o in uno, diversa distribuzione per pagina, prefisso, notazione, corrispondenza biunivoca con le righe datate e lettura della riga intera. Con `description` concordano i due ancoraggi, resta da verificare la riga completa. |
| `opening_stage` | Sull'unione degli inizi di pagina segnalati da almeno un lettore, verificare gli stessi segnali, la geometria, i glifi, il testo e i rettangoli delle parole. Nessun segnaposto di glifo viene eliminato. |
| `kind` | Distinguere testo iniziale, settori datati, testo seguito da settori, intestazione o altro. Serie eterogenee ammettono `mixed` solo se tutte le classi sono accertate e ciascuna raggiunge dieci aperture. |

### Limiti del collegamento

* `lead_readback` richiede la stessa apertura in entrambi i lettori. Righe
  e singole parole devono corrispondere in modo reciproco e univoco entro
  tre punti. `edge_anchors` richiede pagine consecutive dello stesso formato,
  codici singoli distinti nei due blocchi e confini fisici in entrambi i
  lettori. L'ultima riga del settore deve chiudere il corpo nel 32% inferiore.
  L'apertura deve rientrare nel 32% superiore, senza sovrapposizioni e prima
  della prima intestazione. Queste fasce restringono la prova locale.
* `isolated_sectors` richiede righe datate integre, marcatori distinti e
  parole confinate nelle rispettive fasce. `date_context` confronta giorni
  e omissioni con quelli uniformi del blocco precedente, escludendo marcatori
  ripetuti. Anche con date uguali il settore autonomo rimane senza titolare.
* Per una coda testuale senza date, `tail_template` richiede il riscontro
  della descrizione completa in almeno altri due blocchi dello stesso
  originale, chiusi sulla propria pagina da un'intestazione successiva.
  Servono codici formalmente validi, singoli e univoci, riscontro di tutti i
  campi locali, identiche parole, righe e coordinate orizzontali entro tre
  punti. A parità di dicitura iniziale, una chiusura più breve, più lunga
  o diversa blocca la prova. Un blocco difettoso può costituire un veto.
* `text_link` ripete i controlli locali su copie temporanee dei due blocchi
  di lettura estesi della sola coda. Devono restare invariati identità, stato,
  intestazioni, settori e giorni. Un settore datato successivo rimane escluso.
  Questo esito riguarda esclusivamente il completamento letterale della
  descrizione. `ownership` e `verified_position` restano sempre in esame.

Tutti e sei gli indicatori usano lo stesso insieme di aperture per ruolo.
`checked` richiede l'intero insieme non vuoto. `partial` richiede almeno
dieci aperture favorevoli e almeno dieci nel complemento, altrimenti
l'esito è `review`. Non si emettono nuovi conteggi, differenze, localizzatori
o impronte di singoli casi. Nessun aggiornamento di date, posizioni, archivio
o pubblicazione. Conservare SHA, tentativo e rapporto aggregato del job
protetto. Le prove sintetiche non anticipano gli esiti sugli originali.
Per sospendere il confronto omettere il marcatore aggiuntivo.

```sh
PYTHONPATH=src python -m pytest -q tests/test_fiscal_cuneo_continuations.py tests/test_fiscal_cuneo_roles.py tests/test_fiscal_pdf_dates.py tests/test_cuneo_parser_semantics.py
```

### Riscontro visivo dei rettangoli con glifi incerti

Solo per lo stadio `glyph`, nel processo isolato si renderizzano in grigio
le pagine interessate dagli stessi byte già verificati, senza annotazioni.
`glyph_ink` richiede che le aperture segnalate coincidano per pagina, riga
e rettangoli di parola nei due lettori. Per ogni parola con glifo incerto
almeno un pixel interamente interno all'intersezione deve avere intensità
inferiore a 128 su 255 alla scala di un punto per pixel. Se la verifica è
incompleta resta `glyph`. Un tratto può appartenere alla griglia o a una
lettera vicina. Entrambi gli esiti mantengono sospesa la lettura letterale.
Nessuna immagine, coordinata o parola esce dal processo. Nessuna fonte
aggiuntiva. Per il ripristino rimuovere il confronto con PR e conservare
i rapporti già prodotti.

Per distinguere i bordi continui, `glyph_interior` richiede in **ogni**
intersezione problematica una componente scura isolata dal bordo anche in
diagonale (otto vicini), con almeno cinque pixel non tutti allineati ed
estensione di almeno tre pixel su ciascun asse. Sotto cinque pixel per lato
o sopra 4.096 pixel di area si conserva al massimo `glyph_ink`. Il confronto
usa gli stessi pixel e le due letture geometriche indipendenti. Un frammento
di griglia spezzato o un carattere adiacente può superare il filtro. Questo
non identifica il glifo, non risolve disaccordi e non modifica attribuzioni.
