# Riscontro riservato delle coppie isolate sui documenti selezionati

Per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764).
La [prova del 29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52433966400/job/162200227218)
del [primo confronto](fiscal-minimal-review.md) riguarda 1.362 delle 5.360
presenze minimizzate. Fra queste compaiono 1.178 coppie letterali isolate e
134 possibili ambiguità. I restanti motivi rimangono oscurati. La selezione
include 11 serie su 188. Le 85.088 presenze partecipano alla verifica delle
collisioni. Una coppia isolata indica solo quanto si osserva nei campi leggibili.

La [rilettura](../../scripts/fiscal_access_sources.py) misura i riscontri dei
singoli campi sulle **1.178 coppie**, senza suddivisioni territoriali. Prima
di accettare qualsiasi conteggio nuovo, riconcilia nuovamente tutte le 1.362
righe, compresi i casi esclusi e le molteplicità, sulla stessa popolazione
nazionale. Richiede il selettore, il registro e le impronte del primo confronto.
Ogni variazione richiede un altro riesame con denominatore dichiarato.

## Ingressi e riproduzione

Usare il solo job `protected-pairs` di
[National fiscal audit](../../.github/workflows/national-fiscal-audit.yml),
ambiente `evidence-archive`, sullo SHA esatto di un push su main richiesto
con `[access-sources]`. Nessun nuovo calendario o permesso. Prima di
integrarlo verificare la presenza di `_pair_outcomes` del
[riesame nazionale](../../scripts/fiscal_minimal_review.py), la coda e gli
altri lavori sullo stesso evento. Un PR verifica solo il percorso sintetico.

1. Immediatamente prima dei tre cicli fiscali creare un solo `Inputs(store)`.
   Usarlo come parametro di `fiscal_workbooks.replay`, `fiscal_remaining.replay`
   e `fiscal_final.replay`. Le altre operazioni continuano a usare lo store
   ordinario. Lasciare intatti gli eventuali errori dei lettori originari.
2. Il contenitore osserva le letture già riuscite e restituisce i byte
   originali senza sostituire una richiesta. Le 36 catture con manifest
   passano prima dal controllo della ricevuta in catalogo. Per le due serie
   esterne sono vincolate anche le [ricevute per passaggio](../../scripts/depth_receipts.json).
   I due Word di Latina passano dal controllo sul contenuto per SHA-256 e
   dai [vincoli di origine](../../scripts/depth_workbooks.py). Questa prova
   non attesta una nuova lettura delle loro ricevute di cattura.
3. Il limite complessivo dei byte trattenuti in memoria è 16 MiB, con il
   tetto di 8 MiB per risorsa e le dimensioni esatte dei file ove fissate.
   **38 ingressi** comprendono i riscontri ripetuti e le pagine di arrivo.
   Ogni copia deve avere la dimensione e l'impronta verificate. Per le
   catture con manifest devono tornare anche fonte, cattura, URL richiesto
   e risolto e giorno osservato. Per le fonti esterne si ricostruisce
   l'ordine dei collegamenti su byte locali.
4. Dopo la [rilettura delle ricevute](fiscal-receipt-details.md) e il saldo
   fiscale invocare `run(inputs, path, current, supplement)`. La sola
   diagnostica aggiuntiva non interroga il deposito, il database, Pages
   o le Prefetture. Non crea artefatti. Libera i riferimenti alle copie
   in uscita anche in caso di errore. In caso di uscita anticipata prima
   dell'invocazione chiudere il contenitore con `inputs.close()`.
   Il job mantiene le proprie operazioni storiche indipendenti.

La riproduzione richiede Python 3.13, le dipendenze del job, PyMuPDF 1.26.6,
pdfplumber 0.11.9, lxml, openpyxl e la lettura Word nativa e DocBook con
antiword. Per le prove locali usare solo dati sintetici.

```bash
PYTHONPATH=src python -m pytest -q tests/test_fiscal_access_sources.py tests/test_fiscal_minimal_review.py tests/test_fiscal_audit.py tests/test_fiscal_receipt_details.py tests/test_depth_replay.py tests/test_depth_la_spezia.py tests/test_depth_latina.py tests/test_depth_mantova.py tests/test_depth_monza.py tests/test_depth_sondrio.py tests/test_depth_varese.py tests/test_depth_vicenza.py tests/test_check_monza_observation.py
```

## Verifica materiale

