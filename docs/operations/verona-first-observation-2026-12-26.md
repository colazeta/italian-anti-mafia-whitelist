# Verona · 214 domande osservate il 26 dicembre 2026

La [pagina delle domande](https://prefettura.interno.gov.it/it/prefetture/verona/white-list-elenco-imprese-richiedenti-iscrizione)
collega il [PDF di 17 pagine](https://prefettura.interno.gov.it/sites/default/files/89/2026-12/richiedenti-21-12-2026ori.xls_.pdf).
Il [censimento del 26 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51922067956/job/160531464270)
ha verificato il ruolo della pagina, l'unico collegamento e l'originale in archivio.
È cambiata l'impronta della pagina rispetto al 22 dicembre. Il PDF recuperato
coincide con quello archiviato, 334.446 byte e SHA-256
`774a31905ccbd3b009020e7652e372be46af216f7dc77d6400d6a053d7db935c`.

Il [controllo generale](verona-applications-2026-12-26.md) resta sospeso.
La prima griglia di pdfplumber ha sei colonne, le successive cinque.
La colonna dei progressivi compare nell'intestazione ma manca fra le celle
del corpo. La verifica dedicata richiede per ciascuna riga un solo progressivo
nella fascia a sinistra, letto dalle parole di pdfplumber, e lo stesso numero
nella corrispondente cella di PyMuPDF. La sequenza da 1 a 269 è continua.
Le cinque colonne rimanenti hanno i medesimi confini nelle due letture,
entro mezzo punto. La tabella stretta sotto l'ultima riga resta separata.

| Controllo cumulativo | Righe |
| --- | ---: |
| Progressivi concordanti nel corpo | 269 |
| Celle presenti e testo concordante | 266 |
| Identificativo e data letterali, campi completi e segni visibili nelle celle a 144 dpi | 216 |
| Denominazione e identificativo univoci nell'intero documento | 214 |

Mancano due riquadri dell'identificativo e uno dell'attività in una lettura.
Per le altre righe si richiedono undici cifre, con eventuale prefisso IT
e cifra di controllo coerente, e una data di domanda fra il 1° gennaio 2012 e
il 22 dicembre 2026, giorno della [prima osservazione del PDF](../../scripts/successor_review.py).
Le sequenze integrate in altri valori o prive di uno zero iniziale servono
solo a escludere possibili duplicazioni. Anche le righe trattenute partecipano
al controllo.

Il registro aggiunge un unico totale parziale, senza dettagli individuali
o ripartizioni che consentano di ricavare gruppi residui piccoli.
La data è quella dell'osservazione. Non attesta l'edizione o lo stato
attuale delle domande. Le iscrizioni restano escluse. Una futura serie
completa deve sostituire questo conteggio.

Per ripetere il confronto, salvare l'originale in area riservata come
`verona-applicants.pdf` ed eseguire
`python scripts/check_first_observations.py CARTELLA --authority verona`.
La verifica è stata eseguita con pdfplumber 0.11.9 e PyMuPDF 1.26.6.
