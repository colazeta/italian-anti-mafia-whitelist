# Handoff Scouting Documentale — Ciclo 8 (2027-01-01, ~07:15–08:00 CET)

GitHub in sola lettura; nessuna scrittura. Stato repo: PR aperte invariate rispetto al ciclo 6/7 (#1157, #1158, #1072, #1071, #1040, #1036, #1023, #1011, #1002, #495, #220, #219, #162); nessuna PR nuova da evitare di duplicare.

## Regola di priorità
Tutte le 106 autorità hanno già una fonte corrente verificata (ciclo 6); 102/106 con entrambe le popolazioni; le 4 lacune applicant (isernia, nuoro, rimini, vercelli) sono documentate nel ciclo 7 (decisione owner). Questo ciclo è quindi passato a freshness pass + edizioni storiche.

## Metodo (generalizzabile)
1. `scripts/cycle8_delta.py`: delta-scan di tutte le 142 pagine madri del cumulativo (106 autorità), href quotati e NON quotati, confronto con tutti gli URL noti (cicli 1–7). 0 errori HTTP. 235 link nuovi: 140 pertinenti (campobasso, frosinone, cosenza), il resto modulistica/normativa (spostata in `cycle-08/nonpertinent_downloads/`).
2. `scripts/cycle8_anchors.py`: mappa testo-ancora → URL (le date dichiarate vengono SOLO dal testo del link o dal titolo della pagina madre ufficiale) + individuazione di sottopagine white-list non ancora visitate.
3. `scripts/cycle8_subpages.py`: visita delle sottopagine pertinenti (35). Cosenza pubblica ogni edizione in una sottopagina "White List Elenchi aggiornati al …": 21 sottopagine, 19 mai visitate → 209 file.
4. `scripts/cycle8_compile.py` + `cycle8_finalize.py`: validazione (magic bytes, pagine PDF, titolo interno, data interna), SHA-256, classificazione popolazione.

## File
- `sources_cycle_08.csv` — 4 edizioni correnti aggiornate:
  - **campobasso** 17/12/2026 (iscritte XLSX 372.732 B, SHA 529548e8…; richiedenti DOCX 35.025 B, SHA 3fbfba73…). Il cumulativo aveva l'edizione 14/09/2026 (3 mesi di ritardo).
  - **frosinone** 02/09/2026 (iscritte PDF SHA aad166b4…; richiedenti PDF SHA 9906d558…). Il cumulativo aveva il 22/07/2026: la pagina non è in ordine cronologico.
- `sources_cumulative.csv` — 306 righe, 106/106 autorità, 102/106 con entrambe le popolazioni (righe campobasso/frosinone sostituite).
- `historical_editions_cycle_08.csv` — **341 edizioni storiche** scaricate dal server ufficiale (ancora online), originali in `originals/<autorità>/` e `originals/cosenza/historical/`:
  - campobasso: 84 file, 43 date distinte, 24/10/2024 → 23/11/2026 (iscritte XLSX + richiedenti DOCX);
  - frosinone: 37 file, 17 date/mesi, 08/2024 → 20/08/2026 (iscritte + richiedenti PDF; fino a 07/2025 data dichiarata solo a livello di mese);
  - cosenza: 220 file, 20 edizioni, 24/06/2024 → 13/10/2026 (elenco combinato iscritte+richiedenti + 10 sezioni settoriali; PDF dal 2025, DOCX nelle edizioni 2024 e 01/09/2025, 10/03/2025).
- `negative_results_cycle_08.csv` — 3 voci.

## Anomalie da segnalare a Codex
- Campobasso: link "23 giugno 2023" → file 2025-06/23-giugno-2025 (probabile refuso; data non attribuita).
- Frosinone: due file identici (SHA 3ab839f3…) pubblicati in 2025-05 e 2025-06 come "maggio 2025".
- Cosenza: sezioni VII e VIII con SHA identico in 2 edizioni (sezioni invariate); provenienze conservate.
- Campobasso DOCX richiedenti: titolo solo nell'intestazione di pagina; struttura tabellare con data di presentazione istanza.

## Lezione (skill 08)
Il "documento corrente" va scelto per data dichiarata massima, non per posizione: lo stesso errore può riguardare altre pagine con lunghe liste di link (applicare a tutte le pagine "evidenza/white-list" con >10 edizioni). Le Prefetture con sottopagine per edizione (Cosenza) vanno seguite a un livello di profondità.

## Autorità non ancora esaminate
Nessuna: tutte le 106 hanno fonte corrente verificata; delta-scan eseguito su tutte le 106 in questo ciclo.

## Prossimo punto di ripresa (Ciclo 9)
1. Verifica "corrente = data massima" sulle altre autorità con molte edizioni sulla pagina (ordinare tutte le ancore per data dichiarata).
2. Edizioni storiche pre-settembre 2026 per le 33 autorità del ciclo 6 via Wayback CDX (pagine madri + www.prefettura.it/<slug>/FILES/AllegatiPag/), e per le altre autorità con link storici ancora online.
3. Riprova unica CDX Rimini e pagina Isernia.
