# Remote queue review

White List operational queues runs after the main transform, after a successful production push deployment, on queue or reuse request changes and via manual dispatch on main. The selector push starts Pages. Waiting for the deployment receipt avoids checking the previous live directory against a new selector. Only transform events supply a transform run ID. A failed deployment cannot earn credit and the deploy job remains the source of its failure details. It reads both shards of one completed attempt, even if a separate SQL step failed. Only matching reports verified against the current robot revision and selector qualify. A blocked stage fails the job after the other checks run. Wait for fresh evidence if revisions differ.

Read the job log for coverage actions, reuse states, refresh digests and the five Pages hashes. Private drafts expire with the runner. Reproduce them from the identified inputs for documentary review under [archive delivery](archive-delivery.md). This job cannot push, release, approve or export private data. A successful readback of an unchanged selector counts as zero. Follow the existing reviewed candidate, selection and Pages workflows and compare the public data before crediting any delivery.

The full transform emits `coverage_census` only on its robot-triggered
`workflow_run` event. A source-only push may produce readiness without a
census. On such a trigger (or a queue-only push/manual dispatch), select the
latest robot-triggered transform, including queued and running attempts.
Require ancestry and unchanged data, scripts and interpretation inputs
(only the queue runner and individually listed independent diagnostics,
including the Salerno preservation script, are excluded). Still require one attempt, exact current robot revision, selector and
verified report. Never splice reports across attempts or substitute a different
run for failed evidence. An actual change in inputs requires recomputation.

### Interpretare le uscite dalla coda delle coppie

Confrontare `acquisition_wait` e `queue_comparison` nello stesso job di White
List operational queues. Il primo conta le coppie presenti adesso, il
secondo riconcilia la coda con la [rilevazione congelata](edition-queue-reference.json).
La rilevazione di riferimento è un insieme di versioni. Per riprodurla leggere
dal job collegato i soli `edition_route` con `version` e azione diversa da
`watch_selected`. Conservare autorità, registro, versione e primo momento
di disponibilità di entrambi gli allegati. Verificare l'orario sui due SHA
in `capture_history` mediante `edition_pipeline.acquisition_time`. Verificare
che ogni versione corrisponda alle due impronte nelle
[coorti](edition-cohorts) e annotare lo stato robot, il selettore e l'istante
di calcolo. Aggiornare il riferimento solo dopo un altro riscontro completo,
conservando la revisione precedente. Non ruotarlo a ogni incidente.

Le versioni iniziali meno le uscite più gli ingressi devono coincidere
con la coda corrente. Una versione sospesa per controllo incompleto rimane
distinta da una versione sostituita, da una già in osservazione o da una
senza percorso. Nessuno di questi casi prova l'avvenuta distribuzione.
Verificare separatamente il progresso per prodotto. Un'autorità con due
versioni passate non riceve due attese per il medesimo registro.

Mediana e p95 usano le stesse versioni e lo stesso istante di prima
acquisizione nelle due rilevazioni. Un orario non confrontabile esclude
la coppia da entrambe le distribuzioni. Il p95 è il valore in posizione
ceil(0,95 × n) partendo da uno. La misura in secondi decorre dalla
disponibilità di entrambi i documenti. Le ore delle versioni sospese sono
riportate a parte e non determinano il tempo trascorso dalla validabilità.

La [prima riproduzione](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52422393547/job/162161297653)
rispetto alla [coda precedente](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52419509270/job/162151557056)
mostra due controlli incompleti, Bergamo e Foggia, e nessuna nuova versione.
La [coppia di Catanzaro](edition-cohorts/2026-12-28-catanzaro.json) entra nel
denominatore persistente come acquisita. Rimane in attesa di verifica.

### Ripresa dopo aggiornamenti concorrenti

Il [26 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51963609525)
un push ha concluso la trasformazione mentre era già in corso il
[censimento successivo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51963581770).
Limitare la ricerca alle esecuzioni concluse selezionava prove superate.

Quando il censimento compatibile è già in corso, `refresh_pending` registra
esecuzione e tentativo. Restano attive le verifiche di copertura, riuso, registro
e archivio. Un loro errore blocca ancora il job. L'attesa vale zero approvazioni
e zero pubblicazioni. Alla conclusione del trasformatore il trigger
`workflow_run` esistente richiama la coda sul suo identificativo. Nessuna
seconda raccolta e nessuna nuova interrogazione del database.

Prima di preparare bozze occorre un esito positivo sia del censimento nella
partizione 0 sia della verifica di prontezza nella partizione 1, dello stesso
tentativo e della stessa revisione. Restano obbligatori il riscontro del
selettore e la verifica dell'archivio. Una partizione priva del passaggio
atteso o con quel passaggio fallito si ferma con `Incomplete protected refresh step`.
Un errore SQL separato rimane visibile nel suo job. La
[ripresa sul censimento completo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51964695079)
ha confermato 83.152 presenze in 184 serie e i cinque file di archivio.

### Quando cambiano gli input prima della fine del censimento

I push su `main` che modificano dati, codice o dipendenze avviano anche
`Reviewed edition preparation`. Una modifica alle sole impostazioni dei
robot continua a passare dalla raccolta ordinaria. Il solo coordinatore
delle code è escluso. Il job protetto `successors` fissa il commit del push
e la revisione dei robot, verifica le coppie e ricalcola insieme censimento
e prontezza sugli originali conservati. Rifiuta una revisione che cambia tra
le due letture. Non avvia raccolte, connessioni SQL o rilasci.

Alla conclusione del push la coda riceve `PREPARATION_RUN` e il numero
del tentativo. Registra `archive_refresh_run` solo per il produttore protetto.
Per il recupero da un censimento superato serve una differenza effettiva
negli input tra commit della stessa storia. La coda considera unicamente
l'ultimo push del produttore e ne verifica a sua volta la compatibilità.
Uno stato in attesa rimanda al completamento. Errori Git, passaggi falliti,
selettore diverso, revisione diversa e rapporti ambigui bloccano la proposta.
Nessuna autorizzazione di scrittura passa alla coda.

### Tempi di aggiornamento

Dopo ciascun giro nazionale (04:17 e 16:17 UTC), il censimento e la misura
dei nuovi documenti procedono in parallelo. Se la misura dello stesso commit
è ancora in corso, la coda la ricontrolla dopo 20, 40 e 60 secondi successivi.
Accetta solo l'ultima esecuzione compatibile e lo stesso tentativo, con
revisione dei robot e selettore identici. Se mancano queste prove, la misura
resta in attesa. Le altre proposte proseguono. La rilettura di Pages ha una
coda distinta per evitare che un rilascio sostituisca un censimento in attesa.

Le modifiche ai dati, ai lettori, alle dipendenze, ai due workflow di produzione
delle prove o a script nuovi bloccano il riuso. Le eccezioni sono puntuali e
riguardano strumenti autonomi di riscontro documentale e semantico. Il caso
di riferimento è il [censimento del 26 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51941847269/job/160593949305)
interrotto dalla sola modifica alla conservazione di Salerno.

### Priorità per il registro nazionale

La voce `national_review` richiede la rilettura di **entrambi** i file
`presenze.json` e `presenze.csv` su Pages e il confronto byte per byte con le
esportazioni ricostruite dalle decisioni correnti. Una discordanza, anche
durante la propagazione del sito, blocca questa voce. Le altre verifiche
proseguono. I cinque file dell’archivio nominativo hanno una verifica separata.

- `first_presence` elenca le autorità senza presenze nel prodotto nazionale.
- `extend_coverage` distingue le autorità con sole presenze documentali
  (`documentary_only`) da quelle con il solo sottoinsieme societario
  (`corporate_only`). Nessuna delle due categorie equivale a copertura integrale.
