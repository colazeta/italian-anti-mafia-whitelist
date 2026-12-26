# Le sette verifiche sulle prime domande · 26 dicembre 2026

Le verifiche successive di [Terni](terni-directory-2026-12-26.md), [Mantova e Monza e della Brianza](mantova-monza-directory-2026-12-26.md) hanno identificato tre serie congiunte. Restano aperte Isernia, Nuoro, Rimini e Vercelli. La tabella conserva il quadro iniziale.

Il [censimento degli allegati](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51869948818/job/160365379263) e lo [stato delle acquisizioni](https://github.com/colazeta/italian-anti-mafia-whitelist/tree/9135ea0765bf417b1adc0c81efc554b59d288c33) permettono di risalire alle pagine provinciali e ai file effettivamente osservati. Le impronte nel [registro delle verifiche aperte](../../data/source_registry/pending_source_reviews.csv) provengono dalle acquisizioni indicate. Non derivano da un nuovo scaricamento sul computer del ricercatore.

La pagina per presentare una richiesta e la pagina che pubblica le imprese richiedenti hanno funzioni diverse. Per chiudere una verifica occorre individuare un elenco corrente delle prime domande o una serie congiunta che le distingua dalle iscritte e dai rinnovi. Un aggiornamento in corso, una data nel nome del file o la mancanza di una dicitura nel testo estratto non risolvono questo controllo.

| Autorità | Riscontro e verifica necessaria |
|---|---|
| Isernia | Il [PDF delle iscritte](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/9135ea0765bf417b1adc0c81efc554b59d288c33/state.json#L825954) è distinto dalla [pagina storica delle richiedenti](https://www1.prefettura.it/isernia/contenuti/White_list_elenco_imprese_richiedenti_iscrizione-155611.htm), ferma al 16 luglio 2024. Serve un riscontro corrente. |
| Mantova | Il [primo controllo](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/9135ea0765bf417b1adc0c81efc554b59d288c33/state.json#L619180) ha verificato la pagina. La [correzione del rilevatore](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/686) distingue i fogli WL MN. Il titolo non assegna alcuno stato. |
| Monza e della Brianza | Il [PDF](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/9135ea0765bf417b1adc0c81efc554b59d288c33/state.json#L1010815) va distinto da schema, manuale e modulo. La data di presentazione da sola non distingue un’istanza in attesa di decisione. |
| Nuoro | Il [PDF delle iscritte](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/9135ea0765bf417b1adc0c81efc554b59d288c33/state.json#L732737) e la [pagina storica delle richiedenti](https://www1.prefettura.it/nuoro/contenuti/Elenco_imprese_richiedenti_iscrizione_white_list-167126.htm) del 2022 non documentano una coppia corrente. |
| Rimini | Confrontare il [documento generale](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/9135ea0765bf417b1adc0c81efc554b59d288c33/state.json#L250625) con le dieci sezioni. Sommare le copie settoriali può ripetere una stessa presenza. |
| Terni | Per il [foglio Excel](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/9135ea0765bf417b1adc0c81efc554b59d288c33/state.json#L395971) serve una verifica sulle celle. La descrizione del 2024 non consente di assegnare i ruoli nel documento corrente. |
| Vercelli | Il [percorso stabile](https://prefettura.interno.gov.it/it/prefetture/vercelli/evidenza/white-list) rimanda all’aggiornamento delle iscritte. Il [PDF collegato](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/9135ea0765bf417b1adc0c81efc554b59d288c33/state.json#L875665) va esaminato separatamente dai precedenti. |

Il controllo sulle fonti è indipendente dalla disponibilità di posizioni consultabili. Nuoro, Rimini e Terni contribuiscono già al registro con una copertura documentale parziale. L’indice mostra le fonti individuate anche quando manca la seconda popolazione e sostituisce la nota provvisoria solo in presenza dell’inventario verificato.

## Secondo controllo dei quattro territori rimasti aperti

Il 26 dicembre 2026 sono stati recuperati di nuovo i quattro PDF indicati nella
[coda di verifica](../../data/source_registry/pending_source_reviews.csv).
Tutte le impronte SHA-256 coincidono. Le pagine sono state lette con PyMuPDF e
PDFium. Per le intestazioni si è applicato il [riconoscimento delle colonne](../../src/white_list_archive/acquisition/rovigo_intake.py)
alle griglie di PDFPlumber. Le occorrenze delle intestazioni possono ripetersi
in più pagine e settori.

| Territorio | Byte | Pagine | Intestazioni con data di iscrizione | Intestazioni con data di domanda |
| --- | ---: | ---: | ---: | ---: |
| [Isernia](https://prefettura.interno.gov.it/it/prefetture/isernia/elenco-imprese-iscritte) | 2.428.389 | 51 | 10 | 0 |
| [Nuoro](https://prefettura.interno.gov.it/it/prefetture/nuoro/white-list-elenco-imprese-iscritte) | 319.193 | 84 | 10 | 0 |
| [Rimini](https://prefettura.interno.gov.it/it/prefetture/rimini/evidenza/white-list) | 118.454 | 8 | 8 | 0 |
| [Vercelli](https://prefettura.interno.gov.it/it/prefetture/vercelli/evidenza/white-list) | 446.523 | 4 | 1 | 0 |

A **Isernia**, la [pagina del 3 ottobre 2023](https://prefettura.interno.gov.it/it/prefetture/isernia/white-list)
indica un [elenco delle richiedenti](https://prefettura.interno.gov.it/it/prefetture/isernia/elenco-imprese-richiedenti-iscrizione).
La destinazione ha restituito HTTP 403. Riprovare il collegamento nel prossimo
controllo ordinario e verificare documenti, ruolo e data prima di usarlo.
La [pagina aggiornata il 10 settembre 2025](https://prefettura.interno.gov.it/it/prefetture/isernia/evidenza/white-list)
rimanda all'elenco delle iscritte e a [procedura e modelli](https://prefettura.interno.gov.it/it/prefetture/isernia/white-list-procedura-e-modelli).

A **Nuoro** la pagina delle iscritte e il relativo PDF erano raggiungibili
in questo controllo. Il portale per inviare istanze e la
[modulistica](https://prefettura.interno.gov.it/it/prefetture/nuoro/white-list-disposizioni-e-modulistica)
non identificano le imprese in attesa di prima iscrizione.

A **Rimini** la pagina distingue l'elenco generale delle iscritte e dieci
allegati di sezione. Nell'elenco generale PDFPlumber e PyMuPDF concordano
sull'intestazione «Aggiornamento in corso» in tutte le otto pagine. In 47 righe
con denominazione ma senza le date di iscrizione e scadenza, i due lettori
trovano un segno proprio in quella colonna. Non si può interpretare la mancanza
delle date come prova di una prima domanda.

A **Vercelli** il riferimento alla richiesta riguarda
il settore di attività, come documentato nel [confronto delle celle](../operations/vercelli-listings-2026-12-26.md).

Lo zero in tabella riguarda le sole intestazioni riconosciute. Da questi
riscontri non si può dedurre che manchino domande. I quattro ruoli restano
da verificare.
