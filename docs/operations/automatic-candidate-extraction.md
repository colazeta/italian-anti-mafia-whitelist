# Automatic private extraction of newly discovered White List documents

## Scope

The Prefecture robots monitor 106 territorial authorities and archive
verified source bytes in the protected evidence store. The existing
`auto_transform` worker parses changed **previously associated resource URLs**
into private immutable snapshots and verifies the archived output independently.
A separate SQL pass can update `source.parse_snapshot` following a positive
[database preflight](transform-database-availability.md).

For Catania XLSX, the provisional workflow uses the separate
`catania_candidate` family: it requires the expected column headers but
accepts a changing number of data rows, preserves raw malformed sector/date
cells and flags formula, identifier and outcome anomalies. It **does not**
relax or modify the exact-SHA official November 6 release parser. Newer
Perugia PDFs and several other prefectural formats still need additional
schema-family adapters: a parser that is intrinsically pinned to one edition
cannot be safely repurposed by replacing its input hash.

A newly discovered PDF/XLSX/DOC/CSV at **another URL** has previously remained
an unbound `<authority>-robot-discovery` capture. It must **not** be relabelled
as a confirmed listed/applicant SourceSeries merely because its filename
looks promising.

## Additional automatic stage

The existing `transform-reviewed-captures.yml` workflow now also invokes
`white_list_archive.acquisition.candidate_extract` against the same frozen
trusted main revision and frozen robot-state revision. This is done after the
reviewed-source processing step, even when a different approved source fails
or requires quarantine.

The candidate extractor:

1. Inspects source-check metadata for resources with the explicit
   `candidate` role, excluding already associated URLs and landing pages.
2. Restricts candidates to the Prefecture's configured HTTPS host(s),
   relevant document filenames and supported input extensions.
3. Selects a **single parser hypothesis** from the same reviewed Prefecture
   using compatible format and, where the filename has an unambiguous signal,
   listed versus applicant population. Unclear or multiple matches are
   deferred; these heuristics never assign an official source series.
4. Requires a real immutable `<authority>-robot-discovery` capture with a
   valid digest, positive size and timezone-aware capture timestamp.
5. Reads the original source bytes from the protected archive and verifies
   the complete private capture catalogue/manifest, size and SHA-256.
   **No public or live download occurs in the extraction worker.**
6. Runs a compatible parser or, for Catania XLSX, a separate unpinned candidate parser with
   `reference_date=""`. Rejects empty outputs or parser lineage failure.
   Flags source row count, sector count, date and status drift.
7. Re-keys extracted provisional rows to the verified
   `<authority>-robot-discovery` capture, including the **new document URL**,
   true document SHA-256 and source row ordinal. The older approved URL and
   registered series key are retained only as parser-selection hypotheses,
   never as evidential attribution for the new document.
8. Writes the **complete parser output and diagnostics** to an immutable,
   content-addressed private `operations/v1/candidate-extract/` receipt,
   then independently reads back the exact result. A repeat input/parser/code
   identity reuses the stored extraction instead of rerunning the parser.

A parser mismatch after verified archive readback is stored instead as a
`quarantined_candidate_extraction` receipt containing the error class,
a fixed processing stage, the unbound source identity and zero rows. Subsequent runs reuse this immutable
quarantine until the source/parser/code identity changes; failures cannot
indefinitely consume the six-new-attempts-per-shard budget. Provider/archive
readback failures are not cached as parser mismatches.

Each successful extraction carries `review_status=unapproved_candidate_extraction`,
`publication_approved=false` and a **null** source reference date.
The original unbound discovery capture remains unbound. No source
administrative date, canonical entity decision or publication event is inferred.

Each shard budgets six new attempts per execution, four for documents verified
on the robot's latest check and two for history. Both queues rotate across
authorities by UTC day. When one queue is exhausted the other uses its spare
capacity. A reused receipt consumes no attempt. See `current_check_attempts`
and `historical_attempts`. A recent check alone cannot establish an edition
date. Deferred work receives no processing credit.

### Progress across commits

