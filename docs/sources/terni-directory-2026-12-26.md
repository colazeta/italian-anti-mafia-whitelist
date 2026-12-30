# Terni · procedimenti e iscrizioni nello stesso foglio

Il 26 dicembre 2026 la [pagina della Prefettura](https://prefettura.interno.gov.it/it/prefetture/terni/evidenza/white-list) collega l’elenco del 18 dicembre. Il foglio distingue le pratiche in istruttoria dalle posizioni con iscrizione e scadenza, comprese quelle in aggiornamento. Si registra una singola serie ordinaria `terni-combined`. La popolazione procedurale è documentata. La dicitura «in istruttoria» da sola non stabilisce la data di presentazione, l’esito, né se si tratti della prima domanda mai presentata da un’impresa.

## Confronto indipendente

Le impronte SHA-256 e le dimensioni sono state ricalcolate sui due allegati ministeriali e confrontate con lo [stato delle acquisizioni](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/baab1ea5b6373919326ecb2a1b2a49f72af80d97/state.json#L398672-L398816). Le date provengono dalla cella G6 di ciascun originale. Il [controllo del robot](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51868871577) del 26 dicembre alle 00.27 UTC ha confermato il secondo allegato.

| Situazione al | Byte | SHA-256 |
| --- | ---: | --- |
| [10 dicembre](https://prefettura.interno.gov.it/sites/default/files/0/2026-12/white-list-iscritti.xlsx) | 68.774 | `4f17418efbfb97d0f962118ecd3178804099d7c88f586bc972c39355dfa1ae2a` |
| [18 dicembre](https://prefettura.interno.gov.it/sites/default/files/0/2026-12/white-list-iscritti_0.xlsx) | 68.633 | `968ea88fe9c5f0e0d011fdb14982d703be2f2075ce21bda1162b33b72f58f494` |

La lettura con openpyxl è stata confrontata cella per cella con i riferimenti fisici del foglio XML e la tabella delle stringhe condivise. Le colonne A–G coincidono nelle 775 e 771 righe non vuote delle due versioni. Il confronto esclude la formattazione residua della griglia e conserva le formule senza valutarle. L’anomalia di dimensione dichiarata rimane aperta per la lettura integrale.

Nella prima sezione G11 identifica lo stato della pratica, E11 e F11 le date di iscrizione e scadenza. La presenza di «IN ISTRUTTORIA» nella stessa colonna con entrambe le date vuote è riscontrata già in questa sezione. Le intestazioni di G variano nelle sezioni successive. Per il confronto si sono considerate le righe con A, B e D compilate, escludendo le intestazioni.

| Segnale nelle dieci sezioni | 10 dicembre | 18 dicembre |
| --- | ---: | ---: |
| «IN ISTRUTTORIA» con E e F vuote | 18 | 16 |
| Entrambi i campi E e F compilati, anche come testo o formula | 722 | 720 |

Nessuna riga di istruttoria selezionata contiene formule nelle sette colonne. Nessun identificativo osservato in istruttoria coincide, nello stesso foglio, con uno delle righe con date compilate. Le pratiche in aggiornamento e le iscrizioni rinnovate sono distinte e hanno le due colonne compilate. Il confronto tra i due file riscontra anche il passaggio da istruttoria a iscrizione con una data compresa fra le due rilevazioni, sulla base di identificativi esatti. Non se ne ricava un evento amministrativo ulteriore.

I conteggi riguardano righe settoriali, con possibili ripetizioni. Non vanno sommati alle 383 presenze parziali già osservate il 21 dicembre. L’eventuale pubblicazione di un’edizione richiede ancora la verifica delle formule, dei confini delle righe, delle ripetizioni, delle date e del riuso.

## Perimetro dell’indice

La [proposta di aggiornamento](../../data/publication/directory_release_intent.json) modifica soltanto la voce Terni della [selezione di riferimento](https://github.com/colazeta/italian-anti-mafia-whitelist/releases/tag/public-data-51869584251-1). L’inventario passa da 99 a 100 autorità con entrambe le popolazioni mappate. Il nuovo ambito resta `INVENTORY_ONLY`. Restano invariate le altre 105 voci, il registro nei due formati e lo storico. Le osservazioni nazionali mantengono lo stesso perimetro parziale.

## Verifiche ancora aperte

Gli allegati seguenti sono stati riletti il 26 dicembre, con dimensione e impronta coincidenti con lo [stato del robot](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/baab1ea5b6373919326ecb2a1b2a49f72af80d97). L’assenza di una dicitura nell’estrazione testuale non prova che una Prefettura non pubblichi le domande.

| Fonte | Verifica e limite |
| --- | --- |
| [Isernia](https://prefettura.interno.gov.it/sites/default/files/11/2026-11/elenco_ditte_iscritte_alla_w-25.11.2026.pdf) | 51 pagine. La voce relativa all’aggiornamento in corso non identifica le domande iniziali. Cercare una fonte separata. |
| [Monza e della Brianza](https://prefettura.interno.gov.it/sites/default/files/105/2026-10/white-list-del-27.10.2026.pdf) | 220 pagine, oltre il limite di 180 del controllo ordinario. Occorre separare data di istanza, permanenza e iscrizione. La sola data di domanda non dimostra uno stato pendente. |
| [Nuoro](https://prefettura.interno.gov.it/sites/default/files/68/2026-12/07.12.2026-white-list-elenco-iscritti-da-pubblicare-copia.pdf) | 84 pagine. Le colonne delle date e degli aggiornamenti non bastano per identificare la popolazione procedurale. |
| [Rimini](https://prefettura.interno.gov.it/sites/default/files/73/2026-05/white-list-elenco-aprile-2026_0.pdf) | Otto pagine nell’elenco generale. Le dieci copie di sezione richiedono un confronto separato. |
| [Vercelli](https://prefettura.interno.gov.it/sites/default/files/15/2026-12/aggiornamento-w.l-al-21-dicembre-2026.pdf) | Quattro pagine. Le diciture di aggiornamento e la richiesta riferita all’attività non consentono di attribuire il ruolo di richiedente. Conservare separatamente il controllo di novembre. |

Per [Mantova](https://prefettura.interno.gov.it/it/prefetture/mantova/evidenza/white-list) attendere la verifica del foglio collegato dopo la [correzione del rilevatore](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/686). La pagina sulle procedure resta distinta dall’elenco.

## Provenienza delle 383 presenze minimizzate · #759 #760

Per riprendere la selezione del 21 dicembre usare il foglio del 18 dicembre sopra identificato e la ricevuta della ricattura del 26 dicembre. La chiave storica usa A, B ed E. Conservare tutti i numeri di riga del gruppo, compresi quelli con formule e conflitti. Le ripetizioni identiche restano sospese per la consultazione individuale. Una grafia diversa, una formula o una riga nascosta non possono scomparire scegliendo la prima occorrenza. Le istruttorie senza data di iscrizione restano fuori da questa selezione.

Sul push di integrazione usare insieme e una sola volta `[access-dossier] [terni-members]` nel job protetto del censimento fiscale. Riusare il [dossier nazionale](../operations/access-dossier.md) e la sua griglia XML già confrontata con openpyxl. La proiezione fiscale ordinata deve coincidere con tutte le 383 osservazioni. Restano sospesi i 12 conflitti e le 4 posizioni con formule. Il collegamento riservato associa ciascuna posizione alle righe fisiche della prima scheda. Solo per i casi già in riesame di riservatezza, con soglia rispettata per gruppo e residuo, conserva separatamente nel medesimo oggetto i cinque campi per il riesame puntuale. Non trasferire la decisione di Varese.

Richiedere `retained_private`, 383 osservazioni, impronta dell’oggetto completo e zero pubblicazioni. Il deposito usa creazione condizionale e rilettura integrale. L’impronta consente la ripresa privata tramite il lettore delle osservazioni. Non divulgare partizioni soppresse, posizioni, contenuti o impronte individuali. Per interrompere la conservazione omettere il secondo marcatore. Un ripristino del codice non elimina le ricevute già conservate.

## Recupero dei valori fiscali letterali

La [rilettura del 30 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52710516522/job/163131331220) ha conservato i collegamenti di tutte le 383 presenze a 716 occorrenze fisiche. Impronta dell’oggetto riservato `c31546c6c1cf3f4af1c0966ed8dfae80f82d4061910d3b0dc45c1dde7e45eec2`. Le 358 presenze con almeno un valore formalmente valido erano già conteggiate nel controllo sul testo originale.

Sul push main con il solo marcatore `[terni-literals]` il job protetto rilegge l’oggetto completo e usa la stessa griglia del censimento. Confronta in ordine tutti i gruppi e tutte le coordinate. Conserva separatamente le sequenze letterali valide della colonna D e gli intervalli di testo nella cella, a partire da zero con estremo finale escluso. Conserva valori multipli e zeri iniziali. Non attribuisce un tipo, non trascrive numeri da celle numeriche, non modifica il testo né sostituisce campi vuoti. Esclude gruppi discordanti, nascosti o con formule e sospende l’intera cella se una sequenza riconosciuta non supera il controllo.

La ricevuta privata deve avere stato `retained_private`. Il conteggio esatto è sospeso per piccoli residui. La misura delle presenze con valori validi, dei conflitti, delle assenze e degli irrisolti deve restare identica. La copia di ricerca non sostituisce il censimento di riferimento e non estende le facoltà di pubblicazione. Omettere il marcatore per sospendere il trattamento, preservando la ricevuta.
