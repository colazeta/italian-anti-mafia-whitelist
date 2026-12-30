# Tempi per versione, ruolo e prodotto

Per [#225](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764),
il [riscontro offline](../../research/product_timings.py) misura i passaggi
documentati tra acquisizione, prova tecnica, distribuzione e verifica online.
L’obiettivo ordinario di 48 ore decorre dalla validabilità. Il suo rispetto
rimane **n.d.** per tutte le versioni esaminate.

## Popolazioni al 29 dicembre 2026

La [coda](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52465951437/job/162305874003)
delle 06:38:43 UTC usa il tentativo 1, codice `7652137`, stato robot
`506e681` e selettore `public-data-51875676598-1`. La riproduzione locale
parte da `57bb6df`. Il cruscotto [per serie](series-freshness.md) delle
06:04:05 UTC, revisione `f8ede1a`, permette di verificare le corrispondenze
con la selezione. Le attese sono calcolate all’istante della coda.

Le [37 versioni di sostituzione](edition-cohorts) e le quattro prove
su fonti configurate fuori da quella coorte formano 41 versioni distinte.
Le 74 appartenenze ai ruoli della prima coorte corrispondono a 72 documenti
distinti entro autorità. Due documenti, uno per ruolo, ricorrono in due
coppie ciascuno. I tempi dal link si contano una volta per autorità, registro,
ruolo e impronta. Lo scarto fra i file si misura per versione completa.

Quando una versione ricorre in più coorti, si conservano le attestazioni
di ogni passaggio e la si conta una volta sola. Per `resume_tracked_review`
si controllano il nome del file di prova, il profilo dei lettori,
l’autorità, il registro e le impronte dei due ruoli distinti. Se manca il
documento di avanzamento convalidato in `edition-progress`, la coppia rimane
fra quelle senza prova convalidata (`age_without_tracked_trial`). La sola
presenza del file non attesta la validazione della versione o una consegna.

Le [nove prove tracciate](edition-progress) comprendono cinque delle 37
sostituzioni e le quattro prove su fonti configurate. Queste ultime sono
state selezionate proprio perché hanno una prova. Il rapporto 4/4 non stima
la probabilità di validazione delle fonti configurate. Le nove versioni
hanno 17 ruoli e 16 corpi distinti. Biella ha due ruoli con ricevute di serie
diverse per gli stessi byte. Potenza ha un solo elenco congiunto.

**Le due popolazioni di 17 coppie differiscono.** Delle 19 coppie ancora in
lavorazione, 17 hanno almeno 48 ore dalla prima acquisizione completa dei
due file. Fra queste ultime, 16 sono prive di una prova tracciata e una,
Lucca, ne ha una. Fra le altre due, Brindisi ha una prova e Catanzaro ne è
priva. La prima verifica operativa sulle attese riguarda la coppia più
anziana, [Matera](matera-scope.md), ancora in riesame di popolazione.
L’uscita di una versione dalla coda non dà alcun credito di consegna.

## Acquisizioni e attese

Le etichette dei file identificano i ruoli proposti in coda, anche dove
le popolazioni restano da accertare. La prima acquisizione completa è il
massimo fra i primi orari documentati per ciascun ruolo. La ripetizione del
controllo sugli stessi byte non riavvia l’attesa. La prima rilevazione di
un link è attribuita solo se precede o coincide con l’acquisizione e se
l’indirizzo identifica un unico corpo confermato. A Matera l’osservazione
del link disponibile è successiva alla prima acquisizione per entrambi i
file. Si escludono questi due intervalli, conservando l’età della coppia.

| Misura | n / totale | Esclusi | Mediana | p95 |
|---|---:|---:|---:|---:|
| Età delle coppie attive | 19 / 19 | 0 | 176,704 h | 1.773,422 h |
| Età delle coppie con almeno 48 ore | 17 / 17 | 0 | 236,235 h | 1.773,422 h |
| Link → acquisizione, file delle iscrizioni in coda | 18 / 19 | 1 | 16,736 s | 27,372 s |
| Link → acquisizione, file delle domande in coda | 18 / 19 | 1 | 14,216 s | 28,257 s |
| Link → acquisizione, iscrizioni nel gruppo da almeno 48 ore | 16 / 17 | 1 | 16,810 s | 27,372 s |
| Link → acquisizione, domande nello stesso gruppo | 16 / 17 | 1 | 14,966 s | 28,257 s |
| Scarto fra acquisizioni dei due file in coda | 19 / 19 | 0 | 2,899 s | 4,171 s |
| Scarto fra acquisizioni nel gruppo da almeno 48 ore | 17 / 17 | 0 | 2,876 s | 4,171 s |
| Scarto fra acquisizioni nelle sostituzioni storiche | 37 / 37 | 0 | 3,141 s | 228,659 h |

Lo scarto storico può comprendere un documento già acquisito in una coppia
precedente. Non misura la durata di un trasferimento. Le fonti configurate
delle quattro prove hanno indirizzi con versioni multiple. I sette tempi
dal link all’acquisizione per questi ruoli rimangono n.d.

## Dalle acquisizioni alle prove

Cinque job hanno eseguito le nove prove. Per le misure di versione ogni
versione pesa una volta. Per le durate tecniche si conta il singolo passaggio
del job. Le statistiche per ruolo hanno come origine la ricevuta specifica
del file. Nessuna data proviene dal nome dell’allegato o dal riferimento
amministrativo.

| Misura | n / totale | Esclusi | Mediana | p95 |
|---|---:|---:|---:|---:|
| Acquisizione completa → avvio prova | 9 / 9 | 0 | 51,366 h | 145,592 h |
| Stesso intervallo, sostituzioni | 5 / 5 | 0 | 139,049 h | 145,592 h |
| Stesso intervallo, fonti configurate | 4 / 4 | 0 | 9,541 h | 51,366 h |
| Acquisizione iscrizioni → avvio prova | 8 / 8 | 0 | 35,672 h | 145,592 h |
| Acquisizione domande → avvio prova | 8 / 8 | 0 | 35,673 h | 145,593 h |
| Acquisizione elenco congiunto → avvio prova | 1 / 1 | 0 | 51,366 h | 51,366 h |
| Durata del passaggio di prova per job | 5 / 5 | 0 | 100 s | 146 s |
| Acquisizione completa → fine prova | 9 / 9 | 0 | 51,406 h | 145,623 h |

## Riscontri distinti per prodotto

Un riscontro richiede il credito specifico della versione e del prodotto
convalidato da [edition_pipeline](../../scripts/edition_pipeline.py).
Nello stesso job i controlli degli aggregati e delle schede sono passaggi
distinti. Le prove storiche non certificano la presenza odierna di una
versione. Il job documenta la distribuzione osservata, senza datarne la prima
pubblicazione. Il limite superiore termina alla fine del job di verifica
e rimane separato dall’orario del passaggio pertinente.

| Misura | n / totale | Esclusi | Mediana | p95 |
|---|---:|---:|---:|---:|
| Aggregati, acquisizione completa → riscontro | 9 / 9 | 0 | 51,529 h | 145,754 h |
| Aggregati, fine prova → avvio distribuzione | 9 / 9 | 0 | 442 s | 609 s |
| Aggregati, durata distribuzione per job | 5 / 5 | 0 | 6 s | 14 s |
| Aggregati, fine distribuzione → riscontro | 9 / 9 | 0 | 6 s | 7 s |
| Aggregati, fine prova → riscontro | 9 / 9 | 0 | 454 s | 629 s |
| Aggregati, stesso intervallo per coppia di job | 5 / 5 | 0 | 470 s | 629 s |
| Aggregati, fine prova → fine job come limite superiore | 9 / 9 | 0 | 458 s | 640 s |
| Schede, acquisizione completa → riscontro | 4 / 9 | 5 | 142,424 h | 145,754 h |
| Schede, fine prova → avvio distribuzione | 4 / 9 | 5 | 458 s | 525 s |
| Schede, durata distribuzione per job | 3 / 3 | 0 | 6 s | 6 s |
| Schede, fine distribuzione → riscontro | 4 / 9 | 5 | 8 s | 9 s |
| Schede, fine prova → riscontro | 4 / 9 | 5 | 472 s | 540 s |
| Schede, stesso intervallo per coppia di job | 3 / 3 | 0 | 472 s | 540 s |
| Schede, fine prova → fine job come limite superiore | 4 / 9 | 5 | 474 s | 543 s |
| Registro integrale, fine prova → riscontro | 0 / 9 | 9 | n.d. | n.d. |
| Schede, tempo dalla prova senza riscontro tracciato | 5 / 9 | 4 | 63,535 h | 63,535 h |
| Registro integrale, tempo dalla prova senza riscontro tracciato | 9 / 9 | 0 | 63,535 h | 186,167 h |

L’attesa della prova sulle sostituzioni merita un riesame prioritario,
tenendo separate le code operative dai casi con prova. Per le versioni
senza riscontro tracciato occorre controllare il prodotto e la decisione
di accesso prima di interpretare l’intervallo. Mancano per tutte le 41
versioni orari autonomi per pubblicazione ufficiale, estrazione, validazione,
decisione e prima consegna. Per ciascun prodotto il tempo dalla validabilità
alla prima consegna resta n.d. su nove versioni, tutte escluse.

## Riproduzione

Preparare localmente il JSON verificato della [coda](operational-queues.md)
con `meta`, `work` e `summary`, la cartella dello stesso ciclo con `ref` e
`state.json` e le [ricevute dei job](series-freshness.md#prove-di-processo-e-tempi).
Chi raccoglie i metadati verifica sul repository run, tentativo, job,
revisione, esito e orari. Conservare solo i metadati necessari, senza log.
Per questa verifica le impronte SHA-256 sono le seguenti.

| Ingresso | SHA-256 |
|---|---|
| Coda | `1e14e19b3a051a86ee05b9ecb9398d4f0324c88a291e6943b12c10eebe3d5dca` |
| Stato | `5c624fdb96f811e5b7fd040bca948367d99b54069cea0dbc1f38a22256b66d43` |
| Metadati arricchiti dei job | `aa11a2920d919e45ca1167b046b0bb9dca6930a75a07872e51654a67c9d10e4e` |

Nel campione dieci dei quattordici job corrispondono ai collegamenti del
tracciamento. Per le prove si usa `Build reviewed national candidate from
verified private manifest`. Per la distribuzione si verifica il passaggio
`Run actions/deploy-pages@v4` o `@v5` seguito da `Verify all five deployed
public files and confirm the selector change` e dal riscontro del prodotto.
Gli aggregati richiedono `Confirm documentary comparison and public privacy
note independently` e le schede `Match live corporate bytes, interface and
counts`. Il solo controllo dei cinque file non dà credito al registro
integrale in assenza della ricevuta tracciata per quel prodotto.

```bash
export PYTHONPATH="$PWD/src"
python research/product_timings.py "$queue" "$folder" --jobs "$jobs"
python research/product_timings.py "$queue" "$folder" --jobs "$jobs" --markdown
python -m pytest -q tests/test_product_timings.py tests/test_series_freshness.py tests/test_edition_pipeline.py
```

Il JSON riporta secondi, mediana convenzionale, p95 per rango intero
superiore, numerosità, denominatore ed esclusioni. Le tabelle arrotondano
a tre decimali. I passaggi mancanti lasciano n.d. gli intervalli dipendenti.
Con le sole ricevute iniziali il controllo degli aggregati rimane invariato,
i passaggi societari misurabili sono zero su nove e la distribuzione è
senza orario per tutti i prodotti. Con le ricevute arricchite le statistiche
per ruolo delle otto serie selezionate e delle nove alternative riproducono
il cruscotto precedente.

Per integrare il controllo usare `build(queue, robots, jobs=(), root=...)`
con la mappa originale in ordine di lettura e `markdown(report)`. Un conflitto
di versione, stato, ricevuta o sequenza temporale interrompe la misura.
Conservare il rapporto precedente fino al riesame delle prove. Per ritirare
la diagnostica togliere la chiamata tramite PR. Nessuna modifica alle code,
agli originali, alle autorizzazioni o ai prodotti.