A repository commit formerly invalidated all extraction results, including
quarantines, even for an unrelated operational note. Schema 2 retains the
exact producing commit and capture manifest digest inside each private
receipt. Its identity uses URL, source, digest, byte length, configuration,
parser hypothesis and the Git objects for the interpretation, extraction,
archive reader, persistence code and runtime definition. Reuse requires
matching objects at the producing and consuming revisions, exact private
readback, the receipt checksum and an unapproved outcome. Missing Git history
limits the lookup to the exact commit. Legacy receipts stay untouched.

The public summary distinguishes `new_attempts`, `attempted_authorities`,
`fresh_quarantines`, `reused_quarantines` and `unverified_attempts`. A
verified quarantine remains a failure and uses no new slot on reuse. A failed
archive read, filesystem error or failed receipt check consumes one attempt
and remains retryable. The combined quarantine count includes unverified
attempts. Do not equate that total with newly interpreted documents. Only
aggregate counts leave the protected worker. Discovery for authorities with
no reviewed mapping stays separate from parser selection.

### Reading the transform log

Each shard emits one `transform_triage` line per worker that reaches its
report. Check `bound_archive`, `bound_sql` and `unbound` separately. A
missing line gives no processing credit. `verified_rows` counts observations
parsed and read back on this pass. `reused_rows` counts observations verified
from previous interpretations. The same source can occur in multiple passes.
These figures do not estimate distinct companies or new administrative events.
`report_verified` concerns the separate private operating report. A null value
means that its write was not attempted.

Failure counts group by the public catalogue's authority, role and parser
profile, processing stage, reason and a fixed set of error classes. For an
unbound candidate these labels describe the hypothesis only. The stage shows
which reader last refused the input or whether the archive, output contract or
persistence path failed. Earlier receipts without a stage show `unknown`.
A fresh or previously verified parser refusal remains a failure. A failed
verification remains retryable. Compare the counts with the existing
quarantine and readback totals before choosing a repair. No source key, URL,
capture ID, row, exception text or storage location is printed. The uploaded
summaries retain their existing contract.

## Where outputs go

| Output | Destination | Contents |
| --- | --- | --- |
| Unmodified source evidence | Protected private archive | Original bytes and immutable capture catalogue |
| Successful candidate extraction | Protected private archive `operations/v1/candidate-extract/` | Full unapproved extracted source rows, parser diagnostics and SHA provenance |
| Detailed operating report | Protected private archive `operations/v1/transform/` | Source-level status, QA flags and error classes; no exception text |
| Public Actions report | GitHub Actions artifact, 14-day retention | Aggregate counts only; no names, tax identifiers, source URLs or storage keys |
| Previously reviewed source snapshot | Protected PostgreSQL via `auto_transform` | Independently read-back parse snapshot, still unapproved for public release |

This separate candidate store is deliberately **not** a new `source.parse_snapshot`
table, since the identity of an unbound source is not yet a reviewed source series.
Promoting a candidate to a registered series and later to the public release
still requires source-context/edition review, stricter schema-specific QA and
an explicitly selected versioned publication manifest.

## Current limitations

- Candidate parser selection is deliberately conservative and only works
  where exactly one plausible reviewed *scalar* parser matches the file
  extension and population hint. Bundles, unfamiliar layouts, ambiguous
  candidates and unreviewed authorities remain unresolved.
- Exact extraction of newer content is not evidence that a previous parser
  is semantically compatible. QA flags and any parser outputs must be
  reviewed before promotion.
- Scanned PDFs cannot be reliably extracted by the existing text parsers.
- The protected private archive is mandatory; the workflow does not
  silently produce a public-only substitute when it is unavailable.
- Candidate parsing is bounded per shard. A backlog is explicit, rather
  than silently counted as completed.
- The public UI is not a source of truth for private candidate staging.

## Operational check

Inspect the `Transform reviewed captures into private observations`
GitHub Actions run and the four `white-list-candidate-extract-status-*`
artifacts. Confirm separately how many inputs were examined, extracted,
reused, quarantined, blocked and deferred. Check the protected review
receipts before approving a new source series or public edition.

The transform never deploys Pages or modifies
`data/publication/public_snapshot.json`.

## Catania 13 November candidate-source QA

