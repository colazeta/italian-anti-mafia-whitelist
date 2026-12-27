# Estensione delle presenze documentali del 26 dicembre 2026

Il registro passa da 81.319 a **83.152 presenze** in 184 serie. L’incremento di 1.833 riguarda solo gruppi senza dati identificativi. Restano 47.585 schede societarie. Le presenze minimizzate passano da 33.734 a 35.567. Il selettore storico rimane invariato.

Le 106 autorità comprendono 74 con dati nell’archivio nominativo, 29 con soli conteggi documentali e 3 con sole schede societarie. Tra le 29, sette hanno presenze pubblicate per entrambi i ruoli. Ogni gruppo resta parziale. Le presenze si contano per elenco e possono riferirsi alla stessa impresa.

## Confronti ammessi

| Autorità | Prima | Iscrizioni riportate | Domande documentate | Aumento |
| --- | ---: | ---: | ---: | ---: |
| Latina | 202 | 41 | 202 | +41 |
| Mantova | 44 | 222 | 44 | +222 |
| Novara | 244 | 10 | 244 | +10 |
| Ragusa | 42 | 209 | 42 | +209 |
| Salerno | 215 | 696 | 352 | +833 |
| Sondrio | 27 | 132 | 27 | +132 |
| Varese | 79 | 199 | — | +120 |
| Vicenza | 91 | 266 | 91 | +266 |

Il trattino indica un gruppo non pubblicato. Le date indicano la consultazione delle fonti. Una domanda non prova l’iscrizione o la pendenza della pratica.

## Originali e riconciliazione

Il [controllo delle fonti esterne](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51959023186/job/160647803062) ha riletto 166 acquisizioni archiviate, compresi gli indici e le ripetizioni di verifica.

- A Salerno le dieci sezioni contengono 3.661 occorrenze. Ne restano 696 dopo aver escluso 2.138 occorrenze e ricondotto 827 ripetizioni alla medesima iscrizione. Delle 2.119 righe in 53 pagine, 696 corrispondono a iscrizioni già contate, 352 documentano la prima domanda con il campo «Stato attuale» vuoto e 1.071 restano fuori.
- A Sondrio 228 delle 394 righe concordano e descrivono 132 iscrizioni. Confermate le 27 domande su 34.
- A Varese 416 delle 628 righe concordano, di cui 217 sono ripetizioni. Le 199 iscrizioni includono le 79 della prima sezione.

Il [confronto dei fogli](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51959544116/job/160649426035) misura le righe lette e le esclusioni per ciascun ruolo.

- A Mantova su 757 righe, 682 presentano almeno una delle date di iscrizione o scadenza, 72 una nuova istanza con istruttoria datata e tre restano fuori da entrambi i gruppi. Escluse le 104 scadenze calcolate con formule.
- A Vicenza le 1.201 occorrenze esaminate comprendono 266 iscrizioni ammesse, 168 ripetizioni e 767 esclusioni. Dove mancano identificativi nelle domande il nome può solo impedire un abbinamento.
- A Terni restano 383 iscrizioni. Le 16 righe di istruttoria non provano il ruolo di prima istanza.
- A [Latina](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51960021411/job/160650930971) sono stati confrontati i dieci blocchi del documento Word. Le due letture coincidono su 857 righe di griglia su 919, incluse intestazioni e righe vuote. Delle 85 righe ammesse, 44 ripetono un’iscrizione presente in altri settori. Riconfermate le 202 domande del 25 dicembre.
- A [Novara](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51960419292/job/160652169695) le due griglie hanno 380 e 246 righe fisiche comprese le intestazioni e le righe vuote. Dei 239 casi con date leggibili e colonne accessorie vuote restano 26 righe dopo i controlli di identità e sovrapposizione, di cui 16 ripetizioni. Restano invariate le 244 domande verificate il 21 dicembre.

