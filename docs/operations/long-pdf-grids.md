# PDF lunghi, verifica delle due pagine discordanti di BAT · #765

La [prova di #1017](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52429719113/job/162185863926)
su `55369265981b874faf080d2dd2cc0f81174daf95` ha completato i [quattro
confronti oltre 180 pagine](paired-edition-alignment.md). Le misure si
riferiscono alle stesse tre coppie del [censimento di partenza](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52418353699/job/162147787218).
Una pagina della versione precedente e una della candidata di
Barletta-Andria-Trani (BAT) richiedono un riscontro aggiuntivo.

| Serie | Pagine precedenti | Pagine candidate | Pagine sospese | Esito di #1017 |
|---|---:|---:|---:|---|
| Viterbo, iscritte | 237 | 257 | 0 | `different_tokens` |
| Perugia, iscritte | 225 | 218 | 0 | `different_tokens` |
| Perugia, domande | 187 | 183 | 0 | `different_tokens` |
| BAT, iscritte | 211 | 220 | 2 | `unverified` |
| Totale | 860 | 878 | 2 | 1.736 pagine concordi su 1.738 |

Il [nuovo controllo](../../scripts/fiscal_long_pdf_grids.py) verifica
l’impronta dell’intero riepilogo di #1017 e ricostruisce le otto voci
dell’indice congelato per 13.688.638 byte. Conserva i tre confronti
di Perugia e Viterbo, per 1.307 pagine. Le sole nuove letture private
riguardano i due originali BAT, di 1.949.183 e 2.008.878 byte.
Entrambi devono superare la verifica di catalogo, ricevuta, manifesto,
dimensione e SHA-256 già usata nel [primo confronto](../../scripts/paired_edition_alignment.py).

## Dal documento alle celle

1. Ripetere sulle 431 pagine BAT le estrazioni PDFium e Poppler e le
   regole del [confronto documentale](../../src/white_list_archive/acquisition/replacement_evidence.py).
   Contare per pagina ciascuna sequenza isolata di undici cifre, con tutte
   le ripetizioni. Confermare le 429 pagine concordi, la sospensione di
   una pagina per versione e il segnale di margine già rilevato. Una
   differenza rispetto a #1017 blocca la misura.
2. Sulle sole due pagine sospese distinguere l’assenza di testo in uno
   o entrambi i lettori dalla differenza fra sequenze o frequenze.
   Controllare orientamento, origine e dimensioni entro un quarto di
   punto, oggetti, annotazioni e griglie. Confrontare due immagini complete
   a 144 dpi, prodotte in memoria da PDFium e Poppler.
3. Per `empty_confirmed` servono due letture prive di testo, due immagini
   interamente bianche e nessuna parola posizionata, tabella, annotazione,
   carattere o oggetto PDF. Un disegno bianco o una scansione senza testo
   mantengono aperta la verifica.
4. Per `grid_agreement` richiedere testo leggibile e una griglia fisica.
   Escludere immagini, annotazioni e divergenze di resa. Per ogni cella
   confrontare le sequenze del testo estratto da pdfplumber con quelle
   della rilettura di PDFium sul rettangolo della cella e delle parole
   posizionate di Poppler. Ciascuna parola con sequenze ammissibili deve
   ricadere interamente in una sola cella. In entrambe le immagini
   verificare il contrasto nell’interno di ogni cella interessata,
   escludendo un punto di bordo. Per ogni sequenza richiedere esattamente
   il massimo delle due frequenze iniziali sulla pagina. Evitare perdite,
   aggiunte e unioni di frammenti.
5. Se entrambe le pagine superano il controllo, riapplicare il confronto
   originario a entrambe le letture complete. Restano necessari almeno
   dieci valori distinti per documento per confrontare gli insiemi e le
   frequenze. Una discordanza irrisolta lascia `after.comparison` in
   `unverified`, anche quando l’altra pagina ha superato la verifica.

Il valore `different_tokens` segnala soltanto una differenza documentale.
I ruoli restano quelli del censimento congelato. Nessuna attribuzione di
date, significato fiscale, identità, ingresso o uscita. Restano separati
la verifica delle etichette ufficiali, le quarantene dei lettori di riga,
l’aggancio delle acquisizioni e le decisioni di pubblicazione.

## Esecuzione e ripresa

La funzione `run(store)` usa il deposito in sola lettura. Il comando
`PYTHONPATH=src:scripts python scripts/fiscal_long_pdf_grids.py` richiede
il job `review-914` nell’ambiente `evidence-archive`, cronologia completa,
dipendenze ordinarie del job e `pdftotext` e `pdftoppm` da `poppler-utils`.
Il push al repository ufficiale su `main` deve contenere il marcatore
isolato `[long-pdf-grids]` una volta. Richiedere la corrispondenza fra
commit dell’evento, `GITHUB_SHA`, `HEAD` e `origin/main`.

Il processo isolato riceve solo i due PDF verificati. Rimangono i limiti
di 768 MiB di memoria, 24 secondi CPU, 48 secondi complessivi, 2.500.000
byte per originale e 300 pagine per questo confronto congelato. Il limite
ordinario rimane di 180 pagine. Nessuna visita alle fonti o operazione SQL.

Il riepilogo `long_pdf_grids_52418353699` distingue le tre serie già
verificate in `carried` e gli esiti BAT in `before` e `after`. Controllare
`verified_originals = 2`, `concordant_pages = 429` e
`resolved_pages + unresolved_pages = rechecked_pages = 2`. Per ciascuna
versione `cause` descrive il primo ostacolo, `grid` e `render` la struttura
osservata e `outcome` il riscontro finale. Nessun testo, numero estratto,
immagine, posizione individuale o data di margine lascia il processo
isolato. `approvals = publications = writes = bindings = promotions = 0`.

Un errore tecnico restituisce `unavailable` e stato 1. Riprendere dalle
medesime impronte, conservando tutti gli esiti della prima prova.
Per il ripristino rimuovere soltanto il controllo aggiuntivo tramite PR
verificata. Registrare in #765 e #808 solo revisione, job ed esiti aggregati.
Prove locali con PDF sintetici e deposito simulato.

```sh
PYTHONPATH=src:scripts python -m pytest -q tests/test_fiscal_long_pdf_grids.py \
  tests/test_paired_edition_alignment.py tests/test_replacement_evidence.py \
  tests/test_current_holds.py
```