An additional **read-only step in the existing protected transform workflow** (shard 0
only) checks the two original 13 November Catania XLSX SHA-256 pins already
documented in issue #267, using the primary content-addressed archive. It
does not fetch a live URL, change the source registry, issue a new capture,
dispatch another workflow or write to PostgreSQL.

For each original, the step verifies the complete bytes against the frozen
digest and runs the separate provisional Catania candidate parser *without*
an administrative reference date. It emits aggregate source-observation and
status counts and a closed set of quality counters only. The extracted rows
remain ephemeral, and exception messages, raw names, identifiers, private
storage keys and original URLs are never logged.

The reported states are distinct:

- `unknown`: the exact original could not be positively read back; this
  **does not** establish loss or absence;
- `layout_or_parser_review_required`: the original bytes were positively
  verified, but its unapproved sheet/row contract failed;
- `provisional_extraction_for_review`: the exact bytes passed the provisional
  parser, yielding only *candidate* source-row statistics.

Positive primary-byte verification **does not** verify immutable capture
catalogue provenance, associate a robot-discovery capture with a reviewed
SourceSeries, establish the official 13 November edition date, approve the
physical parser, create a `SourceEdition`, create a semantic/canonical
observation or authorise new public records. The independent capture/catalogue
receipt, full layout/row/date/sector/status review and a separately versioned,
fail-closed production parser are still required before an incremental public
candidate and selector change.

The listed parser separately counts expiry cells containing Excel formulas as
`source_expiry_formulas`. This is an informational source-layout count, **not**
itself an error or a date inferred from a formula. `formula_without_cached_date`
is a distinct quality flag that must be retained. The private QA aggregate keeps
both counters distinct, accepts only its documented closed diagnostic keys, and
quarantines unknown counters or parser mismatches. No value, formula or person-
level row is published by this read-only check.

For a verified original that fails the provisional parser, the report now
records only a **closed diagnostic category** (for example, header identity,
worksheet bounds, incomplete data-like row or unclassified source row).
Unknown errors are assigned `other_review_required`. Neither workbook values
nor exception messages enter the public report. This classification is for
triage, not a new parser approval or a reason to drop source rows.

A failure of this read-only diagnostic is isolated from the other transform,
backfill and quarantine lanes. The existing private source reports remain the
authoritative location for detailed review. The latest selected public release
must be preserved until the newer inputs pass their own complete controls.

### Catania 13 November — aggregate-only ambiguous-row triage

When the exact verified listed workbook produces the known
`unclassified_data_like_row` rejection, the protected read-only probe also
counts source-row **shapes** over that same workbook and validated header.
The separate summary distinguishes full anchor rows, incomplete anchors,
ambiguous rows before/between/after anchored rows and two non-exclusive
categories of populated cells (name with office; other non-anchor cells).
It never emits a cell value, source row number, identifier, address, hash of
a row, original URL or private object coordinate. The triage is `null`
when its independent workbook inspection fails or when another parser error
occurs; unknown remains unknown. Its counts are not records accepted by a
production parser and cannot be added to publication totals.

This helps determine privately whether the new XLSX layout contains an
interleaved continuation, extra administrative annotation or another
source-specific structure requiring review. **No ambiguous row is skipped,
reinterpreted or published.** The same exact source hash, Catania-specific
parser approval, capture/catalogue binding, documented edition date,
listed/applicant QA and unchanged non-Catania release comparison remain
mandatory. Synthetic XLSX regressions verify aggregate counts and redaction.

### Catania ambiguous-tail cross-check (source-only)

The same read-only and fail-closed layout probe also counts, **without emitting
any source text**, whether ambiguous rows' cleaned name text matches a name in
any complete-anchor row of that *same exact workbook*, whether both name and
office text match such a row, and whether a row has only those first two fields
populated. Counts are aggregated across the workbook: no exact string, hashed
identity, row position, individual result, or private coordinate leaves process
memory. These are literal text-equality diagnostics, **not identity resolution**:
repeated names can denote different entities and matches do not establish a
continuation, a duplicate, or a harmless note. Non-matches cannot prove a new
company or approve a row with missing source anchors.

