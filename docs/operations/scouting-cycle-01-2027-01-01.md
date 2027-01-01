# Scouting documentale · cicli 1–10 · 1 gennaio 2027

Integrazione delle consegne di scouting nei file di inventario ed evidenza. Non è un'approvazione di fonte, parser, edizione, privacy o pubblicazione. Il ledger [`source_population_evidence.csv`](../../data/monitoring/source_population_evidence.csv) resta invariato: 20 ambiti `INVENTORY_ONLY`, 10 coppie `REVIEWED_CAPTURE_PAIR_NOT_APPROVED`, Ferrara sisma `PARTIAL_DOCUMENT_EVIDENCE`. [`reviewed_capture_bindings.json`](../../data/source_registry/reviewed_capture_bindings.json) e i pin di [`prefecture_robots.json`](../../data/source_registry/prefecture_robots.json) restano invariati.

Gli originali restano fuori da Git. I CSV di consegna sono copiati senza riscrittura da `/cursor/stores/bot/whitelist-scouting/`. Lo script di crawl del ciclo 4 non è nel repository. I JSON di lavoro del ciclo 6 in `raw/` restano fuori da Git: duplicano i metadati dei CSV e contengono percorsi locali. Gli script e i JSON di lavoro del ciclo 7 restano fuori da Git. Gli script `cycle8_*.py` e `stats.json` del ciclo 8 restano fuori da Git. Gli script `cycle9_*.py` del ciclo 9 sono nel pacchetto di consegna. I JSON di lavoro del ciclo 9 restano fuori da Git. Gli script `cycle10_*.py` del ciclo 10 sono nel pacchetto di consegna. I JSON di lavoro del ciclo 10 restano fuori da Git.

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
| [`cycle-04/sources_cycle_04.csv`](../../data/monitoring/scouting/cycle-04/sources_cycle_04.csv) | 41 |
| [`cycle-04/sources_cumulative.csv`](../../data/monitoring/scouting/cycle-04/sources_cumulative.csv) | 231 |
| [`cycle-04/historical_editions_cycle_04.csv`](../../data/monitoring/scouting/cycle-04/historical_editions_cycle_04.csv) | 1 |
| [`cycle-04/negative_results_cycle_04.csv`](../../data/monitoring/scouting/cycle-04/negative_results_cycle_04.csv) | 8 |
| [`cycle-04/non_list_documents_cycle_04.csv`](../../data/monitoring/scouting/cycle-04/non_list_documents_cycle_04.csv) | 35 |
| [`cycle-05/sources_cycle_05.csv`](../../data/monitoring/scouting/cycle-05/sources_cycle_05.csv) | 12 |
| [`cycle-05/sources_cumulative.csv`](../../data/monitoring/scouting/cycle-05/sources_cumulative.csv) | 243 |
| [`cycle-05/negative_results_cycle_05.csv`](../../data/monitoring/scouting/cycle-05/negative_results_cycle_05.csv) | 5 |
| [`cycle-06/sources_cycle_06.csv`](../../data/monitoring/scouting/cycle-06/sources_cycle_06.csv) | 62 |
| [`cycle-06/sources_cumulative.csv`](../../data/monitoring/scouting/cycle-06/sources_cumulative.csv) | 305 |
| [`cycle-06/historical_editions_cycle_06.csv`](../../data/monitoring/scouting/cycle-06/historical_editions_cycle_06.csv) | 58 |
| [`cycle-06/negative_results_cycle_06.csv`](../../data/monitoring/scouting/cycle-06/negative_results_cycle_06.csv) | 5 |
| [`cycle-07/sources_cycle_07.csv`](../../data/monitoring/scouting/cycle-07/sources_cycle_07.csv) | 4 |
| [`cycle-07/sources_cumulative.csv`](../../data/monitoring/scouting/cycle-07/sources_cumulative.csv) | 305 |
| [`cycle-07/historical_editions_cycle_07.csv`](../../data/monitoring/scouting/cycle-07/historical_editions_cycle_07.csv) | 1 |
| [`cycle-07/negative_results_cycle_07.csv`](../../data/monitoring/scouting/cycle-07/negative_results_cycle_07.csv) | 4 |
| [`cycle-07/qa_population_corrections_cycle_07.csv`](../../data/monitoring/scouting/cycle-07/qa_population_corrections_cycle_07.csv) | 4 |
| [`cycle-08/sources_cycle_08.csv`](../../data/monitoring/scouting/cycle-08/sources_cycle_08.csv) | 4 |
| [`cycle-08/sources_cumulative.csv`](../../data/monitoring/scouting/cycle-08/sources_cumulative.csv) | 306 |
| [`cycle-08/historical_editions_cycle_08.csv`](../../data/monitoring/scouting/cycle-08/historical_editions_cycle_08.csv) | 341 |
| [`cycle-08/negative_results_cycle_08.csv`](../../data/monitoring/scouting/cycle-08/negative_results_cycle_08.csv) | 3 |
| [`cycle-09/sources_cycle_09.csv`](../../data/monitoring/scouting/cycle-09/sources_cycle_09.csv) | 0 |
| [`cycle-09/sources_cumulative.csv`](../../data/monitoring/scouting/cycle-09/sources_cumulative.csv) | 306 |
| [`cycle-09/historical_editions_cycle_09.csv`](../../data/monitoring/scouting/cycle-09/historical_editions_cycle_09.csv) | 77 |
| [`cycle-09/negative_results_cycle_09.csv`](../../data/monitoring/scouting/cycle-09/negative_results_cycle_09.csv) | 15 |
| [`cycle-10/sources_cycle_10.csv`](../../data/monitoring/scouting/cycle-10/sources_cycle_10.csv) | 0 |
| [`cycle-10/sources_cumulative.csv`](../../data/monitoring/scouting/cycle-10/sources_cumulative.csv) | 306 |
| [`cycle-10/historical_editions_cycle_10.csv`](../../data/monitoring/scouting/cycle-10/historical_editions_cycle_10.csv) | 126 |
| [`cycle-10/negative_results_cycle_10.csv`](../../data/monitoring/scouting/cycle-10/negative_results_cycle_10.csv) | 35 |

