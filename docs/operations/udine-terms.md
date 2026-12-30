# Udine, verifica delle denominazioni nelle celle intere · #765

Il [riscontro di #1039](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52449446110/job/162251667501)
su `b3c62f86ab5ccf3021fc8e4d44e86f96dfe91230` ha lasciato in sospeso
le [363 discordanze di Udine](udine-grid.md). Il solo gruppo esplicito
`other_name_text/ambiguous` conta 252 occorrenze. I restanti 111 casi
rimangono raggruppati ed esclusi dal nuovo esame. Le 2.520 coppie già
riscontrate e le 17 sospensioni iniziali restano immutate.

Il [lettore in sola lettura](../../scripts/fiscal_udine_terms.py) riproduce
la selezione delle 47 chiavi e dei 13 rifiuti di `52421045221-1`. Riusa
i byte delle sole due letture verificate per le posizioni 2.4 e 2.5
(66 e 64 pagine) e controlla le [due prove conservate](current-hold-recovery.md).
Prima del nuovo confronto esige che coincidano l'impronta di tutte le misure
di #1039 e quella dell'intero riepilogo, compresi gruppi e veti. Un errore
su una delle due versioni blocca il risultato complessivo.

## Ipotesi verificabile

La [verifica di settembre](../sources/udine-operational-check-2026-09-10.md)
documenta un elenco senza bordi. Serve come riferimento per il metodo.
Date, popolazioni ed eccezioni di quella verifica valgono per i suoi documenti.
Nel [lettore della fonte](../../src/white_list_archive/parsers/udine_positioned.py)
la fascia di una riga comincia 3,5 punti prima della quota dell'identificativo.
La riga precedente può proseguire fino a 0,6 punti prima della medesima quota.
L'intervallo comune può quindi misurare 2,9 punti. Una diversa metrica
del carattere può far leggere a Poppler l'inizio della denominazione seguente
anche nella riga precedente. Un PDF sintetico riproduce questo caso. La sua
frequenza nei due originali richiede la prova protetta.

1. Ricavare separatamente gli ancoraggi da pdfplumber, da Poppler con
   `-bbox` e da Poppler con `-raw -bbox`. Quest'ultimo verifica la segmentazione
   usando lo stesso motore. Confrontare le posizioni fisiche nei due versi,
   con un solo risultato entro tre punti. Accorciare la fascia al più fino
   all'inizio della successiva. Conservare senza variazioni testo e rettangoli
   originari di denominazione, sede, codice e due date.
2. Esigere firme, parole e rettangoli univoci, un solo codice letterale valido
   e date di calendario valide in ordine. Richiedere i cinque campi identici
   e disgiunti, con sovrapposizione fra lettori e scarto massimo di tre punti
   per ogni bordo. Separare le celle intere solo negli spazi fra rettangoli,
   senza omettere il testo intermedio.
3. Rileggere le celle intere con PDFium e PyMuPDF e i rettangoli interni
   anche con PDFium. Esigere il testo esatto con il trattamento degli spazi
   già in uso. Per ogni carattere diverso dallo spazio richiedere un solo
   glifo di uguale valore nei due motori con origine entro 0,1 punti per asse.
   Glifi invisibili, duplicati, generati, legature e problemi di codifica
   impediscono il riscontro. Nessuna correzione, ricostruzione o unione.
4. Verificare che ogni parola in eccedenza sia letta una sola volta nella
   denominazione seguente, alla stessa posizione negli altri flussi. Ripetere
   il controllo delle cinque celle intere anche sulla riga adiacente.
   Solo `next_row_overlap/exact` dà un riscontro aggiuntivo. Le divergenze
   residue, comprese `native_only_poppler` e `native_only_raw`, restano sospese.

Restano i limiti ordinari di 2.500.000 byte e 150 pagine e quelli diagnostici
di 8.000.000 byte e 400 pagine sui due documenti vincolati. Sono richiesti
indice PDFium valido, assenza di riparazioni PyMuPDF e pagine senza rotazione
con dimensioni concordi entro 0,25 punti. Restano i massimi di 20.000 parole
e 250.000 caratteri per pagina e di 50.000.000 byte per l'XML di Poppler.

## Esecuzione e lettura

Il comando `PYTHONPATH=src:scripts python scripts/fiscal_udine_terms.py`
richiede il job protetto `review-914`, il marcatore isolato `[udine-terms]`
una sola volta nel push su `main` del repository ufficiale e la coincidenza
di evento, `GITHUB_SHA`, `HEAD` e `origin/main`. Servono cronologia completa,
dipendenze del job, `pdftotext` e PyMuPDF 1.26.6. `run(store)` legge dal
deposito riservato. Nessun contatto con le fonti o accesso SQL.

Il solo riepilogo `udine_terms_52421045221` riporta revisione, prova precedente
e impronta complessiva. Verificare `disputed = 363`, `carried_pooled = 111`,
`inspected = 252`, `previous_verified = 2520` e `original_holds = 17`.
Vale `exact + pending = 252`. Se uno dei saldi è tra uno e nove, entrambi
restano nulli e `combined` mostra soltanto le cause riunite. Il raggruppamento
oscura anche i piccoli residui ricavabili per differenza. Nessun dettaglio
per pagina o soggetto. `writes = promotions = bindings = approvals = 0`.
Un riscontro resta in memoria e riguarda un'occorrenza fisica. Rimangono
aperti identità, tipo fiscale, edizione e appartenenza alla serie.

In caso di `unavailable` e uscita 1 verificare le prove originarie e ripetere
sullo stesso perimetro. Per il ripristino omettere il marcatore o rimuovere
il controllo tramite PR verificata. In #765 e #808 registrare soltanto
revisioni, job e saldi aggregati. Prove locali con PDF sintetici.

```sh
PYTHONPATH=src:scripts python -m pytest -q tests/test_fiscal_udine_terms.py \
  tests/test_fiscal_udine_grid.py tests/test_recover_current_holds.py \
  tests/test_current_holds.py tests/test_recover_candidate_cells.py \
  tests/test_udine_parser_semantics.py
```

## Udine, separazione visibile delle due righe

Nel [job 162297685826 di #1048](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52463455539/job/162297685826)
su `237951c047428ea4a8c0e305ef1388351d5664cf` il riscontro precedente
ha dato zero conferme e 252 sospensioni. Nei 235 casi espliciti classificati
`next_row_overlap`, il primo ostacolo riguardava 138 volte il bordo verticale
della fascia, 60 la rilettura di PyMuPDF e 37 il confronto con Poppler.
Le altre 17 osservazioni di questo esame rimangono raggruppate. Sono distinte
dalle 17 sospensioni iniziali. Le 111 occorrenze escluse restano tali.

Il [confronto aggiuntivo](../../scripts/fiscal_udine_overlap.py) ripete
`#1039` e `#1048` sulle due copie verificate in memoria. Richiede un unico
prelievo per ogni oggetto, comprese le due prove conservate. Prima della
nuova misura vincola l'intero riepilogo di #1048, inclusa la revisione,
all'impronta `2f2c35558fe336ac80feff350ad2cd8ac2b3911fd349081e7dd161f54e3dc766`
e le misure all'impronta `81c69ab1e0bdd09c4b7eed710bb76b239f1dd66b71d70e43ba9531acbf489d19`.
Il nuovo esame usa tutte le stesse 252 posizioni senza ricavare sottogruppi
dal residuo oscurato. Il risultato originale rimane in `previous`.

Un carattere ha una casella tipografica che può estendersi oltre la parte
visibile del segno. Per accertare se l'inchiostro delle righe contigue è
davvero separato, la prova richiede tutti i riscontri seguenti.

1. Ritrovare i rettangoli originari e due righe consecutive negli stessi
   tre flussi. Confermare in entrambi i versi gli ancoraggi, l'univocità
   di parole, firme e rettangoli, i cinque campi letterali e le due date
   valide in ordine su entrambe le righe. Rimangono i limiti di tre punti
   per i bordi e di 0,1 punti per asse per l'origine di ciascun glifo.
   L'unico ostacolo geometrico riesaminabile nella fascia è quello verticale.
   Ogni parola aggiuntiva deve appartenere una sola volta alla denominazione
   seguente e risultare nella stessa posizione anche negli altri flussi.
2. Misurare i contorni di ciascun carattere con PDFium e PyMuPDF in modalità
   di misura precisa. Verificare sull'intera pagina che nessun altro contorno
   entri nelle due righe. Scegliere una sola separazione nello spazio comune
   consentito dagli intervalli originari, dai contorni e dalle posizioni delle
   parole. Nessun tentativo alternativo in funzione del testo ottenuto.
3. Rileggere tutte le celle con entrambi i motori e i rettangoli originari
   anche con PDFium. Per la sola rilettura letterale PyMuPDF mantiene le due
   righe intere con tre punti di margine esterno. Verificare tutte le partizioni
   e la corrispondenza biunivoca dei glifi. Un elemento grafico sovrapposto
   al testo, un'annotazione o un campo interattivo nella zona impedisce la prova.
4. Renderizzare in memoria la striscia con i due motori a 576 dpi.
   Richiedere uno spazio interamente bianco largo almeno mezzo punto
   su tutti i separatori orizzontali e verticali. Esigere pixel visibili
   per ogni glifo ed escludere inchiostro estraneo nei due raster.
   Il controllo dei soli pixel residui concede due pixel per l'antialiasing.
   Lo spazio bianco è verificato separatamente, senza tolleranza di colore.
   Limite di dieci milioni di pixel per striscia. Nessuna immagine salvata.

Nel job `review-914` usare una sola volta il marcatore isolato
`[udine-overlap]` su `main` e il comando seguente con gli stessi prerequisiti
e permessi di lettura. Evitare nello stesso push `[udine-terms]` e
`[udine-grid]`, già riprodotti dal comando. L'esecuzione è legata all'evento
di push e non ha una pianificazione.

```sh
PYTHONPATH=src:scripts python scripts/fiscal_udine_overlap.py
```

Il solo riepilogo `udine_overlap_52421045221` riporta il job precedente,
`previous`, la revisione corrente e una nuova impronta complessiva.
Verificare `inspected = 252`, `exact + pending = 252` quando visibili,
e `writes = promotions = bindings = approvals = 0`. I saldi sono entrambi
nulli se le conferme sono da 1 a 9, se la differenza dai 235 casi espliciti
è compresa tra 1 e 9 o se il totale oltrepassa 235. Quest'ultimo caso
renderebbe deducibile la partecipazione del gruppo oscurato. Nessuna nuova
ripartizione per documento, pagina, motivo o posizione. Le conferme restano
riscontri fisici in memoria. Non modificano sospensioni, denominazioni,
attribuzioni fiscali, pubblicazione o stato delle edizioni.

Il job dura al massimo 20 minuti. Il comando controlla un budget complessivo
di 900 secondi e di 60 secondi per documento aggiuntivo. Restano i timeout
originari dei sottoprocessi. Una misura incompleta, una scadenza superata
o un'impronta discordante comportano `unavailable` e uscita 1 per entrambi
i documenti. Omettere il marcatore per sospendere le verifiche successive.
Per il ritiro del controllo usare una PR verificata. In #765 e #808
riportare solo i saldi consentiti, il job e le revisioni.

I [test locali](../../tests/test_fiscal_udine_overlap.py) includono PDF
sintetici con bordi nominali sovrapposti, testo realmente interferente,
cancellazioni parziali e un caso con diversa metrica simulata di Poppler.
Il secondo comando esegue a parte la prova di carico riproducibile con
66 e 64 pagine sintetiche da 22 righe, 126 posizioni per documento.
Misura la lettura di #1048 e quella nuova. Esclude deposito, riproduzione
di #1039 e preparazione del job. Gli esiti sugli originali richiedono
la prova protetta.

```sh
PYTHONPATH=src:scripts python -m pytest -q tests/test_fiscal_udine_overlap.py \
  tests/test_fiscal_udine_terms.py tests/test_fiscal_udine_grid.py
PYTHONPATH=src:scripts:tests python -c \
  "from test_fiscal_udine_overlap import synthetic_load; synthetic_load()"
```
