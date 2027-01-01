# Handoff Scouting Documentale — Ciclo 6 (2027-01-01, ~05:20 CET)

Stato repo (sola lettura): PR aperte #1158, #1157, #1072, #1071, #1040, #1036, #1023, #1011, #1002, #495, #220, #219, #162. Nessuna scrittura su GitHub.

## Regola di priorità applicata
Dal confronto fra `data/source_registry/territorial_authorities.csv` (106 autorità) e `sources_cumulative.csv` del ciclo 5 (73 autorità) risultavano **33 autorità senza alcun documento verificato nel cumulativo**: alessandria, aosta, barletta-andria-trani, biella, bolzano-bozen, brindisi, cagliari, chieti, como, cremona, crotone, cuneo, enna, forli-cesena, gorizia, grosseto, imperia, laquila, lecco, lucca, messina, modena, napoli, palermo, perugia, piacenza, potenza, prato, ravenna, roma, torino, trapani, trento. Tutte esaminate in questo ciclo.

## File
- `sources_cycle_06.csv` — 62 documenti correnti (33 autorità), originali in `/workspace/whitelist-scouting/originals/<autorità>/` con SHA-256, dimensione, formato rilevato dai byte, pagine/fogli.
- `sources_cumulative.csv` — 305 righe, **106/106 autorità** con almeno una fonte corrente verificata.
- `historical_editions_cycle_06.csv` — 58 edizioni storiche scaricate dal server ufficiale (56 edizioni settembre–novembre 2026 referenziate dai robot del repo, tutte con SHA-256 identico ad `approved_sha256`; + Piacenza ZIP 2026-10; + Napoli "white list speciale" aggiornata al 10/04/2024). Originali in `originals/<autorità>/historical/`.
- `negative_results_cycle_06.csv` — 5 voci (struttura pagina/formato, nessun blocco d'accesso).

## Date
`declared_update_date` valorizzata solo quando il testo del link ufficiale dichiara la data (24 righe); `document_date` solo se una data interna coincide con quella dichiarata/nome file (5 righe). Date da nome file e cartella AAAA-MM riportate solo in `notes`, non attribuite.

## Casi particolari
- Aosta: fonte su regione.vda.it (allegato.aspx pk=84307/84309, PDF 53 e 23 pagine).
- Bolzano: allegati DOCX 28/12/2026 nelle sottopagine "Consultazione…" (link non quotati nella pagina madre).
- Como, Biella: elenchi HTML in pagina (snapshot salvati; pagina aggiornata 24/12/2026 e 29/12/2026).
- Potenza: servizio JSON utgpotenza.it, 1068 record (stato_richiesta 2=682, 1=386) — mappatura stati da confermare.
- Piacenza: elenchi dentro ZIP (XLS), membro iscritte mtime 23/12/2026; edizione 2026-10 ancora online.
- Modena: 4 documenti (provinciali + ricostruzione post-sisma, iscritti/richiedenti).
- Cremona, Enna, Forlì-Cesena, Ravenna: documento unico combinato.

## Per Codex
1. Le 33 autorità hanno già robot nel repo con URL di settembre 2026: le nuove edizioni (dicembre 2026) in `sources_cycle_06.csv` sono candidate a delta/refresh dei robot (SHA diversi dagli approvati).
2. Le 56 edizioni approvate risultano ancora online con SHA identico: utili come conferma di continuità storica.

## Popolazioni ancora mancanti (solo una popolazione nel cumulativo)
belluno (solo listed), isernia (solo listed), nuoro (solo listed), pesaro-e-urbino (solo listed), rimini (solo listed), sassari (solo listed), udine (solo listed), vercelli (solo listed).

## Prossimo punto di ripresa (Ciclo 7)
Tutte le 106 autorità hanno ora una fonte corrente verificata. Passare a: (1) popolazioni mancanti — belluno, isernia, nuoro, pesaro-e-urbino, rimini, sassari, udine, vercelli; (2) edizioni storiche pre-settembre 2026 per le 33 autorità (Wayback sulle pagine madri); (3) freshness pass sulle 73 autorità dei cicli 1–5 con regola href non quotati. Evitare di ripetere Isernia/Nuoro/Rimini/Vercelli finché restano alternative.
