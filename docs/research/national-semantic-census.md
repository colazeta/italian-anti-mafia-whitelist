# Censimento semantico nazionale

[Programma in cinque fasi](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/723) · [Esecuzioni](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/workflows/national-semantic-census.yml)

## Riproduzione

Dalla radice del progetto, con Python 3.12 o successivo, eseguire il primo comando per il quadro offline. Gli altri due aggiungono le misure effettive dei campi dello storico selezionato. Usare una directory temporanea locale per i derivati.

```sh
export PYTHONPATH=src
python -m white_list_archive.semantic.national_census --summary
work=$(mktemp -d)
python -m white_list_archive.publishing.public_snapshot restore --manifest data/publication/public_snapshot.json --data "$work/selected"
python -m white_list_archive.semantic.national_census --registry "$work/selected/registry.json" > "$work/census.json"
```

Il workflow ripete il calcolo su modifiche pertinenti di main, sulle PR del censimento e su richiesta. Nel riepilogo del job si trovano i conteggi aggregati e la matrice per autorità. Il JSON completo si rigenera con i comandi sopra alla revisione del job. Nessuna promozione di fonti o pubblicazione di righe.

## Come leggere la matrice

- **Ambiti**. La base è il repertorio territoriale. Per ciascuna coppia autorità e regime si ricalcola il [bilancio delle fonti](../architecture/geography-and-population-coverage.md) da inventario, pagine verificate, robot, acquisizioni riesaminate e configurazione dello storico. Si aggiungono le verifiche pendenti. Una serie combinata copre due popolazioni e vale una sola serie. Una pagina candidata rimane da verificare. Il campo gate descrive il prossimo controllo e non autorizza alcuna operazione. Se automation_routing_complete è falso si ferma ogni instradamento automatico.
- **Profili**. Si contano le serie con associazione esplicita convalidata fra serie, famiglia e profilo, con lo stesso contratto. Altri percorsi di estrazione possono essere operativi. La configurazione non dimostra l'esecuzione di una proiezione.
- **Registro nazionale**. Si ricostruiscono le serie ammesse con presences.exports, comprese sostituzioni e coperture parziali. Le date di osservazione restano distinte dalle date di riferimento. Le presenze contano righe, anche ripetute per impresa. Un trattino indica che manca la misura. Lo zero di una serie presente è conservato.
- **Storico**. Il denominatore offline è la somma attesa per le serie selezionate. Solo dopo verifica di dimensione, SHA-256, contratto, unicità dei localizzatori e quadratura delle edizioni si misurano i campi. Ogni conteggio indica righe con almeno un valore testuale non vuoto, anche se il valore è ambiguo o impreciso. Per identifiers conta il testo o raw_value, per application_date e physical_locator si considerano anche i plurali. date_conflict conta le segnalazioni esplicite. Un campo vuoto può essere inapplicabile o oscurato. I valori null indicano misura indisponibile. Le sezioni originali non dimostrano l'iscrizione per attività richiesta.
- **Limiti**. L'accostamento tra registro, ambiti e storico avviene solo per autorità. Nessuna equivalenza implicita tra chiavi di serie, regime e registro. Una riga storica non descrive automaticamente l'edizione nazionale più recente. Mancano ancora le misure interne di entità e relazioni canoniche e la verifica delle duplicazioni tra imprese. Nessuna assenza dimostra un esito amministrativo.

## Verifiche di popolamento (fase 1b)

Il formato JSON 2 aggiunge `archive_audit` al riepilogo, `audit` a ogni edizione dello storico e `parser_audit` per nome e versione osservati. Senza archivio verificato le tre misure restano nulle. Il riepilogo di Actions espone le matrici per edizione e per versione. Non sommare le due viste.

### Controlli sulle righe storiche

Per ogni coppia si contano quattro casi disgiunti nella stessa riga. Sono presenti entrambi i valori, solo il testo grezzo, solo la rappresentazione strutturata o nessuno dei due. Il totale deve coincidere con il denominatore. Le varianti multiple valgono una sola presenza.

| Campo | Rappresentazione grezza nel derivato | Rappresentazione strutturata |
|---|---|---|
| Identificativi | identifier_field_raw | identifiers con testo o raw_value |
| Attività richieste | requested_activities_raw | requested_activities |
| Domanda | source_fields.application_date_raw o application_date_raw_variants | application_date o application_dates |
| Iscrizione osservata | source_fields.listing_date_raw_variants | observed_listing_date |
| Scadenza osservata | source_fields.expiry_date_raw_variants | observed_expiry_date |

Un valore presente su un lato solo può dipendere dalla proiezione pubblica. Serve una verifica della fonte per attribuire la causa. Il localizzatore fisico può rimandare a una pagina, una riga di foglio o un riferimento nativo. Una segnalazione di conflitto data e una coppia malformata sono conteggi separati, anche sulla stessa riga.

Per le righe con solo identificativo grezzo il rapporto distingue undici cifre ASCII, sedici caratteri alfanumerici ASCII, soli caratteri non alfanumerici e altre forme. La classificazione riguarda il testo dopo aver eliminato gli spazi esterni e non valida alcun codice. Il log riporta fino a cinque serie con il maggior numero assoluto di casi per ogni controllo. Il confronto non corregge per la dimensione delle edizioni.

La verifica delle ripetizioni confronta soltanto righe con denominazione e identificativo estratto nella medesima edizione. Verifica uguaglianza esatta di denominazione, identificativi, sedi, stato, esito, date selezionate, attività richieste e sezioni. Conserva l'ordine degli elenchi e distingue stringhe differenti. Si contano righe eleggibili, gruppi ripetuti e tutte le righe dei gruppi ripetuti. I valori confrontati restano in memoria. Questa verifica non identifica imprese uniche e non elimina osservazioni.

### Controlli interni su PostgreSQL 18

Il modulo `semantic.internal_census` espone `audit(conn)` per una connessione psycopg inattiva in ambiente autorizzato. Esamina i 40 oggetti di `publishing.model_population.OBJECTS` in sola lettura e in un'unica istantanea. Per ogni oggetto distingue assenza, accesso limitato (inclusa sicurezza per riga attiva), tabella vuota e misurazione. Per ogni colonna conta valori SQL nulli e non nulli, comprese le stringhe vuote in questi ultimi. Per ogni chiave esterna distingue componenti tutte nulle, parziali o complete. Verifica le corrispondenze con le sole destinazioni leggibili del catalogo, rispettando le chiavi composte. Una destinazione fuori perimetro resta senza misura.

