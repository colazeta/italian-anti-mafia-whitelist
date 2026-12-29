# Righe delle edizioni conservate in archivio · #723

Il [censimento semantico](national-semantic-census.md) misura osservazioni della selezione storica. Questo confronto privato copre dieci serie della selezione `public-data-51875676598-1`. I conteggi nella tabella sono denominatori da verificare. Le due serie di Biella usano lo stesso HTML, in tabelle distinte. Le dieci serie richiedono nove oggetti.

| Serie | Data di riferimento | Osservazioni | SHA-256 iniziale | Lettore del registro → rilettura |
|---|---|---:|---|---|
| aosta-listed | 2026-09-17 | 241 | 9e034f0e681d | 1 → 1 |
| aosta-applicants | 2026-09-17 | 141 | 34a6277e6b95 | 1 → 1 |
| biella-listed | 2026-11-12 | 132 | 2f12c48f90ac | 2 → 2 |
| biella-applicants | 2026-11-12 | 111 | 2f12c48f90ac | 2 → 2 |
| como-listed | 2026-11-10 | 400 | f8ea7067f3e2 | 2 → 2 |
| como-applicants | 2026-11-10 | 18 | afd73b6ee128 | 2 → 2 |
| taranto-listed | 2026-11-06 | 383 | 013cc91b1a62 | 1 → 1 |
| taranto-applicants | 2026-11-06 | 226 | c873e011a424 | 1 → 1 |
| lodi-listed | 2026-09-27 | 169 | 0cb78eec4e7c | 6 → 6 |
| lodi-applicants | 2026-09-21 | 6 | c200e90a0410 | 1 → 6 |

Il [lettore](../../src/white_list_archive/semantic/archived_positions.py) fissa le impronte intere. La data di riferimento identifica la selezione. Non determina da sola una data amministrativa. Il [riscontro del 28 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393971951/job/162065824907) ha verificato entrambi i CSV di Lodi con il lettore 6. Per le iscritte resta da accertare la provenienza della ricevuta di cattura. L'integrità dei byte e la disponibilità della ricevuta sono due controlli distinti.

## Criteri e verifiche

Per eseguire il confronto una sola volta su codice già verificato, inserire
`[archive-locations]` nel messaggio del merge pertinente su `main`.
Il job `protected-pairs` di National fiscal audit legge il registro approvato
e le stesse credenziali di lettura già configurate. Conservare il collegamento
alla riga aggregata `Archive locations` e la revisione del job nel registro
operativo. In caso di esito incompleto verificare lo stadio di ciascun rifiuto
prima di riprovare. Non avviare altre acquisizioni per produrre questa prova.

- Il [controllo protetto](../../scripts/fiscal_archived_positions.py) usa il deposito già disponibile nel job `protected-pairs` su main. Verifica il manifest, il registro e ciascuna selezione prima della lettura per impronta. Nessuna ricerca nel deposito, richiesta agli indirizzi istituzionali o scrittura permanente. Un corpo condiviso si legge una volta. Si scartano copie diverse anche se semanticamente equivalenti.
- Si ricostruisce la proiezione completa, con la stessa serie, ruolo, registro, data, ordinale e impronta. Si verificano anche le impronte semantiche disponibili. La versione storica 1 delle domande di Lodi resta distinta dalla rilettura 6. Ogni altro scarto nei campi della proiezione, escluse le coordinate già censite, blocca la serie.
- Per gli HTML si contano i tag di apertura delle tabelle, le righe della singola tabella e le celle fisiche, incluse intestazioni e righe vuote. La numerazione parte da uno. Si controllano anche le tabelle annidate di Taranto. Per i PDF di Aosta si leggono pagina, tabella e riga della griglia. Il confronto delle celle di denominazione, sede e identificativo deve essere univoco nella serie per le righe non raggruppate di HTML e PDF.
- Per Biella iscritti si verificano tutte le appartenenze ai settori con le date, lo stato e la chiave del lettore approvato. A Lodi si rileggono tutte le sette celle delle righe CSV attribuite, comprese le appartenenze multiple. Il numero di riga CSV conta i record con intestazioni e righe vuote, anche quando una cella occupa più linee di testo. Una riga fisica non può essere assegnata due volte.
- Le celle della denominazione e del campo fiscale grezzo si verificano sulla prima riga del gruppo. Il campo fiscale vuoto non riceve credito. Nessuna attribuzione di identità dall'esito del confronto.

Riprodurre le prove sintetiche con `pytest -q tests/test_archived_positions.py`. Nell'esecuzione protetta verificare la revisione del codice, il tentativo e il manifest. Una serie respinta compare in `failed` e resta in `held` per la parte non localizzata. Ispezionare separatamente selezione, disponibilità dell'originale e confronto fisico. Per ogni serie la somma di `already_covered`, `delegated`, `held`, `replayed_row` e `replayed_page` deve uguagliare `records`. Le serie assegnate al lettore ordinario rimangono a suo carico anche in assenza del suo risultato.

L'eventuale incremento sullo stesso registro è limitato a `replayed_row` e `replayed_page`. I contatori `source_rows`, `pdf_rows`, `name_cells` e `identifier_cells` descrivono appartenenze o dettagli già compresi. Non sommarli alle osservazioni. I valori individuali e le coordinate restano nel processo protetto. Nessuna autorizzazione, promozione o modifica al sito. Per il ripristino rimuovere l'invocazione con una PR verificata, conservando i precedenti esiti.

## Censimento indipendente degli originali già acquisiti

Lo stesso marcatore chiede anche una rilettura completa delle serie affidate
al censimento ordinario. La loro popolazione rimane distinta dalle dieci in
tabella. L'indice di dimensioni [506e681e](https://github.com/colazeta/italian-anti-mafia-whitelist/tree/506e681e4b7ac85ac57ede4c2845612c982216d1)
è vincolato sia al commit sia all'impronta di `state.json`. Si legge come
dato, senza checkout. Non far dipendere la disponibilità dello storico
dalla possibilità di scaricare oggi la stessa risorsa.

Prima di interrogare il deposito verificare il manifest del registro, la
selezione storica e il collegamento di ciascuna impronta al documento
conservato. Per la parte ordinaria il limite della prova è di 90 oggetti
e 80.000.000 byte complessivi, con un massimo di 8.000.000 byte per oggetto.
Qualsiasi cambio di indice, insieme dei lettori o superamento dei limiti
richiede un nuovo riscontro prima di cambiare i vincoli. Ogni oggetto è
richiesto una volta per impronta con dimensione esatta. La lettura non
stabilisce da sola chi abbia operato la prima acquisizione.

Il processo figlio rilegge soltanto le copie temporanee con la normale
opzione `--originals`, senza credenziali e senza fallback HTTP. Il risultato
deve quadrare per autorità, registro, popolazione e numero di serie. Si
conservano in log i soli saldi e gli stessi ambiti pubblici del censimento.
Controllare `Offline originals`, `Combined position coverage` e
`Position backlog by scope`. Una copia mancante lascia la posizione sospesa
e invalida il successo del job. In un job interamente riuscito si può usare
questa rilevazione in alternativa a quella pubblica per lo stesso registro,
mai in somma. Solo per i dieci ambiti interamente privi di lettore si può
aggiungere il saldo `Archive locations` dopo i controlli in
[transizione Codex](../operations/codex-transition.md). L'esito riguarda le
edizioni storiche, indipendentemente dallo stato odierno delle fonti.
