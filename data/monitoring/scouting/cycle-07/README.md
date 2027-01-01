# Handoff Scouting Documentale — Ciclo 7 (2027-01-01, ~06:20 CET)

GitHub in sola lettura; nessuna scrittura.

## Contesto
Dal ciclo 6 tutte le 106 autorità hanno una fonte corrente verificata. Questo ciclo è passato alle popolazioni mancanti: 8 autorità avevano solo "listed" nel cumulativo (belluno, isernia, nuoro, pesaro-e-urbino, rimini, sassari, udine, vercelli).

## File
- `qa_population_corrections_cycle_07.csv` e `sources_cycle_07.csv` — 4 riclassificazioni verificate sul contenuto (nessun nuovo download corrente):
  - udine: il PDF 'elenco-dei-fornitori-che-hanno-chiesto-di-essere-iscritti' (23/12/2026) era etichettato listed → **applicant** (titolo interno "ELENCO DELLE IMPRESE RICHIEDENTI…").
  - belluno (PDF 22/12/2026), pesaro-e-urbino (PDF 22/12/2026): titolo interno "Elenco delle imprese iscritte e di quelle richiedenti…" → **listed_and_applicant**.
  - sassari (XLSX 31/12/2026): 169 righe "RICHIESTA ISCRIZIONE" + 7 "RICHIESTA PERMANENZA" + 346 con data di iscrizione → **listed_and_applicant**.
- `sources_cumulative.csv` — 305 righe, 106 autorità; **102/106 con entrambe le popolazioni**.
- `historical_editions_cycle_07.csv` — 1 edizione: Vercelli, iscritte "situazione al 20 agosto 2018" (Wayback 26/08/2018 dal dominio legacy www.prefettura.it, SHA-256 7d1121c1…).
- `negative_results_cycle_07.csv` — 4 voci (nuoro, rimini, vercelli, isernia).

## Le 4 lacune residue (applicant)
- isernia: la pagina richiedenti corrente dà HTTP 403 (3° tentativo); ultima edizione verificabile PDF 07/2024.
- nuoro: una serie richiedenti legacy esisteva (pagina pubblicata 10/04/2015, modificata 23/02/2022) ma l'allegato non è archiviato; nessuna serie corrente.
- rimini, vercelli: nessun elenco richiedenti né sul Drupal 2024-2026 né nel legacy archiviato (Vercelli 2017-2018); CDX Rimini 503.
Proposta: classificare nuoro/rimini/vercelli "applicant non pubblicato (corrente)"; isernia "pubblicato ma non accessibile (403)" — decisione dell'owner.

## Prossimo punto di ripresa (Ciclo 8)
Lacune di popolazione chiuse o documentate. Passare a: (1) freshness pass sulle 73 autorità dei cicli 1–5 (nuove edizioni dicembre 2026, estrazione href non quotati); (2) edizioni storiche pre-settembre 2026 per le 33 autorità del ciclo 6 via Wayback CDX sulle pagine madri e sui domini legacy www.prefettura.it/<slug>/FILES/AllegatiPag/; (3) riprova CDX Rimini e pagina Isernia una sola volta.
