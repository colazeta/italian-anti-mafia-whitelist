# Pesaro e Urbino · controllo delle celle fiscali su due righe

Per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764).
Il [prospetto fiscale di riferimento](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52395802387/job/162071534411)
lascia irrisolti 96 campi su 484 nella serie combinata del 31 agosto 2026.
Nel registro approvato 93 dei 96 campi presentano due parti alfanumeriche
separate da uno spazio. I sedici caratteri supererebbero il controllo
formale se fossero una sequenza unica. La verifica materiale è indispensabile.

## Prove richieste

Il [riesame privato](../../scripts/fiscal_spacing.py) riusa la
[verifica dell’edizione](../../src/white_list_archive/semantic/edition_positions.py)
e il [lettore storico](../../src/white_list_archive/parsers/pesaro_urbino_combined.py).
Vincolare configurazione e metadati della serie prima della sola lettura
dell’[originale verificato](../sources/pesaro-urbino-operational-check-2026-09-10.md),
685.269 byte e SHA-256
`7cadfb4d4473f9100691793b0b695d0c71bf93eebf7b7351060b28196dbe149a`.

1. Riprodurre la tabella di ciascuna delle 21 pagine e il profilo di
   righe del documento. Richiedere orientamento e dimensioni concordi.
2. Verificare su PyMuPDF le parole nelle celle di intestazione e della
   denominazione delimitate da pdfplumber. La denominazione e il campo
   fiscale devono occupare la stessa fascia verticale della griglia.
3. Per il campo fiscale richiedere i due segmenti completi, separati da
   un ritorno a capo nella cella. In PyMuPDF richiedere esattamente due
   parole su linee distinte, con identici caratteri nel medesimo ordine.
   Escludere contenuti misti, spazi interni, disallineamenti, sovrapposizioni,
   valori in celle diverse o già strutturati. Verificare formato e carattere
   di controllo senza correggere, integrare o trasferire caratteri.
4. Verificare l’impronta delle 484 proiezioni integrali in ordine storico
   prima di usare una sola corrispondenza. Il riferimento è `registry.json`
   con SHA-256 `c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7`.
   Selezionare le righe con `source_key == "pesaro-urbino-combined"`
   nell’ordine del file e calcolare `companies.digest(companies.encode(rows))`.
   Il risultato atteso è `b447b91e0a1f026ca82917228289d1a6310124dfc64f45543c3e3c856b8b9e14`.

## Isolamento dei risultati

In `protected-pairs` chiamare `review(store, current)`. Solo il secondo
valore restituito è un rapporto aggregato. Il primo è una funzione privata
oppure `None`. Se presente, applicarla esclusivamente ai gruppi dell’audit
corrente dopo la preparazione delle righe storiche. Verifica nuovamente
l’impronta integrale prima di copiare le sole osservazioni interessate.
Conservare il testo estratto. La sequenza strutturata è distinta e resta
in memoria con l’evidenza di pagina, tabella, riga e colonna per la durata
della verifica. Nessun aggiornamento dello storico, degli originali, dei
parser pubblicati o delle schede. Nessuna trascrizione di identificativi
personali, impronte individuali o posizioni nei log.

Verificare il successo del job sulla revisione esatta. Confrontare
`verified` solo con il saldo della stessa autorità e coorte. Ci si attende
un campo irrisolto in meno e un valore formalmente valido in più per ogni
cella confermata. La misura `confirmed_single` rimane invariata perché
il testo contiene una separazione. L’esito formale non prova titolarità
o identità. Il registro storico continua a esporre la lezione di partenza.

Un esito `held_selection`, `held_original`, `held_readers` o `held_binding`
richiede il riesame della rispettiva prova. In assenza di concordanza non
si aggiunge alcun valore. Con zero riscontri, `first_check` indica la causa
più frequente fra intestazione, riga e cella. Una nuova versione richiede
una prova indipendente. Per ritirare il controllo basta una PR di ripristino.

## Prove riproducibili

In un ambiente Python 3.13 con dipendenze di sviluppo e lettori della
verifica protetta eseguire dalla radice.

```bash
python -m pip install 'pdfplumber==0.11.9' 'PyMuPDF==1.26.6'
python -m pytest -q tests/test_fiscal_spacing.py tests/test_pesaro_urbino_parser_semantics.py tests/test_fiscal_audit.py
PYTHONPATH=src:scripts python tests/test_fiscal_spacing.py
```

L’ultimo comando genera e analizza un PDF sintetico in memoria con
21 pagine e 484 posizioni. Su quel documento i 93 campi su due righe sono
confermati, gli irrisolti passano da 96 a 3 e i validi da 388 a 481.
Questi valori di prova non costituiscono un risultato sull’originale.
