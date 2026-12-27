# Massa-Carrara · una sola serie per due popolazioni

Il 26 dicembre 2026 la [pagina della Prefettura](https://prefettura.interno.gov.it/it/prefetture/massa-carrara/evidenza/white-list) indica un allegato aggiornato al 23 dicembre. Nel [PDF istituzionale, pagina 1](https://prefettura.interno.gov.it/sites/default/files/0/2026-12/12_23_white_list.pdf#page=1) la colonna di stato distingue «iscritta», «richiedente iscrizione» e «in aggiornamento». La fonte consente di censire entrambe le popolazioni del regime ordinario con una sola serie, `massa-carrara-combined`. La terza dicitura va conservata separatamente. La pagina dedicata agli accertamenti antimafia non costituisce un secondo elenco.

## Riscontri e limiti

Nello [stato tecnico del 25 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/b9742f566a48887614ce743835d58507c27126a6/state.json#L102815-L102885) il robot ha registrato la pagina e il collegamento al PDF alle 11:44 UTC. L'[impronta dell'allegato](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/b9742f566a48887614ce743835d58507c27126a6/state.json#L108216-L108262) corrisponde a quella riletta nel [censimento protetto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51781119755/job/160080980882).

| Risorsa | Byte | SHA-256 registrato |
| --- | ---: | --- |
| Pagina | 131989 | `65887b3aaeab63d3af270604b77ebc4613e788e87cb8b421b3d4fa5c2be4d5c3` |
| PDF | 367101 | `79fd9616a1bff63ff657f3e39687309c1ae87fba9c779931ecec1c8a7591f25e` |

La lettura della tabella si basa sulla copia istituzionale indicizzata. Le impronte provengono dallo stato tecnico e dal censimento, senza nuova verifica locale dei byte del PDF. Il censimento ha letto testo su cinque pagine ma non ha riconosciuto una sezione «richiedenti». Il controllo dei titoli esclude le righe con identificativi numerici. Il [lettore diagnostico](../../src/white_list_archive/acquisition/replacement_evidence.py) ora conta separatamente le pagine con un protocollo e uno dei tre stati espliciti in fondo alla stessa riga. I contatori escludono nominativi, protocolli e testi. Un segnale serve solo alla verifica documentale. I controlli sui titoli e sulle date restano separati.

La cattura resta tra i materiali di ricerca. Prima di attribuire dati individuali occorrono il riscontro puntuale della serie e dell'originale, la verifica dei limiti delle righe, la qualificazione del lettore e la revisione per la pubblicazione. Le diagnosi precedenti, inclusa quella del [14 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/380#issuecomment-7899592657), restano legate alle rispettive versioni.

## Perimetro della proposta

Il [vincolo di pubblicazione](../../data/publication/directory_release_intent.json) riguarda una sola voce della [selezione precedente](https://github.com/colazeta/italian-anti-mafia-whitelist/releases/tag/public-data-50489731937-1). L'inventario passa da 96 a 97 autorità con fonti mappate su 106. Le altre 105 voci dell'indice, i due formati del registro e lo storico devono restare invariati. La data del controllo riguarda la mappatura. Non viene attribuita una data di edizione pubblica. Il nuovo ambito resta `INVENTORY_ONLY` fino a ulteriori verifiche.

## Nove autorità ancora da qualificare

Il [censimento del 25 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51781119755/job/160080980882) indica dove cercare la prova mancante. L'assenza di un segnale documentale non dimostra l'assenza di imprese richiedenti.

| Autorità | Prossima verifica |
| --- | --- |
| Isernia | Il [robot](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/b9742f566a48887614ce743835d58507c27126a6/state.json#L815817-L815856) raggiunge già l'allegato dalla [sottopagina delle iscritte](https://prefettura.interno.gov.it/it/prefetture/isernia/elenco-imprese-iscritte). Aggiunta come pagina esplicita per consentire anche al censimento di verificare il collegamento al PDF. La seconda popolazione resta da individuare. |
| Livorno | Verificare la funzione delle menzioni delle richiedenti nelle otto pagine del PDF. Nessun titolo di sezione o campo di domanda riconosciuto. |
| Mantova | Riesaminare il collegamento di consultazione e le possibili destinazioni esterne. Nessun nuovo dominio abilitato. |
| Monza e della Brianza | Recuperare una lettura verificata del documento pertinente prima di classificare la popolazione. |
| Nuoro | Controllare se il PDF di 84 pagine contiene stati di domanda nel corpo della tabella. |
| Pavia | Separare i riferimenti ai rinnovi dalle prime domande, con controllo delle pagine prive di testo. |
| Rimini | Confrontare la versione generale con le dieci sezioni senza sommare le presenze ripetute. |
| Terni | Riesaminare il foglio corrente con controlli sulle celle, mantenendo distinte le versioni. |
| Vercelli | Verificare il documento attuale separatamente dal controllo storico di novembre. |

## Continuità del registro

La proposta aggiorna solo l’indice delle Prefetture. Per riusare i confronti precedenti, il generatore delle presenze verifica l’impronta della configurazione, quelle dei due formati del registro storico e dello storico delle edizioni, oltre ai byte e all’impronta del CSV dell’indice atteso. La data di generazione del JSON e il nome della nuova versione dipendono dall’esecuzione di pubblicazione. Il controllo dei cinque file sull’intero manifesto rimane obbligatorio. Un test di regressione confronta i due formati delle presenze prima e dopo il solo cambio di indice.