Il cumulativo dei cicli 1–5 copriva 243 documenti correnti su 73 delle 106 autorità. Il ciclo 6 porta il cumulativo a 305 documenti su 106 autorità, ciascuna con almeno una fonte corrente verificata. Il ciclo 7 non aggiunge documenti correnti nuovi: riclassifica quattro documenti già raccolti. Il ciclo 8 aggiorna quattro documenti correnti e porta il cumulativo a 306 righe. Il ciclo 9 non aggiunge documenti correnti: il cumulativo resta a 306 righe. Il ciclo 10 non aggiunge documenti correnti: il cumulativo resta a 306 righe. Non ci sono cartelle di ciclo successive al ciclo 10 nello store di consegna. Avere almeno una fonte non rende completa una autorità. Dopo le correzioni del ciclo 7, 102 autorità hanno evidenza di entrambe le popolazioni. Restano ricerche applicant irrisolte per Isernia, Nuoro, Rimini e Vercelli.

## Integrazione effettuata

- [`source_series_inventory.csv`](../../data/source_registry/source_series_inventory.csv): per le 34 serie dei 20 ambiti `INVENTORY_ONLY`, `resource_resolution_status` passa a `direct_series_page_resolved` oppure `linked_application_resolved`. `series_url` resta la pagina di atterraggio HTTPS usata dai robot. Le note registrano URL diretti, SHA-256 e dimensione. Nessuna serie nuova. Il ciclo 4 aggiunge alle note i file settoriali ordinari di Reggio Emilia e i file settoriali iscritte di Vibo Valentia, senza approvazione.
- [`verified_current_documents.csv`](../../data/source_registry/verified_current_documents.csv): 312 righe documento-serie, stato `verified_bytes_not_approved`. Ogni associazione usa autorità, regime e manifestazione della serie. Restano condivise solo le pubblicazioni già dichiarate nell'inventario: PDF richiedenti unificato di Ferrara, PDF Naz+Ricostruzione di Reggio Emilia e snapshot HTML unico di Biella sulle due serie listed/applicant. I file settoriali del ciclo 4 di Reggio Emilia sono annotati L.190/2012 e restano sulle serie provinciali. Il ciclo 7 corregge Udine a `applicant` e Belluno, Pesaro e Urbino e Sassari a `listed_and_applicant`. Il ciclo 8 sostituisce le edizioni correnti di Campobasso e Frosinone. Il ciclo 9 valorizza `declared_update_date` Brescia `2026-12-22` dal testo ufficiale del link e lascia vuote le date Torino. Isernia, Nuoro, Rimini e Vercelli restano senza serie di inventario e nella [coda aperta](../../data/source_registry/pending_source_reviews.csv).
- [`scouting_historical_editions.csv`](../../data/source_registry/scouting_historical_editions.csv): 683 righe storiche, date separate. Il ciclo 5 non ha scaricato nuove edizioni storiche. Il ciclo 6 aggiunge 58 edizioni. Il ciclo 7 aggiunge l'edizione Vercelli iscritte del 20/08/2018. Il ciclo 8 aggiunge 341 file storici e conserva tre documenti correnti sostituiti. Il ciclo 9 aggiunge 77 copie Wayback. Il ciclo 10 aggiunge 123 elenchi storici dopo le correzioni di popolazione Belluno e di cattura Padova; tre file di consegna non sono elenchi e restano fuori dal registro integrato.
- [`scouting_negative_results.csv`](../../data/source_registry/scouting_negative_results.csv): 15 esiti; un ciclo successivo sostituisce il precedente sulla stessa autorità e popolazione mancante. Lodi e Macerata escono dagli esiti correnti perché il ciclo 3 ha recuperato i documenti; Pordenone sezioni I–X esce perché il ciclo 5 ha recuperato i PDF. Il ciclo 7 sostituisce gli esiti applicant di Isernia, Nuoro, Rimini e Vercelli con ricerche irrisolte. I CSV di consegna conservano gli esiti originari.
- [`edition_deltas_vs_reviewed_bindings.csv`](../../data/monitoring/scouting/edition_deltas_vs_reviewed_bindings.csv): confronto con i binding revisionati senza modificarli.
- [`edition_deltas_vs_reviewed_bindings_cycle_05.csv`](../../data/monitoring/scouting/edition_deltas_vs_reviewed_bindings_cycle_05.csv): 2 confronti Brescia del ciclo 5, impronte identiche ai binding revisionati, binding invariati.
- [`edition_deltas_vs_approved_robots.csv`](../../data/monitoring/scouting/edition_deltas_vs_approved_robots.csv): 59 confronti del ciclo 3 con i pin approvati del robot, pin invariati.
- [`edition_deltas_vs_approved_robots_cycle_04.csv`](../../data/monitoring/scouting/edition_deltas_vs_approved_robots_cycle_04.csv): 9 confronti Ferrara del ciclo 4, pin invariati.
- [`edition_deltas_vs_approved_robots_cycle_05.csv`](../../data/monitoring/scouting/edition_deltas_vs_approved_robots_cycle_05.csv): 12 confronti del ciclo 5 (Pordenone I–X e coppia Brescia) con i pin approvati, pin invariati.
- [`edition_deltas_vs_reviewed_bindings_cycle_06.csv`](../../data/monitoring/scouting/edition_deltas_vs_reviewed_bindings_cycle_06.csv): 12 confronti del ciclo 6 con i binding revisionati, binding invariati.
- [`edition_deltas_vs_approved_robots_cycle_06.csv`](../../data/monitoring/scouting/edition_deltas_vs_approved_robots_cycle_06.csv): 63 confronti del ciclo 6 con i pin approvati delle 33 autorità, pin invariati.
- [`edition_deltas_vs_approved_robots_cycle_08.csv`](../../data/monitoring/scouting/edition_deltas_vs_approved_robots_cycle_08.csv): 4 confronti del ciclo 8. Campobasso è `new_edition_detected`. Frosinone coincide con i pin già approvati. I pin restano invariati.
- [`quality_anomalies_2027-01-01.csv`](../../data/monitoring/scouting/quality_anomalies_2027-01-01.csv): anomalie lasciate aperte.

