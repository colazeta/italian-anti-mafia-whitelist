# Savona · riscontro riservato delle denominazioni del 23 dicembre 2026

La [decisione del 23 dicembre](../publication/societa/editions/savona-2026-12-23.md)
riguarda 437 posizioni della serie iscritte e 29 della serie domande. Autorizza
134 schede della prima serie e nessuna della seconda. Il filtro societario
originario conserva 83 denominazioni e ne omette 51. Il supplemento del
[18 dicembre](../publication/societa/history/savona-2026-12-18.md) riguarda
un'altra edizione. Il riesame usa i [criteri sulle denominazioni](../publication/societa/README.md)
sulle sole schede già ammesse.

## Riproduzione e limiti

Nel workflow *Reviewed edition preparation* il push su main che modifica
`scripts/audit_replacements.py` esegue il controllo nel job protetto
`successors`. Si usano i permessi esistenti di `evidence-archive`. Nessun
nuovo calendario. Cercare `savona_name_review` nel risultato di
`python scripts/audit_replacements.py`. Se manca, il riscontro resta
indeterminato. Registrare run, tentativo e commit in #808.

Il controllo nazionale riusa la rilettura di entrambe le fonti e delle
ricevute del [trial](../../data/publication/archive_trials/savona-2026-12-23.json).
Verifica impronte, conteggi, versione del filtro e proiezione societaria.
Per ogni campo vuoto richiede stessa serie, data, identificativo, forma,
stato, date individuali e sezioni. Isola molteplicità, marcatori di campi
misti, testo irrisolto, esclusioni di fonte e disaccordi. Rimuovendo
le sole integrazioni proposte e riordinando le righe deve riottenere
l'impronta della proiezione approvata. Il saldo delle causali deve essere 51.

Nel risultato `restored` conta le proposte tecniche. Il totale di
`visible_proposed` e `remaining` deve essere 134. La dimensione e l'impronta
riguardano la lista canonica delle sole proposte, senza esportarne il contenuto.
Il derivato storico rimane invariato. Prima di un eventuale rilascio
servono un riesame delle esclusioni nazionali, una decisione sulla proiezione
esatta e la verifica separata del saldo e della consultazione su Pages.

## Esclusioni nazionali e limiti della decisione

La [rilettura protetta di #986](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52385516415/job/162039992886)
ha ricostruito 51 su 51 denominazioni mancanti. La lista ordinata delle
proposte misura 14.418 byte con SHA-256
`f47c988cb190656253b25ec10d0ceb2836e409cd01eff0b7e3cfe0b638ac9dc9`.
La decisione del 23 dicembre riguarda esclusivamente il derivato originario
di 19.759 byte. La proposta ha zero autorizzazioni e zero pubblicazioni.

Nel medesimo passaggio protetto cercare anche `savona_national_review`.
Il [controllo](../../scripts/savona_national_review.py) riusa la copia di
`companies.json` appena verificata dal censimento, legge `presenze.json`
e `minime.json` da Pages e confronta dimensioni e impronte con quelle
fissate. La selezione locale deve coincidere con quella online. Il confronto
richiede che le due serie di Savona riproducano insieme il derivato
originario. Ogni codice interessato deve comparire esclusivamente sulla
scheda prevista, anche considerando i codici multipli delle altre schede.
Questa esclusione riguarda l'indice pubblicato, senza collegare presenze
minime o attribuire identità alle imprese.

Il risultato atteso sulla selezione esaminata è di 79.708 denominazioni
contro 79.657, su 79.728 schede. Le 85.088 presenze delle 188 serie,
comprese 5.360 minime, devono restare invariate per serie e ruolo.
Il confronto in memoria restituisce soltanto aggregati e impronte.
Se manca il risultato, cambia un input o emerge una sovrapposizione,
sospendere la proposta e riesaminare le evidenze prima di aggiornare
i vincoli. Conservare il precedente rilascio.

Per il passaggio successivo registrare in #808 commit, run, tentativo,
dimensioni e impronte di `savona_candidate` e `national_candidate`.
Prima di distribuire serve una decisione distinta del titolare sulla
proiezione esatta, inclusi campi, finalità, copie, durata, segnalazioni e
[condizioni di riuso](../publication/criteri-riuso.md). Solo dopo tale
decisione predisporre in PR separata la riproduzione protetta vincolata
alle impronte, preservare la selezione storica e usare *Public retro portal*.
Confrontare il risultato su Pages, la ricerca, le schede e i download
con la decisione. Una nuova selezione richiede un nuovo confronto.

## Pordenone · controllo del denominatore nazionale

Il censimento confronta 401 righe storiche con 399 posizioni selezionate
per la serie provinciale del 1º settembre 2026. Riusa la
[prova strutturale](../../src/white_list_archive/publishing/structural_rows.py)
per escludere soltanto le due intestazioni agli ordinali 139 e 140.
Le righe successive conservano gli ordinali originari. Un disaccordo
sull'impronta, sull'ordine o sui campi delle intestazioni blocca il confronto.
Il registro storico mantiene tutte le righe.

Eseguire `pytest -q tests/test_savona_name_proof.py tests/test_pordenone_residuals.py`.
I test usano dati sintetici. Per annullare la modifica usare una PR
di revert revisionata senza cambiare selettori o dati.