`semantic.edition_census.edition_audit(conn)` usa un'altra transazione di sola lettura. Raggruppa le osservazioni effettivamente proiettate per serie, edizione e singola proiezione riuscita. Le edizioni prive di proiezione non ricevono uno zero. Aggrega separatamente identificativi, sedi, rapporti, procedimenti e settori prima di collegarli. Più esecuzioni riuscite della riconciliazione sulla stessa osservazione rimangono distinte dalle decisioni univoche. Non sommare versioni alternative. Confrontare i due rapporti soltanto su una base stabile.

La CI verifica il caso sintetico con una chiave composta. Il [pilota di Cosenza](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/workflows/cosenza-content-capture.yml) applica entrambe le letture alle due edizioni congelate, dopo il controllo di idempotenza e prima dell'esportazione. Il riepilogo del job mostra per ogni oggetto il numero di righe, gli attributi con almeno un valore SQL non nullo e i vincoli con corrispondenze. Il log riporta solo misure aggregate. Il confronto con le tabelle globali vale unicamente nel database effimero isolato del pilota. Non estendere i risultati alle altre autorità. Nessuna nuova connessione al database nazionale o esportazione di dati individuali.

### Ferrara ordinaria · 20 settembre 2026

La regola `ferrara-ordinary-source-section-v1` collega ciascuna osservazione alla precedente intestazione della [tabella originale](../sources/ferrara-operational-check-2026-09-20.md), solo con documento, autorità, registro, popolazione ed edizione corrispondenti. L'intestazione è citata tramite impronta del PDF e coordinate di pagina e riga. La sezione continua su più pagine fino alla successiva intestazione. La riga principale contiene l’identificativo e la scadenza. Il lettore storico attribuiva alla denominazione precedente un frammento della descrizione del settore X. La verifica della cella iniziale di pagina 76 consente di separarlo nella correzione privata e conservare sia l’originale sia la rettifica. Delle 28 continuazioni storiche rimangono 27 frammenti di dati e un titolo. Ogni altro attraversamento interrompe il controllo. La verifica indipendente confronta le dieci intestazioni con le pagine iniziali rilevate nel testo PDF. Nove sono in tabella. A pagina 75 si verifica geometricamente la posizione del titolo X sotto la decima e ultima riga della tabella e si conserva il riferimento al titolo della pagina. I controlli del lettore originale restano invariati.

Il censimento confronta le ripetizioni esatte prima e dopo l'aggiunta della sezione come dimensione separata. Il totale delle righe di fonte rimane invariato. Si mantiene il riferimento originale di ogni appartenenza, senza attribuire un settore canonico, inferire identità o accorpare righe. Le altre edizioni richiedono verifica autonoma. Il workflow Ferrara verifica l'originale, mentre il censimento periodico può applicare i riferimenti verificati al derivato selezionato anche offline.

### Riesame delle date, delle ripetizioni residue e delle coordinate

Il controllo usa soltanto righe della selezione verificata. Le segnalazioni di discordanza possono riguardare anche lo stato di aggiornamento. Il rapporto distingue i campi effettivi e conta una volta le righe con più segnalazioni. Per le date si preservano varianti, data già proiettata e testo originale. Un'altra cella valida può confermare una data esistente. Una proposta richiede un valore di calendario esplicito, univoco e senza varianti inconciliabili. Nessuna integrazione di anni troncati e nessuna promozione automatica di un esito. Le restanti anomalie rimangono in revisione.

Dopo la separazione per sezione, ogni gruppo residuo viene confrontato per valori di fonte, posizioni distinte, ancoraggi distinti o evidenza insufficiente. A Padova si distingue una ripetizione già controllata dal lettore. Nessun criterio consente la rimozione automatica di osservazioni.

Il censimento riporta separatamente coordinate osservate e coordinate calcolate su griglie documentate di Bergamo, Catania, Matera e Piacenza. Per Bari, Udine, Messina e Lucca si ricavano la pagina e l'ordine tra le imprese della pagina, escludendo le intestazioni. Tale ordine può differire dalla riga della tabella. Per le due serie di Messina la firma pubblicata è `@1` nel repertorio storico, mentre il modulo di lettura dichiara la revisione 2. Il controllo usa la firma associata alla specifica distribuzione. A Viterbo il lettore verifica una sola impresa numerata per pagina. Una griglia vale soltanto per la combinazione verificata di fonte, autorità, registro, popolazione, data, impronta, lettore, versione, localizzatore e progressivo.

Per dieci autorità il job tenta di rileggere i PDF delle serie selezionate. Il modulo `semantic.locator_replay` recupera in privato le posizioni che il lettore aveva prima della proiezione pubblica. Richiede SHA-256 e concordanza puntuale con le osservazioni. A Caserta collega l’indice di origine alla pagina, tabella e riga del lettore, verificando ogni progressivo. Ad Agrigento la prima pagina non contiene osservazioni. Per le domande si utilizzano i [conteggi per pagina verificati](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51952285122) che collocano le due osservazioni ripetute su pagine consecutive. Per le iscritte si ricostruiscono le pagine durante la rilettura. A Genova le sei domande ricomposte da due tabelle a pagina 7 hanno la sola coordinata di pagina. Il riepilogo distingue pagine da righe, documenti cambiati e documenti indisponibili. Riutilizzare `scripts/replay_field_evidence.py "$work/selected/registry.json" --originals DIRECTORY` con gli originali locali denominati per impronta. Senza directory si usano solo gli URL ufficiali configurati. Un file sostituito rimane escluso. I risultati del riesame sono aggiuntivi, senza modifica retroattiva del registro.

### Coda dei localizzatori per ambito (fase 1b)

