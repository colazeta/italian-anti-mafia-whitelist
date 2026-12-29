# Candidature documentali di Benevento e Roma

Il [job 162251667501, tentativo 1](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52449446110/job/162251667501)
di [#1039](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/1039)
su `b3c62f86ab5ccf3021fc8e4d44e86f96dfe91230` ha confrontato gli originali
selezionati con i candidati, ruolo per ruolo. La [prova sulle date](pdf-dates.md)
ha attestato per entrambe le autorità un segnale successivo, concorde fra i
due ruoli, e contenuti differenti. Il riepilogo precedente non contiene il
giorno esatto. L'Aquila e Asti rimangono esclusi per insufficienza di prove
su almeno un ruolo.

| Coppia | Precedente | Origine del nuovo segnale | Prime acquisizioni | Pagine candidate iscritte / domande |
| --- | --- | --- | --- | ---: |
| [Benevento](../sources/benevento-operational-check-2026-09-10.md) | 31 agosto 2026 | Collegamenti visibili sulle due pagine istituzionali | 19 dicembre 2026 | 70 / 15 |
| [Roma](../sources/roma-operational-check-2026-09-15.md) | 14 settembre 2026 | Data e ora nel margine di ogni pagina PDF | 24 dicembre 2026 | 171 / 150 |

Il 21 e il 25 dicembre identificano le coorti. Il 19 e il 24 dicembre sono
limiti temporali per il giorno documentale ricavati dalla cronologia dei
byte esatti. Nessuno di questi riferimenti assegna una data all'edizione.

## Riscontro protetto

Eseguire `python scripts/fiscal_dated_candidates.py` nel job `review-914` per
un push a `main` con il solo marcatore pertinente `[dated-candidates]`
presente una volta. Si applicano i normali controlli del job sul codice
e sulla provenienza del push. Servono Poppler, le dipendenze di pubblicazione,
lettura delle ricevute e i due oggetti git già usati dalla prova precedente.

- [fiscal_dated_candidates.py](../../scripts/fiscal_dated_candidates.py)
  vincola la versione del modulo della prova precedente e riutilizza i
  suoi controlli su catalogo `04fa147cfc248882edd99177442c2d353bc51614`,
  indice robot `506e681e4b7ac85ac57ede4c2845612c982216d1`, autorità, registro,
  ruoli e terne di URL, dimensioni e SHA-256. La funzione
  `verify_date_review(report)` consente di verificare offline l'oggetto
  `pdf_dates_review` del job indicato sopra. Il suo SHA-256 è
  `b8e5c8c15fe14e2796d8630d8827256263d1db1fd8570fbc5bafd8f6cc55d41e`,
  calcolato sul JSON con chiavi ordinate e separatori compatti. Il nuovo job
  usa la prova registrata senza scaricare il log né rileggere i quattro PDF
  precedenti.
- Si rileggono quattro pagine HTML e quattro PDF candidati con verifica di
  manifesti, ricevute e byte. Ogni coppia passa in un processo isolato con
  ambiente minimo e limiti di memoria, tempo e dimensione. Si riesamina
  ogni collegamento visibile. Per Benevento occorre la dicitura completa
  «al giorno» corrispondente al ruolo. Per Roma devono concordare
  pdfplumber e Poppler su tutte le 321 pagine, secondo la regola del margine
  già verificata rispetto a settembre. Una sola data di calendario deve
  ricorrere accanto all'unico orologio nella fascia attesa di ciascuna pagina.
- [fiscal_dated_positions.py](../../scripts/fiscal_dated_positions.py)
  usa le funzioni dei lettori posizionali senza variare le loro impronte,
  i limiti delle edizioni approvate o gli elenchi delle eccezioni storiche.
  Per Roma confronta l'inizio di riga ricavato dalla denominazione con
  quello trovato indipendentemente nella colonna identificativa. Per
  Benevento conserva i limiti della tabella di pdfplumber e individua
  nuovamente le date nelle parole di Poppler. Una fascia può comprendere
  più osservazioni. I campi si confrontano solo su corrispondenze geometriche
  reciproche e univoche, senza ricucire righe o documenti.

## Come utilizzare il resoconto

`dated_candidates_review` mostra il giorno documentale solo se i due ruoli
hanno un unico giorno verificato, successivo al precedente e compatibile
con la prima acquisizione. Il giorno resta una proposta di esame. Una data
mancante, discordante, precedente o successiva alla prima acquisizione
produce `review_date`, con giorno oscurato. Il controllo sulle posizioni
rimane disponibile anche quando la data è incerta.

| Esito | Verifica successiva |
| --- | --- |
| `index_hold`, `receipt_hold`, `reader_hold` | Ripristinare la prova mancante. L'esecuzione risulta incompleta. |
| `review_binding` | Confrontare catalogo, robot e vincoli correnti con le versioni esaminate. Verificare che non sia già in corso una sostituzione. |
| `review_readers` | Esaminare `checks` per ruolo. Verificare geometria, posizioni prive di ancoraggio, disaccordi di campo e identificativi fuori dalle righe. |
| `review_fields` | Verificare denominazione e sede, celle fiscali mancanti o non univoche, ripetizioni, date, attività e note non riconosciute. |
| `review_pair` | I controlli mirati non hanno segnalato anomalie. Restano le verifiche di edizione, qualificazione, riservatezza e distribuzione. |

`counts.positions` conta le osservazioni del lettore primario. Le altre
misure contano occorrenze da riesaminare e possono sovrapporsi. Si controllano
gli identificativi sull'intera pagina e nella posizione corrispondente senza
attribuire uno schema fiscale o deduplicare persone e imprese. I conteggi
piccoli, i complementi e le differenze sotto `MIN_GROUP` diventano `null`.
Lo stesso vale per tutti i conteggi parziali in caso di errore di geometria.
Gli zeri osservati restano zeri. Non si espongono valori di riga, locatori,
impronte individuali o testi delle eccezioni.

Per una data concorde si prova in memoria il contratto di acquisizione
`edition_pipeline.binding_packet`. L'impronta `binding_sha256` copre le
due righe ordinate di metadati con il collegamento al job #1039, senza
assegnare date. Il confronto richiede che entrambe le sorgenti correnti e
il robot corrispondano alla base e che manchi un piano di sostituzione attivo
per quella autorità. Un'impronta valida può convivere con un blocco sulle
posizioni. Prima di proporre la coppia verificare nel job il giorno, gli
esiti per ruolo e il contratto. Una nuova acquisizione con ricevute di serie,
la qualifica dei lettori e ogni eventuale modifica del registro seguono i
passaggi ordinari. Questo controllo non archivia, non aggiorna il catalogo,
non modifica le quarantene e non autorizza il rilascio.

Per le verifiche locali con dati sintetici usare
`PYTHONPATH=src python -m pytest -q tests/test_fiscal_dated_candidates.py`.
La lettura degli originali richiede il job protetto.