| Fonte | Presenze in esame prima dell'isolamento | Riscontro richiesto |
|---|---:|---|
| [La Spezia](la-spezia-listed-2026-12-26.md) | 65 | Cella HTML, tabella e riga con intestazione esatta e sezione unica nei due lettori. Ripetizioni identiche in sezioni distinte. La pagina delle domande serve al veto. |
| [Latina](latina-applications-2026-12-25.md) | 243 | Stessa posizione fisica e colonne nei due lettori Word. Dieci intestazioni per le iscritte e una per le domande. La sola concordanza del giorno normalizzato non certifica la grafia della data. |
| [Mantova](mantova-applications-2026-12-26.md) | 266 | Stessa riga del foglio con XML e openpyxl, formule escluse. La data di istruttoria di una nuova iscrizione non vale come data della domanda. |
| [Monza e della Brianza](monza-listings-2026-12-27.md) | 165 | Pagina e riquadri PDF con due letture, verifica dei pixel nelle celle delle date. Un rinnovo non aggiunge una riga. La terza intestazione è vuota, quindi il numero serve solo per i controlli di concordanza e collisione. |
| [Sondrio](documentary-depth-2026-12-26.md) | 159 | Viste HTML distinte, due acquisizioni coincidenti e due lettori. L'eventuale ripetizione deve essere riconciliata in tutte le sezioni. La richiesta o il rinnovo non prova la data di iscrizione. |
| [Varese](documentary-depth-2026-12-26.md) | 199 | Due passaggi sui dieci PDF, impronta semantica di tutte le griglie incluse le esclusioni. Sezione, pagina e riga ricavate dalle griglie complete verificate con i riquadri disegnati. |
| [Vicenza](first-edition-review.md) | 265 | Coppia esatta del 28 dicembre, sezioni e coordinate XML riconciliate con il foglio. Le domande possono solo escludere coincidenze. Lo stato vuoto rimane vuoto. |

Il confronto richiede la stessa serie e lo stesso ruolo e conserva tutte le
occorrenze settoriali riconosciute dal lettore. Vietati il riuso della stessa
posizione, l'assegnazione per ordine delle righe selezionate e qualsiasi
trasferimento di campi tra ruoli o edizioni. La posizione rimane solo in
memoria. Il risultato non aggiunge localizzazioni all'archivio longitudinale.

## Lettura del risultato

Richiedere un job riuscito sullo SHA atteso con saldo fiscale completo,
`status=compared`, `verified_series=11`, `inputs=38`, `rows=1362`,
`isolated=1178`, `publication_approved=false` e `recoverable_cards=null`.
Le misure in `coverage` hanno lo stesso denominatore di 1.178 osservazioni
e si sovrappongono. Non sommarle.

| Misura | Evidenza minima per il numeratore |
|---|---|
| `position_and_role` | Posizione materiale riprodotta con il ruolo dell'elenco o le date e i campi che lo distinguono nel documento congiunto. |
| `same_pair` | Denominazione e numero concordanti nelle letture e nelle ripetizioni, con la sola gestione degli spazi prevista dai lettori. |
| `explicit_form` | Coppia concordante e forma univoca secondo il lettore delle denominazioni, anche per società di persone. |
| `corporate_form` | I due controlli di forma concordano su SRL, SRLS, SPA, SCARL o cooperativa. Nome invariato, senza nota separata né forma breve. |
| `fiscal_heading` | Intestazione fiscale riconosciuta. Una colonna combinata non permette di assegnare il tipo o la titolarità. |
| `event_date` | Data letterale della domanda o dell'iscrizione nella colonna pertinente. Nessuna sostituzione con osservazione, istruttoria, rinnovo o scadenza. |
| `literal_status` | Dicitura esplicita concordante nel campo dedicato riconosciuto del documento. Il solo ruolo o una cella vuota non bastano. |
| `joint_documentary` | Compresenza di posizione, ruolo, coppia concordante, forma societaria concordante, intestazione fiscale e data pertinente. |
| `joint_with_status` | Stesso insieme di campi e dicitura di stato esplicita. |

Prima di mostrare un marginale si controllano tutte le combinazioni dei
campi già mostrati e del nuovo campo. Oscurare il marginale se una cella
positiva o il complemento scende sotto dieci. Proteggere anche le serie
oscurate nel confronto precedente, senza isolare una singola serie in una
combinazione. `null` non equivale a zero. Non esporre righe, posizioni,
chiavi individuali, ripartizioni per territorio o per stato, dettagli
delle ambiguità o messaggi di eccezione.

