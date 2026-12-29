# Cronologia delle fonti e dei prodotti per serie

Per [#225](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764),
il [riscontro per serie](../../research/series_freshness.py) arricchisce
il [cruscotto nazionale](codex-transition.md) dopo la verifica della selezione.
Le nuove colonne di `autorita.csv` e `serie.csv` e i nuovi indicatori hanno
prefisso `ciclo_`. La procedura è locale. Non richiede accesso a servizi,
database, documenti sorgente o righe individuali.

Per collegare un metodo di lettura e una prossima azione ad ogni ambito
vedere [lettori e coda](series-readers.md).

## Come leggere le date

- `data_fonte` rimane il riferimento della selezione. `data_osservazione`
  vale per le serie prive di un riferimento di fonte adottato. Nessuna delle
  due date determina un evento amministrativo individuale.
- `ciclo_tipo_data` distingue documento, etichetta, pagina, avviso, solo nome
  file e osservazione. Il valore `riferimento` lascia la motivazione da
  riesaminare. Il classificatore riconosce motivazioni esatte del catalogo
  e delle prove ammesse. Non analizza nomi di file per ricavarne date.
- `ciclo_aggiornamento_catalogo` riporta il campo di aggiornamento della
  configurazione associata alla stessa serie, data, ruolo e impronta.
  Può riferirsi all’aggiornamento di una pagina. Per confrontarlo con la
  selezione usare solo le serie con entrambi i valori e conservare distinti
  aggiornamento, riferimento e osservazione.
- `ciclo_data_documento` richiede una data esplicita sul documento secondo
  una prova riconosciuta. Per [Messina](../sources/messina-operational-check-2026-09-18.md)
  il PDF delle iscritte indica il 10 settembre 2026 e l’etichetta l’11.
  A [Catanzaro](../sources/catanzaro-operational-check-2026-09-15.md) il
  10 settembre è stampato nelle iscritte ed è attestato dalle etichette di
  entrambi i ruoli. L’11 riguarda la pagina. A
  [Catania](../sources/catania-publication-review-2026-11-06.md) il 6 novembre
  è documentato dall’avviso sui due file esatti. Le tre verifiche sono
  vincolate alle singole impronte. Non attribuiscono una nuova approvazione.
- `ciclo_indizio_pagina` e `ciclo_indizio_documento` conservano anche i
  riferimenti delle prove ridotte per [La Spezia](la-spezia-listed-2026-12-26.md)
  e [Vibo Valentia](vibo-listed-2026-12-28.md). Le date di osservazione
  rimangono invariate.

## Acquisizioni e versioni

Il riepilogo di autorità distingue l’ultima acquisizione ordinaria di robot,
di pagina di ingresso e di allegato in `capture_history` dalle acquisizioni
della selezione già riportate.
Per ogni evento servono una risposta 200, una ricevuta, un’impronta, una
dimensione positiva e un orario con fuso entro il ciclo. Un allegato può
essere estraneo alla popolazione o all’edizione in esame. Il
[robot](../../src/white_list_archive/acquisition/prefecture_robots.py)
fissa `checked_at` all’avvio. L’orario della relativa acquisizione può
quindi essere successivo al controllo anche nella stessa esecuzione.

Per una serie con impronta grezza l’ultima acquisizione dei byte selezionati
resta in `ultima_acquisizione`. `ciclo_controllo_indirizzo` riguarda invece
l’ultimo tentativo documentato presso lo stesso indirizzo univoco.
`ciclo_acquisizione_indirizzo` è il riscontro più recente del corpo
archiviato a tale indirizzo. Per accreditarlo richiedere identità tra URL
atteso e risolto, impronta, dimensione e ricevuta corrispondenti.
`ciclo_riscontro_indirizzo` richiede anche il controllo dell’indirizzo
nel tentativo corrente entro 24 ore e l’inclusione negli indirizzi acquisiti. Mantenere
distinto l’esito generale del robot, che può essere parziale. Un controllo
riuscito può riusare i vecchi byte. Un cambiamento può riguardare il solo
involucro della pagina.

Per intercettare anche cambi di indirizzo, confrontare con la
[coda di riferimento](edition-queue-reference.json) di
[#1014](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/1014).
Il confronto richiede stessa selezione di archivio, versione tracciata,
registro, entrambi i ruoli e riproduzione dell’orario originario di prima
disponibilità della coppia. Sulla selezione corrente ogni ruolo deve avere
una sola serie. Con controllo completo, allegato scoperto, acquisizione del
robot e verifica della versione attuale si confrontano le impronte grezze.
`ciclo_confronto_coppia` e `ciclo_acquisizione_candidata` descrivono questi
riscontri. Il denominatore comprende due ruoli per coppia della rilevazione
passata. L’assenza di prove rimane nel saldo. Per la coda effettiva usare
[le procedure operative](operational-queues.md). Nessun cambiamento di
impronta o di appartenenza alla coda attesta un’edizione pubblicabile.

## Acquisizioni con ruolo verificato

Per ogni autorità contare a parte le
[coppie configurate](../../data/source_registry/reviewed_capture_bindings.json)
attive dopo il [controllo del catalogo](../../src/white_list_archive/acquisition/capture_bindings.py).
L’acquisizione con ruolo assegnato in `reviewed_capture_history` riguarda
gli stessi byte della scoperta registrata dal robot. Non sommare le due
ricevute per contare i documenti.

Il controllo deve essere completo. Servono un
[riscontro della scoperta](../../src/white_list_archive/acquisition/rotating_coverage.py)
e una [ricevuta distinta del ruolo](../../src/white_list_archive/acquisition/archive_selection.py)
entro i limiti temporali esistenti, con indirizzo, impronta, dimensione,
serie e ruolo verificati. L’orario del primo riscontro non può seguire
quello della seconda ricevuta. I riferimenti duplicati o ambigui e le sole
ricevute di cicli passati non contano.

- `ciclo_ruoli_configurati`, `ciclo_ruoli_riscontrati` e
  `ciclo_ultima_acquisizione_vincolata` descrivono tali riscontri per
  autorità. Il denominatore di `ciclo_ruoli` conta tutti i vincoli
  configurati. Quello di `ciclo_coppie_vincolate` conta le autorità
  interessate, comprese quelle prive di un controllo completo.
- Per attribuire un vincolo alla selezione richiedere su entrambi i ruoli
  la stessa autorità, il registro ordinario, la stessa chiave, la stessa
  pagina e l’impronta grezza pertinente. `ciclo_vincolo_ruolo` distingue
  la stessa `selezione` dalla `candidata` che indica espressamente la
  versione selezionata in `replaces_sha256`. Calcolare i denominatori su
  questi due sottoinsiemi. `ciclo_acquisizione_vincolata` resta vuota
  per il singolo ruolo senza prova corrente. Una corrispondenza limitata
  al solo indirizzo, ruolo o documento non autorizza il trasferimento.
- Conservare anche i riscontri di autorità senza coppia collegabile alla
  selezione. Il vincolo riguarda l’acquisizione. L’integrità degli originali
  nel deposito, il loro contenuto e la pubblicabilità richiedono riscontri
  ulteriori.

## Prove di processo e tempi

1. Il [registro storico](../../src/white_list_archive/publishing/public_history.py)
   deve corrispondere al file selezionato. Se il ramo è avanzato si sospende
   il solo riscontro storico. Richiedere un’unica edizione approvata con la
   stessa autorità, registro, ruolo, chiave, data, pagina, impronta del
   documento e quantità, inclusa la [correzione strutturale](../../src/white_list_archive/publishing/structural_rows.py).
   Non equiparare l’impronta semantica ai byte. Le colonne
   `ciclo_verifiche_documento`, `ciclo_prima_verifica_documento` e
   `ciclo_ultima_verifica_documento` riguardano solo
   `approved_document_verification`. La [riproduzione da archivio](../../src/white_list_archive/publishing/frozen_release.py)
   ripristina in questo campo l’orario di acquisizione. Non usarlo per
   stimare quando è terminata l’estrazione.
2. Il [controllo delle edizioni](../../scripts/edition_pipeline.py) valida
   le prove tracciate in [edition-progress](edition-progress). Confrontare
   tutti i ruoli della stessa versione. Per la selezione servono anche
   la prova scelta dall’esportatore, la medesima impronta e il medesimo
   denominatore. Per una versione diversa mostrare un solo riscontro
   successivo non ambiguo. Confrontare date omogenee. Per Potenza la nuova
   data resta una sola osservazione. Il riscontro online degli aggregati
   di una versione diversa rimane separato dalla disponibilità nel registro.
3. Per datare le prove fornire i metadati dei job già verificati su GitHub.
   Richiedere identità di repository, run, tentativo, job, revisione e
   conclusione positiva. Per ogni job conservare localmente `run_id`,
   `run_attempt`, `id`, `head_sha`, `started_at`, `completed_at`,
   `conclusion` e gli orari, nome ed esito del passaggio pertinente in
   `steps`. Il modulo incrocia run e job con i collegamenti del tracker.
   Chi prepara i metadati verifica revisione e provenienza indipendentemente.
   Nessun log o testo di errore nell’ingresso. In assenza di metadati le prove
   tracciate rimangono riconoscibili e gli orari sconosciuti.
4. `ciclo_intervalli_prova_riscontro_aggregati` misura in ore la distanza
   fra fine del passaggio di prova e fine del controllo degli aggregati
   per serie. Separare le versioni selezionate dalle alternative. Un solo
   job può coprire più ruoli o autorità. Ogni popolazione riporta numero
   misurato, esclusi, denominatore, mediana e p95 per rango intero superiore.
   Non applicare a questi tempi l’obiettivo di 48 ore dalla validabilità.
5. `ciclo_fine_deploy` è l’ora di conclusione del job di distribuzione
   soltanto se esiste una ricevuta esplicita con verifica Pages dello stesso
   run, tentativo, commit e nove impronte. Il campo non identifica la prima
   pubblicazione di un’edizione. `ciclo_ultima_estrazione`,
   `ciclo_ultima_validazione`, `ciclo_validabile_dal` e
   `ciclo_prima_pubblicazione` restano vuoti fino a una prova specifica.

## Riproduzione

Preparare i quattro file dello [stesso ciclo](codex-transition.md) e una
directory di uscita nuova. Dalla radice del repository, con Python 3.13,
usare `--clocks` per separare i tempi disponibili. Aggiungere `--jobs`
solo con i metadati dei job verificati, un oggetto JSON per riga. Lasciare
fuori i log. Le prove storiche e fiscali già ammesse si possono fornire
con l’opzione `--proof` ripetuta per ciascuna prova.

```bash
PYTHONPATH=src python research/national_readback.py "$folder" "$out" --clocks
PYTHONPATH=src python research/national_readback.py "$folder" "$out2" --jobs "$jobs"
python -m pytest -q tests/test_series_freshness.py tests/test_national_readback.py tests/test_national_quality.py tests/test_edition_pipeline.py tests/test_operational_queues.py tests/test_public_history.py tests/test_verify_quality_snapshot.py
```

Per l’eventuale ricevuta di distribuzione fornire il percorso JSON con
`--deployment` insieme alla verifica Pages con `--delivery`.
Includere `repository`, `workflow_path`, `head_branch`, `head_sha`,
`run_id`, `run_attempt`, `id`, `name`, `conclusion`, `completed_at`,
`site` e `files`. Verificare su GitHub il job `deploy` di
[Public retro portal](../../.github/workflows/public-pages.yml) in `main`
e il dominio prima di predisporre la ricevuta.

Una discordanza di selezione, di edizione tracciata o di job fornito
interrompe l’arricchimento prima di modificare le righe. Tenere il
riscontro precedente. Riesaminare il vincolo che ha fallito. Per ritirare
la diagnostica togliere la chiamata tramite PR e conservare le prove.