Salerno: 10 endpoint sezionali `elencoditteiscritte.php?action=getfirms&settore=3..12` più indice e richiedenti. Varese: iscritte `wl_consulta.php` e richiedenti `wl_consulta.php?action=list_richiedenti`. Parma: due PDF distinti del 13 novembre 2026, distinti dalla tabella mista `parma-operational`. Mantova: il foglio cumulativo è classificato `listed_and_applicant`.

## Delta rispetto ai binding revisionati

Invariati: Latina, Oristano, Savona, Treviso, Venezia iscritte.

Nuova edizione o byte diversi, binding invariato: La Spezia, Reggio Calabria, Rovigo, Teramo, Venezia richiedenti, Vicenza, Padova.

## Delta del ciclo 3 rispetto ai pin robot

Lodi: stessi URL Google Sheets CSV, byte nuovi, 315 iscritte e 10 richiedenti. Milano: stesso `https://whitelist.prefmi.it/elenco/elenco.php`, 4.338 righe tabella, SHA-256 diverso dal pin. Macerata: coppia del 30/12/2026 al posto dei PDF del 21/08/2026; la coppia di agosto resta nello storico.

Le 24 autorità delle posizioni 12–36 di [`update-debt-2026-12-22.md`](update-debt-2026-12-22.md) hanno edizioni correnti osservate, in gran parte di dicembre 2026. I pin approvati non sono aggiornati. Pordenone: nel ciclo 3 era recuperata solo la sezione XI richiedenti; le sezioni I–X restavano non osservate in quel ciclo.

