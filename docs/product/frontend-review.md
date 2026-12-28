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

Prima di contrassegnare una riga come verificata, associare PR, SHA di integrazione, CI, pubblicazione e percorso esercitato sulla revisione distribuita. Tenere separati i dati di laboratorio, i dati di campo e la revisione umana. P0 riguarda interruzioni o dati errati, P1 l’uso, P2 l’organizzazione, P3 la resa responsive, P4 la rifinitura, P5 le estensioni. Un errore di rete isolato non prova una regressione in produzione.
