# Revisione del portale pubblico

## Perimetro e metodo

Prima rilevazione del 27 dicembre 2026 su [Pages](https://colazeta.github.io/italian-anti-mafia-whitelist/). La radice apriva il registro. Sono stati aperti in Chromium i 12 percorsi sotto elencati, nelle 11 larghezze 320, 360, 390, 430, 768, 1024, 1280, 1366, 1440, 1920 e 2560 px e a 844 × 390. Sono state acquisite schermate a 320, 390, 844 e 1440 px. La revisione riguarda modelli di pagina e percorsi, non ogni combinazione di parametri e record. Il monitor remoto non ha risposto entro l’attesa del browser. La vista di riserva non dimostra uno stato negativo della fonte.

Per ogni percorso la valutazione manuale considera cinque dimensioni. In **UX** si verificano riconoscibilità dello scopo, accesso al compito principale, leggibilità dei risultati, chiarezza di fonte e unità, ritorno al contesto. In **mobile** si verificano testata, comandi tattili, righe e testi, primo risultato, uso in orizzontale. In **desktop** si verificano uso della larghezza, densità, allineamento, visibilità dei comandi e gerarchia. Per ciascuna dimensione si assegnano 20 punti se la funzione risulta chiara e diretta, 10 se richiede una ricerca o presenta un ostacolo aggirabile, 0 se manca o è inaccessibile. Ogni cella indica il totale delle cinque cifre in ordine, moltiplicato per 10. Sono giudizi iniziali da ripetere sul rilascio, senza assimilare assenza di overflow, superamento di axe o una misura Lighthouse alla qualità complessiva.

| Percorso | UX | Mobile | Desktop | Evidenza iniziale e verifica residua |
| --- | --- | --- | --- | --- |
| [Registro](https://colazeta.github.io/italian-anti-mafia-whitelist/#registry) | 80 · 12212 | 80 · 12221 | 80 · 21221 | P1. Indice nominativo richiesto subito, conteggio compatto ambiguo, titolo mobile generico. Verificare anche la tastiera nella scheda. |
| [Società](https://colazeta.github.io/italian-anti-mafia-whitelist/#societa) | 70 · 11212 | 80 · 12221 | 80 · 21221 | P2. Perimetro diverso dal registro, ricerca e filtro di fonte da rendere condivisibili su richiesta. |
| [Prefetture](https://colazeta.github.io/italian-anti-mafia-whitelist/#prefectures) | 80 · 12212 | 80 · 12221 | 80 · 21221 | P1. La regione è testo libero, il ruolo delle date è spiegato a fondo pagina. Verificare fonti, lacune e righe espanse. |
| [Statistiche](https://colazeta.github.io/italian-anti-mafia-whitelist/#statistics) | 70 · 21121 | 70 · 22111 | 80 · 21221 | P1. Perimetro storico, download nominale da 113 MB e confronto limitato. Verificare denominatori e tabelle. |
| [Storico](https://colazeta.github.io/italian-anti-mafia-whitelist/#history) | 70 · 21121 | 70 · 22111 | 70 · 21121 | P1. Download nominale all’apertura. Alcune colonne scorrono a 768 px. Verificare periodo e assenza di edizioni confrontabili. |
| [Archivio](https://colazeta.github.io/italian-anti-mafia-whitelist/#archive) | 70 · 21211 | 60 · 22101 | 70 · 21121 | P1. Ingresso da Fonti su telefono, filtri prima di ogni risultato. Distinguere le righe storiche dalle posizioni nazionali. |
| [Monitor](https://colazeta.github.io/italian-anti-mafia-whitelist/#robots) | 60 · 21111 | 70 · 22111 | 60 · 11121 | P1. Rapporto remoto indisponibile nel campione. Azione di riga oltre la larghezza iniziale a 768–1024 px. Ripetere con rapporto valido. |
| [Tempi elettorali](https://colazeta.github.io/italian-anti-mafia-whitelist/#electoral) | 70 · 21121 | 70 · 22111 | 80 · 21221 | P2. Indicatore autonomo in navigazione primaria. Conservare il limite sull’interpretazione della graduatoria. |
| [Metodo](https://colazeta.github.io/italian-anti-mafia-whitelist/#method) | 80 · 21221 | 80 · 22211 | 70 · 21121 | P2. Fonti e controlli nella stessa pagina. Verificare provenienza e testi lunghi. |
| [Qualità](https://colazeta.github.io/italian-anti-mafia-whitelist/#quality) | 60 · 11121 | 60 · 12111 | 70 · 21121 | P1. L’ancora punta alla nota estesa, il bilancio è più in basso. Verificare che gli errori non suggeriscano una copertura nulla. |
| [Taranto](https://colazeta.github.io/italian-anti-mafia-whitelist/#taranto) | 70 · 11221 | 70 · 12211 | 80 · 21221 | P3. Titolo in parte sotto la testata dopo il cambio di formato. P2. Ritorno al territorio lontano dal confronto. |
| [Privacy](https://colazeta.github.io/italian-anti-mafia-whitelist/#privacy) | 80 · 22211 | 80 · 22211 | 70 · 11221 | P2. Informativa provvisoria, identità da confermare e tempi di conservazione da definire dal titolare. Conservare il canale di rettifica. |
| [Panoramica](https://colazeta.github.io/italian-anti-mafia-whitelist/#overview) | — | — | — | Nuova. Verificare pubblicazione con dati del rilascio, stati senza dati e riconciliazione territoriale. |

## Componenti e stati

Il documento unico contiene testata, selettore del tema, navigazione primaria, menu mobile, contenuto, messaggi di stato, dettaglio storico e modali. I modelli condivisi comprendono ricerca, selettore territoriale, filtri, ordinamento, paginazione, esportazioni, elenchi, tabelle, grafici, documenti e riferimenti. Il registro e le società accettano il suffisso di autorità. Il fascicolo ha tre schede, le posizioni minimizzate si aprono in linea. Le Prefetture hanno elenco, espansione, fonti, controlli per regime e confronti locali. Qualità è un approfondimento di Metodo. Taranto è un confronto documentale. Archivio e Storico rispondono a domande diverse. Nessun doppione funzionale accertato da ritirare. Restano da verificare sistematicamente gli stati di errore, caricamento, insieme vuoto, tastiera, contrasto scuro, zoom e tecnologie assistive per ciascun modello.

## Registro delle iterazioni

| Data | Superficie | Verifiche e stato | Pubblicazione |
| --- | --- | --- | --- |
| 27/12/2026 | Navigazione e superfici condivise. Nuova Panoramica e filtro regionale | Base 5c11754, ramo feature/portal-navigation-coverage. Su Chromium 1440 × 900 le righe complete passano da 12 a 14 in Registro e da 10 a 12 in Prefetture. A 390 × 844 restano 9 e 10. Lo script public_overview.cjs controlla il bilancio, la ricerca e il ritorno. | Da verificare per revisione e percorso. |
| 29/12/2026 | Registro, selezione della Prefettura, date e fascicolo | Base `0b47e51`. Confronto sui medesimi dati pubblici descritto sotto. | Verifica locale. Ripetere sullo SHA distribuito. |

Prima di contrassegnare una riga come verificata, associare PR, SHA di integrazione, CI, pubblicazione e percorso esercitato sulla revisione distribuita. Tenere separati i dati di laboratorio, i dati di campo e la revisione umana. P0 riguarda interruzioni o dati errati, P1 l’uso, P2 l’organizzazione, P3 la resa responsive, P4 la rifinitura, P5 le estensioni. Un errore di rete isolato non prova una regressione in produzione.

## Registro del 29 dicembre 2026

La barra di paginazione distingue le righe visibili dalle presenze rappresentate, anche dopo i filtri.
Nella prova su `#registry` le 79.728 schede e i 35 gruppi formano 79.763 righe compatte.
I gruppi rappresentano 5.360 presenze minimizzate, quindi il totale è 85.088 presenze.
Il numero di imprese distinte resta indeterminato. La prova usa il JSON pubblico
`companies.json` di 22.238.078 byte con SHA-256 `9979542168bc86255434b5813adc9afc1db81d6de8840666e505d1a68847f8fc`.
I test calcolano i conteggi da `companies.json`, `minime.json` e `presenze.json` della build.

| Prova su Chromium 156 | Prima | Dopo in locale |
| --- | --- | --- |
| Unità e totale delle presenze accanto alla pagina iniziale | 0/6 | 6/6 |
| Invio dalla ricerca con indicatore di focus visibile sui risultati | 0/6 | 6/6 |
| Escape con testo nel selettore, chiusura e ritorno visibile al pulsante | 0/6 | 6/6 |
| Esito del selettore in un’area di stato accessibile | 0/6 | 6/6 |
| Intervallo invertito segnalato sui due campi con possibilità di correzione senza azzeramento | 0/6 | 6/6 |
| Riga individuale collegata al dialogo e pulsante di chiusura coerente con il nome accessibile | 0/6 | 6/6 |
| Scorrimento orizzontale indesiderato della pagina | 0/6 | 0/6 |
| Righe complete nella prima schermata, per dimensione in ordine crescente | 6, 9, 9, 15, 11, 14 | 6, 9, 9, 15, 11, 14 |

Dimensioni in pixel CSS di 320 × 640, 360 × 800, 390 × 844, 768 × 1.024, 1.280 × 800 e 1.440 × 900.
La base è stata provata su Pages e la modifica sugli stessi dati con JS e CSS locali.
In entrambi i casi sono stati verificati ricerca locale, filtri, pagina successiva, scheda, collegamento alla fonte,
espansione dei gruppi, ritorno dalla Prefettura e CSV filtrato su Savona con 134 righe e identificativi corrispondenti.
Il JSON nazionale è stato scaricato una volta per versione e il collegamento è stato verificato a ogni larghezza.
La ricerca non ha avviato richieste aggiuntive. Nessun caricamento dell’archivio storico nel percorso provato.

Su HTTP locale sono stati provati anche i due temi alle sei larghezze. Nei 12 casi successivi alla modifica il controllo
dei nomi accessibili ha trovato zero pulsanti privi di nome nel registro e nei dialoghi esaminati.
In tema chiaro il contrasto fra contorno di focus e sfondo passa da 1,93 a 9,12 sui due comandi di chiusura
e da 1,96 a 9,29 sulla scelta della Prefettura. Il contorno dei risultati raggiunge 9,12 in tema chiaro e 11,14 in tema scuro.
Il rapporto minimo misurato sui testi modificati è 6,63. Sono rapporti di luminanza dei colori CSS calcolati dal browser.
Restano da verificare lettori di schermo, zoom e altri motori prima di un giudizio di conformità WCAG.

Su Chromium Headless Shell 140 con Playwright 1.55, dopo Invio e Maiusc+Tab, il campo di ricerca fisso
copriva il centro dei comandi Stato, Cerca Prefettura e Prefettura a 320, 360 e 390 px.
Riportando in vista il controllo che riceve il focus, i casi di sovrapposizione scendono da 9/9 a 0/9.
Il test usa l’elemento al centro del comando, il focus effettivo e la presenza del contorno.

### Prestazioni e ripetizione

Su server HTTP locale, con cache disabilitata e contesto nuovo, alternare base e modifica tre volte per ciascuna dimensione.
Misurare da inizio navigazione alla prima inserzione di `#pos-list details` con `MutationObserver`.
Sommare `decodedBodySize` delle voci Navigation e Resource Timing per HTML, JS, CSS e JSON.
Per la ricerca misurare la durata sincrona di ciascun evento `input` digitando «savona» un carattere alla volta e azzerando il campo.
Il 95° percentile usa il rango superiore. Durante questa misura era attiva anche la suite di accettazione sullo stesso computer.
I tempi descrivono il campione di laboratorio. Non consentono di attribuire le variazioni di latenza al solo codice o di prevedere i tempi di produzione.

| Misura locale | Prima | Dopo |
| --- | --- | --- |
| Prima riga, mediana e 95° percentile su 18 aperture per versione | 1.586,5 e 2.136 ms | 1.668,5 e 1.935 ms |
| Ricerca, mediana e 95° percentile su 126 eventi per versione | 8 e 64 ms | 8 e 72 ms |
| HTML, JS, CSS e JSON fino a 768 px, 11 risorse | 22.711.416 byte | 22.714.880 byte |
| Stesse risorse a 1.280 e 1.440 px, 12 con il catalogo territoriale | 22.809.852 byte | 22.813.316 byte |

L’aumento di 3.464 byte riguarda JS e CSS. Resta il costo iniziale dell’indice nazionale.
Con gli artefatti della build pubblica serviti da `public-site` eseguire `node tests/public_snapshot_browser.cjs` e
`node tests/companies_browser.cjs`. Il primo riusa il registro caricato per verificare le sei larghezze senza ulteriori download.
Ripetere la verifica sul dominio Pages dopo la distribuzione, confrontando i conteggi con gli artefatti di quella revisione.

## Avvio e ricerca nel registro nazionale · 29 dicembre 2026

Il profilo di avvio ha indicato due costi principali, la preparazione delle
stringhe di ricerca e i confronti per l’ordinamento. Su 79.728 schede,
52.767 ripetono esattamente il nome nella grafia originale. Il browser
ora indicizza la stringa una sola volta e mantiene intatti i due valori
per la scheda e il CSV. Le cifre si cercano solo nei campi originali.
Se l’ultima parola numerica acquisisce una lettera, il registro riparte
dall’insieme completo dei risultati ammessi dai filtri. Per esempio,
`12` esclude una denominazione sintetica come «X A 1 2 B», mentre
`12b` può trovarla anche quando la lettera viene aggiunta digitando.
Le sezioni usano i numeri romani effettivamente presenti nella scheda.
Le presenze minimizzate mantengono lo stesso peso nei conteggi. La mappa
per spostarsi tra le schede serve solo negli ordinamenti in cui gruppi e
schede possono essere intercalati.

Le iniziali ASCII dividono le schede in gruppi di lavoro. Lo stesso
confronto italiano con numeri, autorità e identificativo ordina ciascun
gruppo, controlla i confini e inserisce gli altri nomi. In caso di
sovrapposizione o parità tra gruppi si riparte dall’ordine originale con
l’ordinamento stabile completo. La suite verifica parità con accenti,
alias, cifre separate dalla punteggiatura e passaggio tra schede e
presenze minimizzate in entrambi i versi.

### Prova appaiata riproducibile

Usare una build locale completa di *Public retro portal* sulla stessa
selezione, incluso il catalogo territoriale generato. Servirla su HTTP
locale con `public-site` come radice. Dalla radice del repository, con
Playwright e Chromium della suite già disponibili, eseguire in Bash

```bash
base=$(mktemp)
git show 04fa147:public-site/companies.js > "$base"
BASELINE_COMPANIES_JS="$base" PUBLIC_SITE_URL=http://127.0.0.1:8765/ node tests/registry_performance.cjs
```

Il test usa solo il server locale e sostituisce in memoria il singolo
script per entrambe le versioni. Tre ripetizioni per ciascuna larghezza,
ordine alternato, nuovo contesto e cache disattivata a ogni apertura.
Ogni coppia confronta i risultati iniziali e quelli di 15 eventi di
ricerca con testo progressivo, punteggiatura, sezioni, esito vuoto e
azzeramento. Una coppia confronta anche l’intero CSV ordinato fuori
dalla finestra di misura. I file temporanei scaricati vengono eliminati.
Il rapporto contiene solo aggregati e impronte degli ingressi.

La prima scheda è l’inserimento di `#pos-list details` nel DOM.
Due chiamate consecutive a `requestAnimationFrame` stimano quando la
pagina ha avuto occasione di mostrare l’aggiornamento. La memoria è
l’heap JavaScript dopo la sequenza e il recupero forzato della memoria
inutilizzata. Il rallentamento CPU di Chromium non simula né la rete
mobile né le caratteristiche di un dispositivo specifico. La prova
richiede equivalenza dei risultati e dei download. I tempi dipendono
dalla macchina e dal carico concorrente.

### Risultato locale con 85.088 presenze

Confronto con `04fa147` su Chromium Headless Shell 140.0.7339.16 e
Playwright 1.55. L’indice ha 22.238.078 byte e impronta SHA-256
`9979542168bc86255434b5813adc9afc1db81d6de8840666e505d1a68847f8fc`.
Le misure sono indipendenti dalla prova di accessibilità precedente,
che aveva una sequenza di ricerca diversa. Le colonne prima e dopo
riportano mediana e 95° percentile. La variazione è la mediana delle
differenze appaiate. L’ultima colonna conta le coppie migliorate sul totale.

| CPU | Misura | Prima | Dopo | Variazione appaiata | Migliorate |
| --- | --- | ---: | ---: | ---: | ---: |
| Normale | Prima scheda, ms | 1.486 / 2.022 | 1.147 / 1.538 | −288 | 16/18 |
| Normale | Prima scheda dopo due frame, ms | 1.492,5 / 2.029 | 1.152 / 1.544 | −288 | 16/18 |
| Normale | Ricerca sincrona, ms | 21 / 77 | 6,5 / 42 | −9 | 239/270 |
| Normale | Ricerca dopo due frame, ms | 33 / 90 | 33 / 52 | −4 | 180/270 |
| Normale | Heap JavaScript, KiB | 40.053 / 40.420 | 35.713 / 36.079 | −4.338 | 18/18 |
| Rallentata 4× | Prima scheda, ms | 7.603 / 9.069 | 5.983 / 7.915 | −1.661 | 16/18 |
| Rallentata 4× | Prima scheda dopo due frame, ms | 7.638 / 9.106 | 6.019,5 / 7.953 | −1.654,5 | 16/18 |
| Rallentata 4× | Ricerca sincrona, ms | 111 / 588 | 40 / 231 | −43 | 237/270 |
| Rallentata 4× | Ricerca dopo due frame, ms | 172 / 646 | 105,5 / 309 | −39 | 206/270 |
| Rallentata 4× | Heap JavaScript, KiB | 40.052,5 / 40.422 | 35.716,5 / 36.116 | −4.336 | 18/18 |

Le 36 coppie di aperture e i 540 confronti dopo input hanno conservato
lo stesso contenuto visibile e gli stessi conteggi. Il CSV integrale ha
le stesse 79.728 schede nello stesso ordine. Restano 5.360 presenze
minimizzate. Le righe completamente visibili all’apertura sono 6, 9, 9,
15, 11 e 14 rispettivamente a 320, 360, 390, 768, 1.280 e 1.440 px.
Nessuno scorrimento orizzontale della pagina nei casi misurati.

Il costo aggiuntivo è di 3.651 byte di JavaScript. Le risorse HTML, JS,
CSS e JSON decodificate passano da 22.714.880 a 22.718.531 byte fino a
768 px e da 22.813.316 a 22.816.967 byte sui due schermi più grandi.
Il peso del download dei dati resta invariato. A CPU normale la mediana
della ricerca dopo due frame resta 33 ms. Per la verifica di rilascio
confrontare gli stessi percorsi su Pages e l’impronta dello script
`ea37504d6470ad12b9d00788020a4eb0bfe1926cabde452dd2fbd27bf3b92e32`.
