# Mantova · 44 domande osservate il 26 dicembre 2026

La [pagina della Prefettura](https://prefettura.interno.gov.it/it/prefetture/mantova/evidenza/white-list)
rimanda al [foglio congiunto](https://prefettura.interno.gov.it/sites/default/files/53/2026-11/wl-mn_agg-30-ottobre-2026.xlsx).
La [cattura](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/1b6985648a8e56cbe7a7276d70c76b37b4bd4249/state.json#L628911-L628941)
e il file recuperato per questo controllo coincidono per dimensione, 107.129 byte, e per SHA-256
`a4ec20ad71160805c705adaa8d7eeee849d90df83c58cc37cb365f7a7c555826`.
La data del riscontro resta distinta dall’etichetta di ottobre e dalle date amministrative.

Il [censimento protetto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51875676598/job/160382935474)
identifica il documento esatto e conta le combinazioni dei campi. Per riprodurre la verifica finale eseguire
`python scripts/check_first_observations.py CARTELLA --authority mantova` con
`mantova-combined.xlsx` nella cartella riservata. La lettura diretta di OpenXML
e quella con openpyxl concordano nelle sette colonne esaminate per tutte le 758 righe, intestazione inclusa.
Le 104 formule nella colonna della scadenza rimangono formule. Nessuna riga selezionata ne contiene una.

| Passaggio | Righe rimaste |
| --- | ---: |
| Nota di nuova iscrizione, data nativa di istruttoria, iscrizione e scadenza vuote | 72 |
| Identificativo univoco a undici cifre dopo la rimozione degli spazi esterni, come nel censimento | 46 |
| Identificativo testuale nel formato esatto, senza correzioni, come nella [verifica delle fonti](../sources/mantova-monza-directory-2026-12-26.md) | 45 |
| Esclusa una possibile sovrapposizione con una cella numerica più corta | 44 |

Il confronto senza zeri iniziali serve solo a sospendere una possibile corrispondenza. Non si integrano
identificativi. Tutte le 44 righe hanno sede e denominazione. Il nome rimane univoco anche togliendo
spazi e punteggiatura. Il giorno di istruttoria è compreso fra il 1° gennaio 2012 e la data di controllo.
I due lettori concordano sulla selezione per riga. L’esportazione contiene un solo conteggio documentale.
Non include dati nominativi, iscrizioni o rinnovi e non determina lo stato attuale delle pratiche.
La prima edizione completa deve sostituire questo conteggio.
