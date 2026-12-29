# Dettaglio fiscale delle sei ricevute del 26 dicembre

Per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764).
L’[audit di riferimento](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52395802387/job/162071534411)
considera 84.822 presenze con dettaglio e 266 con sola ricevuta.
Le 266 sono comprese nelle 5.360 minimizzate. La
[ricostruzione delle sei serie](documentary-six-2026-12-26.md) ha già conservato
il campo fiscale originale nelle copie riservate per la ricerca.

Il [lettore](../../scripts/fiscal_receipt_details.py) rilegge soltanto le sei
copie di ricerca vincolate al [job di verifica](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52286277532/job/161698447137)
sulla [revisione d35cfa2](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/d35cfa2cf8e8498c4c0f7e2697306bc52cce8a72).
I file valgono per la sola osservazione del 26 dicembre 2026. Non si
estendono alle successive versioni delle pagine o ad altre sezioni.

| Gruppo | Presenze | Byte di ricerca non compressi |
|---|---:|---:|
| La Spezia, domande | 13 | 2.652 |
| Siena, iscritte | 14 | 2.780 |
| Trieste, iscritte della sezione I | 39 | 7.563 |
| Isernia, iscritte | 42 | 7.810 |
| Verbano-Cusio-Ossola, domande | 73 | 13.263 |
| Vercelli, iscritte | 85 | 15.917 |

## Condizioni del riscontro

1. Nel job protetto `protected-pairs` usare la selezione già calcolata prima
   di `fiscal_audit.main`. Per ogni gruppo verificare chiave, registro, ruolo,
   data, copertura, URL e SHA-256 dell’originale. Le 65 iscritte di La Spezia
   sono una serie distinta. Saltare le serie assenti o già fornite.
2. Con il medesimo accesso di lettura autorizzato di `evidence-archive`,
   controllare dimensione e impronta sui byte decompressi con limite.
   Richiedere schema 2 e la medesima serializzazione canonica. Non si
   prelevano nuovi originali. Nessuna scrittura o interrogazione SQL.
3. Ricalcolare con [il lettore originario](../../scripts/documentary_six.py)
   la proiezione ordinata delle denominazioni e delle date. Verificare
   l'impronta distinta della proiezione e rileggere i campi strutturati
   dalla cella. La normalizzazione degli spazi segue la regola del lettore
   originario. Il testo grezzo con gli eventuali zeri iniziali resta separato.
4. Verificare il numero di controlli numerici positivi di ogni ricevuta.
   Il calcolo [fiscale](../../src/white_list_archive/semantic/fiscal_audit.py)
   riceve il testo e i valori già strutturati, compresi quelli non validi.
   Nessuna qualifica automatica di partita IVA. Il riscontro fra testo e
   valori estratti dallo stesso documento non prova l’identità né la titolarità.
   Le ripetizioni restano osservazioni separate.

## Esito e ripresa

Il metodo `replay(store, current, supplement)` restituisce separatamente
le righe riservate da aggiungere a `supplement` e un riepilogo aggregato.
Soltanto il secondo può finire nel log. Confrontare `Receipt details`,
`fiscal_queue` e `access_balance` della stessa esecuzione. Ogni dettaglio
verificato sostituisce la relativa ricevuta. A selezione identica, solo
se tutte le sei prove riescono e nessun altro gruppo regredisce si attendono
85.088 dettagli e zero sole ricevute. Le presenze e il perimetro di accesso
restano invariati. Il numero di valori fiscalmente irrisolti va ricalcolato
sulla nuova popolazione.

Un esito `held_selection`, `held_readback` o `held_projection` sospende
l’intero gruppo interessato. Il job segnala il blocco dopo aver calcolato
il saldo delle altre serie. La ricevuta aggregata continua a valere
esclusivamente per l’originale esatto. Controllare rispettivamente la
selezione, la reperibilità della copia o il confronto col lettore storico.
Nessun trasferimento della prova a file differenti. Per il ripristino
rimuovere il passaggio con PR di revisione, conservando le copie e le
ricevute precedenti. Nessuna modifica alle decisioni di diffusione.

Prova locale con documenti sintetici e deposito simulato in memoria.

```bash
python -m pytest -q tests/test_fiscal_receipt_details.py tests/test_fiscal_audit.py tests/test_depth_replay.py tests/test_access_audit.py tests/test_depth_salerno.py tests/test_la_spezia_applicant.py
```
