# Tastiera e accessibilità del portale

Prova locale del 29 dicembre 2026 su `0ce0873` e sulla stessa edizione con le correzioni.
I dati, i filtri, le regole di pubblicazione e la conferma prima del trasferimento storico restano invariati.
Il confronto riguarda la revisione del portale, senza variazioni di copertura.

## Risultati

| Problema osservato | Prima | Dopo | Criteri WCAG 2.2 interessati |
| --- | ---: | ---: | --- |
| Focus rimasto nella navigazione dopo la scelta di una sezione con Invio | 42/42 | 0/42 | 2.1.1, 2.4.3 |
| «Vai al contenuto» sostituisce la sezione nell’indirizzo | 2/2 | 0/2 | 2.4.1 |
| Contrasto del bordo di focus di «Vai al contenuto», chiaro e scuro | 1,93 e 8,41 | 7,26 e 8,15 | 1.4.11, 2.4.7 |
| Campo Pagina senza nome nell’albero nativo di Registro e Società | 12/24 | 0/24 | 1.3.1, 4.1.2 |
| Tabelle visibili senza nome nell’albero nativo | 144/180 | 0/180 | 1.3.1, 2.4.6 |
| Fermate di Tab su contenitori di tabella privi di scorrimento | 80/96 | 0/96 | 2.1.1, 2.4.3 |
| Contenitori scorrevoli raggiungibili da tastiera | 16/16 | 16/16 | 2.1.1 |
| Titolo principale assente nello scenario con risorse mancanti | 84/156 | 0/156 | 1.3.1, 2.4.6 |
| Titolo rimasto sull’archivio dopo il ritorno al registro per errore | 12/12 | 0/12 | 2.4.2 |

A 1280 px Maiusc+Tab dal pulsante di chiusura della scheda storica raggiungeva «Vai al contenuto» dietro il pannello.
La scheda ora mantiene il focus anche nella direzione inversa. Esc torna alla riga di partenza.
Il titolo resta scorrevole da tastiera se è più alto dello spazio disponibile.
Quando la tabella di Potenza è aperta a 320 px, le frecce scorrono le colonne.
Dopo il passaggio a 1280 px Tab salta il contenitore. Tornando a 320 px lo raggiunge di nuovo.

## Metodo e limiti

Chromium Headless Shell 140, Playwright 1.55, HTTP locale e movimenti ridotti.
Le finestre misurano 320 × 640, 360 × 800, 390 × 844, 768 × 1024, 1280 × 800 e 1440 × 900 pixel CSS.
La ricognizione considera 156 combinazioni per versione, passando da chiaro a scuro nella stessa vista.
Le 13 viste sono Panoramica, Prefetture, Statistiche, Robot, Taranto, Tempi elettorali, Metodo, Qualità, Privacy, Registro, Società, Storico e Archivio.
Le occorrenze di tabelle e campi includono le ripetizioni fra finestre e temi.
Le 42 attivazioni contano una volta per larghezza i sette comandi Prefetture, Statistiche, Robot, Tempi elettorali, Metodo, Registro e Storico.
Il confronto della scorciatoia usa 320 e 1280 px.
Per i dati assenti il test simula risposte HTTP 503, poi cambia finestra e tema nello stesso stato per tutte le 156 combinazioni.
Una seconda prova apre direttamente le 13 viste a 320 e 1280 px.
Privacy e Taranto rimangono disponibili. Per Qualità si interrompe il solo saldo e per Archivio si verifica il ritorno al registro.

Durante la ricognizione il monitoraggio a 1440 px è passato al messaggio di indisponibilità durante il trasferimento simulato di 55 MB.
Per confrontare lo stesso contenuto, le misure di Robot a 390 e 1440 px usano per entrambe le versioni una ripetizione con lo stesso rapporto servito su loopback.
Alle altre larghezze si controlla la vista senza servizio remoto. La verifica del rapporto completo non misura l’affidabilità del servizio esterno.

Nelle 156 combinazioni non sono emersi scorrimento orizzontale della pagina, identificatori duplicati o riferimenti ARIA mancanti nei controlli esaminati.
Il campionamento automatico di testo e controlli usa i colori CSS risolti e compone le trasparenze su sfondi uniformi.
L’unità è una coppia di colori calcolata per un elemento o un segnaposto. Un campo vuoto può contribuire alla misura.
Sono stati verificati 59.048 casi per versione senza valori inferiori a 4,5 per il testo normale o a 3 per il testo grande.
Altri 5.178 casi per versione restano esclusi, fra cui sfondi con immagini o gradienti, trasparenze del gruppo e controlli disattivati.
Il bordo della scorciatoia è misurato separatamente sullo sfondo adiacente.
Queste prove non certificano la conformità WCAG. Restano da verificare lettori di schermo, dispositivi reali, zoom del browser, altri motori e revisione online.
Axe non era disponibile nell’ambiente locale.

