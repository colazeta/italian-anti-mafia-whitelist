# Handoff Scouting Documentale — Ciclo 10 (2027-01-01, ~10:16–11:45 CET)

GitHub consultato in sola lettura: PR aperte verificate, nessuna sovrapposizione con il lavoro di Codex. Il run delle 10:16 ha prodotto la prima parte del ciclo, ma si è interrotto prima del README. Questo run l'ha verificata e completata, senza ripetere i download.

## Regola di priorità
106/106 autorità hanno una fonte corrente verificata, 102/106 entrambe le popolazioni. Mancano i richiedenti di isernia, nuoro, rimini e vercelli: la lacuna è documentata (decisione owner del ciclo 7) e il CDX di questo ciclo non ha trovato elenchi richiedenti archiviati. Nessuna autorità resta non esaminata per la fonte corrente, quindi il ciclo è stato dedicato allo storico.

## Metodo
1. `cycle10_run.py` / `cycle10_finalize.py` (run delle 10:16): Wayback CDX sulle cartelle numeriche `sites/default/files/<id>/` non coperte nel ciclo 9. Attribuzione con la mappa id→autorità ricavata da URL verificati, download `id_`, validazione con magic bytes e testo interno, dedup SHA-256 sui cicli 1–9. Risultato: **101 edizioni per 27 autorità**, verificate in questo run (file presenti, SHA coincidenti, 0 duplicati rispetto ai cicli precedenti e al loro interno).
2. `scripts/cycle10_files0.py` + `cycle10_files0_attr.py` + `cycle10_files0_append.py` (questo run): CDX sulla cartella condivisa `files/0/` con filtro `white|wl|iscritt|richied`, `collapse=digest`: 36 catture, 5 in 404. **L'autorità è attribuita dall'intestazione interna del documento** ("Prefettura di X" / "UTG di X"), non dalla cartella. Risultato: **25 edizioni per 14 autorità**. Si è scoperto che files/0 non riguarda solo le 9 autorità note: contiene anche file di catanzaro, ferrara, massa-carrara, crotone, parma, ancona, genova e reggio-calabria.
3. Pause di 2,5 s tra le richieste; nessun HTTP 429.

## File
- `sources_cycle_10.csv`: solo intestazione, nessuna nuova edizione corrente.
- `sources_cumulative.csv`: identico al ciclo 9 (306 righe; 106/106; 102/106 con entrambe le popolazioni).
- `historical_editions_cycle_10.csv`: **126 nuove edizioni storiche** (SHA mai visti prima) per **40 autorità**. Popolazioni: 73 iscritte, 51 richiedenti, 2 miste. Formati: PDF, XLSX, DOCX. Catture dal 2024-11 al 2026-06. Tutte sono `public_web_archive` / `archived_copy_of_official_url`, con originali in `originals/<autorità>/historical/wayback_<YYYYMMDD>_<file>`.
  - Per autorità: ascoli-piceno 12, vibo-valentia 11, caltanissetta 7, trapani 7, novara 6, bergamo 6, treviso 6, lecce 5, rieti 4, catania 4, padova 4, modena 4 (2 con regime WL-REGIME-ER-SISMA-2012), catanzaro 3, udine 3, asti 3, belluno 3, foggia 3, verona 3, caserta 2, pistoia 2, vicenza 2, viterbo 2, gorizia 2, perugia 2, parma 2, messina 2, ancona 2, genova 2, e 1 ciascuna per isernia, mantova, ragusa, pordenone, teramo, siena, trieste, ferrara, massa-carrara, crotone, reggio-calabria, enna.
  - Date: document_date è valorizzata solo se letta nel testo interno. Due date interne (gorizia 2016-01-07, enna 2015-08-15) sono state scartate perché implausibili rispetto alla cattura del 2025; la motivazione è nelle note. La data nel nome file resta un indizio non attribuito. capture_date_utc corrisponde al timestamp Wayback.
- `negative_results_cycle_10.csv`: 35 voci. Sono 28 catture 404, 1 limite CDX a 5000 righe (cartelle a una cifra, es. latina e rieti), 1 voce sulla lacuna richiedenti isernia/nuoro/rimini/vercelli e 5 file di files/0 non attribuibili: whitelist-425.pdf (sedi nel savonese, ma l'autorità non è dichiarata), white-list-iscritti_0.xlsx, 2 .doc illeggibili senza antiword, 1 PDF senza testo.

## Anomalie per Codex
- In files/0 lo stesso nome file può appartenere ad autorità diverse: attribuire solo con l'intestazione interna.
- Modena post-sisma: le edizioni storiche sono marcate con il regime speciale WL-REGIME-ER-SISMA-2012, coerente con il cumulativo (vedi PR #1178).

## Lezione (skill 08)
Per le cartelle condivise del portale (files/0), l'attribuzione affidabile viene dall'intestazione del documento. Il metodo è generalizzabile a ogni prefisso non univoco e ha attribuito 16 file di 9 autorità in più rispetto alla sola regola per cartella. Controesempio: quando il testo interno non nomina l'autorità (whitelist-425), il file non viene attribuito.

## Autorità ancora senza edizioni storiche (cicli 1–10)
28 autorità: aosta, arezzo, avellino, bari, benevento, biella, bologna, brescia, como, firenze, la-spezia, latina, livorno, lodi, matera, milano, nuoro, oristano, pesaro-e-urbino, pescara, pisa, potenza, reggio-emilia, rovigo, sassari, savona, sondrio, varese.
Con al massimo 2 edizioni: bolzano-bozen, laquila, lucca, chieti, fermo, macerata, monza-e-della-brianza, pavia, ravenna, taranto, terni, torino, venezia (più altre 17; vedi lo script del conteggio).

## Prossimo punto di ripresa (Ciclo 11)
1. Le 28 autorità senza edizioni storiche: cartelle numeriche via CDX paginato (showNumPages/page) per le cartelle a una cifra troncate a 5000 righe (latina ecc.), con attribuzione tramite intestazione interna.
2. Domini propri: aosta (regione.vda.it allegato.aspx?pk=), potenza (utgpotenza.it), como e biella (pagine HTML): snapshot Wayback delle pagine madri ed estrazione dei link storici.
3. bolzano-bozen, laquila, lucca: nessun file in files/0 con filtro standard; allargare il filtro (elenco|sez|iscrizione) e cercare nelle pagine madri archiviate.
4. I 5 file files/0 non attribuiti: estrazione .doc e OCR.