Il riesame delle posizioni raggruppa le partizioni delle serie già selezionate per autorità, registro e popolazione documentale. Una serie combinata mantiene il proprio ambito, senza essere contata nuovamente nei due ruoli. Ogni ambito distingue localizzatori osservati, derivati, riletti a livello di pagina o riga e indisponibili; per questi ultimi mantiene le cause di sospensione del controllo. I denominatori delle serie, degli ambiti e dell'intero archivio devono coincidere. Gli ambiti con residuo positivo sono ordinati dal più piccolo; quelli senza residuo seguono. La graduatoria non ordina l'ammissione di fonti o pubblicazioni e non dimostra l'assenza di un originale. Il calcolo riutilizza le partizioni dello stesso job, non richiede nuove riletture, non esporta coordinate individuali e non attribuisce nuovi localizzatori.

## Prima rilevazione offline

Riferimento [6c152bf](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/6c152bf22e9ca825f4a53e7733556e18a91a9f55), 26 dicembre 2026. La tabella è una base di confronto fissa. Per i risultati aggiornati usare il workflow.

Su 110 ambiti, 106 hanno entrambe le popolazioni in inventario. Per 75 la coppia di fonti è approvata per il robot, per 10 ci sono acquisizioni riesaminate, per uno prove parziali e per 20 il solo inventario. Quattro ambiti sono in verifica. Solo 2 serie su 198 hanno un collegamento esplicito convalidato al profilo semantico. Il registro ricostruito conta 80.998 presenze su 174 serie. Lo storico selezionato public-data-51875676598-1 ne prevede 74.505. I due totali si sovrappongono.

