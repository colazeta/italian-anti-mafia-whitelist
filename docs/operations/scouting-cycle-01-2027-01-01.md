# Scouting documentale · cicli 1 e 2 · 1 gennaio 2027

Integrazione delle consegne di scouting nei file di inventario ed evidenza. Non è un'approvazione di fonte, parser, edizione, privacy o pubblicazione. Il ledger [`source_population_evidence.csv`](../../data/monitoring/source_population_evidence.csv) resta invariato: 20 ambiti `INVENTORY_ONLY`, 10 coppie `REVIEWED_CAPTURE_PAIR_NOT_APPROVED`, Ferrara sisma `PARTIAL_DOCUMENT_EVIDENCE`.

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

## Integrazione effettuata

- [`source_series_inventory.csv`](../../data/source_registry/source_series_inventory.csv): per le 34 serie dei 20 ambiti `INVENTORY_ONLY`, `resource_resolution_status` passa a `direct_series_page_resolved` oppure `linked_application_resolved`. `series_url` resta la pagina di atterraggio HTTPS usata dai robot. Le note registrano URL diretti, SHA-256 e dimensione. Nessuna serie nuova.
- [`verified_current_documents.csv`](../../data/source_registry/verified_current_documents.csv): 170 righe documento-serie, stato `verified_bytes_not_approved`. Isernia, Nuoro, Rimini e Vercelli restano senza serie di inventario e nella [coda aperta](../../data/source_registry/pending_source_reviews.csv).
- [`scouting_historical_editions.csv`](../../data/source_registry/scouting_historical_editions.csv): 71 edizioni storiche, date separate.
- [`scouting_negative_results.csv`](../../data/source_registry/scouting_negative_results.csv): 12 esiti; il ciclo 2 sostituisce il ciclo 1 sulla stessa autorità e popolazione mancante.
- [`edition_deltas_vs_reviewed_bindings.csv`](../../data/monitoring/scouting/edition_deltas_vs_reviewed_bindings.csv): confronto con [`reviewed_capture_bindings.json`](../../data/source_registry/reviewed_capture_bindings.json) senza modificarlo.
- [`quality_anomalies_2027-01-01.csv`](../../data/monitoring/scouting/quality_anomalies_2027-01-01.csv): anomalie lasciate aperte.

Salerno: 10 endpoint sezionali `elencoditteiscritte.php?action=getfirms&settore=3..12` più indice e richiedenti. Varese: iscritte `wl_consulta.php` e richiedenti `wl_consulta.php?action=list_richiedenti`. Parma: due PDF distinti del 13 novembre 2026, distinti dalla tabella mista `parma-operational`. Mantova: il foglio cumulativo è classificato `listed_and_applicant`.

## Delta rispetto ai binding revisionati

Invariati: Latina, Oristano, Savona, Treviso, Venezia iscritte.

Nuova edizione o byte diversi, binding invariato: La Spezia, Reggio Calabria, Rovigo, Teramo, Venezia richiedenti, Vicenza, Padova.

## Anomalie

- Novara: XLSX e PDF richiedenti annotano righe `ISCRITTA`.
- Ferrara: PDF `agg11112024` sotto `/2026-12/`.
- Siena: richiedenti in `.doc` binario.
- Ferrara sisma h-bis e: `document_date` `2027-07-13` successiva all'acquisizione.
- Varese richiedenti: vista con 0 imprese.
- Milano: portale HTTP con 0 righe; `series_url` resta la landing HTTPS.

Isernia, Nuoro, Rimini, Vercelli e Ferrara sisma richiedenti restano `documento_non_individuato`. L'assenza non è non pubblicazione.

## Proposte riservate al titolare

1. Approvare o rifiutare fonti, parser e binding per le serie ora risolte a documento.
2. Aggiornare `reviewed_capture_bindings.json` solo dopo riesame delle nuove impronte.
3. Estendere host e sorgenti robot per `utgsa.it`, `serversicuro.it`, export Google di Sondrio e portale Milano.
4. Sostituire `parma-operational` con le due serie distinte dopo revisione di popolazione.
5. Qualsiasi pubblicazione, minimizzazione o cambio di selettore.

Ripristino: revert della PR. Nessun originale è nel repository.
