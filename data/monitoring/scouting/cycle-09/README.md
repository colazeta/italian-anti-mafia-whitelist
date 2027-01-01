# Handoff Scouting Documentale — Ciclo 9 (2027-01-01, ~08:10–09:45 CET)

GitHub in sola lettura; nessuna scrittura. Il ciclo 9 avviato alle 08:10 si era interrotto prima di chiudere (restavano solo file di lavoro); questo run lo ha ripreso e chiuso, senza ripetere il lavoro già fatto.

## Regola di priorità
106/106 autorità con fonte corrente verificata; 102/106 con entrambe le popolazioni. Mancano i richiedenti per isernia, nuoro, rimini e vercelli: le lacune sono documentate nel ciclo 7 (decisione owner) e non sono state riesaminate. Nessuna autorità è rimasta non esaminata, quindi il ciclo si è dedicato a freshness ed edizioni storiche.

## Metodo (generalizzabile)
1. `cycle9_fresh.py`: freshness su tutte le 106 autorità (ancore ordinate per data dichiarata massima, lezione del ciclo 8). Sono emersi 4 candidati, tutti falsi positivi o già noti: brescia e torino sono già aggiornati, ma nel cumulativo manca la declared_update_date; per matera il link trovato è l'elenco art. 85 del 2011, che non è una WL; verbano-cusio-ossola 9/2/2026 ha lo SHA 195f31e3…, già presente nel ciclo 1. **Nessuna nuova edizione corrente.**
2. `cycle9_cdx.py` (+ `cycle9_cdx_cremona.py`, nuovo tentativo dopo un 503): Wayback CDX per prefisso `prefettura.interno.gov.it/sites/default/files/<id>/` sulle 20 cartelle numeriche delle autorità del ciclo 6, con filtro sui nomi file.
3. `cycle9_wbdl3.py`: download `id_` (byte originali), limitato ai nomi pertinenti. Pausa di 2–3 s tra le richieste e di 60 s in caso di 429: non si è presentato nessun 429.
4. `cycle9_finalize.py`: validazione (magic bytes, pdftotext/ooxml), controllo di pertinenza sul testo interno e dedup SHA-256 rispetto a tutti i CSV dei cicli 1–8 (786 SHA). **L'autorità viene attribuita con la mappa id-cartella→autorità ricavata dagli URL già verificati, non dalla chiave della query CDX**: il prefisso CDX mescola cartelle diverse (es. files/1/ restituisce anche 10x e 1xx).

## File
- `sources_cycle_09.csv`: vuoto (solo intestazione), perché non ci sono nuove edizioni correnti.
- `sources_cumulative.csv`: invariato rispetto al ciclo 8 (306 righe, 106/106, 102/106 con entrambe le popolazioni).
- `historical_editions_cycle_09.csv`: **77 nuove edizioni storiche** (SHA mai visti prima) per 21 autorità, tutte copie Wayback di URL ufficiali (`source_origin=public_web_archive`, `authenticity_level=archived_copy_of_official_url`). Originali in `originals/<autorità>/historical/wayback_<YYYYMMDD>_<file>`. Popolazioni: 43 iscritte, 34 richiedenti.
  - alessandria 10, agrigento 8, napoli 6, palermo 6, brindisi 4, cagliari 4, siracusa 4, crotone 4, grosseto 4, lecco 4, cremona 4, barletta-andria-trani 2, venezia 2, fermo 2, monza-e-della-brianza 2, cuneo 2, forli-cesena 2, imperia 2, roma 2, trento 2, prato 1.
  - Intervallo delle catture: 2024-11 → 2026-11.
  - Date: document_date è valorizzata solo se letta nel testo interno (15/77). La data nel nome file è riportata nelle note come indizio non attribuito. capture_date_utc = timestamp Wayback.
- `negative_results_cycle_09.csv`: 15 voci (9 catture 404, limiti di metodo, falsi positivi di freshness).

## Anomalie per Codex
- Brescia e Torino: la riga del cumulativo non ha declared_update_date, anche se il nome file e l'ancora riportano 22/12/2026 e 23/12/2026. Va valorizzata.
- Verbano-Cusio-Ossola: i richiedenti sono ancora fermi al 12/08/2025 (update-debt).
- Le catture Wayback dello stesso URL con digest diversi sono edizioni diverse pubblicate con lo stesso nome file (es. cremona white-list-elenchi-ditte_1.pdf, palermo elencoimpreserichiedentiliscrizione_9.pdf): le provenienze sono conservate separatamente.

## Lezione (skill 08)
Un prefisso CDX sulle cartelle numeriche non è univoco. Attribuire sempre tramite la mappa id→autorità ricavata da URL verificati, e scartare gli id non mappati. Il filtro sui nomi prima del download riduce le richieste di circa l'80% (358 candidati → ~100 pertinenti).

## Autorità non ancora esaminate
Nessuna per la fonte corrente. Per lo storico via Wayback restano:
- cartella condivisa files/0: bolzano-bozen, enna, gorizia, laquila, lucca, messina, modena, perugia, trapani;
- domini propri: aosta, biella, como, potenza;
- le altre ~73 autorità, non ancora passate dal CDX per cartella.

## Prossimo punto di ripresa (Ciclo 10)
1. CDX per cartella numerica (stesso script, mappa id→autorità) sulle autorità restanti del portale, partendo da quelle con meno edizioni storiche nei cicli 1–9.
2. Per le 9 autorità della cartella files/0: snapshot Wayback delle pagine madri evidenza/white-list ed estrazione dei link storici.
3. Domini propri (aosta, biella, como, potenza): CDX matchType=domain filtrato.
4. Cagliari: CDX paginato (showNumPages) per files/1/.