| Autorità | Ambiti completi / attesi | Serie con profilo / inventario | Copertura nazionale | Presenze | Righe attese nello storico |
|---|---:|---:|---|---:|---:|
| agrigento | 1 / 1 | 0 / 2 | Nazionale | 1161 | 1161 |
| alessandria | 1 / 1 | 0 / 2 | Nazionale | 455 | 455 |
| ancona | 1 / 1 | 0 / 1 | Nazionale | 577 | 577 |
| aosta | 1 / 1 | 0 / 2 | Nazionale | 382 | 382 |
| arezzo | 1 / 1 | 0 / 2 | Nazionale | 364 | 364 |
| ascoli-piceno | 1 / 1 | 0 / 3 | Nazionale | 601 | 601 |
| asti | 1 / 1 | 0 / 2 | Nazionale | 301 | 301 |
| avellino | 1 / 1 | 0 / 2 | Nazionale | 627 | 627 |
| bari | 1 / 1 | 0 / 2 | Nazionale | 1670 | 1670 |
| barletta-andria-trani | 1 / 1 | 0 / 2 | Nazionale | 574 | 574 |
| belluno | 1 / 1 | 0 / 1 | Nazionale | 402 | 402 |
| benevento | 1 / 1 | 0 / 2 | Nazionale | 938 | 938 |
| bergamo | 1 / 1 | 0 / 2 | Nazionale | 2046 | 2046 |
| biella | 1 / 1 | 0 / 2 | Nazionale | 248 | 243 |
| bologna | 2 / 2 | 0 / 4 | Nazionale | 2365 | 2365 |
| bolzano-bozen | 1 / 1 | 0 / 2 | Nazionale | 1222 | 1222 |
| brescia | 1 / 1 | 0 / 2 | Nazionale | 3187 | 3334 |
| brindisi | 1 / 1 | 0 / 2 | Nazionale | 448 | 411 |
| cagliari | 1 / 1 | 0 / 2 | Nazionale | 837 | 801 |
| caltanissetta | 1 / 1 | 0 / 2 | Nazionale | 806 | 806 |
| campobasso | 1 / 1 | 0 / 2 | Nazionale | 342 | 342 |
| caserta | 1 / 1 | 0 / 2 | Nazionale | 2158 | 2158 |
| catania | 1 / 1 | 0 / 2 | Nazionale | 2037 | 2037 |
| catanzaro | 1 / 1 | 0 / 2 | Nazionale | 887 | 887 |
| chieti | 1 / 1 | 0 / 2 | Nazionale | 936 | 936 |
| como | 1 / 1 | 0 / 2 | Nazionale | 413 | 418 |
| cosenza | 1 / 1 | 1 / 2 | Nazionale | 1334 | 1334 |
| cremona | 1 / 1 | 0 / 1 | Nazionale | 187 | 187 |
| crotone | 1 / 1 | 0 / 2 | Nazionale | 505 | 505 |
| cuneo | 1 / 1 | 0 / 2 | Nazionale | 516 | 516 |
| enna | 1 / 1 | 0 / 1 | Nazionale | 515 | 515 |
| fermo | 1 / 1 | 0 / 2 | Nazionale | 249 | 249 |
| ferrara | 2 / 2 | 0 / 4 | Nazionale | 1583 | 1583 |
| firenze | 1 / 1 | 0 / 2 | Nazionale | 664 | 664 |
| foggia | 1 / 1 | 0 / 2 | Nazionale | 958 | 958 |
| forli-cesena | 1 / 1 | 0 / 1 | Nazionale | 749 | 749 |
| frosinone | 1 / 1 | 0 / 2 | Nazionale | 1236 | 1236 |
| genova | 1 / 1 | 0 / 2 | Nazionale | 762 | 762 |
| gorizia | 1 / 1 | 0 / 2 | Nazionale | 127 | 127 |
| grosseto | 1 / 1 | 0 / 2 | Nazionale | 418 | 418 |
| imperia | 1 / 1 | 0 / 2 | Nazionale | 273 | 273 |
| isernia | 0 / 1 | 0 / 0 | Solo documentale | 42 | — |
| la-spezia | 1 / 1 | 0 / 2 | Solo documentale | 13 | — |
| laquila | 1 / 1 | 0 / 2 | Nazionale | 695 | 695 |
| latina | 1 / 1 | 0 / 2 | Solo documentale | 202 | — |
| lecce | 1 / 1 | 0 / 2 | Nazionale | 915 | 915 |
| lecco | 1 / 1 | 0 / 2 | Nazionale | 256 | 256 |
| livorno | 1 / 1 | 0 / 1 | Solo documentale | 155 | — |
| lodi | 1 / 1 | 0 / 2 | Nazionale | 175 | 175 |
| lucca | 1 / 1 | 0 / 2 | Nazionale | 463 | 402 |
| macerata | 1 / 1 | 0 / 2 | Nazionale | 1358 | 1358 |
| mantova | 1 / 1 | 0 / 1 | Solo documentale | 44 | — |
| massa-carrara | 1 / 1 | 0 / 1 | Solo documentale | 130 | — |
| matera | 1 / 1 | 0 / 2 | Nazionale | 338 | 338 |
| messina | 1 / 1 | 0 / 2 | Nazionale | 1034 | 1034 |
| milano | 1 / 1 | 0 / 1 | Nazionale | 2611 | 2611 |
| modena | 2 / 2 | 0 / 4 | Nazionale | 3792 | 3792 |
| monza-e-della-brianza | 1 / 1 | 0 / 1 | Solo documentale | 49 | — |
| napoli | 1 / 1 | 0 / 2 | Nazionale | 4830 | 4830 |
| novara | 1 / 1 | 0 / 2 | Solo documentale | 244 | — |
| nuoro | 0 / 1 | 0 / 0 | Solo documentale | 285 | — |
| oristano | 1 / 1 | 0 / 2 | Solo società | 125 | — |
| padova | 1 / 1 | 0 / 2 | Nazionale | 1005 | 1005 |
| palermo | 1 / 1 | 0 / 2 | Nazionale | 1538 | 1538 |
| parma | 1 / 1 | 0 / 2 | Nazionale | 1036 | 1036 |
| pavia | 1 / 1 | 0 / 1 | Solo documentale | 219 | — |
| perugia | 1 / 1 | 0 / 2 | Nazionale | 2263 | 2263 |
| pesaro-e-urbino | 1 / 1 | 1 / 1 | Nazionale | 484 | 484 |
| pescara | 1 / 1 | 0 / 2 | Nazionale | 642 | 642 |
| piacenza | 1 / 1 | 0 / 2 | Nazionale | 570 | 570 |
| pisa | 1 / 1 | 0 / 3 | Nazionale | 449 | 449 |
| pistoia | 1 / 1 | 0 / 2 | Nazionale | 317 | 317 |
| pordenone | 1 / 1 | 0 / 2 | Nazionale | 433 | 433 |
| potenza | 1 / 1 | 0 / 1 | Nazionale | 1063 | 1036 |
| prato | 1 / 1 | 0 / 2 | Nazionale | 160 | 160 |
| ragusa | 1 / 1 | 0 / 2 | Solo documentale | 42 | — |
| ravenna | 1 / 1 | 0 / 1 | Nazionale | 706 | 706 |
| reggio-calabria | 1 / 1 | 0 / 2 | Solo documentale | 669 | — |
| reggio-emilia | 2 / 2 | 0 / 4 | Solo documentale | 1000 | — |
| rieti | 1 / 1 | 0 / 2 | Solo documentale | 277 | — |
| rimini | 0 / 1 | 0 / 0 | Solo documentale | 426 | — |
| roma | 1 / 1 | 0 / 2 | Nazionale | 4428 | 4428 |
| rovigo | 1 / 1 | 0 / 2 | Solo documentale | 285 | — |
| salerno | 1 / 1 | 0 / 2 | Nessuna presenza | — | — |
| sassari | 1 / 1 | 0 / 1 | Nazionale | 478 | 478 |
| savona | 1 / 1 | 0 / 2 | Solo società | 135 | — |
| siena | 1 / 1 | 0 / 2 | Solo documentale | 14 | — |
| siracusa | 1 / 1 | 0 / 2 | Nazionale | 419 | 419 |
| sondrio | 1 / 1 | 0 / 2 | Nessuna presenza | — | — |
| taranto | 1 / 1 | 0 / 2 | Nazionale | 628 | 609 |
| teramo | 1 / 1 | 0 / 2 | Solo documentale | 282 | — |
| terni | 1 / 1 | 0 / 1 | Solo documentale | 383 | — |
| torino | 1 / 1 | 0 / 2 | Nazionale | 1663 | 1663 |
| trapani | 1 / 1 | 0 / 2 | Nazionale | 555 | 555 |
| trento | 1 / 1 | 0 / 2 | Nazionale | 1464 | 1464 |
| treviso | 1 / 1 | 0 / 2 | Solo documentale | 57 | — |
| trieste | 1 / 1 | 0 / 2 | Solo documentale | 39 | — |
| udine | 1 / 1 | 0 / 2 | Nazionale | 1450 | 1450 |
| varese | 1 / 1 | 0 / 2 | Nessuna presenza | — | — |
| venezia | 1 / 1 | 0 / 2 | Solo società | 662 | — |
| verbano-cusio-ossola | 1 / 1 | 0 / 2 | Solo documentale | 73 | — |
| vercelli | 0 / 1 | 0 / 0 | Solo documentale | 85 | — |
| verona | 1 / 1 | 0 / 2 | Solo documentale | 214 | — |
| vibo-valentia | 1 / 1 | 0 / 2 | Solo documentale | 218 | — |
| vicenza | 1 / 1 | 0 / 2 | Solo documentale | 91 | — |
| viterbo | 1 / 1 | 0 / 2 | Nazionale | 260 | 260 |


### Denominatore residuo per edizione selezionata

Il riepilogo del replay espone anche una matrice per ogni serie e data della
selezione verificata, incluse le serie non instradate verso i lettori. Per ogni
edizione le righe osservate, derivate, rilette con precisione di riga o pagina
e ancora non localizzabili costituiscono una partizione del denominatore.
Il controllo distingue `not_routed` (nessun lettore invocato), originale mancante,
risorsa non supportata, accesso non riuscito, impronta cambiata e replay fallito.
Non attribuisce assenza di informazione alla fonte. Un esito incoerente con il
numero di righe mancanti arresta il controllo; un replay fallito continua a
far fallire il job dopo la rendicontazione delle altre serie. Il totale dei
residui per causa deve coincidere con il totale nazionale. Il riepilogo contiene
solo chiavi e date di serie pubbliche e contatori, nessuna posizione individuale.

## Identificativi fiscali

