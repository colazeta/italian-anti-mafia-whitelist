# Monza e della Brianza · 49 domande osservate il 26 dicembre 2026

La [pagina provinciale](https://prefettura.interno.gov.it/it/prefetture/monza-e-brianza/evidenza/white-list)
collega il [PDF di ottobre](https://prefettura.interno.gov.it/sites/default/files/105/2026-10/white-list-del-27.10.2026.pdf).
L’originale recuperato corrisponde alla [verifica delle fonti](../sources/mantova-monza-directory-2026-12-26.md)
e all’impronta del [censimento su 220 pagine](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51875676598/job/160382935474).
Misura 1.017.279 byte. SHA-256 `6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090`.

Per ripetere la verifica salvare il file come `monza-combined.pdf` in area riservata ed eseguire
`python scripts/check_first_observations.py CARTELLA --authority monza-e-della-brianza`.
Il controllo richiede quel documento esatto.

| Passaggio | Righe rimaste |
| --- | ---: |
| Righe del corpo nelle 220 pagine | 421 |
| Celle concordanti nel testo fra pdfplumber e PyMuPDF | 418 |
| Data della domanda e assenza di testo per permanenza e iscrizione | 56 |
| Riquadri presenti per tutte le colonne in entrambe le letture | 55 |
| Chiave numerica di undici cifre nella terza colonna | 50 |
| Cifra di controllo coerente e riscontri finali superati | 49 |

Quattro righe hanno celle prive di un riquadro riconoscibile in una lettura.
Tre vengono già escluse dal confronto testuale. La quarta avrebbe l’aspetto di una domanda
se si interpretasse la mancanza di una cella come prova che fosse vuota.

Per tutte le righe ammesse le due colonne successive alla prima domanda sono state
controllate anche sull’immagine a 144 dpi. L’interno, escluso il bordo di 0,75 punti,
deve essere interamente bianco. Si richiedono anche ragione sociale, sede, attività e data
dell’istanza compresa fra il 1° gennaio 2012 e il 27 ottobre 2026. La terza colonna
è priva di intestazione. La sequenza serve solo per il controllo di qualità e di univocità
sull’intero documento insieme alla denominazione. Non le viene attribuito un significato fiscale.

Il registro espone un solo aggregato parziale, datato al giorno dell’osservazione. Non indica
che le domande siano tuttora pendenti. Le imprese iscritte e le richieste di permanenza sono
escluse. Alla prima pubblicazione integrale il conteggio dovrà essere sostituito.
