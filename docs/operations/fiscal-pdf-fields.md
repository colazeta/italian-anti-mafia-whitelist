# Campi fiscali PDF e separazioni interne

Il [controllo privato](../../scripts/fiscal_pdf_fields.py) riguarda
la [mappa di #1050](fiscal-residue-map.md) sul censimento di #1028.
Il [job 162322410518](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52471007896/job/162322410518)
ha riprodotto i 538 irrisolti PDF fuori dalle verifiche mirate.
L'impronta `MAP` vincola l'intero rapporto aggregato di quel job.
Le 821 osservazioni del [confronto dei caratteri](pdf-literals.md)
e i controlli già svolti sulle [celle mirate](fiscal-residual.md)
e sulle [separazioni di Pesaro e Urbino](fiscal-spacing.md) restano distinti.

## Scelta della coorte

Sul registro locale con dimensione e impronta conformi al manifesto, 445
osservazioni PDF irrisolte sono esterne alle serie già profilate e ai
supplementi. La ricognizione ha provato soltanto campi interi. Rispetto
all'ipotesi di una sola separazione interna della mappa, ha considerato
anche più separazioni. Le sole ipotesi formali riscontrate su questa
proiezione richiedono caratteri ASCII maiuscoli o cifre già presenti,
con spazi interni. Nessuna cifra aggiunta, sottostringa, lettera calcolata,
combinazione di campi o attribuzione di natura fiscale.

Perugia e Modena comprendono 88 posizioni da riesaminare. La ricognizione
non ha trovato una sequenza completa formalmente valida su quei campi.
Una differenza fra l'originale e la proiezione resta possibile. La prima
prova riguarda sei serie, comprese tutte le loro osservazioni irrisolte.
Le altre 507 delle 538 rimangono fuori da questo confronto.

| Serie e data 2026 | Presenze | Righe fisiche attese |
|---|---:|---:|
| [Agrigento](../sources/agrigento-operational-check-2026-09-10.md), iscritte 4 settembre | 855 | 855 |
| [Benevento](../sources/benevento-operational-check-2026-09-10.md), domande 31 agosto | 204 | 204 |
| [Genova](../sources/genova-operational-check-2026-09-12.md), iscritte 10 settembre | 652 | 652 |
| [L'Aquila](../sources/laquila-operational-check-2026-09-18.md), domande 11 settembre | 276 | 276 |
| [Palermo](../sources/palermo-operational-check-2026-09-19.md), iscritte 18 settembre | 929 | 929 |
| [Pistoia](../../src/white_list_archive/semantic/legacy_positions.py), iscritte 21 agosto | 272 | 514 |
| Totale | 3.188 | 3.430 |

Sulle sei proiezioni verificate, 31 presenze soddisfano la definizione
di irrisolto. È il denominatore della prova dei campi. Solo il job protetto
può stabilire quali concordino sui documenti originali. I riscontri
di pagina e riga pregressi non attestano da soli il contenuto delle celle.

## Procedura

1. Nel job `protected-pairs` richiedere insieme `[residue-map]` e
   `[pdf-fields]` sul push di integrazione verificato. Il chiamante abilita
   il controllo nell'osservatore `inspect_groups(current, groups, report)`
   della mappa. Inizializzare un dizionario separato `pdf_fields` e usare
   `pdf_fields.update(fiscal_pdf_fields.run(store, current, groups, report))`.
   Prestare i gruppi in memoria in sola lettura dopo le correzioni già
   provate. Richiedere sia `fiscal_residue_map.complete(report)` sia
   `fiscal_pdf_fields.complete(pdf_fields)`.
2. Il modulo ricostruisce la partizione PDF inclusi supplementi e
   oscuramenti. Vincola configurazioni, selezione, ruoli, giorni, ordine
   e intere proiezioni con `companies.digest(companies.encode(obj))`.
   Palermo conserva la numerazione discontinua della fonte.
3. Per copie già disponibili passare `originals`, dizionario in memoria
   indicizzato dallo SHA-256. Una copia difforme sospende la serie senza
   nuova richiesta. In assenza della copia si effettua una sola lettura
   con `read_digest_verified`. Il controllo delle posizioni
   `[row-precision]` condivide Agrigento, Benevento e L'Aquila. Evitare
   letture doppie fra invocazioni indipendenti. Nessuna chiamata alla fonte.
4. Si verificano firma PDF, impronta, dimensione fino a 8 MiB e numero
   di pagine fino a 180. La dimensione esatta è vincolata tranne a Genova
   e Pistoia. Per Pistoia manca anche il vincolo separato sulle pagine.
   Ogni copia viene letta in un processo Linux distinto senza credenziali
   nell'ambiente. I limiti per processo sono 1.536 MiB di spazio virtuale,
   150 secondi di CPU e 180 secondi complessivi. La pipe di ritorno
   trasporta solo conteggi a larghezza fissa.
5. Il parser storico deve riprodurre le presenze complete. Agrigento usa
   la riga della griglia e le bande originali, Benevento le date ancorate
   nella tabella. Genova conserva la posizione precedente all'adattamento
   pubblico ed esclude il frammento con data ricavata dal testo di pagina.
   L'Aquila usa la quarta cella della riga datata. Palermo mantiene
   separate le due colonne fiscali. Pistoia richiede tutte le ripetizioni,
   le sezioni, le date e le varianti di sede già riconciliate.
6. Si confrontano con pdfplumber e PyMuPDF i caratteri di ogni campo
   interessato e le ancore di nome, sede e data. Mancanze, sovrapposizioni,
   segni invisibili, intrusioni, ostacoli e divergenze di posizione
   sospendono il riscontro. Una separazione su più righe richiede gli
   stessi frammenti, righe adiacenti e allineate e una riga precedente
   prossima al margine destro. Ogni ripetizione deve avere lo stesso esito.
   La prova riguarda lo strato testuale. Non ricostruisce il testo da immagini.

## Esiti e limiti

`valid` ammette nel solo log protetto un riepilogo integro. `partial`
significa che almeno una copia o una verifica tecnica è rimasta sospesa.
Proseguire sulle altre copie, senza attribuire conferme a quella sospesa.
`compared` richiede il completamento tecnico sulle sei serie e può
comprendere righe ancora da rivedere. In caso di errore preliminare
conservare solo la fase prevista, senza messaggi liberi.

In `evidence` i valori `text_minimum` e `review_minimum` sono limiti
inferiori. Se una delle due categorie raggiunge venti, se ne indicano
venti. Negli altri casi si indicano dieci per parte. Le undici posizioni
in `pooled` restano sempre senza attribuzione nel riepilogo. La voce
`literal_support` rimane `null` anche con zero conferme perché l'intera
sottopopolazione è sotto soglia. Nessun dettaglio per fonte o ruolo.
Nessuna correzione, scrittura persistente, decisione di riuso o pubblicazione.

Le prove locali usano proiezioni pubbliche verificate e PDF sintetici con
pdfplumber 0.11.11 e PyMuPDF 1.26.6. Il job protetto usa pdfplumber 0.11.9
e PyMuPDF 1.26.6. L'esito locale non sostituisce la ripetizione nel job.
Per riprodurre i test usare
`python -m pytest -q tests/test_fiscal_pdf_fields.py tests/test_fiscal_residue_map.py tests/test_fiscal_pdf_literals.py tests/test_fiscal_page_profiles.py tests/test_fiscal_row_anchors.py tests/test_legacy_positions.py tests/test_agrigento_parser_semantics.py tests/test_benevento_parser_semantics.py tests/test_genova_parser_semantics.py tests/test_laquila_parser_semantics.py tests/test_palermo_parser_semantics.py`.
Per il ritiro rimuovere soltanto l'osservatore PDF e la relativa condizione
di attivazione con una PR verificata.