[Audit su GitHub Actions](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/workflows/national-fiscal-audit.yml). Dopo il ripristino descritto sopra eseguire `python -m white_list_archive.semantic.fiscal_audit "$work/selected/registry.json"`. Riepilogo per autorità e log aggregati. Nessun identificativo in uscita.

Il calcolo usa il registro storico verificato, al netto delle intestazioni strutturali escluse. Lo confronta con le presenze correnti per autorità, registro, serie, popolazione, data e numerosità. Il totale storico comprende le edizioni sostituite e non va sommato al corrente. Le serie senza confronto individuale sono non misurate, anche quando esiste una ricevuta riservata separata, come per le [sei osservazioni](../operations/documentary-six-2026-12-26.md). Domande e iscrizioni restano osservazioni separate.

- rows e names contano righe misurate e denominazioni non vuote. no_field indica assenza in entrambi i campi estratti. Non dimostra assenza nel documento. unresolved indica testo senza formato riconosciuto. recoverable richiede un valore formalmente ammesso nel campo originale, mancante nello strutturato, senza conflitto fra insiemi riconosciuti.
- with_token include numeri di undici cifre e CF alfanumerici riconoscibili. cf include CF alfanumerici e numeri con etichetta specifica. vat richiede etichetta specifica. both richiede entrambi. mixed_number comprende numeri senza tipo certo. Una cifra di controllo corretta non certifica esistenza o titolarità.
- valid_rows e failed_rows possono sovrapporsi in celle multiple. Il controllo numerico usa la regola del progetto, inclusa l'esclusione di numeri con meno di tre cifre diverse. Per CF alfanumerici si controllano formato, lettera del mese e carattere di controllo. distinct_valid deduplica i valori ammessi a livello nazionale. distinct_confirmed richiede inoltre riscontro singolo nei due campi. Non equivale a imprese distinte.

Dopo i cicli dei robot, di trasformazione o di revisione esterna su main il workflow ricalcola la selezione ammessa senza leggere artefatti a monte. Anche le modifiche alla selezione avviano un calcolo. In parallelo le trasformazioni e le estrazioni candidate registrano fiscal_audit nella ricevuta privata per lotto, anche al riuso. Non sommare lotti, esecuzioni o ricevute al totale nazionale. Le acquisizioni senza estrazione non danno misure fiscali. Nessun cambio di pubblicazione.

Le [ricevute del 28 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52286277532/job/161698447137) contano separatamente solo a parità di autorità, registro, serie, ruolo, data, numerosità e impronta. Se manca il confronto con lo storico (unmeasured), si distinguono righe già verificate con ricevuta (receipt_rows, di cui receipt_numeric_pass con controllo numerico positivo) e residue (pending). Presenze = rows + receipt_rows + pending. Le ricevute non alimentano la deduplicazione.

### Brescia e acquisizione senza database

Il job protected-pairs su main produce la matrice nazionale estesa. Il job fiscal conserva la base riproducibile senza credenziali. Il primo verifica gli [originali del 15 dicembre](../sources/brescia-2026-12-15-7d7c99c2ab2608d0.md), dimensioni, profili, impronte delle righe, ruoli e selezione corrente. Conserva entrambe le serie complete nella famiglia privata observations, con campo fiscale originale e identificativi estratti. La rilettura esatta precede il ricalcolo dei distinti. Non sommare le due matrici. Una nuova selezione richiede una nuova verifica.

Prima di qualsiasi scrittura delle nuove interpretazioni in PostgreSQL, il trasformatore delle fonti già associate usa --archive-only con gli stessi controlli su catalogo, originali, composizione dei fascicoli e compatibilità del lettore. Salva osservazioni, diagnostica e riferimenti alla cattura in un oggetto immutabile con verifica dei byte. Il rapporto operativo privato collega l'impronta agli indicatori. Una rilettura privata non incrementa i conteggi PostgreSQL. Restano separati il recupero dei dati pregressi in PostgreSQL, i controlli relazionali e gli indicatori del database. I documenti incompatibili rimangono in quarantena. Le nuove URL seguono la procedura autonoma di estrazione delle candidature.

### Venezia del 18 dicembre e verifica del percorso indipendente

Alla matrice estesa si aggiungono soltanto i 1.499 gruppi del documento delle iscritte e i 251 delle richiedenti della [partizione verificata](../../data/publication/documentary/venezia-2026-12-18.json). Si riproducono gli originali, le impronte delle righe e la partizione completa. Restano esclusi i 172 gruppi con riserve su struttura, campi o concordanza di lettura. La chiave fisica lega denominazione e cella fiscale originale alla medesima riga. Si conservano anche i valori che falliscono il controllo formale. Le riserve su date, identità e stato non vengono sciolte. Nessuna promozione pubblica.

Il salvataggio privato delle nuove interpretazioni parte anche con database disponibile. I report di archivio e SQL hanno percorsi separati. archive_verified conta solo le riletture confermate. Un errore del lettore resta visibile come quarantena senza generare un secondo errore di disponibilità SQL. Le scritture SQL tentate e fallite restano errori.

### Potenza del 20 dicembre

La [fonte combinata](../sources/potenza-private-trial-2026-12-20.md) è osservata il 20 dicembre. La data dell'osservazione non è una data di edizione ufficiale. Il job protetto rilegge l'originale e verifica la dimensione, le impronte del contenuto e delle righe, la distribuzione degli stati e il collegamento univoco a ciascun ID della fonte. Conserva la cella originale partita_iva_cf nella serie privata, anche quando il controllo formale fallisce. Il tipo dei numeri di undici cifre rimane indeterminato in assenza di indicazioni specifiche. Ricalcola i distinti nazionali solo dopo la rilettura.

Il lettore privato delle tabelle PDF versione 2 aggiunge i formati di Lecce, Pisa e Torino per le due popolazioni e quello delle iscritte di Messina. La colonna fiscale accetta anche singoli CF alfanumerici con controllo formale positivo. Restano necessari intestazione, registro, geometria e date concordanti. Le righe prive dei requisiti restano in verifica. I contatori new_grid_v2_documents e new_grid_v2_rows misurano le estrazioni nuove nei sette formati. Nessuna assegnazione automatica di stato, collegamento di impresa o pubblicazione.

### Salerno del 26 dicembre