## Costo della modifica

Nel percorso Panoramica → Prefetture → Statistiche → Metodo restano 13 richieste e 407.633 byte JSON.
I corpi delle risposte locali passano da 722.334 a 725.984 byte, con un incremento di 3.650 byte.
Applicando gzip livello 6 separatamente ai cinque file modificati, la loro somma passa da 72.890 a 74.080 byte.
È una stima locale della compressione. La dimensione effettiva servita da Pages resta da verificare.

Per conservare lo scorrimento si osservano le dimensioni della tabella e del suo contenitore.
Una misura sincrona effettuata a ogni modifica dei filtri richiedeva 21 calcoli del layout per 20 cambi consecutivi.
L’osservazione asincrona torna ai 2 calcoli della versione di partenza a 320, 768 e 1280 px.
La prova alterna un filtro senza risultati e la cancellazione nello stesso ciclo di JavaScript.
Conta i ricalcoli con Chromium e non rappresenta una velocità di digitazione.

### Tempi di laboratorio

Ogni cella indica mediana e 95° percentile in millisecondi, con rango superiore.
Per ciascuna operazione e profilo CPU, 24 coppie sulle stesse finestre e temi in due passaggi a ordine invertito. Nessuna esclusione.
Cache disattivata. Il tempo parte dalla navigazione iniziale, da Invio sul comando o dall’evento di ricerca e termina al secondo fotogramma alla presenza del risultato.
Le somme sono calcolate per singola sessione e omettono le pause tra le azioni.

| Operazione | Prima | Dopo | Prima CPU ×3 | Dopo CPU ×3 |
| --- | ---: | ---: | ---: | ---: |
| Panoramica | 217,5 / 360,3 | 219,3 / 349,0 | 599,5 / 1.920,1 | 524,6 / 856,5 |
| Prefetture | 94,1 / 165,8 | 103,1 / 395,5 | 413,4 / 746,5 | 428,0 / 1.177,4 |
| Ricerca senza risultati | 25,2 / 42,7 | 27,7 / 57,2 | 78,4 / 128,2 | 89,4 / 214,3 |
| Ripristino dell’elenco | 71,5 / 127,3 | 82,2 / 177,2 | 288,8 / 572,8 | 287,5 / 542,0 |
| Statistiche | 163,8 / 292,4 | 184,7 / 324,0 | 572,9 / 1.319,9 | 665,1 / 1.673,2 |
| Metodo | 72,0 / 120,1 | 76,0 / 114,3 | 181,4 / 629,4 | 249,1 / 563,1 |
| Somma dei sei intervalli | 665,3 / 1.023,9 | 711,8 / 1.298,9 | 2.299,1 / 3.916,6 | 2.424,1 / 3.245,2 |

La mediana della somma aumenta di 46,5 ms a CPU normale e 125,0 ms a CPU rallentata.
Le differenze entro ciascuna coppia hanno mediana +51,7 e +136,2 ms.
Il computer era condiviso con altre suite e i valori estremi variano sensibilmente, specie per Prefetture e Statistiche.
Il rallentamento CPU di Chromium non riproduce un telefono reale. Ripetere su hardware dedicato.

## Riproduzione

Servire su loopback l’edizione pubblica completa già assemblata con gli strumenti del progetto.
Con Playwright e Chromium dell’ambiente di test eseguire `PUBLIC_SITE_URL=http://127.0.0.1:8765/ node tests/portal_accessibility.cjs`.
La prova richiede il file statistico compatto e i dati dell’edizione. Blocca le origini esterne e legge i nomi dall’albero di accessibilità di Chromium.
Il riepilogo conserva solo conteggi, senza schermate o nominativi.

La prova di regressione usa 12 sessioni isolate, una per finestra e tema.
Ripete Metodo per aprire l’Archivio, controlla il menu mobile, la ricerca nazionale, le risposte mancanti, i tentativi successivi, il ritorno del focus e un download CSV.
Controlla anche che annullare la conferma delle Statistiche non trasferisca il file nominativo.
La suite `tests/public_snapshot_browser.cjs` copre anche conteggi, filtri, ordinamenti, schede, edizioni, download ed equivalenza statistica.

Il job Pages effettua la prova dopo la generazione della directory dei
robot e del vincolo di integrità delle statistiche in `summary.js`.
Usando il solo modello sorgente con il vincolo vuoto, il riquadro delle
statistiche rifiuta il caricamento. Conservare il controllo di integrità
anche nelle prove locali.
