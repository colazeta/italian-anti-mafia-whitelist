# Siena · 14 iscrizioni documentate il 26 dicembre 2026

Il [censimento verificato](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51922067956/job/160531464270)
ha confermato il collegamento dalla [pagina della Prefettura](https://prefettura.interno.gov.it/it/prefetture/siena/elenco-ditte-white-list)
al [PDF delle iscritte](https://prefettura.interno.gov.it/sites/default/files/94/2026-12/white-nuova-28.pdf).
Il file recuperato coincide con l'originale archiviato, 951.475 byte con SHA-256
`219f281e59707e60301674589ded240346e462fd5b016a06b77288c07bbc6dc7`.
Il primo riscontro risale al 18 dicembre alle 10:42 UTC. Il registro riporta la data
del controllo, 26 dicembre. La data di edizione resta indeterminata.

## Criteri di selezione

| Controllo | Esito |
| --- | ---: |
| Pagine lette e riprodotte a 144 dpi | 13 su 13 |
| Griglie e righe fisiche, comprese le intestazioni | 20 e 493 |
| Griglie con una sola intestazione concordante | 8 |
| Righe con tutte le celle concordanti fra PDFPlumber e PDFium | 136 su 139 attribuite |
| Celle confrontate con l'immagine in tutte le griglie | 3.451 su 3.451 |
| Pagine escluse per discordanze nei margini | 3 |
| Iscrizioni ammesse dopo il controllo di univocità | 14 |

Le [56 candidate della prima lettura](siena-2026-12-26.md) erano un dato diagnostico.
Il controllo delle immagini ha rilevato discordanze in 33 celle di 11 righe. Basta
una discordanza ai margini per trattenere una pagina intera. Entrambi i lettori
cercano ripetizioni della denominazione e del codice anche nelle parti escluse.
Si richiede una data di iscrizione compresa tra il 1° gennaio 2012 e il primo riscontro.
Nel controllo aggiuntivo sulle 14 righe, PyMuPDF ha confermato il testo di tutte le celle
al netto degli spazi. Sono risultati coerenti anche la cifra di controllo dei codici numerici
e l'ordine delle date di iscrizione e scadenza.

## Perimetro e riproduzione

Si conta l'iscrizione riportata nell'elenco anche se la scadenza è trascorsa.
Il dato non attesta la validità attuale e non stima il totale provinciale.
Restano escluse 125 delle 139 righe attribuite, le altre griglie e il documento
delle [domande](https://prefettura.interno.gov.it/it/prefetture/siena/imprese-richiedenti-iscrizione-white-list-0),
per il quale il confronto delle 18 righe non ha riconciliato le letture.

Il registro espone un solo aggregato parziale, senza dettagli per stato o per riga.
Sia il gruppo ammesso sia il residuo superano dieci. Nessun'altra serie di Siena
è selezionata. Prima della sostituzione occorre rivalutare il rischio di deduzioni
per differenza. L'archivio nominativo e l'indice societario restano invariati.

Per ripetere il confronto del censimento salvare l'originale in area riservata come
`siena-listed.pdf` ed eseguire
`python scripts/check_first_observations.py CARTELLA --authority siena`.
Il verificatore richiede l'impronta, le dimensioni, le esclusioni e tutti i conteggi
del confronto protetto. L'uscita attesa è `siena 14`.