This information narrows the private review of the ten trailing ambiguous rows
observed on the pinned 13 November listed source. Every ambiguous row continues
to fail the existing physical parser; no omitted-record exception, new edition,
semantic status, administrative date, source binding, public candidate or
publication is authorised. A source reviewer must still inspect the exact
original privately and document the row treatment before a format-specific
production parser is considered. Synthetic regression checks enforce the
aggregate-only report boundary.


### Exact Catania listed ambiguous-tail private reviewer packet

The separate, existing protected transform worker now stages an **immutable,
source-only, row-level packet exclusively inside the private evidence archive**
for the original Catania listed XLSX of 13 November. The exact original SHA
and a closed workbook/header/layout contract are mandatory before any private
row is selected. The packet retains the ten previously ambiguous trailing
rows, their physical worksheet coordinates, original Excel cell types,
styles, number formats and values solely for authenticated source review.
It does **not** infer that those rows are duplicates, footers, applicants,
administrative status events or companies eligible for public dissemination.

The object key is content-identity-derived, written with conditional create,
and fully read back. Repeated code/input reuses the identical immutable
private packet; a conflicting existing packet fails closed. Logs and public
Actions artefacts carry only aggregate counts and the digest of the *private
review packet*, never source rows, private storage keys, row identifiers,
names, addresses, URLs or provider exception messages. The packet does not
constitute a reviewer signature, capture-catalogue validation, SourceEdition,
parser approval, semantic projection, canonicalisation or a release decision.
The approved 6 November Catania observations and the selected Alessandria
release are unchanged.

If the exact worksheet shape differs from 1,887 complete-anchor rows followed
by ten ambiguous rows, or one incomplete-anchor row appears, the private
packet is **not** created. These counts are for the specifically frozen
13 November original only, not universal publication acceptance thresholds.
The private row reviewer must establish the meaning and disposition of all
ten rows against the original and document source identity, date, population,
sector/status treatment and provenance before a separately versioned
production parser can be proposed. The new private-review step is isolated
as a best-effort lane inside the existing transform workflow; other
acquisition/backfill activities are not interrupted by its failure.

### Legacy DOC applicant profiles and Parma attachment review

In [shard 3 on 28 December](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52338980458/job/161878370954)
the worker attempted six inputs and recorded three fresh refusals. The
Imperia and Prato approved readers both require a previously reviewed
reference date. A new DOC cannot inherit that date. The private fallback
now verifies source, role, approved predecessor parser, office document
signature, digest and a complete seven-field header before taking a
candidate name and tax field from the same observation.

Imperia uses numbered DocBook table rows. Activity-only continuations
remain attached to their physical anchor. Prato uses the start and end
pipe-token ordinals relative to the header. Missing boundaries or header
drift stop the layout. Unconfirmed identities remain held at their
locators. Normalised reader cells and the unaltered original remain private.
All administrative dates remain unassigned and the review-only status
remains unknown. Exact public readers and approved series are unchanged.

For the historical Parma PDF only its pinned size and digest together
with positive institutional telephone clues and no conflicting register
headings can create a manual attachment receipt with zero rows. The
filename has no decision role. Further editions require separate review.
The standard scheduled queue and fresh-attempt cap apply. The
`new_candidates` and `new_attachments` counters in the triage log use
only public predecessor profiles and verified fresh receipts. A missing
held count means the reader supplied no row-level holding metric.

### Reproducing a queued transform (#225, #808)

The trusted main commit is the Actions event SHA. A moving main checkout previously
made a run appear to test a different revision. For example, run 52350983873
reported head 1591d37 and executed 7a3876b. Check the freeze job's
`Transform inputs` line for the attempt, trigger, main SHA and robot-state SHA.
Robot-state is sampled at freeze time. It may have advanced since the triggering
sweep. Compare both SHAs and the exact capture inputs before attributing a recovery.
The existing schedule, archive permissions and four-shard concurrency are unchanged.

For unbound candidates, retry a typed transient lookup, verified archive read,
conditional write or independent readback at most twice after the initial call
(1 and 2 seconds). Each retry repeats only that operation. After a lost write
acknowledgment the conditional write may find the object already present.
Exact payload equality on readback remains mandatory. Never retry a parser,
integrity failure or access denial as transient I/O. Duplicate ordinals in one
candidate would generate identical record locators and require a zero-row
quarantine. A retained refusal still fails the worker. Compare new and reused
quarantines and unverified attempts separately. The next normal robot-triggered
run must be checked independently of push acceptance. No automatic release.
Rollback by reviewed revert, retaining all prior private receipts.

