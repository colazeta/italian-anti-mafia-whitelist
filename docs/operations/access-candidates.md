# Dossier riservato sulle undici serie minimizzate

Per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764).
Il [primo confronto](fiscal-minimal-review.md) riguarda 1.362 delle 5.360
presenze minimizzate. Fra queste identifica 1.178 coppie letterali isolate
sulle 85.088 presenze selezionate. La [prova materiale](fiscal-access-sources.md)
del [tentativo 1](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52450625365/job/162255577612)
ha ritrovato le 1.178 coppie, 915 con i due segnali di forma societaria.
Solo 181 hanno una dicitura di stato esplicita e 143 soddisfano insieme
tutti i controlli documentali e di stato. I marginali si sovrappongono.
Il tentativo si è fermato sul controllo indipendente dei confini delle
denominazioni. Queste cifre servono a verificare la riproducibilità.
Per usare una nuova prova occorre un job riuscito sullo SHA esaminato.

## Qual è il limite tecnico

- La forma societaria può essere riconosciuta mentre il lettore trattiene
  il nome. Possono esserci indicazioni di persone, abbreviazioni o altri
  campi. Un numero formalmente valido può avere un altro titolare.
- Un ruolo documentale, una data di osservazione e un collegamento ufficiale
  sono verificabili indipendentemente dallo stato amministrativo individuale.
  Una nota di istruttoria non dimostra la data della domanda, una scadenza
  non attesta l'iscrizione e un campo vuoto non fornisce uno stato.
- Per le undici serie il [contratto documentale](../../src/white_list_archive/publishing/documentary_depth.py)
  riconosce la partizione aggregata approvata. Il dossier simula solo il saldo
  privato. Non aggiunge un percorso di pubblicazione e non crea una scheda.
  La [verifica delle altre 18 serie](access-dossier.md) e quella delle sei
  serie miste restano distinte.

## Riproduzione nel job protetto

Usare una sola volta `[access-sources] [access-candidates]` sul push di integrazione a `main` nel job
`protected-pairs` di [National fiscal audit](../../.github/workflows/national-fiscal-audit.yml).
Prima delle letture protette preparare **una volta** i tre prodotti pubblici
verificati mediante `fiscal_mixed_access.py`, come per `[access-dossier]`.
Riutilizzare lo stesso `fiscal_access_sources.Inputs` nei tre cicli fiscali.
Dopo i controlli nazionali e delle ricevute invocare un'unica volta

```python
report, candidates = fiscal_access_candidates.run(source, path, current, supplement)
```

Conservare il controllo e il riepilogo `Access sources` di `report`.
Verificare `fiscal_access_candidates.complete(candidates)` e stampare il solo
oggetto aggregato come `Access candidates`. Se sono presenti entrambi i
marcatori, questo passaggio comprende già il confronto delle fonti.
Il [modulo](../../scripts/fiscal_access_candidates.py) usa una sola volta
i sette lettori e le 38 copie già controllate, chiude il contenitore anche
in caso di errore e non richiede altre interrogazioni o scritture.
Restano indipendenti le normali operazioni del job.

1. Riconciliare la distribuzione completa delle 1.362 righe, compresi
   i casi esclusi e le molteplicità. Prima di procedere richiedere
   l'impronta `ce1f678345fd66a4fa8e6b75036c7da46395c1e1c226b2d94561c859cbbe4fd3`
   di `Access sources`, calcolata come SHA-256 del JSON con chiavi ordinate
   e separatori compatti. Comprende solo il rapporto già oscurato.
2. Verificare nuovamente selettore, registro e impronte di `presenze.json`,
   `minime.json` e `companies.json`. Richiedere 188 serie, 79.728 schede
   e 5.360 presenze minimizzate. Per le autorità interessate controllare
   i due ruoli quando presenti, le serie selezionate, i collegamenti,
   le impronte di origine e la qualifica del giorno come osservazione.
   Ogni serie in esame deve corrispondere alla sola cella aggregata del
   proprio ruolo. La presenza di schede presso una di queste autorità
   richiede un nuovo confronto.