Il [controllo di Ragusa](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51962387083/job/160658368847) ha riletto le dieci sezioni e il PDF delle 42 domande. Su 657 occorrenze settoriali, 257 restano escluse e 191 ripetono un’iscrizione già ammessa. La [prima lettura](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51961711090/job/160656233670) riconosceva quattro intestazioni e 14 iscrizioni. La verifica delle intestazioni su più righe ha confermato le cinque colonne in tutte le sezioni, con due lettori. Concordano 656 righe su 657. Le 209 iscrizioni comprendono tutte le 14 già verificate. Le date delle due osservazioni restano distinte.

## Riproduzione

Nel flusso [External source review](../../.github/workflows/external-source-review.yml), scegliere `depth` per le due acquisizioni delle fonti esterne o `workbooks` per le coppie di file e i documenti congiunti. I lettori lavorano in un processo privo di credenziali. Il controllo non pubblica dati. Le [decisioni di proiezione](../../src/white_list_archive/publishing/documentary_depth.py) selezionano ogni insieme di gruppi in blocco e mantengono le chiavi e le date dei gruppi rimasti invariati.

Per le iscrizioni di Ragusa e per Salerno l’impronta di ciascun gruppo è lo SHA-256 della concatenazione ASCII delle impronte esadecimali in ordine di settore o di pagina. A Varese l’impronta è sul contenuto concordante fra le due serie di PDF, comprese intestazioni e sezioni. Per Sondrio e per i file ministeriali si usa l’impronta dei byte. Il [registro delle acquisizioni esterne](../../scripts/depth_receipts.json) identifica le copie e le ricevute, senza contenuti individuali.

## Copertura documentale delle 29 autorità

La [versione precedente](registry-review-2026-12-26.md) riportava 5.859 presenze documentali. La nuova selezione ne conta 7.692. I giorni si riferiscono a dicembre 2026. Per i gruppi ampliati la tabella indica il giorno dell’osservazione per ruolo. Le verifiche successive non riscrivono le date delle domande già documentate.

