# Vercelli · 85 iscrizioni documentate al controllo del 26 dicembre 2026

La [pagina della Prefettura](https://prefettura.interno.gov.it/it/prefetture/vercelli/evidenza/white-list)
rimanda all’[aggiornamento del 21 dicembre](https://prefettura.interno.gov.it/it/prefetture/vercelli/evidenza/aggiornamento-wl-21-dicembre-2026).
Il [PDF](https://prefettura.interno.gov.it/sites/default/files/15/2026-12/aggiornamento-w.l-al-21-dicembre-2026.pdf)
di 446.523 byte corrisponde al [documento acquisito](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/9135ea0765bf417b1adc0c81efc554b59d288c33/state.json#L875665)
e all’originale controllato nel [censimento successivo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51875676598/job/160382935474).
L’impronta SHA-256 ricalcolata è `33862dbee87e6855998f05520cfe268b46661dc1144e6971ae11872a23898e43`.

## Come ripetere il conteggio

Conservare il documento come `vercelli-listed.pdf` in area riservata ed eseguire
`python scripts/check_first_observations.py CARTELLA --authority vercelli`.
Il controllo su data e impronta vale solo per questa versione.

La tabella di pdfplumber e la ricostruzione delle righe e delle colonne dai tratti grafici
con PyMuPDF concordano su 1.410 celle. Le dieci colonne riguardano 54, 31 e 56 righe
nelle prime tre pagine. La legenda prosegue nella quarta. Un secondo riscontro con Poppler
ha confermato il contenuto. Le date e gli identificativi non vengono corretti.

| Esclusioni successive | Righe escluse | Righe rimaste |
| --- | ---: | ---: |
| Annotazione di aggiornamento | 25 | 116 |
| Iscrizione senza data | 1 | 115 |
| Identificativo corto o con cifra di controllo incoerente | 3 | 112 |
| Possibili duplicazioni per identificativo o denominazione | 4 | 108 |
| Rinnovo coincidente con l’iscrizione o successivo al 21 dicembre | 14 | 94 |
| Scadenza anteriore alla verifica | 9 | 85 |

Si richiedono anche ragione sociale, sede, settori riconosciuti, data di iscrizione
fra il 1° gennaio 2012 e il 21 dicembre 2026, nessun valore di sede secondaria, esito
o annotazioni. L’univocità viene verificata su tutte le righe prima della selezione.
La rimozione degli zeri iniziali serve solo a intercettare possibili collisioni.

Il registro espone un solo aggregato parziale, con la data di osservazione.
Il conteggio non certifica la situazione amministrativa attuale e non viene sommato a
un’edizione successiva. La voce sulle attività richieste non identifica le imprese
in attesa di prima iscrizione. La verifica di questa seconda fonte rimane aperta.
