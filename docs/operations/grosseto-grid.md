# Grosseto, verifica di due cartelle di lavoro per ruolo

La [selezione di settembre](../sources/grosseto-operational-check-2026-09-19.md)
usa il 19 settembre 2026 come giorno di osservazione. Il 5 dicembre alle
08:29:49 UTC entrambe le versioni candidate erano state acquisite. Le domande
hanno un campione di parole insufficiente per il confronto standard. Il
[controllo](../../scripts/fiscal_grosseto_grid.py) confronta per intero le
quattro griglie senza abbassare quella soglia. Nessuna delle date di cattura,
dei nomi delle cartelle o delle singole domande sostituisce la data
dell'edizione.

| Ruolo | Byte selezionati | Righe per sezione | Gruppi selezionati | Byte candidati |
|---|---:|---:|---:|---:|
| Iscritte | 61.019 | 762 | 406 | 61.967 |
| Domande | 13.878 | 35 | 12 | 13.678 |

Prima della lettura si controllano la revisione in esecuzione e cinque
ricevute indipendenti di una sola visita completa nell'indice
`506e681e4b7ac85ac57ede4c2845612c982216d1`. I vincoli comprendono i due
URL di settembre, i due di dicembre, la pagina ufficiale, gli indirizzi
risolti, le dimensioni, le impronte e i ruoli. Il confronto delle etichette
della pagina resta distinto dal valore delle celle.

1. Leggere il solo foglio visibile `Foglio1` con openpyxl e riscontrare
   ogni cella con il valore e il tipo XML. Controllare calendario, indirizzi,
   dizionario condiviso, disaccordi ed eventuali righe nascoste.
2. Rendicontare tutte le righe, comprese quelle vuote, i titoli, le
   intestazioni e i marcatori. Le dieci sezioni possono essere vuote. Conservare
   i casi irrisolti. Formule, contenuti inattesi e sezioni fuori sequenza
   impediscono di attestare un confronto completo.
3. Per la griglia selezionata richiedere la riproduzione delle posizioni
   fisiche e di ciascun raggruppamento del lettore approvato. Confrontare
   separatamente le occorrenze tipizzate per sezione e le combinazioni di
   attributi con le rispettive sezioni. Preservare le molteplicità. La
   sola denominazione non stabilisce un collegamento. Una differenza tra
   gruppi non dimostra l'ingresso o l'uscita di un'impresa.

## Verifica e limiti

Usare `pytest -q tests/test_fiscal_grosseto_grid.py`. Per verificare
l'indice locale in un clone con la revisione del robot disponibile usare
`PYTHONPATH=src:scripts python -c "import fiscal_grosseto_grid as f, subprocess as s; print(f.verify_index(s.check_output(['git', 'show', f.REVISION + ':state.json'])))"`.
L'esito richiesto è 5. La prova in archivio richiede un push autorizzato
su main con il marcatore isolato `[grosseto-grid]` una volta nel messaggio
e il job protetto `review-914` già disponibile.

Conservare il riepilogo aggregato `grosseto_grid`, la revisione, il job e
il tentativo. Un controllo riuscito richiede entrambe le misure e la lettura
della pagina. Esigere anche `complete_comparison` per ciascun ruolo prima
di usare le intersezioni. Senza tale esito le differenze restano n.d..
Il controllo non registra nuovi legami fra documento e serie, non aggiorna
il selettore, non scrive sul deposito e non attribuisce date o titoli
amministrativi. Il ripristino avviene tramite PR sul solo controllo.
