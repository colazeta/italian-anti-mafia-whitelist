# Trieste · 39 iscrizioni nella sola sezione I

Il [sommario della Prefettura](https://prefettura.interno.gov.it/it/prefetture/trieste/evidenza/white-list)
rimanda a dieci sezioni e alla pagina delle domande.
Il [controllo del 26 dicembre 2026](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51868871577)
alle 00.24 UTC ha completato le 23 richieste.
Nello [stato delle acquisizioni](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/baab1ea5b6373919326ecb2a1b2a49f72af80d97)
ciascuno dei dieci PDF ha una pagina di provenienza, una registrazione di acquisizione
e un'impronta di archivio corrispondenti. Sono stati recuperati di nuovo tutti e dieci gli
originali dai collegamenti ufficiali. Dimensioni e SHA-256 coincidono per ciascuno.

Il [censimento di quel passaggio](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51872649357/job/160373262821)
ha riletto dal deposito protetto il PDF delle domande. Per le sezioni la prova qui
riportata è il confronto fra gli originali pubblici e i metadati archiviati.
Il controllo dei metadati con `rotating_coverage._entry` è riuscito per il sommario,
la pagina della sezione I e il suo allegato. Il tentativo delle 00.41 UTC ha registrato
due risposte HTTP 403 sulle pagine iniziali. Non è stato usato per il conteggio.

## Perimetro del registro

La sezione I riguarda estrazione, fornitura e trasporto di terra e materiali inerti.
Il registro usa soltanto questo PDF. Una ditta può figurare in più sezioni.
Le altre nove sezioni e le domande sono escluse. Una futura serie con copertura
più ampia dovrà sostituire il gruppo dopo la verifica delle sovrapposizioni.

Le dieci pagine della sezione I hanno lo stesso titolo e sette colonne
allineate entro mezzo punto. La prima contiene le intestazioni di iscrizione,
scadenza e aggiornamento. pdfplumber 0.11.9 e PyMuPDF 1.26.6 concordano
su tutte le celle delle 85 righe. Ogni riga ammessa richiede denominazione,
sede e segni visibili nelle celle usate. Il campo aggiornamento deve essere
vuoto nelle due letture e bianco nell'immagine a 144 dpi, esclusi i due punti
di bordo.

| Controllo cumulativo | Righe |
| --- | ---: |
| Celle concordanti nel documento | 85 |
| Undici cifre letterali con cifra di controllo coerente | 60 |
| Data di iscrizione e scadenza nell'intervallo ammesso | 45 |
| Scadenza semplice o preceduta dalla dicitura «confermata iscrizione fino al» | 42 |
| Aggiornamento vuoto e controlli di univocità superati | 39 |

L'iscrizione deve cadere fra il 1° gennaio 2012 e il primo riscontro del PDF,
il 23 dicembre 2026. La scadenza deve cadere fra il 26 dicembre 2026 e il
23 dicembre 2028. Le righe escluse partecipano al controllo delle ripetizioni
per denominazione e identificativo. Il risultato è un aggregato documentale.
Il giorno del controllo non attesta un'edizione o lo stato amministrativo corrente.

Per il replay privato salvare il PDF della sezione I come `trieste-section-i.pdf` ed eseguire
`PYTHONPATH=src python scripts/check_first_observations.py CARTELLA --authority trieste`.

## Mappa delle fonti osservate

Il collegamento sul numero romano apre la pagina di settore. Quello sul numero
di pagine apre il PDF. Le 83 pagine non costituiscono un conteggio di imprese.

| Sezione | Pagine | Byte | SHA-256 |
| --- | ---: | ---: | --- |
| [I](https://prefettura.interno.gov.it/it/prefetture/trieste/sezione-i-estrazione-fornitura-e-trasporto-terra-e-materiali-inerti) | [10](https://prefettura.interno.gov.it/sites/default/files/99/2026-12/sezione-i-estrazione-fornitura-e-trasporto-di-terra-e-materiali-inerti_4.pdf) | 260114 | `a3dcb7c53d445acccdd5aea389f170d376be327257f16588de8a80b03f9ecfeb` |
| [II](https://prefettura.interno.gov.it/it/prefetture/trieste/sezione-ii-confezionamento-fornitura-trasporto-calcestruzzo-e-bitume) | [7](https://prefettura.interno.gov.it/sites/default/files/99/2026-12/sezione-ii-confezionamento-fornitura-trasporto-calcestruzzo-e-bitume_0.pdf) | 221449 | `512b75fefa329163a68ee3143a54179ec5a27e9ab89e95b407ed8636ecd4b5da` |
| [III](https://prefettura.interno.gov.it/it/prefetture/trieste/sezione-iii-noli-freddo-macchinari) | [10](https://prefettura.interno.gov.it/sites/default/files/99/2026-12/sezione-iii-noli-a-freddo-di-macchinari_4.pdf) | 224649 | `5e64fd3c8fc6cdc826377a781041e4db2a6d34e75c22828e3f0f6bf20a93234a` |
| [IV](https://prefettura.interno.gov.it/it/prefetture/trieste/sezione-iv-fornitura-ferro-lavorato) | [5](https://prefettura.interno.gov.it/sites/default/files/99/2026-12/sezione-iv-fornitura-di-ferro-lavorato_0.pdf) | 211248 | `c4645e374d1ff23ddebc01bec5529c34285ee51026cb95f7fc06395971693d0d` |
| [V](https://prefettura.interno.gov.it/it/prefetture/trieste/sezione-v-noli-caldo) | [14](https://prefettura.interno.gov.it/sites/default/files/99/2026-12/sezione-v-noli-a-caldo_4.pdf) | 254450 | `34de7bb9a50157e9a63265e5dfd3219ecd8400bbd8f6bbb8e27ee5e89338da3a` |
| [VI](https://prefettura.interno.gov.it/it/prefetture/trieste/sezione-vi-autotrasporto-conto-terzi) | [14](https://prefettura.interno.gov.it/sites/default/files/99/2026-12/sezione-vi-autotrasporto-per-conto-terzi_6.pdf) | 350032 | `7dacfec8c44c33fcd10702b460c80a0392afd97a45954a0151cbae50fc94de04` |
| [VII](https://prefettura.interno.gov.it/it/prefetture/trieste/sezione-vii-guardiania-cantieri) | [1](https://prefettura.interno.gov.it/sites/default/files/99/2026-11/sezione-vii-guardiania-ai-cantieri.pdf) | 80763 | `486782fd451f04cb32a9399a2c34439cf0090df81175ce2b591706f73d14dded` |
| [VIII](https://prefettura.interno.gov.it/it/prefetture/trieste/sezione-viii-servizi-funerari-e-cimiteriali-0) | [2](https://prefettura.interno.gov.it/sites/default/files/99/2026-12/sezione-viii-servizi-funerari-e-cimiteriali_2.pdf) | 162296 | `97d710ca3c1fd84104f8e0d12d1659fd8db6faa180a7cfcd57b178b440e75f33` |
| [IX](https://prefettura.interno.gov.it/it/prefetture/trieste/sezione-ix-ristorazione-gestione-mense-e-catering) | [7](https://prefettura.interno.gov.it/sites/default/files/99/2026-12/sezione-ix-ristorazione-gestione-delle-mense-e-catering_4.pdf) | 239259 | `246fa805a558837e6f325634d742a1204653863a3d1d43c362bc3bd3052da4a2` |
| [X](https://prefettura.interno.gov.it/it/prefetture/trieste/sezione-x-servizi-ambientali-comprese-attivita-raccolta) | [13](https://prefettura.interno.gov.it/sites/default/files/99/2026-12/sezione-x-servizi-ambientali-comprese-le-attivita-di-raccolta-di-trasporto-nazionale-e-transfrontaliero_5.pdf) | 340391 | `24f30f6e00f6d617984e7cff17b248e86d2fd595b5b5ce4d29c06f3a392e9d00` |
