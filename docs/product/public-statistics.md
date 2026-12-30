# Statistiche dell’archivio storico

Il percorso [Statistiche](https://colazeta.github.io/italian-anti-mafia-whitelist/#statistics)
conta le presenze nelle ultime edizioni disponibili di ogni serie storica.
Un’impresa può comparire più volte. La scelta di una Prefettura restringe il
denominatore delle percentuali e delle distribuzioni temporali. La tabella di
confronto conserva tutte le Prefetture storiche. Il registro nazionale ha un
perimetro diverso e comprende anche osservazioni parziali.

## Come si ricostruiscono i grafici

Nella copia di lavoro della build, [public_artifact](../../src/white_list_archive/publishing/public_artifact.py)
verifica il contratto di `registry.json` e genera `public-site/data/statistics.json`.
Il file è un derivato della build. I cinque file del [manifest](../../data/publication/public_snapshot.json),
il registro storico delle edizioni, i criteri di ammissione e le decisioni
di riuso rimangono invariati. Nessun originale viene richiesto alle fonti.

1. Per ogni combinazione di Prefettura, registro e serie si seleziona la data
   di riferimento più recente. Una data di riferimento non valida o due
   impronte documentali diverse per la stessa edizione selezionata bloccano
   la build. Le righe di uno stesso documento devono concordare sui metadati
   di edizione che alimentano la tabella delle fonti.
2. Si contano gli stati riportati negli elenchi, in totale e per Prefettura.
   Per le domande in istruttoria si usa la data di invio. Per gli aggiornamenti
   in corso si usa la scadenza osservata. I rinnovi richiesti rimangono distinti.
   Una scadenza da sola non indica una revoca.
3. I grafici usano i conteggi mensili per Prefettura già consultabili,
   gli estremi delle date e i totali delle date mancanti e non interpretabili.
   Le date di invio successive all’elenco restano segnalate e comprese.
   Si accettano date di calendario complete in formato ISO oppure giorno,
   mese e anno a quattro cifre separati da barre. La somma dei mesi e delle
   due classi di date indisponibili deve coincidere con il totale dello stato.
   Il browser aggrega i mesi negli anni richiesti, conserva i valori fuori
   intervallo e applica il limite di 1.200 intervalli.

Il derivato comprende anche lo SHA-256 del registro, le dimensioni
del perimetro e i riferimenti pubblici delle edizioni. Non contiene righe,
denominazioni di imprese, identificativi fiscali, indirizzi, posizioni
individuali o ripartizioni giornaliere. Non estende le statistiche alle
prime osservazioni documentali. I grafici non misurano i tempi di istruttoria.

## Integrità, consenso e ripresa

Il validatore confronta il derivato byte per byte con la ricostruzione e
controlla l’impronta del modello di [summary.js](../../public-site/summary.js)
con l’unico marcatore `STATISTICS_INTEGRITY` vuoto. Una modifica al lettore
richiede il riesame del codice e l’aggiornamento di `_SUMMARY_SHA256`.
Solo nella copia assemblata il marcatore riceve l’impronta SHA-256 del JSON
nel formato Subresource Integrity. Ripetere la build sugli stessi ingressi
conserva i byte. Un lettore modificato, un marcatore estraneo o un aggregato
già presente ma discordante fermano la build. Per cambiare selezione usare
una nuova copia del portale.

All’apertura diretta la pagina richiede il solo JSON aggregato con
`no-store`. Prima di decodificarlo ne controlla l’impronta anche con Web
Crypto, compresi i browser che ignorano il parametro `integrity` di
`fetch`. Con un riepilogo mancante, illeggibile o di un’altra versione,
oppure senza Web Crypto, viene offerto il calcolo dal registro storico.
Il trasferimento del file nominativo richiede sempre una conferma.
Annulla ed Escape conservano la vista precedente. Quando le righe sono
già disponibili in memoria il portale usa il calcolo originale.

Aprire una barra porta al filtro delle ultime edizioni per stato e
Prefettura. Al primo passaggio dal riepilogo alle righe, dopo la conferma,
il portale verifica le edizioni e il numero di risultati. Se cambiano,
mostra il riepilogo ricalcolato dal registro appena caricato e chiede
di ripetere la scelta. Se il trasferimento fallisce, il grafico rimane
disponibile e si può riprovare dalla barra. Anche arrivando dalla
Panoramica, questo errore non avvia il download delle schede nazionali.
Una risposta tardiva non deve riaprire una sezione abbandonata.

## Riscontro locale del 29 dicembre 2026

Confronto con `0b8746b4c79dea3bdc7e5c3601bb5a9db8788bc6` sul rilascio
`public-data-51875676598-1`. I 12 file di dati preesistenti della build
completa coincidono. Ricostruendo da zero le stesse versioni si ottengono
22 file identici su 22 per l’anteprima e 24 su 24 per la build completa.
Le due versioni producono lo stesso riepilogo. La prova non attesta la
distribuzione su Pages.

| File | Byte | SHA-256 |
| --- | ---: | --- |
| Registro storico JSON | 113.124.950 | `c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7` |
| Riepilogo JSON | 144.112 | `4a2ff19d7dbd0bb9361de53cb218864d5d60778e7f8b9ca3910098ad18442978` |
| Lettore assemblato `summary.js` | 10.078 | `42f8d3bada0260f9895ba6b2ba08f7eedfc79054d1ed18429747c849c56ac779` |
| Interfaccia `app.js` | 122.725 | `f1bafb84f5e62ceebbc690a5ca769a53206c1124ad64d8794d69e0580373819a` |

Le 74.505 presenze riguardano 74 Prefetture, 77 registri e 142 edizioni.
Su 19.729 domande in istruttoria, 17.482 hanno una data interpretabile e
2.247 ne sono prive. Tra le prime, 21 date superano la data dell’elenco.
Su 16.047 aggiornamenti in corso, 14.755 hanno una scadenza interpretabile
e 1.292 ne sono privi. Il confronto con il calcolo sulle righe verifica
gli otto stati, i denominatori, gli estremi, i valori fuori periodo e gli
intervalli mensili e annuali per le 74 Prefetture e per l’insieme.

All’apertura diretta i JSON decodificati passano da 113.384.304 a
144.112 byte, con 113.240.192 byte in meno. La base caricava anche i
quattro file della Panoramica prima della conferma. I due script modificati
pesano complessivamente 5.167 byte in più. La misura esclude la compressione
di rete.

| Profilo Chromium | Misura | Prima, mediana / p95 in ms | Dopo, mediana / p95 in ms | Mediana della differenza in ms | Coppie più rapide |
| --- | --- | ---: | ---: | ---: | ---: |
| CPU normale | Apertura | 2.872,9 / 3.691,5 | 180,9 / 1.144,1 | −2.594,35 | 6/6 |
| CPU normale | Filtro | 442,85 / 749,1 | 23,1 / 61 | −423,95 | 24/24 |
| CPU rallentata 3× | Apertura | 9.621,05 / 11.178,4 | 959,05 / 1.444,8 | −8.735,95 | 6/6 |
| CPU rallentata 3× | Filtro | 1.641,2 / 2.326,3 | 97,45 / 408,9 | −1.532,15 | 24/24 |

La prova usa Chromium Headless Shell 140.0.7339.16 e Playwright 1.55,
HTTP locale, contesti separati, cache disattivata e ordine alternato.
Una coppia per larghezza e profilo, a 320, 360, 390, 768, 1.280 e
1.440 px CSS con altezza di 840 px. Nessun caso escluso. Il p95 è il
valore di rango superiore, quindi il massimo per le sei aperture.
L’apertura misura il tempo dall’avvio della navigazione alla disponibilità
dei grafici nel DOM, con conferma automatica immediata solo sulla base.
I quattro cambi di selezione misurano la parte sincrona del filtro
(tutte, Bologna, Cosenza, tutte). Il contenuto HTML della sezione coincide
in 48 confronti su 48. Focus conservato e nessuno scorrimento orizzontale
della pagina nelle prove. La macchina eseguiva anche altri controlli in parallelo.
La prova non stima la latenza su rete mobile né il tempo di visualizzazione
su dispositivi reali.

## Riproduzione e rilascio

Usare una copia di build pulita con i cinque file ripristinati e verificati
e la directory pubblica dei robot. Per la versione completa aggiungere
l’indice societario già approvato. Dalla radice della copia eseguire

```sh
python -m pytest -q tests/test_public_statistics.py tests/test_public_presentation.py
python -m white_list_archive.publishing.public_artifact public-site --companies
python -m http.server 8765 --bind 127.0.0.1 --directory public-site
```

In un altro terminale della stessa copia eseguire
`node tests/public_overview.cjs`, che include [il controllo delle statistiche](../../tests/public_statistics.cjs).
Per l’anteprima senza schede omettere `--companies` e usare
`node tests/public_portal_browser.cjs`. Per misurare i tempi, servire anche
la build della revisione di base sugli stessi dati alla porta 8766 e lanciare

```sh
STATISTICS_BASELINE=http://127.0.0.1:8766/ PUBLIC_SITE_URL=http://127.0.0.1:8765/ \
  node tests/statistics_performance.cjs
```

Il confronto accetta soltanto due URL locali e controlla che il registro
abbia la stessa impronta. Dopo la distribuzione verificare di nuovo le
impronte di riepilogo e lettore assemblato, le richieste all’apertura,
la cancellazione e il passaggio dalla barra al filtro. Per tornare al
calcolo precedente ripristinare insieme validatore, script e test tramite
una PR riesaminata, poi ricostruire il portale sullo stesso manifest.