3. Controllare soltanto la riga materiale corrispondente alla coppia
   integrale già isolata, senza selezionare una variante o completare
   una cella. Verificare tutti i localizzatori, comprese le ripetizioni
   identiche tra sezioni. Confrontare anche il nome senza suffisso
   societario sull'intera selezione e sull'indice effettivo, i nomi di
   fonte, i nomi precedenti, le abbreviazioni e i codici di fonte.
   Le forme normalizzate possono solo porre un veto.
4. Per ogni serie simulare la sottrazione di una sola presenza aggregata
   per osservazione in esame. Una stessa posizione in più settori rimane
   una sola unità. Se il gruppo o il residuo positivo è inferiore a dieci,
   sospendere il gruppo intero. Il saldo deve restare 1.362. Documenti,
   prodotti e conteggi pubblici rimangono invariati.

## Interpretare la prova

Richiedere `status=compared`, `verified_series=11`, `inputs=38`, `rows=1362`,
`isolated=1178`, `national_rows=85088`, `index_rows=79728`, `minimal_rows=5360`,
`writes=0`, `publication_approved=false`, `decision_only_cards=null` e
`recoverable_cards=null`. I campi di `coverage` hanno in comune il
denominatore di 1.178. Non sommarli.

| Misura | Requisito per il riscontro privato |
|---|---|
| `name_retained` | Forma societaria concordante e nome integrale restituito invariato anche dal lettore più restrittivo |
| `name_screen` | Inoltre il filtro del dossier sulle denominazioni, con parola di attività riconosciuta e senza marcatori di contatto, riferimenti individuali riconosciuti, abbreviazioni o note |
| `national_and_index_clear` | Nessun nuovo conflitto individuato nella selezione e nell'indice finale. Il controllo non copre gli originali estranei alla selezione |
| `before_group_check` | Riscontro congiunto su nome, conflitti, posizione, ruolo e percorso con ricevuta di cattura verificata. I due Word di Latina hanno il controllo del contenuto senza nuova lettura del manifesto e restano fuori da questa misura |
| `private_review` | Stesso riscontro, dopo il controllo di gruppo e residuo. È il perimetro di esame riservato per il titolare |
| `also_explicit_status` | Parte del perimetro precedente che soddisfa anche i requisiti documentali e di stato di `joint_with_status` |

La soppressione riprende tutte le misure già visibili e verifica le
combinazioni con le nuove, i piccoli gruppi, le serie già oscurate e le
differenze dai marginali nazionali. Il solo percorso con ricevuta non è
pubblicato separatamente. Una misura `null` rimane indeterminata.
Nessuna ripartizione per territorio, stato o ruolo, nessun esempio di riga
e nessuna impronta individuale. Per `held_sources` verificare prima la
riproduzione delle fonti. Per gli altri blocchi seguire in ordine i prodotti
pubblici, il confronto nazionale, la revisione delle posizioni e le protezioni
del riepilogo. Non utilizzare risultati parziali.

## Decisioni che rimangono al titolare

Verificare se bastino conteggi e rinvio alla fonte ufficiale. L'URL è quello
della selezione e può oggi presentare contenuti diversi. Nel solo riesame
riservato valutare la necessità della denominazione letterale con autorità,
ruolo documentale, data di osservazione qualificata e URL. Un riscontro
positivo non dimostra la forma giuridica effettiva, l'assenza di nomi
personali, lo stato attuale dell'impresa o la liceità del riuso. Escludere
identificativi, sedi, date individuali, testi liberi e legami temporali.
Per le esatte fonti e per ciascun canale documentare finalità, condizioni,
base giuridica, esposizione, durata, rettifica e opposizione secondo i
[criteri di riuso](../publication/criteri-riuso.md) e la
[valutazione riservata](../publication/valutazione-riuso.md).
Non trasferire decisioni da altre edizioni.

Prova locale con sole celle sintetiche e metadati delle serie pubbliche

```bash
PYTHONPATH=src python -m pytest -q tests/test_fiscal_access_candidates.py tests/test_fiscal_access_sources.py tests/test_fiscal_minimal_review.py tests/test_fiscal_access_dossier.py
```
