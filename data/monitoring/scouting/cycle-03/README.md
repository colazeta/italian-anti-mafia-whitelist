# Handoff Scouting Documentale — Ciclo 3 + Cumulativo (2027-01-01)

Pacchetto di evidenze verificabili preparato dall'agente di scouting documentale per **Codex** (`colazeta/italian-anti-mafia-whitelist`).

## File nella cartella
- `sources_cycle_03.csv`: fonti correnti verificate nel Ciclo 3 (Lodi, Milano, Macerata, Pesaro e Urbino, Sassari + 22 registri obsoleti posizioni 12–36).
- `sources_cumulative.csv`: unione deduplicata dei Cicli 1, 2 e 3.
- `historical_editions_cycle_03.csv`: edizioni storiche autentiche recuperate nel Ciclo 3 (Taranto Wayback 22/12/2025, Macerata 21/08/2026, Frosinone apr–mag 2026).
- `negative_results_cycle_03.csv`: risultati negativi verificati (Wayback prefix 500/503 su `www1.prefettura.it`, assenza cattura 07/09/2026 di Taranto).

## Risultati chiave per Codex
1. **Quarantene #267 (Lodi, Milano) e Macerata risolte con evidenze dirette:**
   - **Lodi**: scaricati i due CSV ufficiali da Google Sheets (`pub?gid=0` e `gid=245180329`) con verifica SHA-256 rispetto a `prefecture_robots.json`.
   - **Milano**: decodificato `whitelist.prefmi.it` (`elenco.html` -> `home_elenco.htm` -> `elenco/elenco.php`) e acquisito l'elenco live.
   - **Macerata**: recuperata la coppia corrente del **30/12/2026** (`iscrizioni-30.12.2026.pdf` + `presentazioni-30.12.2026.pdf`), oltre alla coppia storica del 21/08/2026.
2. **Taranto (#204/#217):** acquisite 2 catture storiche Wayback del **22/12/2025** (`398 <tr>` iscritte, `180 <tr>` richiedenti); confermata assenza di catture Wayback del 07/09/2026.
3. **Blocco 12–36 registri storici obsoleti (`update-debt-2026-12-22.md`):** recuperate edizioni correnti fresche (fino al 31/12/2026) per quasi tutte le 24 autorità esaminate.

## Nota aggiuntiva per il Ciclo 4 (01/01/2027 03:04 CET)
Probe live su `www1.prefettura.it`: due pagine storiche ufficiali ancora attive (HTTP 200) da esaminare per le popolazioni `applicant` residue:
- Isernia: https://www1.prefettura.it/isernia/contenuti/White_list_contro_le_infiltrazioni_mafiose_d.p.c.m._18_aprile_2013-71317.htm
- Ferrara: https://www1.prefettura.it/ferrara/contenuti/White_list_contro_le_infiltrazioni_mafiose-66338.htm
Vercelli risponde 200 senza link White List in home; Nuoro e Rimini in timeout a 10s.