Taranto: catture Wayback del 22/12/2025, 398 `<tr>` iscritte e 180 `<tr>` richiedenti. L'originale del 07/09/2026 non è su Wayback.

## Ciclo 4

- 41 documenti correnti nuovi: Ferrara h-bis a) ricostruzione iscritte; 10 settoriali richiedenti e 10 settoriali iscritte di Reggio Emilia; 10 sezioni iscritte di Rimini (aprile 2026); 10 sezioni iscritte di Vibo Valentia.
- Ferrara richiedenti: `document_date` `2025-04-15` rimossa nel cumulativo perché è la data della prima istanza in tabella. `declared_update_date` nel CSV di consegna resta `2025-04-15`.
- Isernia: elenco richiedenti storico luglio 2024 ancora live sul server ufficiale; la pagina corrente risponde HTTP 403. Non è un'edizione corrente.
- Ferrara sisma richiedenti: nessuna pubblicazione separata individuata. Resta proposta, non non-pubblicazione.
- 35 allegati non-elenco esclusi dalle fonti correnti.

## Ciclo 5

- 12 documenti correnti nuovi: 10 PDF settoriali iscritte di Pordenone (sezioni I–X, date di sezione 24/09–21/12/2026 stampate in intestazione) e la coppia XLSX Brescia del 22/12/2026.
- Pordenone: i 10 PDF sono associati a `pordenone-provincial-listed`. I pin robot restano le edizioni di agosto/settembre 2026. Il ciclo 3 registrava `current_document_not_observed`; il ciclo 5 registra `new_edition_detected`.
- Brescia: SHA-256 `77e3f9df…` iscritte e `5fd71c72…` richiedenti. Le impronte coincidono con `reviewed_capture_bindings.json`. I pin robot restano gli XLSX del 10/09/2026. `document_date` resta vuota: la data nel nome file non è attribuita. Nessuna modifica a `scripts/fiscal_brescia_partition.py`, `tests/test_brescia_complement.py`, binding, pin, pubblicazione o revisione riservata a Codex.
- Ancona: il PDF unico `elenco_imprese_wl-28-12-2026.pdf` copre iscritte e richiedenti. Il cumulativo del ciclo 5 e `verified_current_documents.csv` usano `listed_and_applicant`. Il CSV di consegna del ciclo 3 conserva la classificazione originaria `applicant`.
- Ferrara ER-SISMA richiedenti: il ciclo 5 rafforza l'evidenza legacy/portale/PDF. Resta proposta al titolare, non non-pubblicazione.
- Isernia: la pagina richiedenti corrente risponde ancora HTTP 403.
- Nessuna nuova edizione storica scaricata. Otto allegati legacy Ferrara del 13/09/2024 restano non scaricati.

