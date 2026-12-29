# Pordenone e Parma · verifica dei due collegamenti del 28 dicembre

La [prova ottica](image-candidate-evidence.md) sulle quarantene di
[52385071265, tentativo 1](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52385071265)
ha prodotto [due misure](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52427523068/job/162178609363)
e zero promozioni. Sono indizi raccolti con due configurazioni dello
stesso motore. Servono ancora il contesto dei collegamenti e un controllo
visivo privato prima di classificare i PDF.

| Ipotesi del lettore | Pagine con indizi amministrativi concordanti | Pagine con «circolare» concordante | Parole concordanti / lettura italiana | Coppie di intestazioni nelle tre pagine |
|---|---:|---:|---:|---:|
| Pordenone, richiedenti | 1/3 | 1/3 | 669/860 | 0 |
| Parma, serie mista | 3/3 | 2/3 | 852/1.038 | 0 |

## Cosa prova l'indice

Il controllo del [28 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52302504466)
registrato in [49baf598](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/49baf598c1d10170594a22b1ae75ba4ef6533f33/state.json)
lega ciascuna ipotesi a una cattura diretta del PDF e a una pagina
istituzionale acquisita nello stesso controllo. I due percorsi da riesaminare
sono [Circolari e decreti di Pordenone](https://prefettura.interno.gov.it/it/prefetture/pordenone/white-list-circolari-e-decreti)
e [White List di Parma](https://prefettura.interno.gov.it/it/prefetture/parma/evidenza/white-list).
Il campo `landing_page` conserva la prima pagina osservata. L'ultimo
avvistamento del PDF può provenire da una pagina diversa. Per questo
occorre ritrovare il collegamento esatto nell'HTML del 28.

Il [29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52418359276)
lo stato [506e681e](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/506e681e4b7ac85ac57ede4c2845612c982216d1/state.json)
registra 12 HTTP 403 sui 12 errori di Pordenone. Il controllo resta
incompleto. A Parma l'impronta del PDF coincide, quella della pagina cambia
a parità di lunghezza. Il riscontro del 28 resta storico per entrambe.

## Esecuzione e lettura dei risultati

Usare il percorso dedicato `review-914` di
[National fiscal audit](../../.github/workflows/national-fiscal-audit.yml)
su push in `main` con il solo marcatore `[notice-links-52385071265]`.
Verificare il filtro prima dell'attivazione. Occorrono la cronologia Git
completa e la lettura del deposito già predisposta in `evidence-archive`.
Il [lettore](../../scripts/fiscal_notice_links.py) ricostruisce le 48 chiavi
ordinate e le 14 quarantene del tentativo originario. Verifica le due
ipotesi, l'impronta esatta degli URL, i metadati dei PDF e le due ricevute
di pagina. Blocca l'intero passaggio prima della lettura se la coorte cambia.

Legge esclusivamente i due HTML del 28, rispettivamente 88.129 e 129.702
byte, e i rispettivi metadati immutabili. Non rilegge i PDF, non ripete
l'OCR, non interroga le prefetture o SQL e non effettua scritture.
Conservare il collegamento al job e il solo aggregato `candidate_notice_links`.

- `verified` conta le pagine con ricevuta e contenuto verificati.
  `measured` conta quelle analizzate. `confirmed_links` richiede per
  ciascuna un unico collegamento esatto e la riscoperta indipendente
  della destinazione con le regole del robot. Obiettivo 2/2 per ciascuna
  misura. Identificare lo stadio del blocco prima di qualsiasi ripresa.
- `circular_label` e `notice_label` descrivono l'etichetta del singolo
  collegamento. Il titolo della pagina e gli attributi restano separati.
  Il lettore esamina il testo HTML senza renderizzare CSS o JavaScript.
  Il nome del file non attesta il contenuto. `possible_register`,
  `conflicting_signals` e `insufficient_label` richiedono un riesame.
  Anche due collegamenti confermati lasciano aperta la verifica visiva.

## Prevenire tentativi ripetuti

Il [lettore di candidati](../../src/white_list_archive/acquisition/candidate_extract.py)
ha instradato ciascun PDF verso l'unica configurazione compatibile senza
un indizio di ruolo nel nome. Prima dell'estrazione verifica la ricevuta
esistente. Se URL, impronta, byte, ipotesi, configurazione e implementazione
coincidono, può riutilizzare la quarantena senza ripetere la lettura.
Le due chiavi ricostruite sul codice `69d99b93` coincidono con quelle
calcolate su `d014f211`, anche sulle catture del 29. Questo confronto
misura la possibilità di riuso. Non prova l'esecuzione di un worker.

Un cambio di implementazione può invalidare molte chiavi insieme.
Conservare i rifiuti originari. Per un eventuale passaggio a
`manual_attachment_review` richiedere prima la conferma visiva privata
su tutte le pagine, il collegamento verificato e una regola revisionata
limitata alla stessa fonte, stessa impronta, stessi byte e stesso lettore.
Un cambio dei dati o una possibile intestazione di elenco impone riesame.
Il PDF telefonico di Parma da 240.301 byte ha una tutela distinta.
Nessuna variazione alle esclusioni, alla coda o agli originali con questa
diagnostica. Un revert revisionato rimuove il solo controllo aggiuntivo.

Prova locale con pagine e catalogo sintetici.

```sh
python -m pytest -q tests/test_fiscal_notice_links.py tests/test_image_candidate_evidence.py \
  tests/test_candidate_receipts.py tests/test_rotating_coverage.py
```
