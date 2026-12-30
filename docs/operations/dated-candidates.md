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


## Roma, verifica delle posizioni di #1048

Per [#765](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/765).
Il [job 162297685826](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52463455539/job/162297685826)
sulla revisione `237951c047428ea4a8c0e305ef1388351d5664cf` ha verificato
il giorno documentale candidato del **23 dicembre 2026** nei due PDF di
Roma. Entrambi restano in `review_readers`. Le due serie di settembre e
le ipotesi relative ad altre acquisizioni di dicembre restano distinte.

| Prova di #1048 | Iscritte | Domande |
| --- | ---: | ---: |
| Pagine | 171 | 150 |
| Posizioni primarie | 2.207 | 2.384 |
| Celle fiscali senza conferma formale | 157 | 223 |
| Data principale assente o non riconosciuta | 222 | 25 |
| Scadenza assente o non riconosciuta | 28 | 0, campo non previsto |
| Attività non riconosciute | n.d. | 102 |
| Famiglia `identity` discordante fra lettori | sì | sì |
| Censimento degli identificativi da riesaminare | sì | nessun segnale |

Le **380 celle fiscali su 4.591 posizioni** non misurano i disaccordi fra
lettori. Il primo conteggio applica un controllo di forma e cifra o lettera
di controllo al campo integrale letto dal primario. La famiglia `identity`
confronta invece denominazione, sede, sede secondaria, cella identificativa
e sequenza dei suoi identificativi. Anche i conteggi sulle date e sulle
attività riguardano il primario. Le misure si sovrappongono.

### Rilettura delle stesse celle

Il [riscontro separato](../../scripts/fiscal_roma_positions.py) richiede
gli stessi metadati, la stessa proposta di abbinamento delle due fonti e
la riproduzione integrale del giorno, degli avvisi e dei conteggi oscurati
di Roma. Per verificare offline l'oggetto `dated_candidates_review` di
#1048 usare `verify_review(report)`. La sua impronta sul JSON compatto
con chiavi ordinate è
`7705b34d51cc4ad9865a9b8dc028c4b0fbcc24159916133860c9525fce327691`.
Il processo non recupera il log.

1. Riutilizzare nello stesso passaggio le posizioni di pdfplumber e
   Poppler. Per ogni pagina ricontrollare la corrispondenza reciproca e
   univoca delle righe, senza usare l'ordine per abbinarle. Se il
   censimento dei numeri e dei codici dell'intera pagina è incompleto,
   sospendere tutte le posizioni della pagina.
2. Ricavare dalle origini dei caratteri di MuPDF e PDFium le linee
   comuni alle colonne della denominazione e dell'identificativo. In
   ciascuna fascia dei due lettori iniziali richiedere un solo inizio,
   coincidente entro 0,1 punti. Conservare il denominatore primario.
   Un inizio dubbio non aggiunge una riga e non ne elimina un'altra.
3. Per ogni campo da riscontrare controllare il rettangolo completo
   in entrambe le fasce. Devono concordare i testi nativi, l'ordine,
   i caratteri non bianchi e le loro origini entro 0,1 punti per asse,
   con corrispondenza biunivoca. Rifiutare caratteri tagliati,
   sovrapposti nella stessa origine, invisibili o privi di mappatura,
   immagini sul campo e letture discordanti. Per un vuoto occorre
   concordanza sul rettangolo intero anche in assenza di caratteri.
   Il confronto testuale applica la stessa riduzione degli spazi dei
   lettori. Non rimuovere prefissi, punteggiatura o zeri.

| Misura | Denominatore e significato |
| --- | --- |
| `native_alignment_hold`, `token_page_hold` | Posizioni primarie del ruolo. Geometria nativa non univoca o pagina sospesa dal censimento. |
| `row_witness` | Posizioni primarie. Riscontro concorde dei quattro lettori sul nome e sul campo identificativo della stessa riga. Anche un campo formalmente anomalo può essere trascritto fedelmente. |
| `identity_disagreement` | Posizioni primarie. Righe interessate dalla discordanza fra i due lettori storici, compresa la segmentazione degli identificativi. |
| `identity_primary_supported` | Solo fra le discordanti. I motori nativi confermano il primario su tutti i campi della famiglia. La discordanza resta aperta. |
| `fiscal_literal` | Fra le 157 o 223 celle, quelle con riscontro integrale della grafia di fonte e della riga. Rimane il difetto formale. |
| `fiscal_failed_check` | Sottoinsieme di `fiscal_literal` con 11 cifre o 16 caratteri alfanumerici e controllo formale non superato. Le altre grafie non vengono ricondotte a uno schema italiano. |
| `fiscal_native_token` | Fra le 157 o 223 celle, prova separata di segmentazione del primario. Due letture native e Poppler devono fornire autonomamente l'identico valore intero formalmente valido. Il nome deve concordare. Ogni carattere del PDF deve combaciare sulla stessa linea senza spazi stampati o distacchi oltre 0,1 punti. Il primario può differire solo per spazi introdotti dalla lettura. Il valore resta escluso dal saldo storico. |
| `primary_blank`, `primary_uncalendar` | Fra le 222 o 25 anomalie della data principale, vuoti verificati o grafie integrali non interpretabili come date di calendario, con `row_witness`. |
| `expiry_blank`, `expiry_uncalendar` | Stesso riscontro per le anomalie di scadenza, sulle 28 iscritte interessate. Nessuna scadenza attesa nelle domande. |
| `activity_blank`, `activity_other` | Fra le attività non riconosciute, vuoti verificati o altre grafie confermate nella riga. Se il denominatore era oscurato, restano oscurate entrambe. |

Un risultato positivo riguarda il contenuto stampato. Restano da verificare
le identità, la qualificazione fiscale, la copertura di eventuali omissioni
fuori dalle fasce, le note e gli stati. Non dedurre date, ricostruire codici,
trasferire eccezioni da settembre o attribuire provvedimenti.

### Esecuzione e ripristino

Usare `[roma-positions]` una sola volta nel push a `main` per `review-914`,
senza `[dated-candidates]` o `[pdf-dates]` sullo stesso push. Il comando
è `PYTHONPATH=src:scripts python scripts/fiscal_roma_positions.py`.
Occorrono gli stessi oggetti Git del confronto precedente, Poppler,
le dipendenze di pubblicazione e archivio con pdfplumber e PDFium, oltre
a PyMuPDF 1.26.6. Si verificano due HTML e due PDF candidati con le
rispettive ricevute, senza nuova acquisizione o lettura degli originali
di settembre. Il figlio isolato ha limiti di 1.024 MiB e 360 secondi CPU.
Il padre attende al massimo 420 secondi.

Richiedere il successo del job, `status=compared` e `complete(report)`
per `roma_positions_review`. Le misure valgono per ruolo. La soglia
`MIN_GROUP` si applica ai conteggi positivi, ai complementi, alle
differenze dai marginali conosciuti e agli incroci tra le nuove misure.
`null` resta indeterminato. In caso di `held_binding`, `held_receipts` o
`held_reader` riesaminare rispettivamente l'abbinamento e le impronte,
le ricevute o l'esecuzione isolata. Non utilizzare conteggi parziali.
La pubblicazione resta sempre negata. Nessuna scrittura in archivio,
assegnazione di data, approvazione, modifica delle quarantene o sostituzione
del parser. Per sospendere il controllo omettere il marcatore.

Prove locali con PDF sintetici. Il secondo comando usa i due formati
alla scala delle 321 pagine e 4.591 righe. Le grafie di prova non
rappresentano la distribuzione degli originali.

```bash
PYTHONPATH=src python -m pytest -q tests/test_fiscal_roma_positions.py tests/test_fiscal_dated_candidates.py
ROMA_SYNTHETIC_321=1 PYTHONPATH=src python -m pytest -q -s tests/test_fiscal_roma_positions.py -k bounded_isolated_process
```