## Ciclo 6

- 62 documenti correnti nuovi sulle 33 autorità assenti dal cumulativo del ciclo 5.
- Cumulativo: 305 documenti, 106/106 autorità con almeno una fonte corrente verificata. Questo non completa le popolazioni mancanti.
- 58 edizioni storiche: 56 coincidono con lo SHA-256 approvato del robot e restano online; più ZIP Piacenza 2026-10 e PDF Napoli white list speciale 2024.
- Biella: uno snapshot HTML della landing è associato a `biella-listed` e `biella-applicants`.
- Modena: i quattro documenti restano sulle serie provinciali o post-sisma secondo il regime.
- Potenza: JSON `vis_imprese.php`, 1068 record, `stato_richiesta` 2=682 e 1=386. La mappatura di questi valori resta aperta.
- Piacenza: il CSV di consegna registra `declared_update_date` `2023-12-26`. Nel registro verificato la data resta vuota: le note riportano solo mtime del membro ZIP `2026-12-23`, non una dichiarazione ufficiale.
- Modena storico: i due PDF post-sisma `658e24f8…` e `e21f47c9…` sono assegnati a `WL-REGIME-ER-SISMA-2012` nel registro storico integrato. Il CSV di consegna conserva il regime originario.
- I JSON `raw/cycle6_validated.json` e `raw/cycle6_results.json` non sono nel repository.

## Ciclo 7

- Nessun nuovo documento corrente. Quattro riclassificazioni di popolazione su byte già verificati:
  - Udine: il PDF `elenco-dei-fornitori-che-hanno-chiesto-di-essere-iscritti_0.pdf` del 23/12/2026 passa da `listed` a `applicant`. Resta associato a `udine-applicants`. Il PDF iscritte distinto resta su `udine-listed`.
  - Belluno, Pesaro e Urbino e Sassari: i documenti già associati alle serie combinate passano da `listed` a `listed_and_applicant`.
- Il cumulativo del ciclo 7 e `verified_current_documents.csv` applicano queste correzioni. I CSV di consegna del ciclo 3 conservano la classificazione originaria `listed`.
- 1 edizione storica: Vercelli iscritte, situazione al 20/08/2018, cattura Wayback del 26/08/2018 dal dominio legacy `www.prefettura.it`, SHA-256 `7d1121c1…`.
- Isernia, Nuoro, Rimini e Vercelli restano ricerche applicant irrisolte. Non sono classificate come non pubblicate. Quella classificazione resta una decisione del titolare.
- Isernia: la pagina richiedenti corrente risponde ancora HTTP 403. L'edizione 2024 resta storica.
- Gli script `cycle7_*.py` e i JSON di lavoro del ciclo 7 non sono nel repository.

## Ciclo 8

- 4 documenti correnti più recenti: Campobasso 17/12/2026 iscritte e richiedenti; Frosinone 02/09/2026 iscritte e richiedenti. La pagina di Frosinone non è in ordine cronologico.
- I tre documenti correnti sostituiti restano come evidenza storica: Campobasso 14/09/2026 e Frosinone 22/07/2026 ×2.
- 341 file storici, 338 SHA-256 unici: Campobasso 84 file / 43 date, Frosinone 37 file / 17 date, Cosenza 220 file / 20 edizioni. I file si contano separatamente dalle edizioni. Ogni provenienza di hash duplicato è conservata.
- Il cumulativo del ciclo 8 conserva `declared_update_date` `2023-12-26` per Piacenza. Nel registro verificato la data resta vuota. Le correzioni di regime Modena e di popolazione del ciclo 7 restano nei registri integrati.
- Isernia, Nuoro, Rimini e Vercelli restano ricerche applicant irrisolte.
- Gli script `cycle8_*.py` e `stats.json` non sono nel repository.

## Ciclo 9

