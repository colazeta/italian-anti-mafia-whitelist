# Scouting documentale · cicli 1–3 · 1 gennaio 2027

Integrazione delle consegne di scouting nei file di inventario ed evidenza. Non è un'approvazione di fonte, parser, edizione, privacy o pubblicazione. Il ledger [`source_population_evidence.csv`](../../data/monitoring/source_population_evidence.csv) resta invariato: 20 ambiti `INVENTORY_ONLY`, 10 coppie `REVIEWED_CAPTURE_PAIR_NOT_APPROVED`, Ferrara sisma `PARTIAL_DOCUMENT_EVIDENCE`. [`reviewed_capture_bindings.json`](../../data/source_registry/reviewed_capture_bindings.json) e i pin di [`prefecture_robots.json`](../../data/source_registry/prefecture_robots.json) restano invariati.

Gli originali restano fuori da Git. I CSV di consegna sono copiati senza riscrittura da `/cursor/stores/bot/whitelist-scouting/`.

## Pacchetti di consegna

| File | Righe |
|---|---:|
| [`cycle-01/sources_cycle_01.csv`](../../data/monitoring/scouting/cycle-01/sources_cycle_01.csv) | 64 |
| [`cycle-01/historical_editions_cycle_01.csv`](../../data/monitoring/scouting/cycle-01/historical_editions_cycle_01.csv) | 43 |
| [`cycle-01/negative_results_cycle_01.csv`](../../data/monitoring/scouting/cycle-01/negative_results_cycle_01.csv) | 9 |
| [`cycle-02/sources_cycle_02.csv`](../../data/monitoring/scouting/cycle-02/sources_cycle_02.csv) | 77 |
| [`cycle-02/sources_cumulative.csv`](../../data/monitoring/scouting/cycle-02/sources_cumulative.csv) | 141 |
| [`cycle-02/historical_editions_cycle_02.csv`](../../data/monitoring/scouting/cycle-02/historical_editions_cycle_02.csv) | 28 |
| [`cycle-02/negative_results_cycle_02.csv`](../../data/monitoring/scouting/cycle-02/negative_results_cycle_02.csv) | 8 |
| [`cycle-03/sources_cycle_03.csv`](../../data/monitoring/scouting/cycle-03/sources_cycle_03.csv) | 49 |
| [`cycle-03/sources_cumulative.csv`](../../data/monitoring/scouting/cycle-03/sources_cumulative.csv) | 190 |
| [`cycle-03/historical_editions_cycle_03.csv`](../../data/monitoring/scouting/cycle-03/historical_editions_cycle_03.csv) | 8 |
| [`cycle-03/negative_results_cycle_03.csv`](../../data/monitoring/scouting/cycle-03/negative_results_cycle_03.csv) | 3 |

Il cumulativo dei cicli 1–3 copre 190 documenti correnti su 72 delle 106 autorità.

## Integrazione effettuata

- [`source_series_inventory.csv`](../../data/source_registry/source_series_inventory.csv): per le 34 serie dei 20 ambiti `INVENTORY_ONLY`, `resource_resolution_status` passa a `direct_series_page_resolved` oppure `linked_application_resolved`. `series_url` resta la pagina di atterraggio HTTPS usata dai robot. Le note registrano URL diretti, SHA-256 e dimensione. Nessuna serie nuova. Le autorità già revisionate dal robot non cambiano stato di inventario.
- [`verified_current_documents.csv`](../../data/source_registry/verified_current_documents.csv): 196 righe documento-serie, stato `verified_bytes_not_approved`. Ogni associazione usa autorità, regime e manifestazione della serie. Restano condivise solo le pubblicazioni già dichiarate nell'inventario: PDF richiedenti unificato di Ferrara e PDF Naz+Ricostruzione di Reggio Emilia. Isernia, Nuoro, Rimini e Vercelli restano senza serie di inventario e nella [coda aperta](../../data/source_registry/pending_source_reviews.csv).
- [`scouting_historical_editions.csv`](../../data/source_registry/scouting_historical_editions.csv): 79 edizioni storiche, date separate.
- [`scouting_negative_results.csv`](../../data/source_registry/scouting_negative_results.csv): 12 esiti; un ciclo successivo sostituisce il precedente sulla stessa autorità e popolazione mancante. Lodi e Macerata escono dagli esiti correnti perché il ciclo 3 ha recuperato i documenti; i CSV di consegna conservano gli esiti originari.
- [`edition_deltas_vs_reviewed_bindings.csv`](../../data/monitoring/scouting/edition_deltas_vs_reviewed_bindings.csv): confronto con i binding revisionati senza modificarli.
- [`edition_deltas_vs_approved_robots.csv`](../../data/monitoring/scouting/edition_deltas_vs_approved_robots.csv): 59 confronti del ciclo 3 con i pin approvati del robot, pin invariati.
- [`quality_anomalies_2027-01-01.csv`](../../data/monitoring/scouting/quality_anomalies_2027-01-01.csv): anomalie lasciate aperte.

