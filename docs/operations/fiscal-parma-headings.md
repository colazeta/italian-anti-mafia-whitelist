# Parma · Dicitura e confini delle intestazioni nei quattro PDF

Il [job 162312285455](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52467907917/job/162312285455)
della [PR #1051](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/1051)
ha riprodotto il [confronto delle due popolazioni](parma-population.md)
di [#1030](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52442121810/job/162227469908).
Sulle intestazioni riconosciute in ciascun PDF i lettori concordavano
sulle prime cinque etichette. La sesta è rimasta da verificare nei due
allegati selezionati, nelle domande candidate e su parte delle iscritte
candidate. In queste ultime, la ricerca di parole chiave di #1030 trovava
anche intestazioni sospese per la lettura delle caselle. Questo indizio
giustifica un controllo della forma e dei bordi del testo.

| Originale | Pagine | Tabelle | Righe in griglia | Righe di sezione esaminate | Righe con sei etichette e campi confermati da #1051 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Selezione, collegamento iscritte | 29 | 30 | 1.936 | 1.893 | 0 |
| Selezione, collegamento domande | 29 | 30 | 1.936 | 1.893 | 0 |
| Candidato, collegamento iscritte | 21 | 21 | 1.229 | 1.201 | 57 |
| Candidato, collegamento domande | 28 | 29 | 1.801 | 1.766 | 0 |

Il totale di 6.753 riguarda i riscontri fisici sui quattro file. Nella
selezione storica le due proiezioni coincidono e i gruppi si contano una
sola volta. Resta in vigore `MIXED_SCOPE_REQUIRES_POPULATION_REVIEW`.
La data ufficiale della coppia candidata rimane da documentare.

## Esecuzione privata

Nel job `review-914` usare un'unica occorrenza di `[parma-headings]`
separata da spazi nel messaggio del push a `main`. Il controllo è compatibile
con prove su altri originali come Cuneo e Prato. Evitare `[parma-columns]`
e `[population-links]` che ripeterebbero le stesse letture. Sono richiesti
l'ambiente `evidence-archive`, il consueto accesso in sola lettura,
Python 3.13 con gli extra `publication,storage,database`, PyMuPDF 1.26.6
e Poppler con `pdftotext`.

```sh
PYTHONPATH=src:scripts python scripts/fiscal_parma_headings.py
```

[Il comando](../../scripts/fiscal_parma_headings.py) verifica repository,
job, evento, ramo, messaggio e SHA di checkout prima di configurare il deposito.
Le due pagine istituzionali archiviate e i quattro PDF sono acquisiti una
sola volta, per 5.582.754 byte. Si verificano le impronte del descrittore
`_PAIRS`, lunghezze e SHA-256. Nessuna nuova richiesta alle fonti.
Il figlio isolato riceve i sei oggetti su standard input senza credenziali,
con limiti di 2 GiB, 300 secondi di CPU e 360 secondi trascorsi. Il lettore
precedente consuma ciascun oggetto una sola volta dalla memoria.

Con l'osservatore di [#1051](../../scripts/fiscal_parma_columns.py)
si riusano le stesse griglie. Prima di ogni approfondimento servono
l'intera prova di #1030 e l'impronta `original._digest(parma_columns)`
`837fe254df0f565163d0c6efa67001811c89b4a31fb8df51dd1b2806f8ba70fb`
del commit `4a87231c871f8f7a1d6b9767b3d7a2109727c343`.
Una differenza, una copia incompleta, un lettore indisponibile o un
risultato fuori schema interrompono il comando senza risultati parziali.

## Come interpretare il rapporto

Il rapporto `parma_headings` separa i quattro documenti. Le misure usano
denominatori distinti e non attribuiscono alcun atto alle singole posizioni.

* **Intestazioni di #1051.** `label_1` fino a `label_6` verificano
  separatamente sezione, denominazione, sede, campo fiscale e le due
  diciture finali. Le parole di Poppler devono essere confinate nelle
  caselle e riprodurre le letture di pdfplumber e PyMuPDF. I bordi della
  griglia sono quelli di pdfplumber. `fifth_type` riguarda la quinta
  etichetta. `labels_profile` richiede tutte e sei, con ultime due
  coerenti. I tipi ammessi sono iscrizione con scadenza oppure domanda
  con esito. Il nome del PDF e il contenuto delle righe restano esclusi
  dalla scelta del tipo.
* **Seste etichette sospese da #1051.** `sixth_term` classifica la sola
  menzione lessicale concorde tra i primi due lettori. `sixth_form`
  distingue testo semplice, a capo, marcato, numerato, vuoto o danneggiato.
  `sixth_readback` distingue conferma, bordo, spazi, divergenza e glifi.
  `extension` segnala caselle aggiuntive, vuote, aperte oppure contenenti
  altra dicitura. `sixth_edges` confronta il bordo della sesta casella
  con quello della riga sottostante, distinguendo estensione su più colonne,
  suddivisione, scarto o confronto impossibile. Solo `sixth_type` richiede
  la dicitura intera in un vocabolario chiuso e tre letture concordi.
  Annotazioni, richiami numerati e glifi mancanti non vengono rimossi.
* **Inizi dei blocchi.** `block_source` distingue la riga singola, le
  etichette su due o tre righe contigue, le celle fuse o suddivise, i
  frammenti disgiunti, i riscontri parziali o esterni e le ambiguità.
  Una dicitura su più righe richiede rettangoli allineati, parole intere
  e almeno una colonna che continui esplicitamente tra le righe. Le celle
  unite fuori asse o frammenti senza questa prova restano sospesi.
  Se la tabella comincia con una riga di sezione, `outside_band` verifica
  con PyMuPDF e Poppler la fascia immediatamente sopra la griglia, per
  al massimo 60 punti e senza invadere la tabella precedente. Una dicitura
  esterna rimane un segnale a parte. L'assenza riguarda solo la fascia letta.
* **Tutte le righe esaminate da #1051.** Il confronto precedente deve
  avere già confermato geometria e testo di ogni riga nei primi due motori.
  `physical_rows` aggiunge le parole di Poppler nelle ultime due colonne.
  `body_form` registra le sole forme uniformi data e data oppure data e testo,
  verificando il calendario. Una data numerica inserita nel testo della
  sesta colonna sospende la compatibilità. `document_axes` confronta ogni riga con tutti
  i riferimenti geometrici disponibili nello stesso PDF, anche se la sesta
  etichetta è incompleta. `local_axes` richiede invece il contesto contiguo
  della stessa tabella. `local_labels` aggiunge le sei diciture locali
  coerenti. `compatible_rows` verifica inoltre i sei campi valorizzati,
  il marcatore di sezione, la lettura fisica e il tipo delle due celle
  finali. La tolleranza sui bordi è di mezzo punto. Interruzioni, scarti
  o cambi di tabella impediscono di ereditare le intestazioni.

Un valore descrittivo richiede uniformità nella popolazione indicata.
`checked` richiede il riscontro sull'intero insieme non vuoto. `partial`
richiede almeno dieci unità favorevoli e almeno dieci nel complemento.
Gli esiti incerti e quelli oscurati confluiscono in `review`.
Il rapporto esclude nuovi conteggi, testi di cella, coordinate e impronte
individuali. Conservare SHA, tentativo e rapporto aggregato. I test sintetici
non attestano un esito sugli originali.

```sh
PYTHONPATH=src python -m pytest -q tests/test_fiscal_parma_headings.py tests/test_fiscal_parma_columns.py tests/test_fiscal_parma_population.py tests/test_parma_nov13_source.py
```

Per sospendere il controllo omettere il marcatore. Un ripristino del codice
richiede una PR. Non cambiano le assegnazioni di data o di stato, la
selezione, i permessi di riuso, il deposito, PostgreSQL o la pubblicazione.