- Nessuna nuova edizione corrente. `sources_cycle_09.csv` contiene solo l'intestazione. Il cumulativo è identico al ciclo 8.
- 77 file storici Wayback di URL ufficiali per 21 autorità: 43 iscritte e 34 richiedenti. Catture da novembre 2024 a novembre 2026.
- `document_date` è valorizzata solo per 15 file letti nel testo interno. Le date di cattura restano separate. Le date nel nome file restano indizi non attribuiti.
- Due righe del CSV di consegna attribuivano l'hash alla cattura CDX richiesta, mentre `final_url` registra uno snapshot Wayback successivo con gli stessi byte. Nel registro storico integrato la cattura segue lo snapshot risolto: Alessandria `20250803023537` e Agrigento `20250803130214`. Il CSV di consegna resta invariato.
- Brescia: il testo ufficiale del link dichiara `aggiornato al 22 dicembre 2026`. Nel registro verificato `declared_update_date` diventa `2026-12-22`. `document_date` resta vuota.
- Torino: il testo del link non contiene una data e nessuna data interna è stata rilevata. Le date restano pending. Non si attribuisce `2026-12-23` dal nome file.
- Isernia, Nuoro, Rimini e Vercelli restano ricerche applicant irrisolte.
- I JSON di lavoro `cdx_cycle6.json`, `freshness_check.json`, `wb_downloads.json` e `hist_stats.json` non sono nel repository.

## Ciclo 10

- Nessuna nuova edizione corrente. `sources_cycle_10.csv` contiene solo l'intestazione. Il cumulativo è identico al ciclo 9.
- 126 file storici Wayback di URL ufficiali per 40 autorità. Il CSV di consegna classifica 73 iscritte, 51 richiedenti e 2 miste. Catture da novembre 2024 a giugno 2026.
- `document_date` è valorizzata solo per 25 file letti nel testo interno. Le date di cattura restano separate. Le date nel nome file restano indizi non attribuiti.
- Tre PDF Belluno (`dbd97a31…`, `15a16d89…`, `b759aa56…`) sono classificati `applicant` nel CSV di consegna. La prima pagina dice `Elenco delle imprese iscritte e di quelle richiedenti l iscrizione nelle White List provinciali di Belluno`. Nel registro storico integrato passano a `listed_and_applicant`, come nel ciclo 7. Dopo questa correzione il CSV di consegna conterrebbe 73 iscritte, 48 richiedenti e 5 miste.
- Padova `9dd554f1…` registra la cattura `20250418123809`, mentre `final_url` identifica lo snapshot `20260117193648` con gli stessi byte. Nel registro storico integrato la cattura segue lo snapshot risolto. Il CSV di consegna resta invariato.
- Due DOCX Treviso sono modelli di domanda o di rinnovo. Un DOCX Foggia `all-8-white-list_0.docx` è una dichiarazione di procedura negoziata. Restano nel CSV di consegna e non entrano nel registro storico degli elenchi.
- Il registro storico integrato passa a 683 righe e 78 autorità. Due file Modena restano su `WL-REGIME-ER-SISMA-2012`.
- Isernia, Nuoro, Rimini e Vercelli restano ricerche applicant irrisolte. L'assenza di un elenco richiedenti archiviato non è non pubblicazione.
- I JSON di lavoro `cdx.json`, `cdx_files0.json`, `files0_results.json`, `wb_downloads.json`, `neg_wb.json` e `hist_stats.json` non sono nel repository.

## Anomalie

