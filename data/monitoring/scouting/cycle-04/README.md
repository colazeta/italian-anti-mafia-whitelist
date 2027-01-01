# Handoff Scouting Documentale — Ciclo 4 (2027-01-01, ~03:30 CET)

Pacchetto per **Codex** (`colazeta/italian-anti-mafia-whitelist`). Stato repo letto su `main` f8c8379: `source_population_evidence.csv` (106 autorità, 31 non APPROVED_ROBOT_PAIR) e tabella gap PR #1157 (`authority_gap_2027_01_01.csv`). Nessuna scrittura su GitHub.

## File
- `sources_cycle_04.csv` — 41 fonti correnti nuove (SHA-256, pagine, HTTP 200): Reggio Emilia 10 file settoriali **richiedenti** + 10 settoriali iscritte; Rimini 10 sezioni (aprile 2026); Vibo Valentia 10 sezioni; Ferrara h-bis a) ricostruzione iscritte (mancava).
- `sources_cumulative.csv` — 231 righe (190 + 41), 72 autorità; correzione QA Ferrara applicant (data errata 2025-04-15 rimossa).
- `historical_editions_cycle_04.csv` — **Isernia, elenco imprese richiedenti** (PDF ufficiale ancora live, 28 righe, pagina madre aggiornata 17/07/2024).
- `negative_results_cycle_04.csv` — 8 risultati negativi/limiti.
- `non_list_documents_cycle_04.csv` — 35 allegati non-elenco (modulistica F, circolari/decreti E) trovati nel crawl, esclusi dalle fonti.

## Risultati chiave (per MAPPING_APPLICANT_UNRESOLVED di #1157)
1. **Isernia**: la voce di menu "Elenco imprese richiedenti iscrizione" risponde oggi HTTP 403 (antibot). Cattura Wayback 22/12/2025 (via browser) → link a `/sites/default/files/11/2024-07/elenco_ditte_richiedenti_iscrizione_alla_w.l-16-luglio.pdf`, ancora HTTP 200 sul server ufficiale. SHA-256 24cbb8e2…81b4, 8 pagine, 28 imprese, esito "Istruttoria". È l'ultima serie applicant verificabile; l'edizione corrente non è verificabile (403). Decisione owner: accettarla come serie applicant storica.
2. **Nuoro, Rimini, Vercelli**: nessuna serie applicant su portale corrente (pagine + 10 slug probe 404), negli elenchi iscritti (solo colonna "Aggiornamento in corso" = rinnovi) né in Wayback (0 URL "richied/istanz" su 279/365/331 URL archiviati). Manca solo la verifica legacy www1 (timeout/504) prima di proporre "non pubblicato pubblicamente".
3. **Ferrara ER-SISMA applicant**: menu legacy www1 con 5 sezioni senza "ricostruzione-richiedenti"; il PDF richiedenti unificato non menziona ricostruzione/sisma. Proposta: gap documentato come non pubblicato separatamente.
4. **Reggio Emilia (#1158)**: verifica indipendente — nei 10 settoriali richiedenti ci sono 45 identificativi (token CF/P.IVA, conteggio indicativo) assenti da `elenco-completo.pdf` (755 token), nei settoriali iscritti 11 assenti da `elenco-completo_0.pdf`. Conferma che i settoriali vanno acquisiti insieme al comprensivo.

## Strategia generalizzabile
Voce di menu del portale che dà 403 → cattura Wayback della pagina via browser → URL `/sites/default/files/<id>/<aaaa-mm>/…` spesso ancora live sul server ufficiale. Wayback via HTTP diretto dà 429: usare il browser.

## Prossimo punto di ripresa (Ciclo 5)
1. Legacy www1 (`www1.prefettura.it/{nuoro,rimini,vercelli}`, Ferrara 167349/19114) in finestra di minor carico, o via browser/Wayback browser.
2. Isernia: ritentare pagina richiedenti corrente (403).
3. Freshness pass sulle 14 autorità PUBLISHED_POPULATION_GAP e 7 PARSER_EVIDENCE_OPEN (script `scripts/cycle4_delta.py` riutilizzabile).
4. Pordenone sezioni I–X iscritte e Ancona iscritte (buchi nel cumulativo locale, già APPROVED nel repo).

## Priorità per il Ciclo 5
Prima priorità: esaminare le autorità che non compaiono ancora in sources_cumulative.csv (al ciclo 4 erano 34 su 106), inclusi i registri obsoleti rimanenti di update-debt-2026-12-22.md (posizioni 37–77), recuperando iscritte, richiedenti ed edizioni storiche. Solo dopo proseguire con i punti sopra.
Rispettare i limiti di frequenza e le restrizioni di accesso: con HTTP 429 attendere e ridurre le richieste; non usare il browser per aggirare un blocco. Le copie pubbliche archiviate restano consultabili nel rispetto dei limiti del servizio.