Il job protetto rilegge le [tabelle archiviate](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52286277532/job/161698447137) con impronta vincolata. Ripete la riconciliazione di 10 settori e 53 pagine di domande e verifica la precedente proiezione. Conserva la denominazione e la cella mista P.IVA o Cod. Fisc. di ciascuna delle 696 posizioni documentate nelle sezioni e delle 352 domande selezionate. Una posizione ripetuta in più settori vale una volta. Si conservano separatamente entrambe le celle quando c'è riscontro fra domanda e iscrizione. Nessuna deduzione di stato corrente o attribuzione del tipo fiscale.

Per i nuovi PDF di serie ordinarie senza lettore privato dedicato, dopo il rifiuto del lettore precedente è possibile una seconda lettura riservata. Richiede intestazioni univoche sulla stessa tabella e date coerenti con il ruolo ipotizzato. Nessun trasferimento tra tabelle o pagine. L'ipotesi iniziale resta distinta dal lettore effettivo. header_recoveries e header_rows contano documenti e righe fisiche recuperati in questo modo. I risultati restano provvisori e non entrano nel censimento nazionale.

### Reggio Emilia · osservazione del 21 dicembre

Il [PDF misto](../operations/first-edition-2026-12-21.md) riguarda il regime ordinario e il post-sisma. Nessuna attribuzione di regime per riga. Si verificano la ricevuta di cattura, l'originale e le [impronte già ottenute](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52286277532/job/161698447137) per griglia, selezione fisica e proiezione. Sono attese 47 intestazioni, 1.000 posizioni e una riga esclusa per discordanza di data. L'archivio privato mantiene le celle fiscali originali e la posizione fisica. La selezione fiscale non decide la pubblicazione di nomi né lo stato amministrativo corrente.

Per gli XLSX candidati di serie ordinarie, la seconda lettura dopo un rifiuto del lettore precedente richiede intestazioni univoche nello stesso foglio, identificativi testuali e date compatibili. Formule, celle numeriche che potrebbero aver perso zeri iniziali e righe senza intestazione restano in verifica. I contatori sheet_recoveries e sheet_rows riguardano solo documenti e righe provvisorie del ciclo. Nessuna confluenza automatica nel registro.

### Cagliari · edizione del 13 dicembre 2026

L’audit riservato riproduce i due PDF di #650 con il lettore della stessa edizione. Verifica le impronte delle righe, la selezione corrente e i riferimenti univoci prima del salvataggio. Le 1.913 righe settoriali corrispondono a 806 posizioni. Le 31 istanze restano separate. I campi fiscali originali restano disponibili anche quando la lettura strutturata è incompleta. Nessun aggiornamento dello stato amministrativo o della pubblicazione nominativa.

La seconda lettura di PDF e XLSX candidati riconosce ulteriori varianti esplicite delle intestazioni. Se coesistono date di domanda e di iscrizione, la tabella resta in verifica. Il confronto tra cicli riguarda lotti potenzialmente diversi.

### Reggio Calabria · osservazione del 21 dicembre 2026

Le 669 richieste documentate sono separate dalle iscrizioni. L'audit verifica la cattura catalogata, la colonna fiscale, il conteggio e l'impronta della proiezione esistente. Conserva nel deposito riservato il campo fiscale originale anche quando non è interpretabile. Nessuna attribuzione automatica del tipo di identificativo numerico.

Il controllo puntuale [review-914] sul push di integrazione usa solo dati storici da Git e codice corrente. Riproduce il turno UTC del 28 dicembre del ciclo 52311623179, controlla 24 ricevute e rilegge i 17 rifiuti. La coppia partizione e progressivo individua il tentativo nel lotto. Le righe di codice nei risultati si riferiscono alla revisione che esegue il controllo. Nessuna modifica delle ricevute o delle decisioni di pubblicazione.

### Taranto · 16 e 18 dicembre 2026

La selezione ricalcolata comprende 400 posizioni tra iscrizioni e rinnovi e 228 domande. La verifica riservata confronta HTML originale, celle della tabella, impronta semantica e impronta delle righe di ciascuna serie. La versione con 227 domande resta separata.

### Nuove edizioni · confronto con #916

Il controllo [replay-916] ripete sugli undici originali la lettura delle posizioni fisiche dopo il rifiuto del lettore ordinario. La coda usa gli stessi lettori per le nuove copie. Il risultato è sempre parziale e riservato. Non certifica né la data né lo stato della posizione. I conteggi per riga possono includere ripetizioni settoriali. Le posizioni trattenute misurano solo le righe proposte ma respinte dal controllo di identità. Il registro selezionato e le precedenti ricevute rimangono invariati.

### Savona · 23 dicembre 2026

Il controllo fiscale riproduce le due proiezioni selettive verificate e recupera le celle originali solo nel deposito privato tramite pagina e riga. Mantiene i segnali di disaccordo tra lettori. Le 437 righe della serie delle iscritte e le 29 richieste non implicano conferma di uno stato amministrativo attuale.

### Riconciliazione delle righe fisiche di #922

Il controllo [balance-922] usa le ricevute originali sui dieci file, senza sostituirle con acquisizioni successive. Confronta solo la stessa autorità, registro, serie e popolazione. Raggruppa identificativi formalmente validi con denominazione coincidente dopo normalizzazione di spazi e maiuscole. Isola casi plurimi, non interpretabili e conflitti. Le coppie non riscontrate nella serie sono ipotesi da verificare. Nessuna data di successione, cancellazione o variazione è dedotta dal confronto. Le sei ulteriori letture restano separate dal denominatore iniziale.

### Lucca e confronto fra edizioni

L’audit riproduce le impronte delle due serie del 15 dicembre 2026 con il lettore delle coppie di dicembre. Comprende 356 righe fra iscrizioni e rinnovi e 107 richieste. Il controllo [review-925] confronta le 3.513 righe aggiuntive con le rispettive serie selezionate e rilegge le ricevute delle prime 4.216 righe. Le celle etichettate di Lucca sono interpretate mediante il lettore locale. Gli originali rimangono invariati.