- Novara: XLSX e PDF richiedenti annotano righe `ISCRITTA`.
- Ferrara: PDF `agg11112024` sotto `/2026-12/`.
- Siena: richiedenti in `.doc` binario.
- Ferrara sisma h-bis e: `document_date` `2027-07-13` successiva all'acquisizione.
- Varese richiedenti: vista con 0 imprese.
- Milano: portale HTTP `elenco.html` con 0 righe; `series_url` resta la landing HTTPS. Il ciclo 3 ha poi acquisito `elenco.php`.
- Pescara: iscritte e richiedenti in `.doc` binario.
- Udine: il file richiedenti è classificato `listed` nel CSV di scouting del ciclo 3; l'inventario lo assegna a `udine-applicants`. Il ciclo 7 corregge il cumulativo e i documenti verificati a `applicant`.
- Ancona: file combinato classificato `applicant` nel CSV di scouting del ciclo 3. Il ciclo 5 corregge il cumulativo e i documenti verificati a `listed_and_applicant`.
- Belluno, Pesaro e Urbino e Sassari: file combinati classificati `listed` nel CSV di scouting del ciclo 3. Il ciclo 7 corregge il cumulativo e i documenti verificati a `listed_and_applicant`.
- Pisa: il file richiedenti osservato è `richiedenti-iscrizione.pdf`; il pin robot usa `richiedente-iscrizione.pdf`.
- Ferrara richiedenti: `2025-04-15` era la prima data di istanza, non la data del documento.
- Isernia: pagina richiedenti corrente HTTP 403; PDF 2024 storico ancora live.
- Potenza: valori `stato_richiesta` 1 e 2 osservati, significato di popolazione non confermato.
- Piacenza: `declared_update_date` `2023-12-26` nel CSV di consegna non è una data dichiarata ufficiale.
- Campobasso: il link dichiara 23 giugno 2023, il percorso indica 23 giugno 2025. La data resta irrisolta.
- Frosinone: due file di maggio 2025 condividono lo stesso SHA-256 e restano due provenienze.
- Cosenza: alcune sezioni hanno SHA-256 identico tra edizioni o URL fratelli. Le provenienze restano distinte.
- Torino: la data `23/12/2026` compare solo nel nome file. La data dichiarata resta pending.
- Verbano-Cusio-Ossola: i richiedenti restano all'edizione del 12/08/2025.
- Belluno storico: tre PDF combinati del ciclo 10 sono classificati `applicant` nel CSV di consegna. Il registro integrato usa `listed_and_applicant`.
- Padova: la cattura richiesta `20250418123809` non è lo snapshot risolto `20260117193648`.
- Treviso e Foggia: tre file di consegna del ciclo 10 non sono elenchi White List.

Nuoro, Rimini, Vercelli e Ferrara sisma richiedenti restano senza elenco richiedenti corrente individuato. L'assenza non è non pubblicazione. Isernia ha un elenco storico 2024; l'edizione corrente non è verificabile. Il ciclo 7 registra queste quattro lacune applicant come ricerche irrisolte.

## Proposte riservate al titolare

1. Approvare o rifiutare fonti, parser e binding per le serie ora risolte a documento.
2. Aggiornare `reviewed_capture_bindings.json` solo dopo riesame delle nuove impronte.
3. Aggiornare i pin di `prefecture_robots.json` solo dopo riesame delle nuove impronte, inclusi Lodi, Milano, Macerata, Ferrara, Pordenone, Brescia e le 33 autorità del ciclo 6.
4. Estendere host e sorgenti robot per `utgsa.it`, `serversicuro.it`, export Google di Sondrio e portale Milano.
5. Sostituire `parma-operational` con le due serie distinte dopo revisione di popolazione.
6. Decidere se l'elenco richiedenti Isernia del luglio 2024 può valere come ultima serie applicant storica, visto il 403 sulla pagina corrente.
7. Decidere se il gap richiedenti Ferrara ER-SISMA va documentato come non pubblicato separatamente.
8. Qualsiasi pubblicazione, minimizzazione o cambio di selettore.
9. Qualsiasi esito della revisione riservata Brescia di Codex, distinta da questa registrazione di evidenza.
10. Confermare o rifiutare la mappatura dei valori `stato_richiesta` di Potenza.
11. Decidere se le ricerche applicant irrisolte di Isernia, Nuoro, Rimini e Vercelli possono essere classificate, inclusa qualsiasi proposta di non pubblicazione.
12. Riesaminare le nuove impronte correnti di Campobasso del 17/12/2026 prima di qualsiasi aggiornamento dei pin robot.
13. Decidere se attribuire una data dichiarata ai documenti correnti Torino, visto che il link ufficiale non la riporta.

Ripristino: revert della PR. Nessun originale è nel repository.
