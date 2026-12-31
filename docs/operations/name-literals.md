# Denominazioni sospese, due originali e un controllo sul supplemento

La [verifica di #1019](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52433966400/job/162200227218)
ha esaminato le 20 schede prive di denominazione su 79.728. Il controllo dei
[bordi e delle ancore](name-boundaries.md) copre 16 schede. Per le altre
quattro si conservano gli esiti delle [prime nove](selected-name-evidence.md)
e delle [undici successive](residual-name-review.md).

| Serie del 2026 | Esito di #1019 | Approfondimento |
| --- | --- | --- |
| Chieti, iscritte del 18 settembre | `anchor_disagreement` | Cinque campi esclusa la denominazione, sul DOC selezionato |
| Catania, iscritte del 6 novembre | `address_clue` | Struttura e delimitazione della cella sul file XLSX selezionato |
| Rimini, osservazione del 21 dicembre | `syntax_hold` | Solo categoria sintattica sul supplemento corrente |
| Cagliari, iscritte del 13 dicembre | `field_hold`, `csv_prefix` | Nessuna rilettura. Il rischio CSV è già stato riscontrato su una cella con quattro lati verificati |

Si controllano due originali per 2.623 schede storiche e, separatamente,
il collegamento a 426 posizioni del supplemento. Rimangono sospese tutte
le decisioni. Questi denominatori non misurano il numero di imprese
distinte o di denominazioni recuperabili.

## Chieti

Il DOC selezionato misura 2.552.320 byte, con SHA-256
`09c9b3ae1b1f4145c2a3795738a8d80d872c9816752cedb31b34cd730d801ddd`.
Il [DOC di dicembre](word-candidate-review.md) ha dimensione e impronta
diverse. L'eccezione al limite del lettore nativo vale solo per questi
byte di settembre. Nessun campo o giudizio si trasferisce tra le edizioni.

L'estrattore approvato con antiword riproduce 759 schede da 1.352
occorrenze. Le sezioni conservate nel registro forniscono 1.333 abbinamenti
distinti fra scheda e settore. Una ripetizione nella stessa sezione non
può essere desunta da questi abbinamenti. Si verifica il limite inferiore
di molteplicità di ogni combinazione dei cinque campi e il totale fisico
separatamente. Si controlla anche che il campo fiscale della scheda
sospesa distingua un solo gruppo nella selezione. Nessuna equiparazione
tra identità tramite questo campo.

I due controlli aggiuntivi omettono la prima colonna. Il lettore MS-DOC
distingue i terminatori di riga dai campi vuoti tramite la tabella dei
frammenti e le proprietà dei paragrafi. Writer usa la stessa conversione
isolata di #1019. Con celle unite, revisioni, istruzioni o larghezze incerte
il confronto salta la riga prima di consultare il testo. Un nuovo blocco
richiede un'intestazione locale per le colonne di riferimento.
La lettura Writer concatena i nodi di testo nello stesso paragrafo senza
aggiungere spazi ai confini dei run tipografici. Gli spazi letterali,
tabulazioni, interruzioni di riga e paragrafi restano separatori. Elementi
di run non interpretabili (inclusi simboli e interruzioni di pagina)
sospendono la riga e azzerano il contesto di intestazione. Nessuna
ricomposizione per eliminare separatori realmente presenti. La modifica
non dimostra il recupero del caso Chieti: occorre la prova protetta sulla
stessa impronta, quando prevista dal coordinatore.

- `coverage` verifica il totale e la copertura dei gruppi delle cinque
  colonne con le relative molteplicità minime. `literal_cover` riguarda
  la grafia dopo la normale gestione degli spazi dell'estrattore.
  `compacted_only` richiede anche il confronto senza spazi e differenze
  di maiuscole. Quest'ultimo può accorpare gruppi distinti e resta diagnostico.
- `anchors` e `header` distinguono chiave assente o diversa, intestazione
  locale non provata, occorrenze insufficienti e divergenze negli altri campi.
  `comparison` confronta separatamente numero, ordine e campi delle
  ricorrenze nei due lettori. `review` sospende il confronto in caso di
  geometria incerta, intestazione mancante o chiave assente.
- Una concordanza fra i due lettori lascia aperto il blocco di #1019.
  La proiezione storica non conserva tutte le ripetizioni originarie.
  Non si legge la denominazione da una riga contigua e non si ricava
  alcun nuovo nome da questo controllo.

## Catania

Il foglio selezionato misura 210.966 byte, con SHA-256
`ccd1a9abbf8144ae4edb43c7df07c1648c0273196a7aff278c03c62b39b733ff`.
Il parser di novembre riproduce tutte le 1.864 schede. La prova verifica
la relazione del foglio con il file XML, la posizione d'origine, le due
intestazioni e il campo fiscale intero. Esclude celle unite, nascoste,
con formule, maschera di soppressione o formattazione condizionale.
Il confronto nelle sole colonne A ed E distingue contenuto continuo,
spazi modificati dalla proiezione, interruzioni o controlli e segmenti
di testo formattato. L'indizio di indirizzo rimane vincolante anche se
il testo coincide. Nessuna suddivisione in presunta denominazione e sede.

## Rimini e Cagliari

Per Rimini si riusa esclusivamente il supplemento prodotto da
`documentary_fiscal.replay` nello stesso job. Il confronto verifica la
selezione e l'impronta di tutte le coppie posizione e data con la scheda
sospesa completa. Restano escluse le 47 righe esterne alla selezione.
La categoria distingue caratteri non stampabili, lunghezza, alfabeto e
regole sintattiche. Non vengono riportati caratteri, testo o coordinate.
`name_validated` resta falso e `original_reads` vale zero per questa prova
aggiuntiva. Non si apre il PDF. Per Cagliari rimane vietato rimuovere o
alterare il prefisso per superare la protezione CSV.

## Esecuzione e riscontro

Nel job `protected-pairs` su push a `main` usare il marcatore isolato
`[name-literals]` una volta. Eseguire la prova separatamente da
`[name-residue]` e `[fiscal-display]` per evitare letture ripetute degli
stessi oggetti. Bastano le dipendenze del job e l'accesso di lettura già
presente in `evidence-archive`. Nessun nuovo servizio o contatto con le fonti.

[Il modulo](../../scripts/fiscal_name_literals.py) espone
`run(store, path, current, supplement)`. Riceve il percorso del registro
storico con SHA-256 `c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7`.
Confronta selezione, configurazione, intera serie e scheda sospesa prima di
leggere una sola volta ciascun originale dal deposito. I processi separati
ricevono solo l'originale pertinente su standard input, senza credenziali.
La conversione impiega un profilo temporaneo con macro e aggiornamenti
esterni disabilitati. Si controllano nuovamente byte e impronte e l'intera
proiezione approvata. Non si salvano documenti, estratti o impronte personali.

Verificare `complete(report)` e registrare in #808 revisione, run, tentativo
e soli esiti di `Name literals`. `selection_hold`, `original_hold`,
`reader_hold` e `unverified` danno misura incompleta. Se fallisce uno dei
due lettori aggiuntivi del DOC rimane visibile l'esito dell'altro.
Un rapporto completo
può confermare blocchi di merito. Nessuna approvazione, correzione, scrittura
o pubblicazione. Per il ripristino usare un revert revisionato senza interventi
sui dati.

```sh
python -m pytest -q tests/test_fiscal_name_literals.py tests/test_fiscal_residual_names.py tests/test_fiscal_name_boundaries.py tests/test_documentary_fiscal.py
```

Le prove locali sono sintetiche. La verifica delle copie reali richiede
l'esito protetto sulla stessa selezione.
