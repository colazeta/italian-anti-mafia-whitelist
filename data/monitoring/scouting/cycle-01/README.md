# Handoff Scouting Documentale — Ciclo 1 (2027-01-01)

Pacchetto di evidenze verificabili preparato dall'agente di scouting documentale per l'integrazione da parte di **Codex** nel repository `colazeta/italian-anti-mafia-whitelist`.

## Contenuto della cartella
- `sources_cycle_01.csv`: fonti correnti ufficiali verificate con download diretto HTTP 200, `sha256`, dimensione in byte, formato reale, pagine/fogli e date separate.
- `historical_editions_cycle_01.csv`: edizioni storiche autentiche recuperate da portali ufficiali (`vercelli`, `verbano-cusio-ossola`), da Wayback Machine (`salerno` 2021-2023) e tramite recupero di file storici orfani ufficiali scoperti via Wayback (`parma`, `novara`, `rieti`).
- `negative_results_cycle_01.csv`: risultati negativi, lacune residue e strategie già tentate.
- Originali scaricati sul box in `/workspace/whitelist-scouting/originals/<authority_key>/`.

## Come integrare i risultati (indicazioni per Codex)
1. `data/source_registry/source_series_inventory.csv`: aggiornare `resource_resolution_status` da `landing_page_resolved` a `direct_series_page_resolved` e registrare i `parent_page_url` / `direct_url` verificati per le **19 autorità `INVENTORY_ONLY`** (20 ambiti, incluso Reggio Emilia L.190 + Sisma 2012).
2. `data/source_registry/unreviewed_official_pages.csv`: promuovere le pagine indicizzate i cui byte sono stati acquisiti e verificati con `sha256` (`livorno`, `pavia`, `ragusa`, `reggio-emilia`, `siena`, `trieste`, `verona`, `isernia`, `nuoro`).
3. `data/source_registry/prefecture_robots.json` e `reviewed_capture_bindings.json`:
   - **Parma** (`configuration_issue_count=1`): sostituire la configurazione della tabella mista con i due PDF ufficiali separati (`elenco-white-list-iscritte-13-novembre-2026.pdf` e `elenco-imprese-richiedenti-white-list-13-novembre-2026-3.pdf`).
   - **Sondrio**: configurare l'export diretto XLSX dai due Google Sheets ufficiali linkati sulla pagina della Prefettura.
   - **Salerno** (`utgsa.it`) e **Varese** (`prefetturavareseit.serversicuro.it`): registrare le piattaforme istituzionali esterne ufficiali.
   - **Trieste** e **Ragusa**: registrare i 10 allegati sezionali (`SEZIONE I`–`SEZIONE X`) oltre all'elenco richiedenti.
4. **Edizioni storiche** (`data/source_registry/` / `data/history/`): importare `historical_editions_cycle_01.csv` preservando separatamente data documento, data aggiornamento dichiarata, data cattura archivistica e data acquisizione UTC.

## Anomalie di qualità segnalate (Skill 07)
- **Novara**: `richiesta_di_iscrizione_white_list.xlsx` contiene anche righe marcate `ISCRITTA` — filtrare sullo stato dichiarato, non solo sul nome file.
- **Ferrara**: `white-list-provinciali-elenco-imprese-iscritte-agg11112024.pdf` è ospitato in `/2026-12/` ma reca `agg11112024` nel nome file.
- **Siena**: elenco richiedenti in formato `.doc` binario (`white-list-iscrizione-22.doc`).

## Strategie generalizzabili validate (Skill 08)
1. **Crawler Drupal unificato + pattern `sezione-`**: sblocca le Prefetture che pubblicano le 10 sezioni come sottopagine dedicate (Trieste, Ragusa).
2. **Estrazione link esterni in `<main>`**: sblocca autorità prive di allegati su Drupal (Salerno `utgsa.it`, Sondrio Google Sheets export XLSX, Varese `serversicuro.it`).
3. **Wayback-to-Live-Drupal orphan recovery**: interrogare Wayback CDX su URL esatti delle landing page scopre vecchi URL `/sites/default/files/...` spesso ancora serviti live (HTTP 200) da Drupal.