| Autorità e riscontro | Giorno | Presenze ammesse | Verifica da completare |
| --- | ---: | --- | --- |
| [Isernia](isernia-observations-2026-12-26.md) | 26 | 42 iscrizioni | Solo 83 righe riconducibili alle intestazioni confermate. Verificare le altre griglie e la [fonte corrente delle domande](../sources/pending-source-reviews-2026-12-26.md). |
| [La Spezia](la-spezia-applications-2026-12-26.md) | 26 | 13 domande | Tutte le righe della tabella delle domande sono incluse. Per le iscritte restano da riesaminare 32 righe e da acquisire la ricevuta indipendente della serie. |
| [Latina](latina-applications-2026-12-25.md) | 26 e 25 | 41 iscrizioni e 202 domande | Verificare le colonne non attribuite e le righe per cui le letture del documento Word divergono. |
| [Livorno](../sources/livorno-pavia-directory-2026-12-26.md) | 21 | 155 iscrizioni | Il controllo usa la dicitura «iscritta» e la scadenza. Separare le domande dagli aggiornamenti nello stesso PDF e controllare le ripetizioni. |
| [Mantova](mantova-applications-2026-12-26.md) | 26 | 222 iscrizioni e 44 domande | Restano escluse le date calcolate, le note ambigue e le chiavi discordanti. |
| [Massa-Carrara](../sources/massa-carrara-directory-2026-12-26.md) | 21 | 130 iscrizioni | Il PDF usato per mappare i due ruoli ha un’impronta diversa. Ricontrollare i confini delle righe e distinguere le prime domande dagli aggiornamenti. |
| [Monza e della Brianza](monza-applications-2026-12-26.md) | 26 | 49 domande | Il PDF congiunto distingue iscrizione, prima domanda e permanenza. Verificare le iscrizioni e riesaminare le righe in cui manca il contorno di una cella. |
| [Novara](../sources/novara-rieti-directory-2026-12-13.md) | 26 e 21 | 10 iscrizioni e 244 domande | Riscontrare le occorrenze sovrapposte alle domande e le eventuali differenze tra foglio e PDF. |
| [Nuoro](../sources/pending-source-reviews-2026-12-26.md) | 21 | 285 iscrizioni | Individuare una fonte corrente delle prime domande. La pagina storica risale al 2022 e la modulistica riguarda l’invio delle istanze. |
| [Pavia](../sources/livorno-pavia-directory-2026-12-26.md) | 21 | 219 iscrizioni | La verifica usa la scadenza. Controllare la pagina senza testo estratto su 39 e distinguere le prime domande dai rinnovi e dagli aggiornamenti. |
| [Ragusa](../../scripts/depth_ragusa.py) | 26 e 21 | 209 iscrizioni e 42 domande | Verificare le celle escluse per date, annotazioni o ripetizioni discordanti nei dieci settori. |
| [Reggio Calabria](first-edition-review.md) | 21 | 669 domande | Riscontrare separatamente le date di edizione dei due PDF e riesaminare gli esiti prima di includere le iscrizioni. |
| [Reggio Emilia](../sources/coverage-pairs-2026-12-13.md) | 21 | 1.000 iscrizioni | Distinguere le serie provinciali da quelle post-sisma. Verificare entrambi i ruoli per ciascun regime, anche quando condividono un allegato. |
| [Rieti](../sources/novara-rieti-directory-2026-12-13.md) | 21 | 277 domande | Verificare le intestazioni ripetute e la funzione delle colonne nei due fogli Excel prima di estendere la lettura alle iscritte. |
| [Rimini](../sources/pending-source-reviews-2026-12-26.md) | 21 | 426 iscrizioni | Evitare di sommare i dieci allegati all’elenco generale. Le 47 righe senza date recano un segno in «Aggiornamento in corso». Le prime domande restano da individuare. |
| [Rovigo](rovigo-observations-2026-12-26.md) | 26 | 285 iscrizioni | Le letture del documento Word si allineano omettendo una riga. L’elenco delle domande serve solo a verificare la coppia di originali. |
| [Salerno](external-observations-2026-12-26.md) | 26 | 696 iscrizioni e 352 domande | Mantenere separate le righe con stato non indicato. Riesaminare i conflitti di identità e le sezioni discordanti. |
| [Siena](siena-listings-2026-12-26.md) | 26 | 14 iscrizioni | Tre pagine escluse per discrepanze ai margini. Riconciliare anche le due letture delle 18 righe delle domande. |
| [Sondrio](external-observations-2026-12-26.md) | 26 | 132 iscrizioni e 27 domande | Restano righe fuori intestazione, scadenze non tipizzate e pratiche con note di aggiornamento. |
| [Teramo](first-edition-review.md) | 21 | 282 domande | Ricomporre le righe spezzate nei due PDF, controllare la data a margine e verificare separatamente le iscrizioni. |
| [Terni](../sources/terni-directory-2026-12-26.md) | 21 | 383 iscrizioni | Le 16 righe settoriali in istruttoria non dimostrano altrettante prime domande. Verificare ripetizioni e formule nelle dieci sezioni. |
| [Treviso](first-edition-review.md) | 21 | 57 domande | Verificare le righe a cella singola e quelle prive di identificativo riconosciuto in entrambi i PDF. Confermare le date separatamente. |
| [Trieste](trieste-section-i-2026-12-26.md) | 26 | 39 iscrizioni nella sezione I | La sezione contiene 85 righe. Confrontare le altre nove sezioni per individuare ripetizioni e verificare il PDF delle domande. |
| [Varese](external-observations-2026-12-26.md) | 26 | 199 iscrizioni | La pagina delle domande non fornisce date esplicite delle prime istanze. Tenere distinti gli aggiornamenti. |
| [Verbano Cusio Ossola](verbano-applications-2026-12-26.md) | 26 | 73 domande | Le date delle domande arrivano al massimo al 12 agosto 2025. Verificare l’allegato delle iscritte separatamente dalla relazione annuale. |
| [Vercelli](vercelli-listings-2026-12-26.md) | 26 | 85 iscrizioni | La tabella ha 141 righe. Il riferimento alla richiesta riguarda il settore di attività. Serve una fonte che identifichi le prime domande. |
| [Verona](verona-first-observation-2026-12-26.md) | 26 | 214 domande | I progressivi sono 269. Riesaminare celle mancanti, identificativi e duplicazioni. L’elenco delle iscritte resta fuori dal conteggio. |
| [Vibo Valentia](observations-2026-12-26.md) | 26 | 218 domande | Riesaminare il PDF delle iscritte e le possibili sovrapposizioni della stampa generica con entrambi gli elenchi. |
| [Vicenza](first-edition-review.md) | 21 | 266 iscrizioni e 91 domande | Riesaminare le ripetizioni discordanti, le annotazioni di stato e gli identificativi non leggibili. |