Per `held_baseline` riesaminare selettore, saldi e collisioni. Per
`held_sources` verificare separatamente il transito dei byte, i controlli
dei lettori e la corrispondenza delle posizioni. Le altre fonti vengono
ancora verificate. Non mostrare margini incompleti che potrebbero essere
sottratti da una prova successiva. Per `held_fields` controllare le regole
e il saldo nazionale senza abbassare le soglie. Per ritirare la diagnostica
rimuovere l'innesto con PR e preservare la prova precedente.

## Perimetro minimo di un eventuale riesame

La conta dei campi non misura schede ammissibili. Conservare le minimizzate.
Per una futura proposta, verificare prima se sia sufficiente un rinvio alla
fonte ufficiale. Altrimenti valutare solo denominazione letterale, autorità,
ruolo documentale, giorno di osservazione esplicitamente qualificato e URL,
con prova privata dell'esatta riga. Escludere codici, date individuali, sedi,
note, riferimenti personali ulteriori e collegamenti longitudinali. Neppure
un riscontro completo dei campi attesta identità fiscale, forma giuridica
effettiva, pendenza attuale o iscrizione in vigore.

Richiedere una [valutazione di riuso](../publication/valutazione-riuso.md)
per quelle precise edizioni, separando domande e iscrizioni, rischio di
indicizzazione dei nomi personali, canali, durata, rettifica ed eventuale
riduzione del perimetro. Riesaminare il conflitto con le schede già ammesse
e la sostituzione delle minime una sola volta. Le
[decisioni societarie](../publication/societa/README.md) non si trasferiscono
a questi documenti. Ogni derivato individuale richiede una decisione distinta.

## Recupero dei campi fiscali dalle intestazioni

Per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759)
e [#765](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/765)
riusare le 38 letture della [prova protetta](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52491565547/job/162390773956).
Il messaggio del push di integrazione in `main` deve contenere soltanto
i due marcatori `[access-sources] [documentary-columns]`. Dopo il riscontro
nazionale, prima di liberare gli originali, il job `protected-pairs` richiede
la corrispondenza esatta del riepilogo oscurato precedente. Non suddividere
le 1.178 coppie isolate in base ai nuovi esiti fiscali.

| Fonte | Presenze esaminate | Prova di colonna |
|---|---:|---|
| La Spezia | 65 | Terza colonna di ogni tabella HTML ammessa, «Partita IVA» |
| Latina | 41 iscritte e 202 domande | Due DOC, intestazioni locali delle dieci sezioni e tabella delle domande |
| Mantova | 222 iscritte e 44 domande | Colonna O del foglio congiunto, intestazione mista |
| Sondrio | 132 iscritte e 27 domande | Quarta e quinta colonna delle rispettive tabelle, intestazioni miste |
| Varese | 199 | Quinta colonna, «Cod. fisc», in ciascuna pagina PDF, comprese le ricorrenze tra sezioni |
| Vicenza | 265 | Intestazioni locali nelle dieci sezioni del foglio delle iscritte. Le domande non hanno colonna fiscale |
| Monza e della Brianza | 116 iscritte e 49 domande | Colonna senza intestazione, esclusa dal recupero |

Per Latina l’indice di acquisizione `506e681e` documenta le medesime
impronte e dimensioni il 26 dicembre per le iscritte e il 25 per le
domande. Il [recupero](../../scripts/fiscal_access_columns.py) richiede
la prima copia corrispondente di ogni giorno UTC e verifica entrambi
i manifesti e le ricevute nel catalogo contro i byte già letti. Non
cambia la prova storica sui soli contenuti usata per la consultazione.

Le nove serie con intestazione contano 1.197 presenze. L'unità è la
presenza selezionata. Conservare tutte le occorrenze fisiche in una
stessa voce. Nell'oggetto privato, `document` è l'indice a partire da zero
nell'elenco ordinato degli originali della Prefettura. `group` conserva
il numero di tabella, pagina o sezione, se presente. Riga, colonna e riga
di testata partono da uno. La cifra iniziale di un codice resta parte
della stringa. Non conservare denominazioni, stati o date individuali
in questo prodotto. L'intestazione mista rimane senza attribuzione di tipo.

Usare il saldo `Documentary columns` solo se il job riesce con
`retained_private` e la rilettura integrale per SHA-256. Le voci
`added_cf`, `added_vat` e `untyped` devono chiudere a 1.197. Si misura
una nuova struttura di valori già leggibili. La variazione di presenze
con numero valido è zero. Non sommare questi valori a quelli delle altre
edizioni, né modificare la selezione, i giudizi di riservatezza o
l'indice pubblico. La scrittura condizionata riusa il medesimo oggetto
a parità di contenuto. Per fermare il passaggio omettere il marcatore
aggiuntivo. Conservare le prove già depositate.