- `partial_counts` riporta per ogni autorità parziale le presenze pubblicate
  per ruolo. L’assenza di una chiave indica che quel gruppo non è pubblicato.
  Uno zero indica una serie senza presenze ammesse. `partial_with_both_roles`
  conta solo autorità con presenze in entrambi i gruppi. Le differenze rispetto
  alle fonti vanno verificate nella [ricognizione delle 32 autorità](documentary-depth-2026-12-26.md).
- `missing` in `edition_pipeline` resta riferito al solo archivio nominativo.
  Comprende entrambi i gruppi precedenti. Un’autorità presente nell’archivio
  può ancora richiedere verifiche su una popolazione o un regime.

Per ogni gruppo si esaminano prima i problemi di configurazione, poi le
coppie già acquisite in attesa di valutazione del lettore, le prove parziali
e i casi che richiedono acquisizione. Incrociare per autorità
`automation_next_gate`, distinto per regime, con l’azione documentale di
`edition_route` del turno verificato. La voce `mapping_review` conta separatamente le autorità e
gli ambiti dell’inventario. Per ogni autorità senza ambiti indica una verifica
documentale precisa in `pending`, dando precedenza a quelle senza presenze.
La coda deriva dal censimento corrente. Alla prima mappatura la voce scompare
anche se occorre ancora completare l’acquisizione o la pubblicazione. Se `automation_routing_complete` manca o è falso, la coda nazionale
si ferma. Una rilettura riuscita non accredita una nuova edizione.

Ogni blocco riporta il nome del controllo solo se appartiene al vocabolario
consentito. `unclassified` evita di esporre messaggi arbitrari. Per
`Changed refresh inputs` o `Stale robot state` attendere il prossimo
censimento compatibile. Per `Live national register mismatch` controllare
la pubblicazione Pages e ripetere la verifica dopo la propagazione.

### Unassigned replacement discovery

When the replacement check stops at `review_link_labels`, it may report `unassigned_candidate_metadata`: two distinct, current discovery SHA-256/size metadata records linked exactly once from verified landing pages. This is diagnostic only: no attachment readback, assigned population, edition date, pair-for-review credit, or approval. A filename is not a role. No URLs, labels, capture IDs or row data are emitted. Missing, stale, redirected, repeated or conflicting evidence stays blocked. Use the same robot revision for subsequent protected documentary review; do not trigger a replay solely to populate this field.

### Replacement receipts for selected pairs

Keep each approved source active. After the protected census confirms the two
roles on the authority page, include both new, distinct, reviewed attachment
pins in reviewed_capture_bindings.json with replaces_sha256 set to each
selected predecessor. A change to either baseline retires the pair. A pin
change runs the existing acquisition worker for the changed authorities.
A fresh, direct, uniquely labelled response must match a prior discovery.
Preserve the discovery and create a distinct series receipt. No date, parser
result, approval or public data follows from enrolment.