## Bilancio riproducibile di un tentativo

Dalla radice del repository eseguire con Python 3 e gh autenticato in lettura

```sh
python research/candidate_balance.py 52385071265 1
```

Sostituire entrambi i numeri con run e tentativo del trasformatore. Il
[controllo](../../research/candidate_balance.py) legge metadati e log da GitHub
Actions. Richiede main, quattro partizioni distinte dello stesso tentativo,
lo stesso commit, rendiconti privati verificati e conti coerenti. I log
vengono elaborati in memoria con la normale cache locale di gh. Non allegare
i log al rapporto. Se mancano dati o cambia il formato, il comando si ferma.
Controllare i singoli job prima di usare un altro canale di lettura autorizzato.
Uno zero non può sostituire un log mancante.

Il codice di uscita riguarda il calcolo del bilancio. Verificare sempre
`transform_succeeded` ed esito delle singole fasi. La misura riguarda solo
i candidati privi di associazione. Un tentativo nuovo conta una volta tra
estrazioni, allegati nuovi da esaminare, nuove quarantene ed esiti non verificati.
Il totale delle quarantene comprende anche i riusi e i tentativi non verificati.
Le letture di righe nuove e riusate rimangono separate. I conteggi dei due
gruppi non identificano imprese distinte. Le righe di griglia trattenute
restano fuori dalle righe estratte. Due esecuzioni possono esaminare file
diversi, anche con lo stesso numero di tentativi. Nessuna autorizzazione
di pubblicazione discende dal bilancio.

### Confrontare tentativi, anche quando gh non restituisce il testo

Un comando `gh run view --log` può terminare con codice zero e testo
vuoto. Il bilancio ordinario deve continuare a rifiutarlo. Dove è disponibile
la lettura diretta dei log dei job, si può produrre una ricevuta minima per
ciascun tentativo. Il file di destinazione non deve già esistere.

```sh
python research/candidate_balance.py 52385071265 1 --collect /tmp/coorte-a.json
python research/candidate_balance.py 52393971951 1 --collect /tmp/coorte-b.json
python research/candidate_balance.py 52385071265 1 --aggregates /tmp/coorte-a.json
python research/candidate_series.py /tmp/bilanci /tmp/coorte-a.json /tmp/coorte-b.json
```

Per ogni partizione `--collect` usa il log del singolo job, dopo il comando
`candidate_extract` ed entro i secondi di inizio e fine dello step dedicato
su GitHub. Richiede un unico riepilogo e un unico `transform_triage` per
`unbound`, nell'ordine indicato. Scrive solo dopo aver verificato tutte le
partizioni, senza log grezzi, errori privati, nomi, documenti o identificativi
di impresa. Se il canale non rende disponibili gli output, non tentare di
aggirare le restrizioni. Un operatore che già dispone dei log tramite un
connettore autorizzato può fornire gli stessi campi aggregati con
`--aggregates`. In assenza di prova lasciare il bilancio non disponibile.

La ricevuta JSON versione 1 ha le chiavi `schema`, `run`, `attempt`, `revision`
e `parts`. Le quattro parti in ordine 0–3 riportano `job`, `step`, `reported_at`,
`triaged_at` (UTC al secondo), `counts` e `triage`. La proiezione esatta è
definita da `_projection` in [candidate_balance.py](../../research/candidate_balance.py).
I campi aggiuntivi o duplicati sono rifiutati. `--aggregates` controlla su
GitHub repository, workflow, revisione, tentativo, job, step e intervalli
temporali. Il suo risultato è etichettato `supplied_aggregates`. L'impronta
SHA-256 identifica il file ricevuto, ma non autentica la trascrizione dei
conteggi. Verificarla separatamente rispetto agli output prima di usare la
misura. Il metodo di lettura non viene modificato automaticamente.