Salerno: 10 endpoint sezionali `elencoditteiscritte.php?action=getfirms&settore=3..12` più indice e richiedenti. Varese: iscritte `wl_consulta.php` e richiedenti `wl_consulta.php?action=list_richiedenti`. Parma: due PDF distinti del 13 novembre 2026, distinti dalla tabella mista `parma-operational`. Mantova: il foglio cumulativo è classificato `listed_and_applicant`.

## Delta rispetto ai binding revisionati

Invariati: Latina, Oristano, Savona, Treviso, Venezia iscritte.

Nuova edizione o byte diversi, binding invariato: La Spezia, Reggio Calabria, Rovigo, Teramo, Venezia richiedenti, Vicenza, Padova.

## Delta del ciclo 3 rispetto ai pin robot

Lodi: stessi URL Google Sheets CSV, byte nuovi, 315 iscritte e 10 richiedenti. Milano: stesso `https://whitelist.prefmi.it/elenco/elenco.php`, 4.338 righe tabella, SHA-256 diverso dal pin. Macerata: coppia del 30/12/2026 al posto dei PDF del 21/08/2026; la coppia di agosto resta nello storico.

Le 24 autorità delle posizioni 12–36 di [`update-debt-2026-12-22.md`](update-debt-2026-12-22.md) hanno edizioni correnti osservate, in gran parte di dicembre 2026. I pin approvati non sono aggiornati. Pordenone: recuperata solo la sezione XI richiedenti; le sezioni I–X restano non osservate in questo ciclo.

Taranto: catture Wayback del 22/12/2025, 398 `<tr>` iscritte e 180 `<tr>` richiedenti. L'originale del 07/09/2026 non è su Wayback.

## Anomalie

- Novara: XLSX e PDF richiedenti annotano righe `ISCRITTA`.
- Ferrara: PDF `agg11112024` sotto `/2026-12/`.
- Siena: richiedenti in `.doc` binario.
- Ferrara sisma h-bis e: `document_date` `2027-07-13` successiva all'acquisizione.
- Varese richiedenti: vista con 0 imprese.
- Milano: portale HTTP `elenco.html` con 0 righe; `series_url` resta la landing HTTPS. Il ciclo 3 ha poi acquisito `elenco.php`.
- Pescara: iscritte e richiedenti in `.doc` binario.
- Udine: il file richiedenti è classificato `listed` nel CSV di scouting; l'inventario lo assegna a `udine-applicants`.
- Ancona: file combinato classificato `applicant` nel CSV di scouting.
- Pisa: il file richiedenti osservato è `richiedenti-iscrizione.pdf`; il pin robot usa `richiedente-iscrizione.pdf`.

Isernia, Nuoro, Rimini, Vercelli e Ferrara sisma richiedenti restano `documento_non_individuato`. L'assenza non è non pubblicazione. Il README del ciclo 3 segnala due pagine storiche `www1.prefettura.it` per Isernia e Ferrara da riesaminare nel ciclo 4; non sono acquisite in questo pacchetto.

## Proposte riservate al titolare

1. Approvare o rifiutare fonti, parser e binding per le serie ora risolte a documento.
2. Aggiornare `reviewed_capture_bindings.json` solo dopo riesame delle nuove impronte.
3. Aggiornare i pin di `prefecture_robots.json` solo dopo riesame delle nuove impronte, inclusi Lodi, Milano e Macerata.
4. Estendere host e sorgenti robot per `utgsa.it`, `serversicuro.it`, export Google di Sondrio e portale Milano.
5. Sostituire `parma-operational` con le due serie distinte dopo revisione di popolazione.
6. Qualsiasi pubblicazione, minimizzazione o cambio di selettore.

Ripristino: revert della PR. Nessun originale è nel repository.
