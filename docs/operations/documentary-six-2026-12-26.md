# Ricostruzione riservata di sei gruppi del 26 dicembre 2026

Il [verificatore](../../scripts/documentary_six.py) ricostruisce le 266 osservazioni già conteggiate a La Spezia (13 domande), Siena (14 iscrizioni), Trieste (39 iscrizioni della sezione I), Isernia (42 iscrizioni), Verbano-Cusio-Ossola (73 domande) e Vercelli (85 iscrizioni). Le selezioni parziali e i motivi delle esclusioni sono documentati nel [confronto delle fonti](documentary-depth-2026-12-26.md). La data è quella dell’osservazione. Ogni esecuzione riguarda esclusivamente gli originali fissati nel [catalogo delle osservazioni](../../src/white_list_archive/publishing/observations.py).

## Conservazione e recupero

L’esecuzione di [External source review](../../.github/workflows/external-source-review.yml) su main nel perimetro protetto di Salerno richiama `python scripts/depth_replay.py salerno` e, dopo la verifica della raccolta principale, `documentary_six.replay(store)`. Non avviare un secondo processo per la stessa selezione. Non occorre il database. Le sei letture sono indipendenti. Per ciascuna si verificano dimensione e SHA-256 dell’originale, struttura e selezione delle righe, ruolo, date e numero atteso. Gli errori lasciano una ricevuta con la sola fase bloccata. Non assumere che il completamento del controllo di Salerno basti a verificare le altre sei fonti.

Il risultato per ogni gruppo è un array JSON di triple contenenti chiave di serie, giorno di osservazione e oggetto della singola posizione. La posizione è un indice locale della proiezione e non identifica l’impresa o la riga fisica. La denominazione e la forma sono valorizzate solo se ammesse dal filtro. La data è quella della domanda o dell’iscrizione. Lo stato descrive esclusivamente il tipo di evidenza. Identificativo, codici, sezioni e scadenza restano vuoti. Sedi e annotazioni non vengono trasferite. Il contenuto resta riservato anche dopo la minimizzazione.

La serializzazione è UTF-8 con chiavi ordinate, senza spazi tra elementi né valori non finiti. La funzione [retain](../../scripts/observation_history.py) scrive in modo condizionale e rilegge l’oggetto compresso in `history/v1/observations/<sha256>.json.gz`. La chiave è l’impronta del JSON non compresso. La ricevuta aggregata `six_sources` associa autorità, impronta, numero di byte non compressi, righe e denominazioni, oppure una fase non verificata. Per recuperare una versione, in ambiente riservato, usare soltanto il digest della ricevuta riuscita. Leggere il percorso esatto, decomprimere al massimo la lunghezza dichiarata più un byte, verificare dimensione e SHA-256 e confrontare con la ricostruzione dalla stessa revisione e dall’originale fissato. Arrestare il confronto se una verifica fallisce. Non trasferire file, contenuti o collegamenti privati nei log o nella pubblicazione.

Un cambiamento produce una chiave diversa e lascia intatte le altre versioni. Un ripristino del codice non rimuove oggetti già conservati. L’esposizione di schede richiede una decisione separata di riuso e minimizzazione, verifica della corrispondenza con la serie e controllo della proiezione pubblica. Nessuna scomparsa o scadenza documentale determina di per sé un esito amministrativo.

## La Spezia · riscontro del 28 dicembre

La [rilettura protetta](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52171273801/job/161326712769) ha restituito 13 domande con 13 denominazioni in 4.125 byte. Il controllo automatico confronta la ricevuta completa, inclusa l’impronta del contenuto, prima di accettare una nuova esecuzione. In caso di differenza restituisce `projection_receipt` e sospende la verifica. Conserva gli errori specifici delle fasi precedenti. Il controllo vale solo per la selezione del 26 dicembre. Per una nuova selezione riesaminare originale e proiezione prima di aggiornare la ricevuta. Rimane in vigore la [decisione aggregata](la-spezia-applications-2026-12-26.md).

### La Spezia · controllo dei campi

