# Audit del backend · 31 dicembre 2026

Base 9e9e06bc, pilota Brescia, [coordinamento #808](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/808). Analisi statica trasversale e verifica verticale del passaggio fra due edizioni. Nessun aggiornamento dello stato pubblicato.

## Esito e prova riproducibile

Il cambio di edizione richiede oggi modifiche coordinate in punti diversi. La prova [CI 52966467322](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52966467322) ha evidenziato vincoli fiscali e di consultazione. La [prova del portale 52966467310](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52966467310) ha intercettato il disallineamento tra serie nazionale e indice societario. Mantenere questo rifiuto. Il problema è che emerge a valle, quando una parte delle proiezioni usa già la nuova selezione.

| Stato nelle due fonti | 15 dicembre | 22 dicembre | Differenza |
|---|---:|---:|---:|
| Iscritte | 2.011 | 2.048 | +37 |
| Rinnovo o aggiornamento in corso | 180 | 156 | −24 |
| Domande | 996 | 970 | −26 |
| Presenze | 3.187 | 3.174 | −13 |

Le prime due righe formano la serie delle iscritte (2.191 → 2.204). A parità di ogni altra serie, 85.088 − 13 = 85.075. È una simulazione. La variazione non identifica ingressi, cancellazioni o imprese uniche. La [ricevuta del 22](edition-progress/brescia-2026-12-22.json) attesta gli aggregati. La [prova privata](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52704899044/job/163112888713) sulle altre 140 serie del suo perimetro non estende l’autorizzazione alle 1.841 posizioni della proiezione societaria. Non confondere tale perimetro con le 188 serie del controllo fiscale nazionale.

## Inventario

[CI 52979505744](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52979505744/job/164034916939), proposta 4a7b5dc7, incluso lo strumento. Scansione dei moduli Python in src e scripts. Conteggi separati di 525 file test_*.py sotto tests, 45 SQL in db e 36 workflow. Sono misure di struttura, senza stime di copertura dei rami o giudizi automatici sulla qualità.

| Misura | Valore | Conseguenza |
|---|---:|---|
| Moduli / righe fisiche / funzioni | 579 / 165.099 / 5.722 | 66 moduli di almeno 500 righe, 145 funzioni di almeno 100. |
| Dipendenze interne stimate | 2.319 | 21 coppie reciproche dirette, 56 collegamenti dal pacchetto agli script. |
| Moduli con date / impronte esadecimali / SELECTION / Brescia | 220 / 255 / 109 / 17 | Verificare chi possiede i riferimenti di versione prima di modificarli. |
| Corpi ripetuti oltre la prima occorrenza | 2 | Solo corpi AST identici di funzioni di almeno 20 righe. Le varianti logiche sfuggono al confronto. |

Gli import sono stimati anche dentro funzioni e condizioni. Un nome breve può essere attribuito allo script omonimo. Non si risolvono caricamenti dinamici, cicli indiretti o frequenza di esecuzione. Le ricerche testuali includono commenti. I file più grandi sono acquisition.new_authority_archive_probe (1.954 righe), publishing.public_national_registry (1.825), acquisition.late_november_pdf_preflight (1.811), scripts.company_index (1.609) e scripts.operational_queues (1.469).

**Prima separazione proposta.** In semantic/brescia_replay.py, run occupa 328 righe nella base misurata. Il modulo importa brindisi_fiscal e invoca replay(store). Estrarre il coordinamento dei confronti nazionali dal modulo provinciale dopo la consegna #1141. Passare alla funzione di confronto risultati tipizzati per edizione lasciando accesso allo storage e avvio dei replay al chiamante. Criteri di accettazione: nessun import di brindisi_fiscal nel modulo Brescia, stesso esito del confronto a input invariati, rifiuto di coppie incoerenti e nessun nuovo collegamento inverso. Evitare di iniziare da parsers.multi_prefecture_tables e storage.evidence, con rispettivamente 140 e 134 moduli importatori stimati.

## Percorso dei dati e interventi

| Fase | Riscontro e rischio | Intervento verificabile |
|---|---|---|
| Acquisizione e archivio | Le due fonti in data/publication/archive_trials hanno hash di origine e del risultato, parser e data. Una data comune da sola non identifica la revisione. | Codex conserva entrambe le versioni e verifica origine, revisione, appartenenza al registro e ruoli prima del replay. Rifiutare una coppia incompleta o mista. |
| Estrazione e semantica | Le celle fiscali miste richiedono il contesto della colonna. tests/test_fiscal_brescia_cells.py lega il test della selezione corrente al vecchio caso. | Work separa le fixture storiche dal test del selettore corrente su file liberi. Conservare valore grezzo, normalizzato, ruolo e motivo degli scarti. Testare anche celle ambigue e zeri iniziali. |
| Persistenza | La CI prova schema, acquisizione ripetuta, snapshot e revisione su PostgreSQL temporaneo. La disponibilità del servizio operativo è indipendente. | Codex #225 e #765 verifica scrittura, rilettura e seconda esecuzione senza duplicati su lotto autorizzato al ripristino del servizio. Nessun reset condiviso. |
| Selezione e fiscale | publishing/presences.py associa le prove agli hash. scripts/fiscal_originals.py verifica anche digest nazionale, 188 serie, 106 autorità e 85.088 presenze. Un cambio locale invalida il riferimento globale. | Codex conserva il riferimento storico e costruisce un candidato distinto. Derivare gli attesi da una ricevuta indipendente versionata. Vietato rigenerarli dal risultato da validare. |
| Correzioni | publishing/structural_rows.py riconosce intestazioni di Pordenone con vincoli su edizione e denominatore. | Work isola le eccezioni documentate in regole per formato, conservando i limiti di applicazione. Provare due fonti e un caso negativo prima di estendere. |
| Proiezioni | scripts/company_index.py e publishing/minimal_positions.py combinano indice, stati e presenze. La sottrazione presuppone stessa autorità, registro, popolazione, data e consistenza. | Validare tutto prima di produrre file. Per serie complete verificare per stato che visibili più residue diano il totale, senza negativi. Conservare soppressioni delle celle rare e percorsi separati per coperture parziali e documentali. |
| Consultazione e distribuzione | #1140 espone aggregati recenti accanto alla selezione precedente. Una cifra recente può essere letta come data di tutte le schede. | Codex verifica data e copertura per prodotto, ricerca e dettaglio, corrispondenza CSV/JSON e impronte dei cinque file. Solo il processo di pubblicazione esistente promuove la versione autorizzata. |

## Ordine di lavoro e ritorno alla versione precedente

1. **Codex · confronto privato**. Registrare in #808 la base, le impronte delle due fonti e il risultato per prodotto. Separare variazioni di fonte, di parser e di copertura. Su base identica le 140 serie di controllo devono restare invariate. Se la base avanza, isolare prima le modifiche concorrenti.
2. **Work · interfaccia comune**. Usare il controllo di coppia come diagnostica offline. Estenderlo a una seconda autorità compatibile prima di inserirlo nel percorso operativo. Una PR per interfaccia, con prova negativa e confronto prima/dopo. Non adattare le fonti con ruoli differenti forzandole in questa coppia.
3. **Codex · integrazione**. Preparare in area privata un manifesto per versione con riferimenti agli originali, parser, serie, stati, correzioni, prodotti, impronte e decisioni distinte. Generare tutti i prodotti dipendenti dalla stessa selezione candidata. Promuovere il riferimento solo dopo le verifiche di coerenza e autorizzazione. Se manca una decisione, tenere il prodotto precedente con data esplicita e proseguire sui lotti liberi.
4. **Ripristino**. In caso di discordanza prima della promozione scartare il candidato derivato conservando le prove. Dopo la promozione ripristinare insieme i riferimenti all’ultima versione verificata e ricontrollare il portale. Non cancellare snapshot o storia. Per il solo audit basta una PR di revert.

## Limiti e ripetizione

Eseguire `python scripts/audit_backend.py` quando cambia la struttura o serve una nuova base di confronto. Per il pilota usare `pytest -q tests/test_audit_backend.py`. Il controllo legge prove archiviate, senza scaricare o rielaborare originali privati. Non certifica la validità amministrativa, le autorizzazioni, il DB di produzione, le prestazioni sotto carico o la sicurezza del servizio. Non ripetere l’inventario a ogni ciclo. Conservare CI obbligatoria e verifiche dopo il merge.

## Attuazione · confronti nazionali del 31 dicembre

Dopo #1141 e #1142, scripts/national_supplements.py coordina dieci confronti nello stesso ordine, da Venezia a Brindisi. Il risultato separa la sequenza nazionale dalle righe di Cagliari richieste anche a valle. L’ingresso storico brescia_replay.run conserva l’avvio e la gestione delle fasi successive. Nel blocco estratto cinque import diretti di script fiscali diventano una dipendenza dal coordinatore (saldo −4). Rimane quindi un collegamento dal pacchetto agli script. Una futura migrazione dell’ingresso CLI potrà eliminarlo.

semantic/paired_editions.py controlla i ruoli, l’appartenenza a una stessa edizione e registro, le impronte delle fonti rispetto alle modifiche e i saldi per stato. È usato prima della lettura privata di Cagliari e Lucca e dall’audit delle ricevute di Brescia. Prove sulle edizioni archiviate di Brescia (3.187 e 3.174), Brindisi (448), Cagliari (837) e Lucca (463). Potenza usa una fonte combinata ed è esclusa dal contratto a due fonti. Eseguire `pytest -q tests/test_national_supplements.py tests/test_audit_backend.py` nell’ambiente del progetto.

Restano distinti il controllo strutturale, il replay degli originali protetti e la decisione di rilascio. Nessuna modifica alle selezioni o alle autorizzazioni. Prossimo passaggio di Codex in #808: confrontare le proiezioni sulla stessa base e registrare la prima divergenza prima di ogni sostituzione.

## Versioni nazionali · pilota Brescia

[edition_manifest.py](../../src/white_list_archive/publishing/edition_manifest.py) conserva V1 e il riferimento CURRENT. V1 raccoglie gli otto aggiornamenti di serie precedentemente dichiarati in presences.SELECTION, l’impronta indipendente di presenze.json e i vincoli su 188 serie, 106 autorità e 85.088 presenze. Gli otto aggiornamenti non esauriscono le fonti nazionali. L’impronta copre anche il risultato delle correzioni, delle serie parziali e delle osservazioni. La selezione esposta dal registro rimane compatibile. Controllo degli originali e calcolo delle posizioni residue verificano lo stesso export. I replay storici restano associati alle rispettive prove, anche quando cambierà CURRENT.

Con `pytest -q tests/test_edition_manifest.py` confrontare entrambe le prove di Brescia con l'export nazionale e la ricevuta aggregata del 22. Il confronto controlla identità, ruoli, impronte, conteggi e date. Mantiene per costruzione le altre 186 serie del registro e calcola 85.075 presenze ipotetiche. Non riesegue gli originali delle 186 serie e non sostituisce la diversa prova privata sulle 140 serie.

Per la prossima versione aggiungere una voce distinta, preservando V1. Ottenere l'impronta attesa da evidenza indipendente, verificare gli scostamenti per fonte, ricostruire indice societario e residue e verificare separatamente CSV, JSON, accesso e decisioni per prodotto. Prima di cambiare CURRENT, Codex registra in #808 la base e le prove dei prodotti compatibili. Se la selezione cambia occorre aggiornare la prova della nuova versione conservando la fixture storica. Le ricevute restano nel loro archivio. Per annullare una modifica di codice usare una PR di revert. Un eventuale rilascio richiede il ripristino coordinato dei prodotti.

## Proiezioni coordinate

Il portale genera una coppia CSV/JSON dal registro verificato per ogni fase di costruzione. edition_projections.read_exports confronta colonne, valori, ordine, chiavi e totale. Il calcolo delle residue riusa la stessa selezione all’interno di ciascuna fase. Prima di scrivere l’indice societario si verifica la partizione dopo le integrazioni autorizzate. L’indice fiscale in memoria conserva per ogni identificativo non vuoto le posizioni nelle diverse serie. Il numero di valori distinti non è un conteggio di imprese accertate.

Per il confronto privato, edition_projections.candidate riceve la prova selezionata esplicitamente e il registro già verificato. Ricostruisce le presenze dalle osservazioni, riconcilia serie e stati, applica companies.project con le impronte delle righe, indicizza i riferimenti fiscali e calcola le residue con le stesse soppressioni del portale. Non applicare le eccezioni nazionali di copertura parziale a questo confronto di serie complete. Brescia usa il percorso protetto esistente e confronta anche l’impronta dell’indice con il riferimento indipendente del 22 dicembre. I saldi riguardano il perimetro societario candidato, prima delle eventuali ulteriori autorizzazioni di consultazione.

Eseguire `pytest -q tests/test_edition_projections.py tests/test_edition_manifest.py`. I test ordinari usano le due distribuzioni storiche con osservazioni sintetiche. La prova sugli originali richiede il job protetto su main. Se una proiezione diverge fermare la consegna, conservare la versione selezionata e registrare la prima divergenza in #808. La prova privata non modifica CURRENT. Ripristino del solo codice tramite revert della PR.

## Riconciliazione distribuita

Dopo il deploy, company_index.confirm verifica i byte sia di presenze.csv sia di presenze.json. Dalla stessa partizione verificata dell’indice e delle consultazioni separate produce il prospetto per serie e live_balance. Il riepilogo distingue autorità con tutte, alcune o nessuna presenza consultabile nel perimetro distribuito. Una copertura integrale delle righe selezionate non implica che la Prefettura abbia fornito tutte le serie richieste.

Ordinare le residue per volume, poi verificare fonte, autorizzazione e causa prima di stimare il recupero. Separare i canali di consultazione della stessa edizione. Non sommare versioni successive o trasferire schede dalla precedente. Per Brescia confrontare sempre la copertura di tutti i canali correnti con quella della nuova versione prima di promuoverla.

## Recupero documentale per occorrenza

scripts/fiscal_documentary_recovery.py riusa le righe già verificate nel job protetto e la partizione online vincolata alle impronte nazionali. Pilota Venezia, Terni, Savona, Vicenza e Rovigo. La richiesta isolata `[documentary-recovery]` su main usa il percorso fiscale esistente. Nessun nuovo servizio o pianificazione.

La chiave comprende autorità, registro, serie, popolazione e data. Per ciascuna serie sottrarre le occorrenze dell’indice o quelle della consultazione separata validata. Usare il numero letterale per la sottrazione e la denominazione per distinguere omonimie di numero. Se il numero manca si confronta il nome nel solo gruppo di origine. Questi confronti non costituiscono identificazione tra edizioni. Un abbinamento parziale con duplicati resta ambiguo. Se la sottrazione non è dimostrabile, trattenere tutta la serie per revisione.

La prova privata conserva origine e progressivo del replay, eventuale localizzatore, valori disponibili, sospensioni e saldo irrisolto. Il progressivo non sostituisce una coordinata fisica. Riutilizzare la ricevuta a parità di input. Prima della distribuzione verificare separatamente supporto, conflitti, perimetro del prodotto e decisione applicabile. Solo i saldi aggregati escono dal job. Un revert disattiva il percorso senza cancellare la storia privata.

La versione 2 conserva il localizzatore fisico disponibile e confronta anche lo stato originale per le schede societarie. Nel primo confronto (#1150, prova 7942dc06) a Venezia 22 occorrenze residue restavano indistinguibili usando solo numero e nome. Il lettore privato può recuperare entrambi i campi anche sulle righe sospese. La proiezione societaria esclude lo stato sconosciuto. Applicare questo vincolo prima di distinguere gli omonimi e lasciare sospesi i casi ancora ambigui. Il canale HTML separato resta privo di stati individuali.

## Contratto di coppia esplicito

Il controllo offline `semantic.paired_editions.paired_counts_for_scope`
riceve da chi possiede il binding verificato il registro e le due chiavi
opache per ruolo, oltre ad autorità e data. Non deduce il ruolo dal nome
della fonte. Il precedente ingresso `paired_counts` mantiene la convenzione
storica e delega allo stesso controllo, senza modificare i chiamanti fiscali.
Un registro identico nelle due righe non basta quando il chiamante dispone
del registro atteso indipendente. Coppie miste, chiavi invertite, registri
incompatibili e stati fuori ruolo restano rifiutati.

`pytest -q tests/test_paired_editions.py tests/test_audit_backend.py tests/test_national_supplements.py` verifica le due edizioni Brescia (3.187 e 3.174), Como 24 dicembre (418),
Brindisi 18 dicembre (448) e il rifiuto della coppia Biella 21 dicembre
con stati incompatibili nel ruolo domande. Gli alias sintetici di Como
non modificano alcun binding reale. È un confronto strutturale sui
manifesti già conservati, non una rilettura degli originali o una
nuova approvazione. Nessuna modifica a CURRENT o alla riconciliazione
fiscale. Ripristino del solo codice tramite revert.


## Identità di versione indipendente dal manifesto

Il controllo strutturale di coppia resta compatibile con i chiamanti
esistenti. Per un nuovo confronto con una versione già identificata usare
`paired_counts_for_version` con le due impronte SHA-256 per ruolo ottenute
da evidenza indipendente dal manifesto candidato. La concordanza interna
fra config e changes, anche con uguale data e saldi, non dimostra l'identità
della versione. Il controllo esplicito rifiuta pin mancanti o malformati,
pin scambiati e la sostituzione coerente di una delle due fonti.

I test offline conservano i saldi di Brescia 15/22 dicembre (3.187/3.174)
e Como 24 dicembre (418) e usano pin di fixture congelati separatamente
dal documento sottoposto al controllo. Non sono una nuova lettura degli
originali né un'autorizzazione. `pytest -q tests/test_paired_editions.py`.
Nessuna modifica ai chiamanti fiscali, selettori o distribuzione. L'adozione
operativa richiede i pin effettivi della prova autorizzata. Revert della
sola PR per ripristinare il codice precedente.

## Identità dell'estrazione separata dai byte sorgente

Per il confronto offline di un replay già identificato,
`paired_counts_for_replay` aggiunge a `paired_counts_for_version` un
`ReplayPin` indipendente per ruolo: famiglia del parser, versione e SHA-256
dei record estratti. A byte e conteggi invariati un cambio di parser o di
risultato può invalidare la prova precedente. Il controllo confronta i
metadati del manifesto con quelli attesi; non ricalcola il digest dei record,
non legge gli originali, non identifica amministrativamente le imprese.
Le impronte attese devono provenire da una prova separata già verificata,
mai dal candidato sottoposto al controllo.

`pytest -q tests/test_paired_editions.py` confronta le fixture congelate
di Brescia 15/22 dicembre (3.187/3.174) e Como 24 dicembre (418).
I casi negativi conservano byte e saldi ma cambiano digest dei record,
famiglia o versione del parser, omettono metadati o scambiano i ruoli.
Il controllo strutturale e quello dei soli byte rimangono compatibili
con i chiamanti esistenti. Nessuna modifica alle prove fiscali, selettori,
autorizzazioni o prodotti. L'adozione operativa richiede i pin effettivi
della prova protetta; rollback del codice tramite revert della PR.


## Saldi per stato separati dall'identità dell'estrazione

`paired_counts_for_replay` accetta facoltativamente `expected_counts`,
un saldo atteso indipendente dal candidato e dai pin di replay: esattamente
`listed`, `renewal_update_in_progress` e `pending`, con interi non negativi.
Un digest dei record coincidente non dimostra che i saldi riportati nel
manifesto siano gli stessi della prova verificata. Anche una variazione
compensata tra iscritte e rinnovi, a totale invariato, deve essere rifiutata
quando è richiesto questo confronto. Un pin incompleto, con stati aggiuntivi
o tipi non validi non viene corretto implicitamente.

L'omissione del parametro conserva il controllo di sola identità di replay,
senza attestare la concordanza con una proiezione indipendente.
Per richiedere anche il confronto dei saldi il chiamante deve fornire
i tre conteggi della prova già verificata della stessa edizione, senza
derivarli dal candidato. Non si trasferiscono pin o autorizzazioni tra versioni.

`pytest -q tests/test_paired_editions.py` verifica Brescia 15/22 dicembre
(3.187/3.174) e Como 24 dicembre (418) con i saldi per stato congelati
nelle fixture. I casi negativi simulano scambi di stato e variazioni
coerenti del totale con byte e digest invariati, nonché pin malformati.
La prova è documentale sui metadati: non rilegge gli originali, non
ricalcola i digest dei record e non autorizza la pubblicazione.
Nessun cambio ai chiamanti fiscali, ai selettori o al DB.
Rollback con revert della sola PR tecnica.


## Controllo di una fonte separato dalla composizione della coppia

`semantic.paired_editions.source_role_counts` esegue il controllo
strutturale su una singola fonte e il relativo riepilogo, con autorità,
registro, data, chiave e ruolo forniti esplicitamente. Restituisce solo
gli stati del ruolo richiesto: non attribuisce zero all'altro ruolo
quando il relativo documento manca. `paired_counts_for_scope` conserva
il requisito delle due fonti e compone i risultati dello stesso
controllo per ruolo. I pin indipendenti di versione, estrazione e saldo
restano nei contratti esistenti, invariati.

`pytest -q tests/test_paired_editions.py` confronta separatamente
iscritte/rinnovi e domande nelle fixture di Brescia 15/22 dicembre
(2.191/996 e 2.204/970) e Como 24 dicembre (399/19). Verifica che una
sola fonte non soddisfi il contratto di coppia; rifiuta binding e stati
incompatibili e metadati di un'altra edizione. Il controllo singolo
resta diagnostico, non verifica gli originali, non identifica
indipendentemente i byte e non attesta completezza o autorizzazione.
Nessuna modifica ai dati, chiamanti fiscali, selettori o distribuzione.
Rollback del solo codice tramite revert della PR.


## Identità di replay della singola fonte

`source_role_counts_for_replay` separa la disponibilità della prova per
un ruolo dalla disponibilità della coppia. Riceve il binding esplicito,
il digest della fonte e il pin di replay indipendenti, oltre alla
versione del parser registrata per il ruolo. Può confrontare anche il
saldo atteso dei soli stati pertinenti. Rifiuta una sostituzione coerente
del documento, della famiglia/versione del parser o del digest dei record,
nonché saldi incompatibili. Non introduce stati dell'altro ruolo.
Il contratto di coppia conserva le verifiche di completezza e condivide
la validazione dei pin e dei metadati di replay senza cambiare i chiamanti.

`pytest -q tests/test_paired_editions.py` verifica separatamente i due ruoli
nelle fixture di Brescia 15/22 dicembre (2.191/996 e 2.204/970) e Como
24 dicembre (399/19). I casi negativi simulano prove incompatibili,
pin mancanti e saldi che includono l'altro ruolo. Una singola fonte
non completa una coppia. Nessuna nuova lettura degli originali, ricalcolo
dei digest, autorizzazione, modifica fiscale o promozione di prodotti.
Rollback con revert della sola PR tecnica.