## Limiti della copertura societaria

Le tre decisioni riguardano il solo indice societario (`company_index_only`). Le 922 presenze delle sei serie sono già incluse nel registro. **Le decisioni esaminate non autorizzano ulteriori presenze minimizzate.**

| Edizione e decisione | Schede incluse | Verifica possibile e limite |
| --- | --- | --- |
| [Oristano, 9 dicembre 2026](../publication/societa/editions/oristano-2026-12-09.md) | 117 nelle iscritte e 8 nelle domande | La [prova](../../data/publication/archive_trials/oristano-2026-12-09.json) permette di isolare le iscrizioni documentate rimaste fuori dall’indice. Tenere sospese le 70 occorrenze del foglio senza intestazioni affidabili. Per le domande il residuo è inferiore a dieci e sarebbe ricavabile per differenza. |
| [Savona, 18 dicembre 2026](../publication/societa/editions/savona-2026-12-18.md) | 135 nell’elenco delle iscritte | La [prova](../../data/publication/archive_trials/savona-2026-12-18.json) distingue iscrizioni e aggiornamenti in corso. Escludere le righe sospese per identità, lettura o stato. Tutte le domande restano sospese. L’assenza di schede per quel ruolo non indica assenza di domande. |
| [Venezia, 18 dicembre 2026](../publication/societa/editions/venezia-2026-12-18.md) | 496 nelle iscritte e 166 nelle domande | La [prova](../../data/publication/archive_trials/venezia-2026-12-18.json) consente di distinguere i due ruoli. Conservare le ripetizioni per attività e tenere escluse le posizioni sospese. Per entrambi i ruoli manca la decisione sulla diffusione dei conteggi residui. |

### Riscontro sui file

Per ciascuna coppia coincidono le impronte della decisione e della prova con i rispettivi vincoli in [editions](../publication/societa/editions/). Le due serie estratte da `companies.json` riproducono dimensione e impronta del derivato autorizzato. Su tutte e sei le serie coincidono data, ruolo e conteggi fra schede societarie e registro nazionale nei formati CSV e JSON. In `minime.json` le sei distribuzioni sono vuote.

È possibile simulare il calcolo in ambiente riservato. Per ogni serie partire dai soli stati documentati della [partizione](../sources/selective-private-trial.md), escludere `other_or_unknown` e sottrarre le schede già pubblicate per lo stesso stato. Verificare che ogni differenza sia non negativa. Sottrarre le schede dal totale del file includerebbe anche la quarantena.

L’[esportazione nazionale](../../src/white_list_archive/publishing/presences.py) ammette per queste serie solo le schede verificate. La [proiezione minimizzata](../../src/white_list_archive/publishing/minimal_positions.py) controlla che il conteggio coincida e salta il calcolo dei residui. Un’estensione richiede un [riesame distinto](../publication/valutazione-riuso.md) di gruppi, complementi e possibili collegamenti con dati già pubblicati. Solo dopo tale decisione si potrà verificare una selezione comune ai due prodotti, mantenendo invariato l’indice societario.