Per i 387 casi ambigui si controllano separatamente ripetizioni, attività disponibili, grafie e conflitti. Per le 207 coppie assenti si verificano anche le altre serie disponibili della stessa autorità, il testo del documento e le eventuali date esplicite di aggiornamento. Il riscontro di una variante grafica o di un identificativo non certifica un soggetto giuridico o un evento amministrativo. Il controllo delle pagine pubbliche confronta i totali effettivamente serviti e legge separatamente lo stato dei robot.

### Brindisi e validità formale dei campi fiscali

La [coppia selezionata del 18 dicembre](../sources/brindisi-2026-12-18-c6d582113e159498.md) è vincolata alle impronte della prova, dei PDF, dei profili e delle osservazioni. Il job protetto controlla 845 righe settoriali per 418 posizioni e 30 domande, con 2 e 8 eccezioni al criterio del singolo identificativo. La [verifica delle due versioni delle domande](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52178242478/job/161349464321) ha riscontrato tutte le 30 occorrenze in entrambi i PDF. Su tre pagine e 170 celle non risultano variazioni di testo, immagine, geometria o valori. Si considera soltanto la versione selezionata da 334.162 byte. Gli originali del 23 dicembre richiedono un profilo autonomo.

Nel deposito privato ogni posizione rimanda a pagina, riga di griglia progressiva nella pagina e coordinate di denominazione e campo fiscale, anche per i settori ripetuti. Il secondo lettore confronta le celle sulle stesse coordinate. Il conteggio `aligned` richiede concordanza di entrambe le celle in tutte le occorrenze, al netto di spazi e maiuscole. Il solo recupero automatico ammesso per un campo senza token riguarda la spaziatura quando il secondo lettore trova un singolo valore integro con carattere di controllo valido. Il campo di nove cifre resta grezzo. La prova privata include anche il risultato precedente. Una divergenza non produce una nuova identità.

A livello nazionale `cf_valid` e `vat_valid` contano le posizioni con almeno un valore del tipo indicato che supera il controllo formale. `both_valid` richiede entrambi, anche se il valore coincide. `mixed_number_valid` riguarda un numero valido di tipo incerto. Le categorie possono sovrapporsi. Le ricevute prive di righe di dettaglio restano escluse da questi indicatori. Nessun conteggio attribuisce la titolarità o autorizza la pubblicazione.

Il 28 dicembre 2026 il [censimento](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52278635649/job/161673070659)
ha mantenuto le 18.843 posizioni osservate e 10.113 derivate ma non ha
riprodotto le 24.208 localizzazioni ottenute nel
[turno precedente](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52162638220/job/161298910266).
Il selettore e i lettori erano invariati. Il precedente motivo generico
`unavailable` non consente di distinguere rifiuto, indisponibilità e timeout.
I nuovi esiti ammessi distinguono accesso negato, risposta HTTP 404/410,
limitazione, timeout, errore di servizio, altra risposta HTTP e trasporto.
Non si registra l'URL, il messaggio o il corpo della risposta. Una risposta
404/410 non dimostra l'assenza del documento. Non si aggiungono tentativi né
si aggirano rifiuti. Il riepilogo segnala esplicitamente le osservazioni
trattenute per recupero fallito, senza attribuire loro nuove posizioni.
La quadratura per serie e nazionale e i pin delle fonti non cambiano.

### Gorizia · pagina delle domande (#723)

Nel [censimento di riferimento](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52378602808/job/162012990741)
le dieci domande del registro ordinario risultavano prive di localizzazione.
Il replay riguarda esclusivamente `gorizia-applicants` del 13 settembre 2026.
Il lettore verifica l’impronta del PDF, le due pagine, l’unicità di ogni
ancora identificativa e la corrispondenza delle denominazioni e delle date.
Solo dopo il confronto letterale con la selezione si conta la pagina
dell’ancora. L’ordine delle osservazioni non determina una riga fisica.

Nel job National semantic census verificare la voce `Source replay gorizia-applicants`
e il totale di `gorizia-ordinary` per la popolazione `applicant`. Una fonte
irraggiungibile o con impronta diversa lascia il residuo in sospeso. I test
sintetici non attestano un recupero sul PDF originale. Le iscritte nel DOCX
restano fuori da questa verifica. Il riepilogo contiene solo aggregati.

Il job installa anche `python-docx`, già compreso nelle dipendenze del progetto,
perché il modulo condiviso di Gorizia lo importa al caricamento.

### Riscontro delle pagine su sette serie ordinarie · #723

Il censimento confronta le domande di Asti e le due popolazioni distinte
di Avellino, Benevento e L’Aquila con i rispettivi PDF selezionati.
I lettori emettono un record per ogni elemento accettato, in ordine di pagina.
Si usano i conteggi effettivi di ogni pagina, incluse le pagine senza posizioni.
Per Asti le iscritte raggruppano più righe settoriali e restano escluse.

La prova richiede impronta esatta, ruolo e parser coerenti, profilo delle
pagine, totale della selezione, ordinali consecutivi e confronto letterale
per localizzatore. Non assegna righe fisiche. Un documento cambiato o
irraggiungibile resta in sospeso. Confrontare in National semantic census
le sette voci Source replay e Position backlog by scope con il
[censimento precedente](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52380941737).
Controllare anche gli altri ambiti e gli eventuali errori di rete.

### Rilettura delle edizioni con più registri o più righe fisiche

Il modulo `semantic.edition_positions` limita il riscontro a 18 edizioni
puntuali di 10 autorità. Le 9.823 osservazioni costituiscono il perimetro
candidato. Solo le righe riscontrate su byte identici e assenti nella base
di partenza aumentano la copertura. Ricalcolare il saldo con
`PYTHONPATH=src python scripts/replay_field_evidence.py "$DATA/registry.json" --robot-state "$STATE"`
nel job esistente o con `--originals "$ARCHIVE"` su una copia locale
autorizzata. Servono le dipendenze publication e pdftotext per Cosenza.
Una risorsa cambiata, non raggiungibile o non verificata resta sospesa.

* Verificare chiave di fonte, autorità, registro, popolazione, lettore, giorno,
  numero di osservazioni e SHA-256. Conservare separatamente i due registri
  bolognesi e le tre serie di Pisa. L'ordinale lega l'osservazione, senza
  assegnarle una coordinata fisica. Confrontare anche il contenuto letterale,
  comprese sedi, date, attività e stato. Rifiutare l'intera serie se diverge.
