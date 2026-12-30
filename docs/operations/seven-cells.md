# Confronto delle celle ancora aperte in #1043

La [prova protetta del job 162273700320](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52456138917/job/162273700320)
ha riprodotto le [cinque coppie con griglia](seven-populations.md).
Quattro documenti hanno `cells=review`. Fra i documenti con posizioni lette,
tre hanno `identity=review`. L'unione comprende cinque PDF. Le domande di
Catanzaro sono ferme all'intestazione e non hanno posizioni confrontabili
nella lettura originaria.

| Originale | Pagine / righe fisiche di #993 | Celle | Identità | Che cosa resta da distinguere |
| --- | ---: | --- | --- | --- |
| Messina domande | 4 / 213 | Aperte | Aperta | Differenze di lettura, confini della griglia e tabella sovrapposta. Il censimento identificativi era concorde. |
| Foggia iscritte | 24 / 488 | Aperte | Verificata | L'intestazione dello stato non è univoca. Una colonna senza destinazione può bloccare le celle. |
| Foggia domande | 42 / 852 | Aperte | Aperta | Il titolo delle colonne era verificato. Restano da separare testo, geometria e attribuzione degli identificativi. |
| Catanzaro iscritte | 86 / 1.713 | Verificate | Aperta | Un campo d'identità vuoto o una diversa suddivisione in identificativi può coesistere con celle concordi. |
| Catanzaro domande | 37 / 289 | Senza posizioni | Senza posizioni | `header_application` impedisce al lettore originario di delimitare l'insieme da confrontare. |

Le 193 pagine e 3.555 righe fisiche descrivono le griglie. Non autorizzano
una conta di soggetti, un accorpamento tra settori o una deduzione di date.
Le cause nella tabella sono ipotesi da discriminare col confronto supplementare.

## Riproduzione e vincoli

Nel job protetto `review-914` usare il solo marcatore `[seven-cells]` una volta
su push a `main`, dopo i preliminari di #1043. Servono Poppler, le dipendenze
di #1043, PyMuPDF 1.26.6 da [tests/requirements-pdf.txt](../../tests/requirements-pdf.txt)
e accesso in sola lettura alle medesime ricevute.

```sh
PYTHONPATH=src:scripts python scripts/fiscal_seven_positions.py --cells
```

[Il comando](../../scripts/fiscal_seven_positions.py) verifica repository,
job, evento e coincidenza fra revisione dell'evento, `GITHUB_SHA` e checkout.
La revisione corrente è verificata separatamente dalle impronte documentali.
Restano fissi il catalogo, l'indice, le ricevute e le griglie di tutte le
dieci copie secondo [la procedura originaria](seven-populations.md).
Non si usano fonti correnti o correzioni delle edizioni sostituite.

Il primo rapporto `seven_positions_review` mantiene lo schema e le decisioni
di #1043. Per emettere `seven_cells_review` si richiede che l'intero oggetto
JSON del primo rapporto, compresi i cinque controlli fuori bersaglio, le
separazioni tra ruoli e i contatori a zero, restituisca con `digest` l'impronta
`e0e87c175ec7989ffb65f1b3439264aeb5820d36dc583d6e68aff729774676dc`.
Non si esclude alcun campo. Il confronto aggiuntivo richiede i cinque riscontri,
le stesse pagine e tutte le righe censite. Un esito tecnico mancante o
un'incoerenza blocca il supplemento con `unavailable` e uscita non nulla.
Un disaccordo documentato fra lettori è invece un esito della prova.

[Il lettore](../../scripts/fiscal_seven_rows.py) inoltra le pagine già
esaminate da pdfplumber e Poppler all'[osservatore](../../scripts/fiscal_seven_cells.py)
solo con l'opzione dedicata. PyMuPDF apre i byte già in memoria una volta
per PDF interessato nel medesimo processo isolato. Restano i limiti di
tempo, memoria e dimensione di #1043. Non si aggiungono accessi al deposito.
Il percorso `[seven-positions]` rimane disponibile senza l'opzione.

## Come leggere il supplemento

