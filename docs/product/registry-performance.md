# Avvio e ordinamento del registro nazionale

Per [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764)
e [#808](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/808).
Questo controllo di [Registro](public-portal.md) prosegue la
[misura del 29 dicembre](frontend-review.md#avvio-e-ricerca-nel-registro-nazionale--29-dicembre-2026)
di [#1016](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/1016).
La base è `afa7064`, comprensiva delle statistiche aggregate di
[#1035](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/1035).
Nessuna variazione al percorso delle statistiche, ai criteri di accesso o
ai prodotti scaricabili. Restano 85.088 presenze, 79.728 schede e 5.360
presenze minimizzate. Nell’elenco compatto le 35 aggregazioni portano
il totale visualizzato a 79.763 righe.

## Preparazione dell’indice

Il browser prepara tutte le chiavi di ricerca all’apertura. Su questa
selezione 79.131 schede hanno una sola grafia utile alla ricerca. Per
quelle prive anche di annotazioni aggiuntive si normalizza il nome una
sola volta. La forma giuridica viene normalizzata una volta per valore.
Le varianti, le denominazioni precedenti e le annotazioni conservano
il percorso completo. Interrogazioni numeriche, parole con punteggiatura,
sezioni e identificativi di posizione mantengono le rispettive regole.
Il testo originale resta disponibile per la scheda e il CSV.

L’ordinamento iniziale usa al massimo sei caratteri ASCII per raggruppare
le schede da confrontare. Le cifre condividono un solo valore e chiudono
il prefisso, per lasciare il confronto dei numeri al collatore italiano.
Ogni prefisso occupa 30 bit. La chiave temporanea moltiplica il prefisso
per il numero delle schede e aggiunge l’indice di ingresso. Prima di
usarla si verifica che anche il limite superiore sia un intero esatto.

Il confronto italiano con sensibilità di base e ordinamento numerico
rimane decisivo dentro ogni gruppo e su tutti i confini. In caso di
parità o inversione fra gruppi si riparte dall’ingresso intatto con
l’ordinamento stabile completo. I nomi con prefisso esterno all’alfabeto
previsto e quelli mancanti vengono ordinati separatamente e inseriti con
ricerca binaria. Anche a parità di nome, Prefettura e codice si conserva
l’ordine d’ingresso. Nessun accorpamento di righe.

## Durante la consultazione

Con un solo termine sull’intero indice si leggono le chiavi nell’ordine
di creazione. Si riporta il risultato in ordine alfabetico mediante gli
indici interni. I filtri più stretti continuano a lavorare sulle righe
ammissibili. Le opzioni di forma e sezione vengono raccolte durante il
controllo iniziale. Se le serie selezionate cambiano o due grafie di
forma sono equivalenti per il collatore, le opzioni vengono ricalcolate
sulle schede ordinate.

Per data e Prefettura il browser confronta i valori distinti delle serie
e distribuisce le righe nei gruppi corrispondenti. Due etichette diverse
equivalenti per il collatore condividono il gruppo. L’ordine in ciascun
gruppo rimane stabile anche nella direzione inversa. Le posizioni
minimizzate mantengono il proprio peso nella paginazione. L’esportazione
continua a includere le sole schede filtrate, in ordine di nome.

## Prove riproducibili

Usare una build locale completa di *Public retro portal* con il catalogo
territoriale generato. Servire `public-site` su HTTP locale e usare
Playwright e Chromium già disponibili per la suite del portale.

```bash
export PUBLIC_SITE_URL=http://127.0.0.1:8765/
base=$(mktemp)
git show afa7064:public-site/companies.js > "$base"
BASELINE_COMPANIES_JS="$base" node tests/registry_performance.cjs
node tests/registry_index.cjs
node tests/companies_browser.cjs
node tests/public_snapshot_browser.cjs
```

La [prova appaiata](../../tests/registry_performance.cjs) cambia solo
`companies.js` tra le due aperture. Alterna l’ordine delle versioni e
usa contesti nuovi con cache disattivata a 320, 360, 390, 768, 1.280 e
1.440 px. Per ogni coppia confronta le risorse, il numero di righe
visibili e il contenuto dei risultati dopo l’apertura, 15 input e sei
cambi di ordinamento. I tempi di riordino comprendono le quattro
direzioni per data e Prefettura. Il ritorno all’ordine alfabetico
e la sua inversione vengono verificati separatamente. Una coppia
verifica tutti i byte del CSV e il numero delle righe, fuori dalle misure.

La prima schermata è stimata dopo due chiamate consecutive a
`requestAnimationFrame` dall’inserimento della prima scheda. Il tempo
dopo il download parte da `responseEnd` di `companies.json` e include
lettura, preparazione e resa della pagina. È tempo trascorso, comprensivo
delle pause. Per i comandi si misurano sia l’elaborazione sincrona
dell’evento sia il tempo fino al secondo frame. L’heap JavaScript è
misurato a fine sequenza dopo recupero forzato della memoria inutilizzata.
La simulazione CPU 4× non riproduce una rete mobile o un telefono specifico.

Il job `build` del portale esegue la [prova con dati sintetici](../../tests/registry_index.cjs) prima della distribuzione. La prova percorre
le 324 pagine di sei ordinamenti su 5.316 posizioni e confronta ogni
sequenza con l’ordinamento stabile diretto di Chromium. Include parità
fra grafie diverse, prefissi lunghi identici, accenti, punteggiatura,
numeri e nomi assenti. Verifica 17 ricerche e sei casi di rifiuto per
campi non validi. La prova locale e la suite `companies_browser.cjs`
sono passate. Un controllo locale aggiuntivo ha confrontato in memoria
le 79.728 schede prima e dopo, con parità di ordine, riferimento alla
scheda, sezioni, termini separati da spazi e varianti compatte per tutte
le righe. La proiezione in ingresso è rimasta invariata.

## Misure locali del 29 dicembre 2026

Chromium Headless Shell 140.0.7339.16, Playwright 1.55.0, origine HTTP
locale. L’indice in entrambe le versioni ha 22.238.078 byte e SHA-256
`9979542168bc86255434b5813adc9afc1db81d6de8840666e505d1a68847f8fc`.
I file `presenze.json` e `minime.json` hanno rispettivamente 86.008
e 11.321 byte. L’unico incremento riguarda `companies.js`, da 73.590
a 76.605 byte. Il CSV integrale delle 79.728 schede è identico byte
per byte. Nessuna osservazione scartata. Ogni coppia di numeri indica
mediana e 95° percentile con arrotondamento del rango per eccesso.

### Primo giro con i caratteri del sistema

Un giro sulle sei larghezze con carico concorrente variabile. I tempi
sono in millisecondi. Con sei coppie il 95° percentile è il massimo
osservato. La prima ricerca è inclusa anche nella sequenza dei 15 input.

| CPU | Misura | Coppie | Prima | Dopo |
|---|---|---:|---:|---:|
| Normale | Prima schermata | 6 | 1.639 / 2.747 | 1.332 / 2.367 |
| Normale | Dopo il download | 6 | 1.153,5 / 1.559 | 859,5 / 1.469 |
| Normale | Primo input sincrono | 6 | 46,5 / 52 | 21 / 94 |
| Normale | Ricerca sincrona | 90 | 10 / 52 | 8 / 47 |
| Normale | Ricerca dopo due frame | 90 | 163,5 / 374 | 132 / 314 |
| Normale | Riordino sincrono | 24 | 151,5 / 212 | 27 / 61 |
| 4× | Prima schermata | 6 | 8.933 / 9.670 | 7.500,5 / 9.181 |
| 4× | Dopo il download | 6 | 6.644 / 7.389 | 5.341,5 / 5.917 |
| 4× | Primo input sincrono | 6 | 163,5 / 189 | 147 / 219 |
| 4× | Ricerca sincrona | 90 | 63 / 395 | 47 / 279 |
| 4× | Ricerca dopo due frame | 90 | 1.186,5 / 2.956 | 1.658 / 3.439 |
| 4× | Riordino sincrono | 24 | 1.114,5 / 1.542 | 164,5 / 335 |

In questo giro migliorano 12 aperture su 12 dopo il download e 48
riordinamenti sincroni su 48. Il massimo del primo input aumenta in
entrambi i profili. A CPU 4× peggiora il tempo fino al secondo frame
durante la ricerca, con 42 miglioramenti su 90. Tenere separata questa
misura dal controllo seguente, che usa una configurazione diversa dei
caratteri. Le righe visibili sono 6, 9, 10, 15, 12 e 14 prima e dopo.

### Due giri con i caratteri di riferimento

Per riprodurre questo confronto impostare `REGISTRY_ROUNDS=2` prima
del comando appaiato. La configurazione Fontconfig del controllo
precedente esclude i caratteri aggiuntivi della macchina in
`/usr/share/fonts/openai-sans/`. Si usa la stessa configurazione per
entrambe le versioni. Il secondo giro inverte l’ordine delle versioni
per ogni larghezza. Le 24 coppie hanno dato gli stessi risultati in
528 confronti del contenuto e dei conteggi. Le righe visibili sono
6, 9, 9, 15, 11 e 14 prima e dopo.

Le misure sono in millisecondi salvo la memoria, indicata in KiB.
La variazione è la mediana delle singole differenze appaiate.
La colonna delle diminuzioni conta solo i valori strettamente inferiori.

| CPU | Misura | Coppie | Prima | Dopo | Variazione appaiata | Diminuzioni |
|---|---|---:|---:|---:|---:|---:|
| Normale | Prima scheda nel DOM | 12 | 1.503 / 2.413 | 1.271 / 2.251 | −431 | 10 |
| Normale | Prima schermata | 12 | 1.510 / 2.418 | 1.277,5 / 2.277 | −426,5 | 10 |
| Normale | Dopo il download | 12 | 1.017 / 1.645 | 856,5 / 1.206 | −289,5 | 11 |
| Normale | Primo input sincrono | 12 | 27 / 72 | 19,5 / 337 | −8,5 | 10 |
| Normale | Primo input dopo due frame | 12 | 46,5 / 91 | 29,5 / 369 | −13 | 10 |
| Normale | Ricerca sincrona | 180 | 8,5 / 60 | 8 / 57 | 0 | 85 |
| Normale | Ricerca dopo due frame | 180 | 33 / 90 | 32 / 71 | 0 | 88 |
| Normale | Riordino sincrono | 48 | 140 / 239 | 29,5 / 49 | −110 | 47 |
| Normale | Riordino dopo due frame | 48 | 151 / 248 | 40 / 63 | −109,5 | 47 |
| Normale | Heap JavaScript, KiB | 12 | 35.720 / 36.119 | 35.788,5 / 36.187 | +66,5 | 0 |
| 4× | Prima scheda nel DOM | 12 | 6.841,5 / 9.035 | 5.412 / 8.733 | −1.353,5 | 11 |
| 4× | Prima schermata | 12 | 6.897,5 / 9.101 | 5.457 / 8.784 | −1.324,5 | 11 |
| 4× | Dopo il download | 12 | 5.308,5 / 7.820 | 3.846 / 5.997 | −1.618,5 | 12 |
| 4× | Primo input sincrono | 12 | 184 / 330 | 145 / 350 | −33,5 | 9 |
| 4× | Primo input dopo due frame | 12 | 270 / 711 | 250 / 538 | −19,5 | 6 |
| 4× | Ricerca sincrona | 180 | 45,5 / 299 | 41,5 / 283 | −5 | 110 |
| 4× | Ricerca dopo due frame | 180 | 119,5 / 426 | 115 / 389 | −17 | 107 |
| 4× | Riordino sincrono | 48 | 784 / 1.141 | 149,5 / 201 | −617,5 | 48 |
| 4× | Riordino dopo due frame | 48 | 843,5 / 1.323 | 217 / 371 | −606,5 | 48 |
| 4× | Heap JavaScript, KiB | 12 | 35.721 / 36.125 | 35.791 / 36.184 | +69,5 | 0 |

Il peso complessivo decodificato di HTML, CSS, JS e JSON passa da
22.723.698 a 22.726.713 byte alle quattro larghezze minori e da
22.822.134 a 22.825.149 byte nelle altre due. Il catalogo territoriale
è richiesto solo nelle due maggiori. Si osserva un incremento mediano
della memoria dopo la sequenza di circa 67–70 KiB.

### Controllo del primo input

Con 12 coppie il 95° percentile è il massimo. Nel controllo principale,
a CPU normale, un primo input ha richiesto 337 ms. Per riscontrare il
picco è stata ripetuta a parte la stessa apertura alternata con il solo
primo input, senza ordini successivi o esportazione. Quattro giri sulle
sei larghezze, CPU normale, 24 coppie, nessuna esclusione.

| Misura in ms | Prima | Dopo | Variazione appaiata | Diminuzioni |
|---|---:|---:|---:|---:|
| Prima schermata | 1.268,5 / 1.722 | 973,5 / 1.415 | −238,5 | 19/24 |
| Dopo il download | 941 / 1.197 | 648 / 918 | −246,5 | 23/24 |
| Primo input sincrono | 26 / 37 | 23 / 34 | −5,5 | 16/24 |
| Primo input dopo due frame | 39 / 64 | 36,5 / 65 | −3,5 | 14/24 |

Il massimo sincrono è stato 45 ms prima e 41 ms dopo. Il picco
iniziale resta nel rapporto. Questi campioni non consentono di
attribuirgli una causa certa né di garantire una latenza massima
su dispositivi reali.

Per ripetere il controllo supplementare sul primo input nella stessa
build locale, mantenere il percorso dello script di base.

```bash
REGISTRY_FIRST_ONLY=1 REGISTRY_ROUNDS=4 BASELINE_COMPANIES_JS="$base" node tests/registry_performance.cjs
```

## Verifiche d’uso

Alle sei larghezze, la verifica sul registro completo ha incluso la
ricerca senza richieste aggiuntive, l’assenza di risultati e il
ripristino, l’intervallo di date invertito e la correzione, la
paginazione, la scelta della Prefettura da tastiera, la scheda,
il ritorno dal territorio e il collegamento alla fonte. La verifica
su Savona ha ritrovato le 134 righe con identificativi corrispondenti
nel CSV filtrato e le 29 domande nel gruppo minimizzato. Nessun
caricamento dell’archivio storico nel percorso provato.

Nei due temi alle sei larghezze, zero pulsanti privi di nome accessibile
e nessuna eccedenza orizzontale nei casi provati. Il centro del controllo
con focus è rimasto visibile sui risultati, nella scelta della Prefettura,
nel fascicolo e al ritorno dopo Escape. Fra i testi controllati, il minimo
rapporto di luminanza dei colori CSS calcolati è 6,63:1. Fra i contorni
di focus controllati sui risultati, sulla scelta e sulla chiusura del
fascicolo è 9,12:1. La verifica riguarda questi criteri specifici di
WCAG 2.2 AA in Chromium. Restano da provare altri motori, zoom e lettori
di schermo. L’esito locale non certifica la distribuzione su Pages.

Sono passati anche i 63 test Python su indice, registro e ripristino
dei prodotti pubblici. La suite `public_snapshot_browser.cjs` è passata
senza modifiche, comprese le statistiche aggregate. I due riscontri
del monitor esterno sono stati serviti da copie locali già disponibili.
Le 26 schermate di prova sono rimaste nella cartella temporanea,
rimossa alla chiusura.

### Riscontro finale in parallelo alla suite completa

Un giro aggiuntivo ha verificato entrambe le modalità del programma di
misura. A differenza della misura principale, durante questa prova era
attiva anche la suite Chromium del portale. Sono riportati separatamente
i valori di avvio e primo input sulle sei coppie di ciascuna modalità,
in millisecondi, senza esclusioni.

| Modalità | CPU | Misura | Prima | Dopo |
|---|---|---|---:|---:|
| Solo primo input | Normale | Prima schermata | 1.656,5 / 1.895 | 1.056 / 1.500 |
| Solo primo input | Normale | Primo input sincrono | 39 / 45 | 26,5 / 133 |
| Completa | Normale | Prima schermata | 1.387 / 1.709 | 1.194,5 / 1.779 |
| Completa | Normale | Primo input sincrono | 38 / 49 | 20,5 / 219 |
| Completa | 4× | Prima schermata | 6.793 / 9.239 | 4.991 / 5.789 |
| Completa | 4× | Primo input sincrono | 209,5 / 360 | 118,5 / 222 |

Con carico concorrente si osservano ancora picchi sul primo input a CPU
normale. Il tempo dopo il download diminuisce in tutte le 18 coppie.
Nel giro completo i 48 riordini sincroni migliorano tutti e il CSV
coincide ancora integralmente. Verificare su Pages la revisione, le
dimensioni, i due percorsi di consultazione, i filtri e i download.
Per ritirare la modifica basta ripristinare lo script con una PR
verificata. Nessun prodotto dati da rigenerare.