[Il confronto](../../research/candidate_series.py) produce `tentativi.csv`,
`tentativi.json` e `tentativi.md` in una cartella nuova. Conserva una riga
per run e tentativo, senza riunire documenti di coorti distinte. Rifiuta
duplicati e confronti parziali. La validazione richiede i metadati remoti
anche per un bilancio conservato. Per la riproducibilità conservare le
ricevute aggregate e il risultato assieme al riferimento al commit del codice.

Eseguire `pytest -q tests/test_candidate_balance.py`. Nessun nuovo trigger,
scrittura remota o effetto sui controlli di pubblicazione. Per rimuovere
il controllo basta una PR di revert revisionata.

## Verifica delle 14 quarantene del 28 dicembre 2026

Il [tentativo 1 di 52385071265](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52385071265)
ha registrato 14 nuove quarantene su 24 tentativi, oltre a 24 riusi.
Sette rifiuti riguardano il controllo delle intestazioni PDF, due le griglie
PDF, quattro i lettori registrati e uno il contratto di uscita.
Il totale riguarda documenti candidati. Le righe trattenute nei documenti
letti appartengono a un conteggio separato.

[La verifica mirata](../../scripts/review_candidate_receipts.py) ricostruisce
la sequenza compatibile per ciascuna partizione usando il codice di selezione,
la configurazione a `69d99b9`, lo stato dei robot a `49baf59` e la rotazione
UTC. Il riscontro dei profili e delle quote indica sei riusi seguiti da sei
nuovi tentativi per partizione. L’impronta delle 48 chiavi in ordine vincola
la ricostruzione. Si leggono dal deposito soltanto le 14 ricevute ipotizzate
e gli originali con relativa prova di acquisizione.

Le ricevute non contengono l’ID del job. Prima di mostrare un profilo si
richiedono la finestra UTC del passo 62 del job corrispondente, la stessa
revisione, l’identità e l’integrità della ricevuta, lo stadio e l’errore
attesi, la quarantena senza righe, lo stesso manifest e i byte verificati.
Un disallineamento temporale o un metadato mancante sospende il confronto.
Il ruolo del profilo resta un’ipotesi anche dopo queste verifiche.

Per la prima prova protetta il messaggio del commit di integrazione su
`main` include `[review-52385071265]`. Si usa il job esistente `review-914`
di National fiscal audit, con accesso in lettura a `evidence-archive`.
Usare un solo marcatore di revisione per commit. Nessun nuovo calendario.
Controllare `candidate_review_52385071265` e richiedere 14 ricevute
verificate e 14 diagnosi. Un caso bloccato non impedisce gli altri e fa
fallire il job. Se i conti non quadrano, riesaminare le prove prima di
qualunque nuovo tentativo.

Per i PDF la controprova conta intestazioni esplicite distinte per ruolo
e applica i controlli stretti di griglia solo con ruolo univoco. I conteggi
`strict_grid_candidates` e `strict_grid_held` misurano il risultato in memoria.
Servono a scegliere i casi per una verifica indipendente del layout. Non
rimuovono la quarantena e non approvano un nuovo lettore. Nessuno scritto
nel deposito, nel database o nel registro. Ripristino tramite revert revisionato.
Verifica locale con `pytest -q tests/test_candidate_receipts.py`.

### Estrazione privata di campi dalle 14 ricevute

Il [riscontro del job 162057742269](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52391733839/job/162057742269)
ha confermato 14 ricevute su 14 e zero promozioni. Tre PDF eccedevano
il limite di pagine, sette richiedevano una lettura diversa della griglia
o delle etichette, due documenti Office si fermavano sulla configurazione
o sulle attività. Parma e Pordenone avevano ciascuna tre pagine senza
tabelle. Restano da esaminare visivamente e sono esclusi dall’estrazione.

Per la seconda prova includere solo `[recover-52385071265]` nel messaggio
di integrazione su `main` con lo script nel diff. Il job esistente
`replay-916` ricontrolla le 14 ricevute e le acquisizioni congelate.
Il ramo `review-914` resta in sola lettura. Nessuna nuova richiesta alle
prefetture. Per Roma, Viterbo e Perugia il limite locale è 400 pagine.
Gli altri PDF richiedono il numero di pagine già misurato e, per le
griglie, gli stessi totali di righe e celle. Nessuna modifica ai limiti
o alle chiavi dei lettori ordinari.

