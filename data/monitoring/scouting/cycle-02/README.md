# Handoff Scouting Documentale — Ciclo 2 + Cumulativo (2027-01-01)

Pacchetto di evidenze verificabili preparato dall'agente di scouting documentale per **Codex** (`colazeta/italian-anti-mafia-whitelist`).

## File nella cartella
- `sources_cycle_02.csv`: fonti correnti verificate nel Ciclo 2 (Salerno 10 settori, Varese richiedenti, quarantene #267/#204, 10 coppie `REVIEWED_CAPTURE_PAIR_NOT_APPROVED`, top 10 registri obsoleti).
- `sources_cumulative.csv`: unione deduplicata e aggiornata dei Cicli 1 e 2 (incluso l'aggiornamento di Mantova a `A+B`).
- `historical_editions_cycle_02.csv`: edizioni storiche autentiche recuperate nel Ciclo 2 (17 file orfani Wayback-to-Live-Drupal su 6 autorità + edizioni storiche 2026 del portale ufficiale di Campobasso).
- `negative_results_cycle_02.csv`: risultati negativi verificati e prossime alternative.

## Risultati chiave per l'integrazione Codex
1. **Chiusura 19/19 `INVENTORY_ONLY` (100% con entrambe le popolazioni A+B):**
   - **Mantova**: `wl-mn_agg-30-dicembre-2026.xlsx` contiene la colonna `Istruttoria in corso` con righe `nuova iscrizione` (confermato combinato A+B).
   - **Varese**: individuato e scaricato `https://prefetturavareseit.serversicuro.it/whitelist/wl_consulta.php?action=list_richiedenti` (popolazione B).
   - **Salerno**: scaricati tutti i 10 endpoint sezionali `elencoditteiscritte.php?action=getfirms&settore=3..12` (3.664 righe `<tr>` complessive).
2. **Aggiornamenti rilevati sulle quarantene (#267/#204) e sulle 10 coppie `REVIEWED_CAPTURE_PAIR_NOT_APPROVED`:**
   - **Nuove edizioni (SHA-256 diverso dallo snapshot revisionato):** Catania (31/12/2026 XLSX iscritte+richiedenti), La Spezia (entrambe le tabelle HTML), Reggio Calabria (28/12/2026 PDF), Rovigo (`_2.doc`), Teramo (`_3.pdf`), Venezia (`requestlist_3.pdf`, mentre `whitelist_2.pdf` è invariato), Vicenza (`_5.xlsx` / `_7.xlsx`).
   - **Invariate (SHA-256 identico a `reviewed_capture_bindings.json`):** Latina, Oristano, Savona, Treviso.
   - **Milano (#267):** confermato portale esterno `http://whitelist.prefmi.it/elenco.html`.
   - **Taranto (#204/#217):** acquisite le edizioni correnti dalle due sottopagine ufficiali; verificato esito negativo su Wayback per la cattura del 07/09/2026 (disponibili solo 19/08/2026 e 22/11/2026).
3. **Registri storici obsoleti (top 10 più vecchi da `update-debt-2026-12-22.md`):** recuperate edizioni correnti più recenti per Fermo (09/10/2026), Matera (settembre 2026), Asti, Cosenza (17/11/2026), Ascoli Piceno, Campobasso (14/09/2026 + storico 2026), Bologna (24/12/2026 provinciale + post-sisma), Padova, Pistoia (31/12/2026).