Brescia, 21 December 2026. [Protected census](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50763948614/job/156650074931)
at robot revision dcdeed10070677b0d2c3c34899576d0c913a73b9 associates both
distinct attachments with the [Prefecture page](https://prefettura.interno.gov.it/it/prefetture/brescia/evidenza/white-list).
Both labels give 15 December, with 298430 and 107571 bytes archived for
listed and applicant populations. The dates still require review against
these originals. Keep the 10 September selection until national replay,
reuse review, selection and live verification succeed.


### Turno di produzione nazionale

Dopo ogni acquisizione, leggere il job `successors` del trasformatore avviato dai robot.
Usare solo lo stato congelato e il codice di quel turno. Il risultato contiene una voce per coppia
collegata. Un elemento in sospeso resta in revisione anche quando il job è terminato regolarmente.
Un documento illeggibile non cancella le altre pratiche. Le misure della griglia di un PDF
non sono conteggi di imprese e non possono alimentare una pubblicazione.

Il coordinatore `operational_queues.py` verifica il censimento e le prove rispetto alla revisione
e al selettore correnti. Una voce `edition_route` identifica l'azione per ogni registro o autorità
ancora priva di righe. Le prime edizioni riprendono l'azione specifica di `first_delivery` con
l'impronta disponibile. I fogli e i PDF sostitutivi con entrambi i ruoli, le pagine e le date
verificati ricevono una proposta di acquisizione. Le fonti combinate, gli allegati multipli,
i cambiamenti a URL invariato e i casi non determinati hanno percorsi distinti. Conservare
le eccezioni di regime. Una proposta è temporanea e non autorizza modifiche al catalogo.

1. Riprendere le pratiche tracciate. Individuare la versione con autorità, registro, ruoli e
   impronte degli originali. Se esiste già una prova, ripartire dal primo prodotto in sospeso.
   In caso di impedimento registrare in #225 il controllo fallito e l'evento necessario per la ripresa.
2. Per `review_binding_packet` riprodurre le due voci con il censimento e lo stato identificati
   dal turno, verificare l'impronta e confermare la corrispondenza con l'inventario. Integrare le
   sole voci confermate tramite PR. La scansione mirata richiede due ricevute nuove di serie.
   Una modifica alla fonte richiede un nuovo controllo. Conservare le versioni intermedie.
3. Per `review_physical_profile` confrontare il risultato del lettore con le righe fisiche, le
   eccezioni, le date, i settori e gli stati. In caso di scostamento aggiornare e testare il
   contratto della sola versione interessata. Verificare l'impronta della prova sul selettore attuale.
   Eseguire il confronto nazionale e la rilettura riservata. Tenere separati i tre prodotti.
4. Archiviare le coorti complete in `edition-cohorts/` con il riferimento al censimento e le
   sole impronte per ruolo. Distinguere il riscontro iniziale di due date e due cambiamenti
   documentali dalla validazione nazionale. Inserire in `edition-progress/` la prova nazionale
   con impronta e job. Aggiungere solo le decisioni già integrate e, successivamente, le prove
   effettive di ciascun prodotto su Pages. Controllare manualmente gli esiti e le identità nel
   job di produzione riuscito, inclusi i cinque file. Il controllo locale delle ricevute verifica
   la coerenza dei metadati. Il registro integrale richiede la ricevuta di consegna prevista.

**Bergamo e Padova · 28 dicembre 2026.** Il [censimento](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52381123926/job/162023974736)
sullo stato robot `82bd96a6e05a731057e0704d8095c5672abf5c04` distingue due PDF per territorio.
Le quattro serie ordinarie coincidono per ruolo e pagina con l’inventario. I contenuti differiscono
dai precedenti. L’11 dicembre indica la prima acquisizione osservata. La data ufficiale resta ignota.
Le impronte delle due proposte corrispondono alla [coda](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52382543358/job/162026482895).
La modifica riguarda solo l’acquisizione. Verificare due nuove ricevute di serie per territorio
prima del confronto fisico. Conservare le selezioni pubbliche e sospendere la coppia se cambia un originale.

Per le [altre sette coppie verificate in archivio](seven-readers.md),
leggere le misure di pagina, griglia e foglio soltanto se corrispondono le
impronte dei quattordici allegati. Confrontare separatamente i due ruoli
e mantenere sospesa la pubblicazione durante la revisione del tracciato.

**Lettura protetta delle tre coppie.** Dopo #985 la
[misura privata](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52385516415/job/162039992886)
su `49baf598c1d10170594a22b1ae75ba4ef6533f33` ha raggiunto i lettori per i quattro PDF.
Bergamo presenta 139 pagine di iscritte e 58 di domande senza griglie rilevate.
Padova presenta 116 e 8 pagine con griglie a 17 colonne.
I lettori di agosto restano invariati. Al passaggio successivo di Reviewed edition preparation,
leggere `layout` in `reviewed_successors`. Per i soli originali osservati l’11 dicembre
`paired_pdf_review.py` confronta il testo delle celle letto con pdfplumber e Poppler
nella stessa geometria, ignorando gli spazi. Verificare per Bergamo le fasce occupate,
i vuoti interni e le divergenze. Per Padova riconciliare intestazioni, righe vuote,
larghezza e campi anomali. `occupied` conta candidati fisici, `agree_all_cells` le
coincidenze di testo. Il confronto dipende dalla geometria adottata. Anche una concordanza
totale richiede verifica dei limiti delle righe, delle eccezioni e del contratto di lettura.

A Brescia il foglio delle iscritte del 22 dicembre ha 3.559 righe non vuote sotto le
intestazioni, una forma estranea, 100 nomi spostati e una scadenza vuota. Solo la misura
privata sul file esatto può mantenere la scadenza ignota con identificativo e data di
iscrizione leggibili. Verificare `blank_expiry_dates`, le 3.558 righe settoriali e i
raggruppamenti. Non imputare una scadenza da righe simili. Il passaggio successivo resta
la revisione del lettore prima della prova nazionale. Nessuna autorizzazione di rilascio.

Il riepilogo `edition_pipeline` misura la coorte delle coppie sostitutive documentate e delle
prove tracciate da questa modifica in avanti. Deduplica verifiche ripetute della stessa versione.
Il denominatore non è il numero di Prefetture. Segnalare le altre pratiche a parte finché mancano
impronte sufficienti a conferirle alla coorte. Con denominatore nullo il rapporto rimane indeterminato.
Riportare separatamente il saldo effettivo delle presenze pubblicate, le nuove edizioni e
l'avanzamento delle pratiche senza accredito. Le metriche di sola lettura non danno credito.

### Allegato selezionato non più collegato

`watch_selected` richiede che l’allegato pubblicato sia ancora collegato alla pagina ufficiale. Il vecchio indirizzo può
continuare a rispondere con gli stessi byte dopo la sostituzione. Per le fonti uniche e per le autorità con più regimi,
escluse dal controllo delle coppie, la coda confronta l’indirizzo selezionato con i collegamenti rilevati nello stesso turno.
`review_unlinked_selection` indica le popolazioni interessate. Individuare il sostituto, il ruolo e la data dall’originale.
Un controllo incompleto della pagina produce `recover_original_check`. Le tabelle web e i fogli condivisi restano esclusi,
perché sono aggiornati nella stessa posizione. Nessuna nuova edizione è dedotta da questo segnale.

### Coorte del 22 dicembre 2026

Il [censimento](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51052804942/job/157629208261) aggiunge quattro versioni, per un totale di 28.
Brindisi ha entrambe le date. Foggia, Perugia e Prato attendono la prova documentale. Le ricevute di Brindisi del 18 dicembre
nella versione precedente, Cagliari del 13 e Lucca del 15 sono ora registrate in `edition-progress/`. L’indice societario e
i totali per stato risultano in linea per quattro versioni su 28. Vedi i [debiti di aggiornamento](update-debt-2026-12-22.md).

### Prima coorte del 21 dicembre 2026

Il [censimento verificato](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50794209779/job/156751988911) riguarda 106 autorità,
77 registri selezionati e 32 autorità ancora prive di righe. Individua 23 coppie
sostitutive con ruoli attribuiti. Per quattro coppie documenta due date e differenze
di contenuto su entrambi i ruoli. I risultati si riferiscono a quella revisione.

La [verifica in produzione](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50801400216/job/156778872634) conferma per Brescia l'edizione del 15 dicembre
nell'indice societario e nei conteggi per stato. Sono 1848 presenze societarie contro
1931 al 10 settembre. Le 3187 presenze documentali restano una misura separata.
Le due uscite rappresentano la stessa versione. Il registro integrale resta alla selezione
precedente. Non ripetere l'accredito per una nuova esecuzione o per cambi tecnici.

La successiva acquisizione riguarda sei allegati. Brindisi al 18 dicembre,
Cagliari al 13 dicembre e Lucca al 15 dicembre. Per Cagliari rimane invariata la serie
delle richiedenti con i settori richiesti. Verificare per ogni originale la ricevuta
indipendente prima di interpretare i dati. I PDF hanno contratti specifici di edizione.

### Registro nazionale delle presenze: seconda selezione

Dopo #653, il prodotto nazionale delle presenze è distinto dall'archivio nominativo congelato, dall'indice societario e dagli aggregati accessori. La prova nazionale di Brescia del 15 dicembre ([ricevuta protetta](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50800509268/job/156773142108)) usa lo stesso manifest dell'archivio storico. Le due serie non si sovrappongono a Brindisi, Cagliari e Lucca. I conteggi per stato già verificati in produzione (#635) hanno tutte le celle sopra la soglia conservativa; questa selezione pubblica soltanto il totale per serie, già riconciliato, senza dettagli individuali o nuovi incroci. La sostituzione attesa è 2.071→2.191 e 1.263→996, totale 3.334→3.187; 74.639→74.492 presenze nazionali, 142 serie, 74 autorità, ultima edizione 18 dicembre. Il saldo negativo è un aggiornamento effettivo, non una perdita di copertura. Verificare entrambi i file nazionali online e gli altri cinque file invariati prima di accreditare. Non attribuire una seconda pubblicazione societaria o integrale a questa selezione. Le decisioni di riuso dei dati individuali restano sospese.

### Coorte del 25 dicembre 2026 e nuova impronta Brindisi

Il [censimento protetto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51781119755/job/160080980882) (`report_verified=true`, robot-state `b9742f566a48887614ce743835d58507c27126a6`, selettore invariato) e la [coda operativa](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51782597646/job/160085250553) concordano su sei nuove identità di coppia: Barletta-Andria-Trani, Catanzaro, Cuneo, Genova, Roma, Siracusa. Le impronte per ruolo sono registrate in `edition-cohorts/2026-12-25.json`; le date o i contenuti restano in riesame. 29 → 35 versioni persistenti previste dopo integrazione; nessuna nuova validazione o pubblicazione attribuita.

Per Brindisi il pacchetto di acquisizione `b93eed375094c128837a5e231c8e4b8a9cfefbebc0a946a1561975148679b2d9` è stato ricostruito dal censimento e dalle ricevute di scoperta correnti. Entrambi i margini indicano il 18 dicembre; la nuova impronta delle richiedenti (334.164 byte) è distinta da quella precedente (334.162 byte); le iscritte mantengono 2.487.460 byte e lo stesso SHA. Il digest canonico coincide con la proposta della coda. Sostituire soltanto l'aggancio di acquisizione della coppia, conservando le prove storiche. Dopo il merge verificare nuove ricevute di serie e il singolo esito di `successors`; il lettore della precedente edizione non si trasferisce automaticamente. Nessun aggiornamento al selettore o ai prodotti autorizzato da questa proposta.

**Guardia di successione PDF.** I profili già misurati restano associati alle prove storiche, non ai pin attivi: una nuova impronta (anche con data uguale) non può ereditare le eccezioni né usare il fallback del vecchio parser. Il worker registra `unreviewed_pdf_version` e, dopo il readback verificato, confronta griglia e seconda estrazione Poppler per pagina, con soli contatori e `qualified=false`. La riconciliazione logica, l'ispezione delle anomalie e la nuova prova nazionale rimangono obbligatorie.

### Verifica della pubblicazione e ripresa del lavoro

La verifica successiva a una pubblicazione riuscita su Pages usa la revisione del
push di produzione. Se un altro commit ha già modificato gli input del registro
o il selettore, `superseded_deployment` indica che la ricevuta riguarda una
versione precedente. Non certifica la nuova versione. Il controllo della nuova
pubblicazione spetta alla sua esecuzione. Un errore nel confronto Git resta
bloccante. A parità di input, `deployment_readback` verifica i due file delle
presenze e i cinque dell'archivio. Una discordanza blocca il controllo.

Il riepilogo di Actions riunisce in una riga i regimi di ogni autorità da
esaminare. Dopo le prime presenze e le estensioni, `selected_reviews` include
anche le autorità già nell'archivio con verifiche di configurazione o di fonte
ancora aperte. Per gli ambiti mancanti mostra la verifica documentale da fare.
Il riepilogo richiede entrambe le esportazioni nazionali confermate. La prova
dei cinque file rimane separata e il riepilogo non attribuisce nuove consegne.

Le preparazioni private, il controllo dei riusi e le proposte di aggiornamento
rimangono nelle esecuzioni del trasformatore, della coda e negli avvii manuali.
La ricezione di una pubblicazione Pages non ripete queste operazioni. Solo un
censimento compatibile può alimentare una proposta di aggiornamento.

### Verifiche aperte sulle prime domande

Il controllo dopo la raccolta confronta le [verifiche aperte](../../data/source_registry/pending_source_reviews.csv) con la revisione dei robot già caricata. Nel rapporto di copertura, `source_review_alerts` segnala per ciascuna autorità il passaggio utile. Non effettua richieste aggiuntive.

- `recover_incomplete_check` richiede un controllo completo. Il contatore `forbidden` distingue le risposte HTTP 403. Non riutilizzare i vecchi allegati come prova di una verifica corrente.
- `inspect_document_change` segnala un’impronta cambiata o altri documenti nuovi o modificati fra i collegamenti osservati. `inspect_page_change` indica una modifica della sola pagina in assenza di questi segnali.
- `verify_document_link` richiede il riscontro del collegamento e della cattura. `await_new_check` indica un controllo anteriore alla verifica registrata.
- `seek_applicant_source` mantiene aperta la ricerca di una fonte per le prime domande anche quando il file conosciuto è invariato.

Prima di aggiornare l’inventario, verificare la pagina, il ruolo dell’allegato e la distinzione dai rinnovi. Escludere moduli, istruzioni e copie per sezione. Una volta verificata la serie, rimuovere la voce dalle verifiche aperte e controllare sia la selezione sia la ricevuta `source_directory_verified` sul portale. Quest’ultima confronta i byte della mappa e del lettore pubblicati, separatamente dai cinque file di archivio e dalle due esportazioni nazionali.

Per ricostruire l’indice prima della proposta usare l’[anteprima locale](directory-preview.md).
La [verifica del 26 dicembre](registry-review-2026-12-26.md) distingue le
ricevute per mappa, archivio e posizioni e documenta come gestire una
modifica degli input durante la preparazione del rilascio.

### Consultabilità per elenco

La costruzione dell’indice verifica le tre proiezioni per serie, prima della
distribuzione. Il riepilogo di verifica di company_index su Pages riporta la
matrice dopo la rilettura di companies.json, presenze.json e minime.json.
Il CSV nazionale resta verificato separatamente. La tabella usa solo conteggi
già pubblici. In corporate_only lo zero residuo riguarda la selezione ammessa.
In national il residuo è la differenza rispetto alle schede della stessa serie.
In documentary_only l'intero gruppo è documentale. Nessuna categoria spiega
da sola la causa individuale. Per #760 occorre ancora confrontare gli originali
e le esclusioni in ambiente riservato. Nessuna nuova edizione attribuita.

### Localizzazione storica dei gruppi XLSX di Brescia (#723)

Il replay semantico può ricostruire i membri fisici dei gruppi della selezione del 10 settembre 2026 con il lettore originario, solo sui byte corrispondenti al pin. Il riferimento `s1:rN` identifica la riga effettiva del primo foglio già verificato dal parser, non l'ordinale dell'osservazione aggregata. Il controllo richiede copertura e unicità delle righe fisiche, corrispondenza delle osservazioni selezionate e rifiuta impronte diverse. I riferimenti esistono solo nel replay; l'output produttivo e le decisioni di pubblicazione restano invariati. Contabilizzare l'incremento soltanto dopo la prova del censimento semantico; se l'originale non è disponibile o non coincide, mantenere il residuo.

## Conservazione integrale delle osservazioni · 27 dicembre 2026

Per tutte le autorità, conservare anche le righe con periodo concluso, stato
non interpretato o aggiornamento in corso. Non dedurre un esito dall'assenza
successiva o dal superamento di una data. Non unire righe solo per nome
o codice. Preservare ruolo, regime, versione del lettore, valori letterali,
date e riferimenti fisici quando disponibili. L'archivio privato e le
decisioni di diffusione hanno ambiti distinti.

Il censimento protetto esistente esegue scripts/observation_history.py
sullo stato congelato. In history/v1 nel deposito privato registra gli
indici di acquisizione disponibili, i byte del registro di base verificato
e la selezione nazionale con la revisione del robot. Scrittura condizionale
per digest, compressione e rilettura integrale. I riferimenti non certificano
la disponibilità di ogni originale. Una serie solo documentale non fornisce
automaticamente osservazioni individuali. Il rapporto distingue le conferme
dalle verifiche mancanti. Non rimuovere vecchie versioni durante il rollback.
Per le due Reggio richiedere identificazione nel catalogo e rilettura del PDF
del 21 dicembre prima di derivare schede. Nessuna modifica al perimetro pubblico.

Il job protetto delle edizioni ricostruisce anche le serie sostitutive e
parziali quando cambia la selezione. Conserva tutte le righe della serie
prima delle esclusioni e lega ciascuna versione alla decisione verificata.
Nel controllo esterno depth, Salerno conserva le dieci tabelle settoriali e
le 53 pagine di domande. Per le due Reggio si conservano tutte le tabelle
estratte dai PDF, nell'ordine di pagina, tabella, riga e cella, comprese
intestazioni, celle nulle e ripetizioni. Il conteggio distinto è una
verifica separata. Il solo digest senza ricevuta conferma il contenuto,
non la data di acquisizione. Il PDF rimane la fonte per eventuali elementi
fuori tabella. Non dedurre rinnovi o esiti dalla presenza in archivio.

Il bilancio Reggio lega ogni riga al digest della tabella mediante indici
di pagina, tabella e riga a partire da zero. Le ripetizioni usano la chiave
documentale preesistente (denominazione, sede e giorno), senza dedurre
l'identità dell'impresa. Le intestazioni sono riconosciute per etichette.
Le righe non risolte rimangono nel deposito e sono contate separatamente.

See [automation ownership and recovery](schedule-health.md) for schedule checks and handover.

Il controllo delle due Reggio produce nel deposito privato due proposte
di schede, separate per ruolo e vincolate ai PDF verificati. Le eccezioni
sono localizzate per pagina e riga di tabella, entrambe da uno. La data
deve concordare tra lettori. Un nome difforme o misto resta solo nella
fonte privata. Per altri sette PDF il recupero storico per digest conserva
le tabelle prima dei filtri, senza attribuire una ricevuta o una nuova data.

Rilettura [52123722048](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52123722048/job/161174264058).
Le schede pubbliche delle due Reggio sono vincolate ai digest delle proiezioni
e alle serie del 21 dicembre. Reggio Emilia, 1.000 iscrizioni senza ripartizione
per regime, 989 nomi. Reggio Calabria, 669 domande, 668 nomi. Data di fonte
e ID documentale per tutte. Nessun identificativo fiscale o esito dedotto.
Il numero progressivo è interno alla proiezione e non identifica un'impresa.
Residui esterni al conteggio, pagina/riga di tabella da uno: Emilia 7/12
(disaccordo sulla data), Calabria 18/7 e 52/2 (data non interpretata),
47/9 e 67/8 (sede assente). Preservare i cinque originali.

Il secondo passaggio conserva il testo originale tramite coordinate nel PDF
archiviato. Registra a parte l'interpretazione della data, richiede accordo
tra lettori per il recupero e tratta una sede vuota come informazione mancante.
Le ripetizioni mantengono le coordinate. Le scadenze sono distinte dalle date
di iscrizione. Le proposte non cambiano la selezione. Per le denominazioni
serve una corrispondenza univoca per fonte, edizione, codice, stato, date e
sezioni oppure il riscontro della cella documentale nella medesima posizione.

Rilettura [52130645953](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52130645953/job/161196446545).
Le sette serie del 21 dicembre sono selezioni documentali. La scadenza
(Livorno e Pavia) rimane separata da iscrizione (Nuoro, Massa-Carrara,
Rimini) e domanda (Treviso e Teramo). I 1.554 ID sono locali alla rispettiva
serie. Il prospetto di recupero delle denominazioni si applica solo alle
righe ancora vuote con impronta e molteplicità uguali a quelle controllate.
Il nome non crea collegamenti tra fonti. 171 nomi recuperati sulla base
#816, cinque ancora sospesi, oltre a due nella nuova serie di Rimini.
Conservare nel deposito le posizioni con esiti diversi, le celle discordanti
e tutte le righe per settore. La seconda lettura per sede facoltativa resta
separata dal conteggio finché non è stata verificata la corrispondenza
con le presenze già conteggiate.

Il secondo controllo delle sette celle (#824 e #825) ha riprodotto lo
stesso supplemento in due esecuzioni. Le due nuove letture riguardano
Rimini e Reggio Emilia. Restano sospese le celle pagina/riga di tabella
15/15, 27/14 e 43/5 di Reggio Emilia e 1/51 di Rimini, insieme a una
denominazione di Trapani con il marcatore TEL. Nessuna inferenza da altre
edizioni. Il supplemento sostituisce il precedente conservandone tutte
le 171 correzioni e aggiungendone due. Gli identificativi di posizione
e le date non cambiano.

### Recupero delle acquisizioni interrotte

Il robot ripete una sola volta una richiesta interrotta da timeout, connessione o lettura incompleta. Per HTTP 408, 429, 500, 502, 503 e 504 attende da 2 a 10 secondi. Attese più lunghe o non numeriche lasciano il controllo parziale. Nessun nuovo tentativo immediato per 403, certificati o errori di validazione. Restano i due cicli nazionali e gli stessi limiti per URL. Controllare le acquisizioni nel ramo robot-state dopo il giro completo.

### Cronologia per serie

Dopo la verifica degli export nazionali, series_dates distingue riferimento della fonte, prima osservazione nota, ultima acquisizione dei medesimi byte e completamento del deploy Pages verificato. Quest’ultimo vale per il rilascio corrente, non per la prima comparsa della riga. È disponibile solo sul callback del deploy. Per bundle e impronte semantiche non si attribuiscono catture di file singoli. I controlli parziali riportano fase, codice e indice a partire da zero nel catalogo, senza URL.

## Controllo nazionale e serie storica di qualità

Il [cruscotto delle 106 autorità](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/robot-state/qualita.md)
accompagna il rapporto dei robot. Controllare prima [l’esito del ciclo](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/robot-state/qualita-stato.txt).
Le [misure per serie](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/robot-state/qualita.json)
includono i riferimenti alle fonti e le impronte delle nove risorse rilette.
[Indicatori per tentativo](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/robot-state/indicatori.csv)
conserva una riga per ciclo verificato. Il commit del ramo conserva la corrispondente versione dei file.
Le misure sono riferite all’ora UTC indicata, anche quando il controllo riguarda una sola autorità.
Per gli altri territori vale il rispettivo orario di controllo. Un controllo più vecchio di 24 ore resta in evidenza.

Il job state di Prefecture robots usa i permessi esistenti di lettura Actions e scrittura del ramo
robot-state, senza scritture su main, credenziali aggiuntive, nuovi servizi o nuovi orari. Esegue
`PYTHONPATH=src python scripts/national_quality.py STATE OUTPUT SHA RUN-ATTEMPT` dal codice di main.
Confronta le cinque impronte del selettore, entrambi i formati del registro, la struttura dell’indice
e la ricostruzione delle minimizzate. Blocca il nuovo punto se una serie è disallineata. Una pubblicazione
Pages concorrente, un cambio di intestazione o un errore lasciano visibile il ciclo precedente con
avviso e stato separato. I robot conservano comunque le acquisizioni. Ripresa al prossimo ciclo ordinario.
La chiave run e tentativo previene doppie append. Per annullare la modifica ripristinare il workflow
via PR e conservare lo storico già prodotto.

Alle autorità con controllo incompleto o inventario irrisolto è attribuita copertura non verificabile.
In assenza di serie e con controllo completo la copertura del registro è assente. Le altre restano
parziali finché non esiste la verifica di tutte le edizioni e dei supplementi e la riconciliazione
fisica per regime. Il saldo pubblico non certifica la completezza dell’originale. Una cattura
richiede stessa autorità, SHA dei byte, risposta 200, identificativo e orario. Non equivale a una
nuova rilettura privata. Le impronte semantiche e di gruppo richiedono controlli distinti.
Il tempo di 24 ore è calcolato solo per link associabili a una singola versione conosciuta,
osservati non oltre la prima acquisizione. Il conteggio delle altre versioni delle risorse può
includere moduli e allegati. Non misura l’arretrato. Restano da provare il momento della trasformazione,
la prima pubblicazione per identità di versione e l’obiettivo di 48 ore. Nessuna deduzione amministrativa.

[Prima misurazione verificata del 27 dicembre](qualita-2026-12-27.md) prima della pubblicazione di #861 e #867.

### Rilettura delle varianti allo stesso indirizzo del 27 dicembre 2026

Nel confronto fra il [rilascio verificato](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52165858010) e lo [stato dei robot](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/5f687296a994a6de68bc0903603beafa0487db4e), 170 delle 186 serie hanno un solo URL storico con impronta esatta. Di queste, 154 hanno gli stessi byte all’ultimo controllo del robot, dieci indirizzi non risultano riletti in quel controllo e sei presentano byte diversi. Una serie ha due URL storici. Altre quattro non hanno un abbinamento e undici usano impronte derivate o composite. Una nuova pagina può collegare ulteriori elenchi altrove.

Il controllo protetto esamina sei coppie di acquisizioni su cinque indirizzi. Biella ha una pagina condivisa per i due ruoli, Como due pagine separate, La Spezia la tabella delle domande, Lodi il CSV delle domande con reindirizzamento. Gli indirizzi temporanei di destinazione non vengono riportati. La seconda versione indica un’acquisizione successiva. La data di edizione richiede una prova separata.

Una modifica ai [riferimenti](../../scripts/compare_route_pins.py) o al [verificatore](../../scripts/compare_selected_routes.py) attiva il controllo esistente su main. I dodici identificativi di acquisizione provengono dallo stato pubblico dei robot. Il confronto richiede riscontro nel catalogo, indirizzo, orario, tipo, dimensione e impronta. Se manca il manifesto nei formati storici è ammessa solo una verifica diagnostica dei byte con esito incompleto. Il processo prosegue sulle altre serie e segnala l’errore. Il log riporta esclusivamente esiti per serie.

Il verificatore confronta la serializzazione delle tabelle HTML, compreso l’ordine, o le celle CSV in ordine. Per La Spezia ripete inoltre il controllo a due lettori di entrambe le versioni. Un esito uguale non convalida i contenuti fuori tabella, un aggiornamento amministrativo o la diffusione di ulteriori dati. Un esito diverso richiede un confronto di contenuto. Nessuna modifica ai dati pubblicati, alle decisioni di ammissione o all’archivio privato.

### Confronto delle coppie con il registro delle presenze

Per #761 e #764 la coda emette `presence_backlog` dopo la rilettura positiva
del CSV e del JSON nazionali e il controllo del censimento protetto dello
stesso ciclo. La verifica precedente confrontava i documenti con il solo
archivio congelato. Per esempio, nella [coda del 28 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52334167532/job/161860604620)
Lucca attende ancora la revisione del prodotto integrale, ma i due SHA-256
sono già quelli del registro delle presenze. Il tempo di attesa del prodotto
integrale rimane nella coda originaria.

Ogni confronto richiede stessa autorità, registro, popolazione e una sola
serie con impronta dei byte. `online` richiede entrambe le impronte nel
registro delle presenze. `both_later` e `one_later` segnalano due o una
data candidata successiva a quella esplicita nella serie online. Richiedono
un controllo completo nelle ultime 24 ore, un collegamento univoco attivo,
una ricevuta di scoperta e contenuto diverso rispetto all’archivio congelato.
Il segnale di data distingue etichetta, margine e concordanza. Una semplice
variante dei byte richiede ancora verifica. `not_comparable` segnala
l’assenza di un confronto univoco per almeno un ruolo, salvo l’eventuale
segnale positivo sull’altro. Le altre coppie restano in `review`.

L’ordine privilegia le coppie con due date successive, poi quelle con una.
A parità di classe precedono le coppie in attesa da più ore. Il tempo
trascorso dall’acquisizione di entrambi gli allegati e la distanza tra date
di edizione non misurano il ritardo dalla pubblicazione ufficiale.
`link_to_capture_seconds` riusa il criterio di attribuzione di
`national_quality.py` sulle serie online. Riporta numerosità, media e
mediana fra primo link e acquisizione. La misura dalla pubblicazione
ufficiale alla prima disponibilità online resta nulla senza entrambi gli
estremi. Nessun credito di consegna o modifica delle autorizzazioni.

Nella riproduzione del [censimento](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52333373459/job/161858140607)
con 106 autorità e 187 serie, le 21 coppie comprendevano Lucca già online,
due con entrambi i ruoli candidati (Brescia e Brindisi), tre con le sole
domande candidate (Asti, Viterbo e Foggia) e 15 da chiarire. Per le altre
85 autorità l’assenza di una coppia confrontabile non certifica la
tempestività. Il controllo si esegue nella coda già programmata senza
nuove acquisizioni, scritture, dipendenze SQL o pubblicazione di righe.

### Nuovo push durante il controllo del 28 dicembre

Nel [controllo interrotto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52337331788/job/161871431369)
la coda aveva già scaricato `386ff5e` quando la preparazione più recente
è passata a `cb47e99`. Il nuovo commit mancava nella copia locale.
Solo dopo aver accertato il cambio degli ingressi del precedente censimento,
la coda può verificare tramite GitHub che il nuovo push attivo del medesimo
workflow su main abbia per unico genitore la revisione locale. Se il
riscontro è esatto attende il completamento. Il nuovo controllo scarica main
e ripete tutte le verifiche di compatibilità. Nessun recupero di dati dal
commit sconosciuto, nessuna autorizzazione, nessun invio al pubblico.
Restano bloccanti le prove mancanti, i rami divergenti e i tentativi falliti.

### Allegati correnti oltre le coppie già riconciliate

Il confronto degli allegati parte da entrambe le esportazioni del registro
verificate online e dal medesimo stato dei robot usato per la tempestività.
Funziona anche mentre si prepara il confronto protetto delle coppie.
Una chiave è un URL distinto nella singola autorità. Per attribuirlo a
un'impronta servono rilettura corrente, indirizzo risolto, ricevuta di
acquisizione con identità, dimensione e SHA-256 concordanti. Il riscontro
nel registro richiede il digest originale nella stessa autorità.
Un archivio o un derivato richiede un confronto diverso.

Solo sui controlli completi e recenti, la finestra di 48 ore termina al
tentativo dell'autorità. Distingue collegamenti osservati per la prima
volta, collegamenti nuovi con impronta fuori dalla selezione e collegamenti
visti di recente ma non ritrovati. Quest'ultimo segnale non prova il
ritiro di un documento. Per calcolare i secondi dalla prima osservazione
all'acquisizione si escludono cronologie incoerenti e URL con più impronte.
Il tempo si riferisce ai link, compresi quelli non ancora selezionati.
Non si somma alla misura sulle serie online. I risultati espongono solo
conteggi, senza URL dei documenti o righe.

Esempio del 28 dicembre su `7e1e656`. Dei 23 link recenti, due di Vicenza
hanno già la stessa impronta del registro. I restanti 21 in 11 autorità
comprendono anche formati diversi dello stesso elenco. Solo l'esame della
fonte può confermare quante edizioni siano effettivamente successive.

### Audit fiscale delle selezioni documentali del 21 dicembre

Il controllo protetto di [National fiscal audit](../../.github/workflows/national-fiscal-audit.yml)
riutilizza gli originali e le [impronte di griglie e posizioni](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52286277532/job/161698447137).
[La rilettura](../../scripts/documentary_fiscal.py) riguarda solo le sei selezioni corrispondenti.
Le date sono di osservazione. Ogni versione successiva richiede una verifica propria.

| Autorità | Ruolo | Posizioni | Occorrenze | Data controllata per riga |
|---|---|---:|---:|---|
| Rimini | Iscritte | 426 | 426 | Iscrizione |
| Nuoro | Iscritte | 285 | 917 | Iscrizione |
| Pavia | Iscritte | 219 | 219 | Scadenza |
| Livorno | Iscritte | 155 | 155 | Scadenza |
| Massa-Carrara | Iscritte | 130 | 130 | Iscrizione |
| Treviso | Domande | 57 | 58 | Domanda |

L'audit controlla la serie selezionata, l'impronta e la dimensione dell'originale,
la griglia completa e l'ordine dei collegamenti alle celle. Confronta PDFPlumber con
PyMuPDF per ogni occorrenza. Le 633 ripetizioni mantengono le coordinate nel deposito
privato. A Rimini il controllo separato delle righe prive delle due date e con
indicatore di aggiornamento rimane fuori dal totale. I dieci allegati di settore
restano esclusi. La verifica delle prime domande è ancora aperta.

Il lettore conserva le celle e le intestazioni originali nel deposito riservato.
La colonna mista non attribuisce un tipo al numero. Un valore discordante fra lettori
o fra ripetizioni rimane da riesaminare e non alimenta il conteggio dei valori validi.
Le anomalie nella denominazione richiedono una verifica della titolarità separata.
La voce no_field indica assenza di valore disponibile per la misura, anche per
una colonna non riconosciuta o un valore trattenuto. Controllare i motivi
reader_disagreement, repeat_disagreement, no_recognised_column, empty_cell
e candidate_elsewhere prima di concludere che il dato sia assente alla fonte.
Il controllo formale non certifica l'attribuzione all'impresa.

Le righe entrano nel totale di dettaglio solo dopo la rilettura della copia privata.
In caso di errore strutturale resta esclusa la singola serie, il controllo elabora
le altre e termina segnalando il blocco. Nessun aggiornamento SQL, caricamento
di file pubblici o nuovo orario di esecuzione. Per il ripristino usare una PR
conservando le ricevute precedenti.

### Matera · due fogli, due popolazioni da verificare

Il controllo riservato `[mt-review]` nel messaggio del commit integrato su main
riusa la fase protetta dell’audit fiscale nazionale. Lo [script](../../scripts/matera_review.py)
verifica catalogo, indirizzi, impronte, dimensioni e rilettura degli originali
individuati in [robot-state](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/7e1e65672697d4ff6f20585d880abe6c689f4689/state.json).
Confronta per cella le letture XML e openpyxl. Le intestazioni e gli stati
espliciti prevalgono sui nomi dei file. Le date delle etichette dei link e i
riferimenti nei nomi dei fogli sono indizi distinti dalla data ufficiale di
pubblicazione. Entrambi i file risultavano acquisiti il 16 ottobre alle 09:13 UTC,
prima dell’avvio del tracciamento dei collegamenti il 13 novembre. Il confronto
con i 248 iscritti e le 90 richieste o aggiornamenti selezionati al 31 luglio
controlla denominazione, identificativo e possibili ripetizioni nelle due serie.
Alle osservazioni senza corrispondenza locale si applicano le regole del confronto
nazionale di Palermo. Una corrispondenza fra stati diversi è documentale.
I risultati mantengono le coordinate e la prova nella memoria privata con
rilettura integrale. I log espongono solo aggregati e impronte. Nessuna promozione
di schede, inferenza di eventi o modifica del denominatore nazionale.

Il riepilogo distingue sovrapposizioni di soli codici, corrispondenze con
denominazione concorde nelle due serie e casi da verificare. Una presenza
contemporanea negli elenchi delle iscritte e delle richieste di aggiornamento
è conservata in entrambi. Nel registro di luglio i 338 record comprendono
329 codici diversi e nove coppie con denominazione e codice concordi tra le
due serie. Il conteggio non attesta l’identità legale delle imprese.

### Fogli XLSX con valori testuali costanti

Nel confronto dei contenuti, una cella di tipo formula con la sola costante
`="01234567897"` conserva le undici cifre, compreso lo zero iniziale. Il lettore
di [indizi documentali](../../src/white_list_archive/acquisition/replacement_evidence.py)
non calcola formule, non usa risultati memorizzati e non ricava date da queste
celle. I fogli nascosti, le espressioni, i riferimenti e le costanti non conformi
restano esclusi. La soglia minima di dieci token distinti per documento e i
controlli di provenienza rimangono invariati. Una differenza apre la verifica
del contenuto. Non attesta validità fiscale, titolarità, data o stato amministrativo.
Se manca un riferimento esplicito, la coda può usare la prima acquisizione
verificata come sola data di osservazione.

Il [controllo del 28 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52349888779/job/161914527451)
ha riprodotto griglie e collegamenti anche a Livorno e Massa-Carrara, poi ha
bloccato queste due serie. Il secondo indice della disposizione delle colonne
rappresenta un campo di confronto, che in questi due PDF coincide con il campo
fiscale. La versione 2 richiede la stessa disposizione completa e una sola
colonna fiscale riconosciuta in quella precisa posizione. Restano distinti
denominazione, data e stato. Il controllo segnala separatamente celle con
più valori, valori accompagnati da testo e dati di formato anomalo.

Per i due casi di colonna condivisa, la stessa intestazione fiscale deve essere
riconosciuta anche dal secondo lettore, nella stessa posizione. Le discordanze
fra parole passano alla rilettura dei caratteri per centro geometrico della
stessa cella. Un altro identificativo integro non si sostituisce con questo
metodo. Le due letture restano nel deposito privato. Il rapporto distingue
lunghezze, cause delle sospensioni ed esiti formali. Le 47 righe di Rimini
senza le due date hanno un prospetto separato con gli stessi criteri.

### Matera · verifica delle osservazioni intermedie

Dopo la prima ricevuta di Matera, il marcatore `[mt-history]` su main richiama
il [confronto riservato](../../scripts/matera_timeline.py) nello stesso audit.
Il controllo rilegge la ricevuta per impronta e confronta i 387 riferimenti di
riga con tre documenti intermedi collegati a catture del 4 e 15 ottobre.
Queste sono date di acquisizione. Le singole versioni restano separate,
compresi i file con contenuti differenti nello stesso mese. La corrispondenza
richiede denominazione e codice integri nella medesima riga. La stessa presenza
in due versioni precedenti conta una sola volta nel confronto globale. Per
ogni osservazione la ricevuta privata conserva tutti i riferimenti precedenti.
Un documento illeggibile rimane esplicitamente escluso e blocca la certificazione
dell’insieme. I risultati positivi degli altri restano verificabili. Un mancato
riscontro vale solo per i documenti e le righe che è stato possibile confrontare.

La [prima lettura](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52349888779/job/161914527451)
ha prodotto una ricevuta indipendente per Matera anche se il controllo complessivo
si è fermato su due altre province. Nei file correnti le 287 righe del primo
comprendono 254 iscritte e 33 richieste, le 100 del secondo 33 richieste e
67 aggiornamenti. I 387 record contengono 333 codici distinti e 54 condivisi.
Per il confronto delle 77 candidature si riproducono gli stessi due ingressi
dei tentativi 2 e 6 della partizione 0 del lotto originale (codice 0927c53,
stato robot a0fbefb). Le 287 righe del file corrente sono abbinate alle 40
righe del foglio storico delle domande, acquisito per l’ultima volta il 15 ottobre.
Il gruppo di 327 non costituisce una coppia di elenchi contemporanei. Si confrontano
separatamente i gruppi, le occorrenze con lo stesso stato e le sovrapposizioni
con stati diversi, senza inferire il numero di pratiche né aggregare le due versioni.

### Allegati che comprendono più popolazioni

Il confronto riga per riga del [documento di Matera](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52349888779/job/161914527451)
destinato alle iscritte rileva anche 33 richieste su 287 righe. La coda conserva
la versione e la rinvia a `review_population_scope` con motivo `mixed_attachment`.
Per questa impronta la coda esclude la proposta di associazione a un unico ruolo,
anche se cambia il documento complementare. Gli originali restano acquisibili.
La revisione successiva deve assegnare i ruoli per riga e controllare le
sovrapposizioni tra i documenti. Le versioni con impronte differenti
seguono i controlli ordinari.

Il secondo file contiene 33 richieste e 67 aggiornamenti. Sono due stati
distinti già previsti nella serie delle istanze di Matera, incompatibili
con la destinazione alle sole iscritte. Il controllo si applica alle due
impronte esatte, alla proposta, alla prova di aggiornamento e al conteggio
del progresso. La CI verifica anche le associazioni, le prove archiviate
e le selezioni nazionali. Il controllo non autorizza il secondo file e
non modifica i requisiti del lettore di luglio o l’acquisizione originale.

### Graduatoria fiscale nella verifica nazionale

Nel riepilogo di `protected-pairs` il [controllo fiscale](../../src/white_list_archive/semantic/fiscal_audit.py)
bilancia il dettaglio, le sole ricevute e le posizioni residue di ogni autorità con
la selezione nazionale. Controlla separatamente che le righe con un identificativo
riconoscibile, quelle senza campo e quelle con campo irrisolto ricostruiscano il
dettaglio. La graduatoria si aggiorna nello stesso processo, senza ulteriori letture
degli originali. Se manca un controllo documentale obbligatorio o è disponibile
solo la base pubblica, la graduatoria resta sospesa. Per il consuntivo usare
solo un job completato con successo.

La riga `fiscal_queue` riporta il residuo in ordine decrescente, a parità di
volume ordinato per codice di autorità. Il totale cumulato è una simulazione
a denominatore fisso. Per superare il 95% servono almeno
`floor(95 × presenze / 100) + 1` posizioni verificate, indipendentemente
dall’arrotondamento mostrato. Un controllo con esito negativo contribuisce
all’audit. La validità formale e la conferma singola stretta restano
misure diverse e non accertano la titolarità.

### Sovrapposizioni e righe sospese

Il [controllo del 28 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52351390274/job/161919677423)
ha riprodotto le 77 candidature originarie di Matera. Per 65 la stessa
denominazione e lo stesso codice risultano nell’altra serie di luglio. Altre
otto posizioni sono presenti nei due elenchi intermedi delle iscritte, contate
una sola volta. Restano quattro righe con tre coppie distinte di codice e
denominazione. Nei due file correnti il confronto separato con luglio e tre
file intermedi lascia cinque righe con tre coppie distinte. L’uguaglianza dei
due conteggi di coppie non dimostra l’identità dei due gruppi.

Il controllo successivo confronta gli insiemi, conservando le righe originali.
Conta a parte le ripetizioni dello stesso codice e nome con stati diversi.
Per le 55 righe trattenute nel primo foglio intermedio conserva il riferimento
fisico, i campi e gli eventuali riscontri parziali nel secondo foglio. Una
coincidenza di nome da sola non trasferisce il codice da una riga a un’altra.
Il dettaglio resta nell’archivio privato e le categorie aggregate nei log.

Lo stesso principio vale per le griglie PDF. L’audit distingue quanti
identificativi formalmente validi si ripetono e quante righe coinvolgono.
A Rimini le righe di aggiornamento prive delle date restano fuori dal
denominatore selezionato. Il confronto con le righe datate conserva tutti
i riferimenti compatibili, anche quando il nome e il codice conducono a
posizioni diverse. Non aggiorna la selezione e non deduce eventi.

### Denominazioni sospese fuori Savona

Per le venti omissioni dell'indice e la verifica riservata di nove schede
seguire il [riscontro di Macerata e Cagliari](selected-name-evidence.md).

### Acquisizioni del 29 dicembre 2026 · #225

Il [censimento protetto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52685339858/job/163049261223) e le code
[prima](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52684774528/job/163047162774)
e [dopo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52686473302/job/163052688923)
la preparazione concordano sulle [cinque nuove coppie](edition-cohorts/2026-12-29.json).
La data indica la prima acquisizione completa dei due ruoli in UTC.
Le versioni precedenti restano distinte. La coorte persistente passa da 37
a 42 versioni. Queste cinque erano già comprese nelle 46 della coda estesa.

Solo Lucca supera la verifica documentale. Riesaminare le proposte di
associazione delle fonti per Lucca, Catanzaro e Siracusa. Per Roma e
Viterbo verificare date e contenuti. Nessuna delle cinque coppie eredita
validazioni, decisioni di riuso o pubblicazioni dalle precedenti.

### Acquisizione del 30 dicembre 2026 · #225

Per Catanzaro il [censimento protetto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52748961919/job/163261758128)
e la [coda](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52750858354/job/163267161649) concordano sulle due impronte
della [nuova coppia](edition-cohorts/2026-12-30.json), acquisita per intero
alle 12:17 UTC. Entrambi i documenti hanno contenuto diverso nel confronto
e nessuna data esplicita rilevata. La data di acquisizione non data l'edizione.
Conservare anche le versioni precedenti e riesaminare il pacchetto di binding.
La coorte persistente passa da 42 a 43. La coda estesa include già la coppia
nelle sue 47 versioni. Nessuna verifica documentale, validazione nazionale
o pubblicazione attribuita alla nuova coppia.

## 30 dicembre 2026, giro serale

Il [censimento verificato](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52853075246/job/163616207820)
e la [coda](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52855145794/job/163622377741)
concordano sulle quattro impronte delle [due coppie](edition-cohorts/2026-12-30-evening.json).
Padova alle 22:18 UTC ha contenuti diversi senza data esplicita in entrambi i ruoli.
Riesaminare il binding senza trasferire il lettore dell'11 dicembre. A Viterbo alle
22:23 UTC la data candidata delle domande compare solo nel margine e il confronto
delle iscritte resta non verificato. Gli orari indicano acquisizioni complete.
Coorti persistenti da 43 a 45, già comprese nelle 49 versioni della coda estesa.
Nessun passaggio di prodotto.

Per Bergamo (#723, fase 1b) confrontare i rettangoli delle parole dei due lettori
solo nelle celle discordanti. Ogni fascia discordante conta una volta. Distinguere
assenza di attraversamenti del bordo, attraversamento con interni uguali o con
interni diversi. Il contatto esatto non è un attraversamento. Due interni vuoti
possono coincidere. Nessuna di queste classi modifica il testo, risolve da sola
una discordanza o certifica il tracciato. Ricontrollare la quadratura per ruolo
sommando gli accordi e le tre classi e confrontando con le fasce occupate.

Per le stesse fasce discordanti verificare separatamente i rettangoli dei
caratteri non bianchi di pdfplumber nelle sole celle in disaccordo. Contare
una volta per fascia un attraversamento (`glyph_crossing`), altrimenti solo
rettangoli interni (`glyph_inside_only`) o nessuna sovrapposizione di area
positiva (`glyph_no_overlap`). La somma deve uguagliare le fasce discordanti
per ruolo. Non sommarla ai contatori delle parole. Sono misure geometriche
del primo lettore, da confrontare in privato con immagine e seconda lettura.
Non esportare caratteri, posizioni o ritagli e mantenere la sospensione.

Per le sole fasce di Bergamo con `glyph_crossing`, renderizzare in memoria
la pagina originale a 288 dpi. Nei margini attraversati dai rettangoli dei
caratteri discordanti cercare due pixel adiacenti perpendicolari al bordo,
uno per lato, entrambi sotto 128 su 255 in scala di grigi. Il conteggio
`raster_bridge` più `raster_no_bridge` deve uguagliare `glyph_crossing`.
Verificare allineamento e scala prima della misura. Un tratto può appartenere
alla griglia, un tratto sottile o inclinato può sfuggire. Nessuno dei due
esiti autorizza a ricostruire il testo o ad ammettere la riga.

Per ogni fascia con `raster_bridge` verificare la continuità delle coppie
di pixel lungo il bordo su tutto il segmento esaminato e sugli otto pixel
aggiuntivi per lato (circa due punti a 288 dpi). Contare una sola volta
la fascia come `bridge_continuous`, `bridge_interrupted` (almeno una lacuna),
`bridge_unobservable` (estensione fuori immagine) o `bridge_mixed` se più
segmenti con inchiostro hanno esiti diversi. La somma deve coincidere con
`raster_bridge`. La continuità è compatibile con la griglia ma non ne prova
l'origine. Non eliminare tratti, esportare ritagli o modificare le letture.

## Coppie acquisite il 31 dicembre 2026

Il [censimento verificato](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/53127111983/job/164515230251)
e la [coda del 1° gennaio](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/53127618088/job/164516695658)
concordano sulle dieci impronte per ruolo delle [cinque coppie](edition-cohorts/2026-12-31.json).
Le acquisizioni complete risalgono alle 12:25–12:42 UTC del 31 dicembre.
Entrambi i documenti di ogni coppia mostrano contenuti diversi dai precedenti.

- Bergamo, Genova e Prato richiedono il riesame dei legami. Manca una data esplicita per entrambi i ruoli.
- Per Foggia il 23 dicembre è una data candidata rilevata solo a margine su entrambi i documenti. Il valore
  `verified` registra il solo controllo preliminare della coda. Riesaminare il legame prima del trial nazionale.
- Per L’Aquila manca la data delle domande e resta da verificare quella delle iscritte.

Le versioni conservate nei file di coorte passano da 45 a 50. La coda estesa
ne includeva già 54. Nessuna nuova validazione nazionale, approvazione o
pubblicazione. Conservare separatamente tutte le versioni precedenti.