- `untyped` distingue colonne con testo senza destinazione nel titolo
  (`heading`), nel corpo (`body`), in entrambi o in nessuno dei due.
  `readback` separa testo discordante dopo la rimozione dei soli spazi
  bianchi, assenza del rettangolo di un campo mappato o entrambe le cause.
  Questi due segnali devono spiegare esattamente il controllo `cells`.
- `name`, `office` e `identifier` riproducono il controllo di identità
  originario per campo. Un rettangolo assente, un valore vuoto, una
  differenza di testo o identificativi segmentati diversamente mantengono
  aperta l'identità. `unread` indica assenza di confronto possibile.
- `basis=positions` usa le posizioni originarie. Solo per le domande
  illeggibili di Catanzaro si tenta un confronto separato su cinque colonne
  della stessa tabella e pagina. Servono titoli concordi e distinti per
  denominazione, sede, identificativo e attività. `four_columns` lascia
  l'altra colonna senza interpretazione. `date_caption` richiede anche
  una dicitura esplicita di data della domanda, istanza o richiesta secondo
  `DATE_CAPTION`. È un segnale dei primi due lettori sul titolo. Non verifica
  il calendario delle celle. Una nuova intestazione invalida la precedente.
  Il marcatore isolato con asterisco vale soltanto nella colonna identificativa
  allineata. La prova non aggiunge posizioni al registro originario.
- `coverage=enumerated` indica che la verifica ha considerato i corpi
  e distinto le righe strutturali senza lasciare righe irrisolte o pagine
  senza corpi. `partial` segnala tali residui. La copertura delle righe
  resta distinta dalla qualità del testo e dalla geometria.
- `third_name`, `third_office`, `third_identifier` e `third_other`
  confrontano le tre trascrizioni nelle sole colonne esplicite. Si esigono
  la stessa cornice di pagina, titolo confermato, allineamento orizzontale,
  altezza della singola riga e assenza di intersezioni con altre celle o
  parole a cavallo dei bordi. La griglia è condivisa. La terza lettura
  è indipendente nell'estrazione delle parole. `literal` riguarda i testi
  prodotti dai lettori, inclusi gli spazi ricostruiti, senza attestare
  quali spazi siano stampati. `spacing` indica accordo solo eliminando
  gli spazi bianchi. `first_only` e `second_only` indicano concordanza
  del testo compatto di PyMuPDF con il solo pdfplumber o il solo Poppler.
  `third_differs` e `all_differ` mantengono evidenti le altre divergenze.
  Nessun accordo a maggioranza modifica un valore.
- `geometry` riassume confini mancanti o disallineati, sovrapposizioni e
  parole a cavallo. `transcripts` riassume separatamente i riscontri sui
  campi con confini validi, incluso l'eventuale disaccordo sul titolo.
  `mixed` conserva la presenza di cause diverse senza ripartire i soggetti.
- `miner_census`, `poppler_census` e `third_census` verificano le occorrenze
  di identificativi sull'intera pagina attribuendo il centro della parola
  a un solo rettangolo. Distinguono parole esterne, attribuzione multipla,
  molteplicità discordanti e scambi fra righe a totale invariato. Si
  conservano ripetizioni e omocodie. I primi due censimenti devono
  riprodurre `identifiers` quando #1043 ha letto posizioni. Il controllo
  non attesta validità fiscale, unicità di un soggetto o corrispondenza
  delle date laterali di Messina.

I soli esiti documentali ammessi sono codici chiusi. Non si esportano
testi, riferimenti di riga, coordinate, impronte individuali, numeri di
posizioni, suddivisioni o allegati. Conservare il collegamento al job e
la revisione sottoposta a verifica. Nessun risultato assegna un'edizione,
approva dati, cambia quarantene, autorizza riuso, scritture o pubblicazione.

Le prove locali usano esclusivamente dati sintetici.

```sh
PYTHONPATH=src python -m pytest -q tests/test_fiscal_seven_positions.py tests/test_fiscal_seven_cells.py
```

Per interrompere il confronto supplementare è sufficiente tornare al comando
di #1043 senza `--cells` con il marcatore dedicato a quella prova.