Si conservano separatamente solo coppie denominazione e campo fiscale
con posizione fisica univoca, lettura nella stessa riga, blocco o fascia
e controllo formale del singolo identificativo. Le coordinate partono
da uno e indicano pagina, tabella e riga per le griglie, pagina e ordine
del blocco per Ascoli e Roma, pagina per Viterbo, tabella o foglio e riga
per Office. I valori sono quelli letti, con ricomposizione spaziale per
il testo posizionato. Non si completano frammenti, non si interpreta
il tipo fiscale, non si assegnano stati o date. Le attività sconosciute
di Arezzo restano da classificare. I campi possono essere incompleti.

Per ogni documento con almeno una coppia lo script conserva una prova
`physical_cell_review_52385071265_v1` nel deposito privato delle
osservazioni con impronte di ricevuta, acquisizione, originale e revisione.
La chiave deriva dal contenuto. A parità di revisione e risultato il
riavvio ritrova la stessa chiave. Scrittura condizionale e rilettura
integrale obbligatorie anche in caso di collisione. I messaggi
`candidate_cells` riportano soltanto indicatori tecnici e conteggi.
Verificare 14 tentativi, zero errori e zero promozioni. Un errore
blocca quel documento e rende negativo il job anche se altri documenti
hanno già prodotto prove. Zero coppie indica assenza di recupero.
Le coppie non certificano la completezza, l’identità dell’impresa o
l’edizione. Ogni quarantena resta in vigore. Un eventuale revert
revisionato rimuove il percorso e preserva le prove private immutabili.
Test locale con `PYTHONPATH=src pytest -q tests/test_candidate_receipts.py tests/test_recover_candidate_cells.py`.

### Ripresa senza riscrivere le prove già conservate

Il [primo passaggio](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52411527115/job/162124489362)
ha conservato 4.096 coppie in otto documenti ed è fallito su due controlli
di struttura. Due PDF hanno dato zero coppie e altri due attendono la
verifica delle immagini. Le quattordici quarantene restano attive.

Per riprendere usare il medesimo marcatore di recupero su un aggiornamento
verificato dello script. Il job verifica da capo ricevute, originali e
impronte di tutti i documenti. Le otto copie immutabili v1 devono esistere,
essere rileggibili e corrispondere a contenuto, revisione, acquisizione e
ricevuta. Non vengono ricalcolate né riscritte. Le eventuali nuove coppie
vanno in copie separate v2, esclusivamente nel deposito privato.

- Sassari legge prima le celle fisiche di tutti i fogli. Formattazioni vuote
  fuori dal rettangolo non sono dati. Celle non vuote oltre i limiti bloccano
  il documento, come un tracciato non univoco. Formule e valori numerici
  nei tre campi iniziali restano sospesi.
- Foggia conserva le posizioni fisiche reali, esige la stessa intestazione
  esplicita una volta per pagina ed esclude il prefisso. Ascoli Piceno
  richiede etichette adiacenti nello stesso modulo a due colonne, con il
  solo eventuale indirizzo intermedio. Gorizia verifica anche intestazioni
  spezzate su due righe contigue della stessa griglia.

Richiedere `failures=0`, `reused_pairs=4096`, `promotions=0`. Distinguere
`new_pairs` dalle copie rilette e controllare i residui documento per
documento. Nessuna autorizzazione di rilascio, correzione dei lettori
ordinari o sostituzione delle ricevute di rifiuto. Il ripristino del codice
tramite PR lascia sia le copie v1 sia le eventuali v2 recuperabili.

### Controprova delle due griglie senza coppie

Il [riscontro del 29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52423436679/job/162164909847)
ha riletto le otto copie v1 e aggiunto due copie v2, Sassari con 512
coppie e 9 sospensioni e Ascoli Piceno con 256 e 7. Sono 4.864 coppie
conservate su dieci documenti, senza promozioni. Le 14 ricevute di rifiuto
del tentativo `52385071265-1` restano il riferimento. Parma e Pordenone
richiedono una verifica separata delle immagini.

