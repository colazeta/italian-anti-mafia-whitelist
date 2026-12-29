# Riscontro fisico delle presenze nelle sei serie ad accesso parziale

Per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764).
Il [confronto delle sei serie](mixed-access-review.md) ha riconciliato
921 schede sulle 2.518 presenze di Oristano del 9 dicembre, Venezia del
18 dicembre e Savona del 23 dicembre 2026. Fra le 1.597 minimizzate ha
individuato **112 coppie letterali isolate** con stato già espresso nella
proiezione e **521 occorrenze di coppie ripetute**. Sono due gruppi
disgiunti. Le altre 964 presenze conservano i precedenti motivi di attesa.

La base della verifica è il [job 162217903079](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52439244077/job/162217903079),
tentativo 1, revisione `de8457f9f39b9043ebaada067fa8583fd7085260` di
[#1025](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/1025).
Questo job documenta la selezione iniziale. Il riscontro supplementare
richiede un nuovo esito protetto. Le prove locali usano esclusivamente
celle inventate e metadati pubblici.

## Preparazione e controlli

Nel job `protected-pairs` su push in `main`, prima di aprire l’archivio,
usare la preparazione pubblica del [confronto misto](mixed-access-review.md).
Dopo le ricevute fiscali chiamare
[`run(store, path, current, supplement)`](../../scripts/fiscal_partial_sources.py)
con il percorso del registro e le letture già in memoria. Per questo
riscontro basta una chiamata. Il codice ripete internamente i saldi
del confronto precedente.

1. Verificare dimensione e SHA-256 dei cinque file ripristinati dal
   [manifest](../../data/publication/public_snapshot.json) fissato per
   impronta, di `presenze.csv` ricostruito in memoria e dei tre prodotti
   predisposti nella cartella del registro. Restano 188 serie con 85.088
   presenze, 79.728 schede e 5.360 minimizzate.
2. Verificare le tre prove di edizione e le ricevute delle proiezioni.
   Confrontare le schede separatamente per serie. La somma deve dare
   509 corrispondenze singole e 412 occorrenze riconciliate per pari
   molteplicità. Evitare attribuzioni individuali dentro un gruppo ripetuto.
   Escludere le 70 righe di Oristano senza testata e le 172 righe di
   Venezia esterne alla selezione.
3. Confrontare tutti gli esiti aggregati con il precedente `Mixed access`,
   comprese le soppressioni. Distinguere le posizioni per autorità, registro,
   serie, ruolo, edizione, impronta del documento e coordinata fisica.
   Le 633 occorrenze riesaminate devono trovarsi interamente nel residuo
   disgiunto dalle 921 schede. L’indice temporaneo di riga serve solo
   a trasferire l’esito del filtro nazionale in memoria.
4. Ricontare le coppie esatte di denominazione e campo numerico nelle
   188 serie. Mantenere i veti nazionali su grafie e frammenti numerici.
   Per ogni coppia isolata esigere una sola occorrenza nazionale. Per
   ogni ripetizione verificare tutte le molteplicità nelle sei serie
   prima di procedere. Vietato integrare cifre mancanti o trasferire
   campi da un ruolo all’altro.

## Copie strettamente necessarie

Ogni copia ammessa è già archiviata e vincolata per dimensione e SHA-256.
La funzione la legge al massimo una volta e la conserva solo in memoria.
Le letture di Venezia e Savona integrano le ricevute verificate e avvengono
solo per i documenti con occorrenze che richiedono il confronto delle celle.

- **Oristano.** I due ODS sono necessari già per riconciliare le schede.
  Verificare foglio e riga espansa, testata diretta e univoca anteriore
  alla riga, celle utilizzabili e sezione attestata. Il secondo foglio
  delle iscrizioni resta escluso.
- **Venezia.** Per ogni PDF richiesto verificare ruolo, data,
  griglia continua, pagina e gruppo. Richiedere l’accordo fra la lettura
  tabellare e PDFium sui riquadri dell’intera riga. I campi di calendario
  servono soltanto a confrontare testi fisici. Le intestazioni delle
  iscrizioni non consentono di attribuire eventi individuali.
- **Savona.** Ammettere solo il PDF delle iscrizioni. Controllare edizione,
  ruolo, pagina, riga, testate, formulazioni e accordo con PDFium. Le
  29 domande restano minimizzate con stato indeterminato. La
  [decisione del titolare](../publication/societa/supplements/savona-2026-12-23.md)
  copre soltanto il ripristino di 51 denominazioni nelle 134 schede già
  approvate. Nessuna estensione alle 303 iscrizioni minimizzate o alle
  domande.

## Lettura del risultato

Richiedere `status=compared`, `series=6`, `selected=2518`, `cards=921`,
`one_to_one=509`, `equal_multiplicity=412`, `minimal=1597`,
`detailed=85088`, `single_pair=112`, `repeated=521`. Ogni valore in
`headings` o `reasons` conta presenze. L’assenza di uno stato accertato
continua a valere anche quando le celle di una ripetizione si distinguono.

Per le 112 isolate controllare la corrispondenza letterale di entrambi
i campi alla coordinata verificata e la compatibilità dello stato già
espresso con il ruolo. `headings` distingue le diciture singole
(`single_heading`), quelle congiunte (`combined_heading`) e le altre
(`heading_review`). Una dicitura non prova la natura del numero,
l’identità di un’impresa o il diritto di riuso.

Per le 521 ripetute leggere `reasons` in questo ordine di priorità.

| Esito | Riscontro |
|---|---|
| `different_roles` | La coppia ricorre fra iscrizioni e domande. |
| `other_series` | Altre serie nello stesso ruolo. |
| `card_overlap` | Nella stessa serie una distinta occorrenza della coppia rientra tra le schede riconciliate. |
| `other_hold` | Un’altra occorrenza resta in esame oppure il gruppo riguarda le domande di Savona. |
| `activity` | Nell’unica serie, tutte le occorrenze differiscono per sezione o attività. |
| `calendar` | Servono anche le celle di calendario, oppure bastano da sole se manca un’attività confrontabile. |
| `partial` | Restano valori ripetuti tra le combinazioni distinguibili. |
| `same_fields` | I campi confrontabili coincidono. |
| `incomplete` | Mancano colonne confrontabili per l’intero gruppo. |

Usare soltanto campi presenti su tutte le occorrenze. Scartare differenze
di a capo e spaziatura. Una coordinata distinta prova la presenza di
un’altra riga. Evitare deduplicazioni e conteggi di imprese a partire
da questi gruppi.

Oscurare celle positive e complementi inferiori a dieci, differenze piccole
da subtotali pubblici pertinenti e ulteriori celle per impedire sottrazioni.
Evitare ripartizioni per autorità o ruolo, margini incrociati, messaggi
d’errore dei lettori, coordinate, testi e impronte individuali.
`null` significa quantità oscurata o indeterminata. Richiedere sempre
`publication_approved=false`, `recoverable_cards=null`,
`decision_only_cards=null`, `writes=0`, `approvals=0` e `publications=0`.

Qualunque `held_*` interrompe il confronto. Usare unicamente la fase e
`local_lines` per ricontrollare nell’ambiente protetto prodotti, selezione,
ricevute, residuo, sovrapposizioni, celle o saldi. Non modificare le
impronte per superare una divergenza. Per ritirare la verifica rimuovere
la chiamata tramite PR. Non ci sono dati persistenti da ripristinare.

```bash
PYTHONPATH=src python -m pytest -q tests/test_fiscal_partial_sources.py tests/test_fiscal_mixed_access.py tests/test_fiscal_minimal_review.py tests/test_access_audit.py
```