* Ricostruire da tabella e riga le appartenenze multiple di Parma e Cagliari.
  Per Bolzano verificare i vettori delle sezioni e delle righe DOCX, tenendo
  distinte le domande. Contare ogni osservazione una volta anche se compare
  in più sezioni. Rifiutare riusi della stessa riga.
* Per Bologna, Caltanissetta e Pisa riscontrare la riga nella griglia completa.
  Per Ancona, Forlì-Cesena, Pesaro e Urbino e le domande di Cagliari limitarsi
  alla pagina ricavata dai conteggi del lettore nell'ordine del documento.
  A Cosenza si rileva la pagina iniziale del blocco, anche quando il testo
  prosegue sulla pagina successiva.
* Sono pubblicati soltanto conteggi. Nessuna coordinata aggiunta alle schede,
  nessuna promozione di identificativi e nessun confronto tra imprese.
  La copertura riguarda la selezione del censimento semantico, distinta dal
  registro corrente e dalla verifica di ogni singolo campo.

### Righe Office e pagine di appartenenza nelle serie settoriali

La prova [#994](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52392943284)
ha riscontrato 6.628 osservazioni in più alla riga e 3.195 alla pagina
su 74.505. Restavano 9.231 osservazioni prive di localizzazione. La seconda
estensione esamina un sottoinsieme distinto di 5.673 osservazioni su 24
edizioni. I conteggi candidati si ricavano dai due dizionari `EDITIONS`
e non sono un credito automatico.

* `office_positions` comprende 10 edizioni di Arezzo, Campobasso, Fermo,
  Firenze, Gorizia e Grosseto. Si ricontrollano i 3.770 riferimenti di
  foglio o tabella per 2.029 osservazioni, inclusi i gruppi multisettoriali,
  le intestazioni ripetute e la posizione delle celle vuote. I numeri di
  riga sono fisici, comprensivi delle intestazioni.
* `table_positions` comprende 14 edizioni di Ascoli Piceno, Asti, Barletta
  Andria Trani, Belluno, Brindisi, Cremona, Crotone, Firenze e Trapani.
  Delle 3.644 osservazioni candidate, 1.543 richiedono la griglia completa
  e 2.101 il riscontro della pagina. Un gruppo può iniziare su più pagine
  in settori diversi soltanto nelle serie iscritte di Asti, Barletta
  Andria Trani e Brindisi. Si conservano tutte le pagine distinte,
  contabilizzando una sola osservazione. L'appartenenza a un gruppo del
  lettore originario non attribuisce identità fra pubblicazioni.

La classe condivisa `position_contract.Edition` respinge scambi fra registri,
ruoli, date, lettori e byte. Il comando di riproduzione rimane quello della
sezione precedente. Controllare le voci `Source replay` e il saldo finale
dello stesso tentativo. Per un arretramento confrontare le serie a parità di
disponibilità delle fonti. I rifiuti di accesso non sono errori del lettore.

### Griglie di Alessandria e Pistoia, documenti Word di Chieti e Prato

`legacy_positions` descrive sette edizioni a impronta fissa. Le 1.731
osservazioni di questi tracciati sono un denominatore potenziale. Per
attribuire copertura servono la rilettura degli stessi byte, la riproduzione
del lettore registrato e il confronto con le osservazioni selezionate.
La procedura è quella di `scripts/replay_field_evidence.py`. Per i tre
DOC richiede Antiword. Un originale cambiato, mancante o inaccessibile
non produce coordinate. Nessuna richiesta a pagine di ricerca o ad altri
siti, nessuna promozione di una nuova edizione.

- Alessandria e Pistoia, rispettivamente 455 e 317 osservazioni. La griglia
  identifica pagina, tabella e riga con tutte le occorrenze settoriali e
  le varianti di sede. Conservare separati gli esiti e le date in conflitto.
  Ad Alessandria le date malformate sono accettate solo se già registrate
  dal lettore nella loro unica osservazione. A Pistoia, se il nome viene
  da testo esterno alla griglia, il riferimento di riga localizza la domanda.
  Non certifica la posizione della cella del nome.
- Chieti, 759 osservazioni da 1.352 righe settoriali. Confrontare sei
  colonne e gruppi completi usando le tabelle fisiche restituite da Antiword.
  Per 177 domande, `paraN:belM` identifica il paragrafo con separatori BEL
  e la prima cella del blocco a otto campi, contando anche l'intestazione.
- Prato, 23 domande. `pipeN` indica la prima cella del blocco nel flusso di
  193 campi delimitati a partire dall'intestazione, compresi i vuoti.
  In entrambi i formati delimitati la precisione di riga riguarda il gruppo
  fisico di campi nel testo DocBook estratto, senza inferire impaginazione
  o coordinate grafiche del documento Word.

Gli indici partono da uno. Ogni prova resta legata alla revisione e allo
strumento di lettura. Eseguire `pytest -q tests/test_legacy_positions.py
tests/test_edition_positions.py tests/test_locator_replay.py` e verificare
gli esiti per serie e l'intero saldo nel job nazionale.

### Controllo degli accessi durante la rilettura

Usare come STATE il file `state.json` del ramo pubblico `robot-state`. Il job
registra la revisione e legge soltanto quel file. Un indice mancante o
incoerente impedisce di avviare la rilettura in rete. URL, lettori e impronte
provengono sempre dalla selezione storica. L'indice può solo sospendere
una verifica. Richiedere ultimo controllo riuscito, stessa risorsa senza
reindirizzamento, impronta invariata e controllo nella medesima rilevazione.

Un rifiuto 401, 403, 407 o 451 sospende l'autorità e lo stesso URL presso
altre autorità. Un 429 sospende il dominio per tutto il controllo. Conservare
il motivo tra le osservazioni senza localizzazione, anche se il censimento
termina regolarmente. Riprendere dopo un esito ordinario favorevole dei robot
oppure con `--originals` su originali conservati per SHA-256. Questa seconda
modalità esclude la rete anche se manca un oggetto e non attesta l'accesso
attuale al sito. Mai sommare le due rilevazioni della medesima popolazione.