La ripresa con `[recover-grids-52385071265]` usa il medesimo job protetto.
Scegliere solo questo marcatore nel push su main, con HEAD e origin/main
uguali alla revisione dell'evento. Il [lettore v3](../../scripts/recover_candidate_grids.py)
è separato dal [lettore v2](../../scripts/recover_candidate_cells.py).
Quest'ultimo deve coincidere byte per byte con la versione di `433fa04`
per consentire la ripresa delle [cinque autorità](../../scripts/recover_five_cells.py).
Restano invariati sia il percorso del secondo esame sia il controllo dei
lettori precedenti. Una modifica diretta a tale file renderebbe quella
ripresa impossibile. La v3 consente nuove misure solo sulle due griglie.
Richiedere `attempted=14`, `failures=0`, `reused_pairs=4864` e
`promotions=0`. La rilettura delle dieci copie deve confermare per
ciascuna impronta, versione del metodo, revisione, acquisizione, originale,
rifiuto, cardinalità e assenza di approvazioni. Una copia mancante o
diversa blocca il documento. Il processo non la rigenera.

| Documento congelato | Pagine | Righe fisiche | Celle | Controllo sulla struttura |
| --- | ---: | ---: | ---: | --- |
| Foggia, iscritte | 24 | 486 | 4.374 | Una testata completa a pagina, 120 righe prima delle testate e nessuna riga bianca |
| Gorizia, domande | 2 | 72 | 478 | 26 righe di sei colonne e 46 di sette, 17 righe bianche per il primo lettore |

Per queste due griglie PDFium rilegge il testo di ciascun rettangolo
individuato da pdfplumber. Due motori di testo condividono quindi i confini
della griglia. Foggia esclude tutti i prefissi. Gorizia richiede nella
stessa tabella una sola coppia di etichette esplicite, anche su due righe
contigue. La presenza di un numero formalmente valido in quarta o quinta
colonna non identifica il campo. Nessuna testata passa alla pagina o
tabella successiva.

Foggia ammette una seconda verifica se la testata e il corpo hanno lo
stesso numero di rettangoli contigui, con piccoli scarti di allineamento.
Ogni bordo verticale deve differire di al massimo sei punti e la larghezza
comune deve coprire almeno nove decimi di ciascun rettangolo. La posizione
alternativa deve essere vuota nell’altra partizione. Entrambe le date
devono concordare ed essere in ordine cronologico. I due motori rileggono
nome e identificativo nel solo spazio comune. Le quattro letture per campo
devono coincidere. Le eventuali coppie così recuperate sono comprese nel
totale e identificate da `retained_intersections`. Queste soglie di cautela
non stimano l’accuratezza del documento.

Per ogni coppia servono confini orizzontali corrispondenti alle etichette,
la medesima riga fisica e due letture concordi dopo il solo confronto
degli spazi. Sono esclusi stati amministrativi nel nome, campi multipli,
identificativi interrotti o con controllo formale fallito. L’eventuale
etichetta fiscale davanti a un unico valore letterale resta conservata
insieme alla lettura grezza. La copia privata v3 registra pagina, tabella,
riga, colonne e rettangoli in punti PDF con origine in alto a sinistra.
Nessuna interpretazione del tipo fiscale, dello stato o dell’edizione.

Verificare per ogni griglia che coppie, sospensioni, righe di testata e
righe bianche sommino alle righe fisiche. Le cause con prefisso `held_`
contano una sola volta ogni sospensione. Gli altri indicatori su campi,
etichette e lettori sono diagnostici e possono sovrapporsi. Contare come
nuove solo le coppie in `new_pairs` dopo la rilettura della copia v3.
Nessun dato individuale nei log o nel registro pubblico. Il revert
revisionato lascia recuperabili tutte le copie già conservate.
La suite `tests/test_recover_candidate_grids.py` include due PDF sintetici
con le dimensioni delle griglie congelate ed esegue entrambi i lettori.

La terza prova controlla anche nel comando il tipo di evento, il job, il
ramo, il marcatore e la corrispondenza tra SHA eseguito e commit ricevuto
prima di inizializzare il deposito. In caso di discordanza non leggere né
scrivere gli oggetti. Verificare che entrambe le letture di ogni intersezione
siano presenti e concordi. Una sola lettura non basta.
