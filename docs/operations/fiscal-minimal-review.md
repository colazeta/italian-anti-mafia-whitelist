# Riesame riservato delle coppie di denominazione e numero

Per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764).
L’[audit del 28 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52395802387/job/162071534411)
rileva un nome e un solo valore riconoscibile e formalmente valido in ciascuna
delle 1.362 osservazioni in esame. Il numero deriva dal campo grezzo.
Manca un riscontro strutturato indipendente. La verifica riguarda 11 serie
delle 35 con presenze minimizzate alla data dell’audit.

| Autorità | Iscritte | Domande | Lettura di partenza |
|---|---:|---:|---|
| La Spezia | 65 | — | [Griglie HTML](../../scripts/depth_la_spezia.py) |
| Latina | 41 | 202 | [Due letture Word](../../scripts/fiscal_final.py) |
| Mantova | 222 | 44 | [Foglio condiviso](../../scripts/fiscal_workbooks.py) |
| Monza e della Brianza | 116 | 49 | [Coppia di documenti](../../scripts/depth_monza.py) |
| Sondrio | 132 | 27 | [Due viste](../../scripts/depth_sondrio.py) |
| Varese | 199 | — | [Impronta semantica](../../scripts/depth_varese.py) |
| Vicenza | 265 | — | [Foglio delle iscritte](../../scripts/depth_vicenza.py) |
| Totale | 1.040 | 322 | 1.362 |

Il trattino indica un ruolo fuori dal gruppo di riesame. Le 13 domande
di La Spezia e le 95 domande di Vicenza concorrono solo al confronto
nazionale, con le informazioni effettivamente disponibili per ciascuna.

## Esecuzione e lettura

Nel passaggio esistente `protected-pairs` chiamare
[`review(path, current, supplement)`](../../scripts/fiscal_minimal_review.py)
dopo la riconciliazione fiscale, comprese le [sei ricevute](fiscal-receipt-details.md).
Il confronto usa il registro di base verificato, le sole edizioni selezionate e
le letture già disponibili in memoria. Nessun altro accesso alle fonti.
Il [lettore nazionale](../../scripts/reconcile_successors.py) esclude le
intestazioni strutturali e mantiene i vincoli sui campi disallineati di Ferrara.

Servono contemporaneamente l’impronta del registro, le 188 serie esatte,
la corrispondenza integrale dei metadati delle undici serie e il dettaglio
di tutte le 85.088 presenze. `held_selection` sospende il conteggio in caso
di variazioni, copertura incompleta, sovrapposizioni o problemi di lettura.
Per `held_comparison` riesaminare i tipi dei campi e il saldo delle righe in
ambiente protetto. Soltanto `compared` restituisce le quantità confrontate.
Verificare il successo del job sulla revisione esatta, il saldo fiscale e
`access_balance` prima di riferire il risultato alla minimizzazione corrente.

Assegnare una sola causa per presenza, in quest’ordine.

1. `field_review` comprende i campi diversi da una singola stringa di undici
   cifre con controllo formale positivo. Non modificare la cella.
2. `name_review` comprende i nomi respinti dal filtro letterale e gli indizi
   di campi misti. Il filtro non richiede una forma societaria.
3. `ambiguous` segnala altre occorrenze del nome o del numero diverse dalla
   medesima coppia letterale. Il confronto prudenziale del nome ignora spazi,
   segni, maiuscole e accenti. Il filtro [di Latina](../../scripts/depth_latina.py)
   intercetta anche frammenti numerici e possibili perdite di zeri iniziali.
   Queste trasformazioni servono solo a sospendere il caso.
4. `repeated` indica una coppia letterale ripetuta senza altri conflitti.
   Ogni presenza resta nella propria serie anche in caso di ripetizione.
5. `single_pair` conta le coppie letterali isolate rispetto ai campi esaminati.
   Privilegiare queste righe nella successiva verifica puntuale dell’originale.
   I campi mancanti o illeggibili nel confronto non escludono altre coincidenze.

I totali delle cause e i soli conteggi delle coppie isolate per serie sono
aggregati. Oscurare celle positive inferiori a dieci e relativi complementi,
inclusi i conteggi ricavabili per differenza. `null` non equivale a zero.
Nessun identificativo, nome, impronta di riga o riferimento individuale nel log.

## Decisioni e ripresa

La verifica non assegna il tipo fiscale o la titolarità, non riconcilia imprese
e non sostituisce la verifica di posizione fisica, data, stato e ruolo in fonte.
Una coppia isolata non certifica la forma giuridica, l’ammissibilità né il
numero di schede recuperabili. `recoverable_cards` resta indeterminato e
`publication_approved` falso. Per La Spezia partire dalle 65 iscritte
nell’osservazione del 26 dicembre 2026 e conservare distinte le ripetizioni
settoriali. Documentare la [valutazione di riuso](../publication/valutazione-riuso.md)
per gli esatti campi ed edizioni prima di qualsiasi proposta di accesso.

La prova storica richiede `presenze.json` con SHA-256
`3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09`
e `minime.json` con SHA-256
`5e9b130d4217fb3b1bb024380bf5588ecec9128428ad8062babaf876c4da6c6a`.
Una nuova selezione richiede un nuovo riesame. Per ritirare il controllo
rimuovere la chiamata tramite PR e conservare la prova precedente.
Test con sole celle sintetiche e metadati delle serie pubbliche.

```bash
python -m pytest -q tests/test_fiscal_minimal_review.py tests/test_fiscal_audit.py tests/test_fiscal_receipt_details.py tests/test_palermo_national.py
```

Il marcatore esplicito `[minimal-review]` nel commit di integrazione è
indipendente da `[name-residue]`. Il secondo riguarda solo le 20 schede
già consultabili senza denominazione. Il primo confronta 1.362 presenze
minimizzate di undici serie con il dettaglio delle 188. Il job verifica
le due popolazioni separatamente e non convalida i rapporti incompleti.
Conservare il saldo di ciascuna prova senza attribuire la riuscita di una
all'altra. Riesaminare su una nuova selezione prima di riusare i vincoli.

Dopo il primo saldo verificare le
[coppie isolate sugli stessi documenti](fiscal-access-sources.md).
Le prove delle [serie miste](mixed-access-review.md) e delle
[altre 18 serie](access-residue.md) hanno popolazioni separate.
