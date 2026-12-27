# Mantova e Monza e della Brianza · due serie congiunte

La verifica del 26 dicembre 2026 individua le due popolazioni documentali nei rispettivi elenchi ordinari. Le serie `mantova-combined` e `monza-e-della-brianza-combined` restano a livello di inventario. Non si aggiungono posizioni individuali, conteggi al registro nazionale o date di edizione pubbliche.

## Mantova

La [pagina provinciale](https://prefettura.interno.gov.it/it/prefetture/mantova/evidenza/white-list) collega un foglio identificato dalla sigla WL MN. Il documento che la pagina presenta come aggiornato al 30 ottobre è stato recuperato due volte con la stessa impronta. Il confronto riguarda anche il precedente allegato di agosto. Le date delle etichette della pagina sono distinte dalla data di controllo e non stabiliscono una data amministrativa.

| Allegato individuato sulla pagina | Byte | SHA-256 ricalcolato |
| --- | ---: | --- |
| [28 agosto](https://prefettura.interno.gov.it/sites/default/files/53/2026-08/wl-mn_agg-28-agosto-2026_1.xlsx) | 106.250 | `07b9e35d02ca64910d37105edfc2ea2a400cdd694eaad2257f82243a96025a79` |
| [30 ottobre](https://prefettura.interno.gov.it/sites/default/files/53/2026-11/wl-mn_agg-30-ottobre-2026.xlsx) | 107.129 | `a4ec20ad71160805c705adaa8d7eeee849d90df83c58cc37cb365f7a7c555826` |

La lettura diretta di `sheet1.xml` e delle stringhe condivise concorda con openpyxl per tutte le celle delle colonne N–R dalla riga 16. Il confronto interessa rispettivamente 744 e 758 righe non vuote, intestazione inclusa. Le formule rimangono tali.

La riga 16 distingue note, identificativo, iscrizione, scadenza e istruttoria in corso. Per accertare la presenza di domande iniziali sono state considerate solo le righe con la nota «nuova iscrizione», entrambe le date di iscrizione e scadenza vuote, data di istruttoria tipizzata, identificativo di undici cifre univoco nel foglio. Sono 41 nel primo e 45 nel secondo. È una selezione di controllo. Una nota isolata non attribuisce alcuno stato. Le righe con iscrizione e scadenza compilate comprendono anche istruttorie in corso e restano distinte. Occorre ancora verificare le celle ambigue, le formule e le ripetizioni prima di qualsiasi uso individuale.

Lo [stato tecnico delle 00.23 UTC](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/baab1ea5b6373919326ecb2a1b2a49f72af80d97) conferma la pagina, senza una ricevuta dell’allegato. Dopo la [correzione del rilevatore](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/686), il [controllo delle 00.42 UTC](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/1b6985648a8e56cbe7a7276d70c76b37b4bd4249/state.json#L628911-L628941) ha acquisito e conservato il foglio di ottobre. I 107.129 byte e l’impronta coincidono con la verifica locale. Il [primo censimento](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51873902124/job/160377262319) ha letto un foglio visibile e 104 formule. Le sole etichette generiche non intercettavano la nota di nuova iscrizione.

La diagnostica ripetibile controlla l’impronta, la dimensione, il foglio e le cinque intestazioni prima di leggere le combinazioni sulla stessa riga. Distingue date leggibili, date native e sottoinsieme con identificativo univoco. I conteggi servono a verificare la lettura delle due versioni. Non modificano le presenze pubblicate.

## Monza e della Brianza

La [pagina provinciale](https://prefettura.interno.gov.it/it/prefetture/monza-e-brianza/evidenza/white-list) collega il PDF di ottobre. Sono esclusi il manuale del portale, lo schema dei controlli e il modulo. Entrambi gli allegati esaminati corrispondono per impronta e dimensione alle [acquisizioni registrate](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/baab1ea5b6373919326ecb2a1b2a49f72af80d97/state.json#L1016739-L1017389).

| Allegato | Pagine | Byte | SHA-256 ricalcolato |
| --- | ---: | ---: | --- |
| [Settembre](https://prefettura.interno.gov.it/sites/default/files/105/2026-09/white-list-del-29.09.2026.pdf) | 216 | 1.008.400 | `d0a55148039f32c7b62cc571baade691f037dbb1764f19bf9620805dede552fd` |
| [Ottobre](https://prefettura.interno.gov.it/sites/default/files/105/2026-10/white-list-del-27.10.2026.pdf) | 220 | 1.017.279 | `6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090` |

Su tutte le pagine le ultime tre colonne distinguono istanza di iscrizione, istanza di permanenza e iscrizione. Le letture indipendenti delle griglie con pdfplumber e PyMuPDF trovano 422 e 421 righe rispettivamente. In ciascun file tre righe sono state escluse perché le estrazioni non concordano in tutte le celle dopo la rimozione degli spazi. Una divergenza riguarda la data di iscrizione e mostra perché un solo lettore non è sufficiente.

Le 419 e 418 righe concordanti includono rispettivamente 61 e 56 casi con data della prima istanza e celle di permanenza e iscrizione entrambe vuote. Il controllo dei pixel nell’interno delle due celle conferma l’assenza di segni. Sono esclusi da questo gruppo i casi con una domanda di permanenza, anche quando manca la data di iscrizione.

La distinzione tra popolazioni è confermata dal confronto delle versioni. Per dieci identificativi univoci di undici cifre, con la stessa denominazione e la stessa data di istanza, l’allegato di settembre riporta la sola domanda iniziale e quello di ottobre aggiunge una data di iscrizione successiva alla domanda, senza una domanda di permanenza. La corrispondenza documenta le due fasi nella serie. Una cella vuota in un singolo allegato non determina lo stato giuridico o la pendenza attuale.

## Quattro verifiche residue

Per ciascuno dei quattro territori sono stati confrontati gli allegati ministeriali con le impronte e le dimensioni dello [stato delle acquisizioni](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/baab1ea5b6373919326ecb2a1b2a49f72af80d97). I 17 riscontri sono limitati alla ricerca delle popolazioni e non qualificano lettori di produzione.

| Territorio | Esito |
| --- | --- |
| [Rimini](https://prefettura.interno.gov.it/it/prefetture/rimini/evidenza/white-list) | I dieci allegati di sezione coincidono con l’elenco generale sulle 1.077 combinazioni di sezione, identificativo, date e indicatore di aggiornamento riscontrate, conservando la molteplicità. Risultato concorde con entrambi i lettori. Le 46 righe generali prive di date con una X nella colonna degli aggiornamenti non identificano prime domande. |
| [Nuoro](https://prefettura.interno.gov.it/it/prefetture/nuoro/white-list-elenco-imprese-iscritte) | [Precedente](https://prefettura.interno.gov.it/sites/default/files/68/2026-12/01.12.2026-white-list-elenco-iscritti-da-pubblicare-copia.pdf) e [corrente](https://prefettura.interno.gov.it/sites/default/files/68/2026-12/07.12.2026-white-list-elenco-iscritti-da-pubblicare-copia.pdf), 84 pagine ciascuno. Le indicazioni di aggiornamento non individuano la popolazione delle prime domande. |
| [Isernia](https://prefettura.interno.gov.it/it/prefetture/isernia/elenco-imprese-iscritte) | [Precedente](https://prefettura.interno.gov.it/sites/default/files/11/2026-10/elenco_ditte_iscritte_alla_w-12.10.2026.pdf) e [corrente](https://prefettura.interno.gov.it/sites/default/files/11/2026-11/elenco_ditte_iscritte_alla_w-25.11.2026.pdf), 50 e 51 pagine. La voce aggiornamento in corso resta distinta dalle prime domande. |
| [Vercelli](https://prefettura.interno.gov.it/it/prefetture/vercelli/evidenza/white-list) | [Precedente](https://prefettura.interno.gov.it/sites/default/files/15/2026-11/aggiornamento-white-list-al-27-novembre-2026.pdf) e [corrente](https://prefettura.interno.gov.it/sites/default/files/15/2026-12/aggiornamento-w.l-al-21-dicembre-2026.pdf), quattro pagine ciascuno. La descrizione della procedura sul sito e la colonna delle attività richieste non distinguono le prime domande. |

Resta da reperire una fonte corrente che documenti le prime domande in questi territori. Le [fonti storiche](pending-source-reviews-2026-12-26.md) rimangono separate. L’esito non implica che tali elenchi non siano pubblicati.

## Limiti della selezione

La [proposta di indice](../../data/publication/directory_release_intent.json) riguarda solo Mantova e Monza e della Brianza a partire dalla selezione di [Terni](terni-directory-2026-12-26.md). L’inventario passa da 100 a 102 autorità verificate su 106 e da 104 a 106 ambiti su 110. Le altre 104 voci del repertorio, l’archivio nei due formati e lo storico devono rimanere invariati. Entrambe le nuove serie restano `INVENTORY_ONLY`.