Una denominazione conservata può anche essere priva di forma societaria riconosciuta. Per la sola selezione del 26 dicembre il confronto riservato verifica ruolo, posizione, data della domanda e assenza di dati estranei. Conta come candidata solo una denominazione che il filtro societario restituisce integralmente con la stessa forma. Le altre restano sospese. La data serve al controllo interno e non viene esposta. La ricevuta aggregata `la_spezia_field_screen` compare solo dopo la verifica della proiezione esatta. Non contiene righe né autorizza la pubblicazione. Prima del riuso occorre documentare separatamente il perimetro consentito per le domande.

### La Spezia · riuso delle domande del 26 dicembre

La [fonte](https://prefettura.interno.gov.it/it/prefetture/spezia/elenco-ditte-hanno-richiesto-iscrizione-alla-white-list) descrive domande. La [verifica protetta](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52263451014/job/161622697742) distingue sei candidate e sette sospese. La forma societaria da sola non esclude riferimenti a persone fisiche, come spiega la [Commissione europea](https://eur-lex.europa.eu/legal-content/IT/TXT/?uri=CELEX:52019DC0250R(01)). L'[articolo 52 CAD](https://docs.italia.it/italia/piano-triennale-ict/codice-amministrazione-digitale-docs/it/stabile/_rst/capo_V-sezione_I-articolo_52.html) esclude i dati personali dalla presunzione di apertura.

Le [note ministeriali](https://www.interno.gov.it/it/note-legali) indicano CC BY 4.0 per i testi del sito salvo eccezioni. Verificare l'applicabilità alla tabella prefettizia e le eventuali condizioni particolari. Il controllo dei collegamenti HTML esatti fornisce un indizio, non decide la licenza. Prima di ogni riuso verificare la singola denominazione, indicare Prefettura, pagina di origine, ruolo, data di osservazione, modifiche e licenza applicabile. Escludere codici, sedi, date individuali e note. Mantenere il solo totale fino a una decisione documentata.

Per ciascuna posizione il controllo riservato conserva il motivo tecnico principale e il riferimento interno alla proiezione verificata nella famiglia observations. La ricevuta audit_sha256 consente la rilettura con le stesse restrizioni dell'originale. I conteggi per motivo non identificano persone né stabiliscono la natura giuridica. Esaminare le forme non supportate sul documento originale e distinguere i termini di fantasia dai riferimenti personali prima di allentare un blocco.

### La Spezia · serie di ricerca uniforme

L’esportazione riservata contiene tutte le 13 domande con denominazione originale e data della domanda. La fonte e la data di osservazione valgono per l’intero gruppo. Il confronto con la proiezione esatta precede la scrittura. Nessun campo descrive il filtro applicato alla diffusione. Non deduplicare né interpretare una domanda come iscrizione.

La ricevuta la_spezia_research del controllo protetto riporta il conteggio, la dimensione non compressa e l'impronta. Con accesso di lettura autorizzato recuperare history/v1/observations/<sha256>.json.gz, verificando lunghezza e impronta del JSON decompresso. La pagina Qualità dei dati rimanda alla tabella corrente della Prefettura, che può differire dalla copia storica. Il portale non riceve il file di ricerca.

### La Spezia · collegamento con dati economici

Lo schema riservato 2 conserva la colonna mista originale come testo per tutte le domande. I campi cf_alfanumerico e numero_11 sono candidati per formato. Il controllo numerico verifica la cifra di controllo ed esclude sequenze poco variabili. Nessun controllo attesta titolarità o identità. Un valore mancante resta nullo. Non ricostruire il codice fiscale dal nominativo.

Per collegare ricavi e domande occorre verificare il tipo di identificativo, il soggetto e il periodo nella fonte commerciale. Sospendere collegamenti automatici per numeri anomali, ambigui o multipli. Conservare separatamente le chiavi e le variabili economiche dopo il collegamento. L'esigenza di evitare omonimie giustifica la verifica delle chiavi per la ricerca. Per la consultazione pubblica rimane aperta la [valutazione di riuso](../publication/valutazione-riuso.md).

### Siena · serie di ricerca parziale

Per le 14 iscrizioni verificate nel PDF del 26 dicembre (data di osservazione) il controllo conserva denominazione e data di iscrizione con la cella fiscale della stessa riga. I due lettori devono concordare e i controlli visivi e di unicità restano invariati. In assenza della colonna identificativa il dato rimane nullo. Non usare l'indirizzo come identificativo. Il testo fiscale originale resta disponibile anche se il valore non supera il controllo numerico. La classificazione per formato non prova l’identità.

La ricevuta siena_research riporta impronta, dimensione e conteggi aggregati dopo la rilettura della serie riservata nella famiglia observations. Non usare l'impronta della proiezione precedente per aprire la serie di ricerca. Le 125 righe sospese tra le 139 attribuite e le tabelle non attribuite restano da esaminare. Nessuna modifica al sito pubblico o dipendenza dal servizio di consultazione.

### Trieste · sezione I, osservazione del 26 dicembre 2026

Il [PDF](https://prefettura.interno.gov.it/sites/default/files/99/2026-12/sezione-i-estrazione-fornitura-e-trasporto-di-terra-e-materiali-inerti_4.pdf) riguarda estrazione, fornitura e trasporto di terra e materiali inerti. La selezione delle 39 iscrizioni deve riprodurre la [proiezione precedente](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52278170760/job/161671525271). I due lettori confrontano le celle della stessa riga. Conservare il testo originale della quarta colonna con gli zeri iniziali. La chiave semplificata usata per escludere duplicati non sostituisce il dato originale.

La ricevuta trieste_research verifica il salvataggio e la rilettura nella famiglia riservata observations. I numeri di 11 cifre superano il controllo formale. La colonna congiunta non permette di distinguere codice fiscale e partita IVA né prova la titolarità. Non estendere i conteggi alle altre sezioni. Nessuna esposizione di identificativi nei log o sul sito pubblico.

### Isernia · 42 iscrizioni osservate il 26 dicembre 2026

Il [PDF prefettizio](https://prefettura.interno.gov.it/sites/default/files/11/2026-11/elenco_ditte_iscritte_alla_w-25.11.2026.pdf) è vincolato a dimensione e impronta. Le 42 righe devono riprodurre la [proiezione verificata](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52279798079/job/161676984652). La denominazione, la data di iscrizione e la cella fiscale provengono dalla stessa riga concordante tra i due lettori. Una sede usata per il confronto non diventa un identificativo fiscale. Il testo fiscale rimane intatto anche quando il controllo formale fallisce.

La ricevuta isernia_research documenta il salvataggio e la rilettura nella famiglia riservata observations. I numeri di undici cifre non sono attribuiti automaticamente a un tipo fiscale o a un titolare. I valori alfanumerici sono riconosciuti per formato. Nessuna riga individuale nei log o sul sito pubblico.

### Verbano-Cusio-Ossola · 73 domande

Il [PDF prefettizio](https://prefettura.interno.gov.it/sites/default/files/102/2025-08/elencorichiedentiscrizionewhitelist-12ago25.pdf) è stato osservato il 26 dicembre 2026. La data del 12 agosto 2025 nel nome del documento serve solo come limite superiore per le date delle domande. La selezione deve riprodurre la [proiezione precedente](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52281735950/job/161683428297).

I due lettori devono concordare sulla quarta cella della stessa riga. Conservare il valore originale di undici cifre, con eventuali zeri iniziali, senza attribuzione automatica del tipo fiscale. La ricevuta verbano_research documenta il salvataggio e la rilettura nella famiglia riservata observations. Le 73 domande selezionate non attestano iscrizioni né esauriscono il documento. Nei log compaiono solo conteggi, dimensione e impronta. Nessuna modifica al registro pubblico.

### Vercelli · 85 iscrizioni

Il [PDF prefettizio](https://prefettura.interno.gov.it/sites/default/files/15/2026-12/aggiornamento-w.l-al-21-dicembre-2026.pdf) aggiornato al 21 dicembre è stato osservato il 26 dicembre 2026. La selezione deve riprodurre la [proiezione precedente](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52284652574/job/161693042631). Dopo il confronto delle due letture, la posizione nella griglia individua denominazione, quarta cella fiscale e data di iscrizione della stessa riga. Il controllo esclude duplicati e non ricostruisce zeri mancanti.

La ricevuta vercelli_research verifica la serie riservata nella famiglia observations. Gli identificativi di undici cifre nella colonna congiunta non distinguono automaticamente il tipo fiscale. Le 85 iscrizioni costituiscono la selezione verificata, senza generalizzazione all’intero documento o alla situazione attuale. Nessun identificativo nei log o nella pubblicazione.
