# Protected transformer database availability boundary

The 6 December 2026 protected run [47630854485](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/47630854485) demonstrates a provider quota/connection failure independent of source-format QA. A failed Ascoli write on shard 0 also suppressed subsequent archive-only steps and the capture-index load. The original probe alone could not distinguish the exhausted allowance.

One read-only probe is shared by the four transform shards. It checks the
production client TLS connection and runs a constant `SELECT 1`. Its deadline
is 45 seconds plus a five-second forced-kill grace period, with a two-minute
step timeout. The gate requires a successful probe job and an affirmative
output. Provider messages, DSN, host and credentials stay private.

Each shard verifies the reviewed observations in the private archive
independently. A negative probe, timeout or setup failure leaves SQL
unconfirmed and skips dependent work. This includes legacy SQL replay,
Ascoli and historical capture writes, SQL interpretation, approved snapshot
backfill and database KPI collection. A successful probe job alone proves
neither availability nor a committed write. The SQL steps themselves must
succeed once attempted. Terminal gates still surface required write failures
and incomplete archive replay. Extraction quarantines and failed evidence
checks remain failures irrespective of SQL availability.

The [scheduled runs on 7](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/47723785671),
[14](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/49242622410),
[20](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50685144322)
and [27 December](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52182483412)
used an earlier terminal availability gate. On all four occasions the probe
was negative and candidate extraction also failed. On 27 December, 23 fresh
refusals and 41 previously stored refusals accounted for 64 candidate
quarantines across the four shards. On [28 December](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52335408702)
the robot-triggered run verified nine archive snapshots independently of
SQL and kept three reviewed edition refusals and 15 fresh candidate
quarantines visible. These runs examined different inputs. Check the
[separate worker summaries](automatic-candidate-extraction.md#reading-the-transform-log)
before attributing any change to a parser or treating it as a new release.

## Free plan recovery and transfer controls

On 11 December 2026 UTC, the provider reported project network transfer above the [monthly Free allowance](https://neon.com/docs/introduction/plans), an HTTP 402 quota refusal and a reset scheduled for **1 January 2027 at 00:00 UTC**. The counters establish exhaustion. They cannot attribute each transferred byte to a particular job.

1. Keep the existing collection and private source review paths running. Preserve the last confirmed cursor, all intervening captures and the selected release. Do not retry failed jobs in a loop.
2. After the advertised reset, check the provider counters and one small read. The regular 04:17 UTC robot run triggers the protected transformer on completion. Its own TLS and SQL preflight still governs every write. Check the actual run and shard outcomes before considering any catch-up. A delayed or failed probe leaves database status unconfirmed.
3. Reconcile the [private production checkpoint](private-production-checkpoints.md) and its readback, committed capture links and interpretation counts with the last confirmed state. Inspect missing bindings, outstanding deferrals and quarantines separately. Check reuse on unchanged inputs and a full committed readback on a new input. A successful connection alone cannot close the incident.
4. Track provider transfer for the whole project alongside per-run counters. Keep optional heavy replays on hold if the monthly projection exceeds the allowance. Keep new input checks, curation and [publication gates](validated-candidate-publication-handoff.md) intact. A selected release still requires live verification of all five files.

### Existing approved snapshots

The previous four-source limit per shard applied to missing snapshots. It still allowed every existing approved result to be downloaded at every run. The protected lookup now rehashes the exact PostgreSQL serialisations of records and diagnostics in a read-only repeatable-read transaction. It also checks the run identities, stored digests, counts, lengths, configuration and complete labelled input hashes. A private conditional-write receipt binds all of this evidence to the verification code and a staggered 28-day period. A receipt contains no records, URLs or credentials. Changed evidence, code or period requires a full check. Repeated QA drift remains a failure. Missing, malformed or conflicting evidence cannot certify a result.

Each of the four shards can claim one 16,000,000-byte window per UTC day in the existing private store. The reader reserves bytes before transfer and cannot reclaim a failed or unused reservation on retry. One group larger than the window requires investigation. Otherwise a cold check that cannot fit waits for a later day. It earns no verification or publication credit. The next eligible run can still fill missing snapshots and verify new writes independently.

| Aggregate | Meaning |
|---|---|
| `recheck_body_bytes` | Bytes reserved for full historical JSON checks, including failed attempts |
| `recheck_full_sources` / `recheck_receipt_sources` | Full verifications / matching prior proofs with fresh server hashes |
| `recheck_receipt_bytes_avoided` | Distinct JSON bytes omitted through matching proofs |
| `recheck_budget_deferred` / `recheck_oversize` | Work waiting for capacity / groups requiring investigation |
| `recheck_repeated_qa_drift` | Unchanged, previously measured QA failures kept in quarantine |

This limits these bulk values to 64 MB a day and 1.984 GB in a 31-day month. Metadata, protocol overhead, fresh input processing, independent readbacks and other consumers also use transfer. The provider counter remains authoritative for the project.

A rollback-only PostgreSQL 18 TLS rehearsal used the five-file release's public rows for 139 routable sources at robot state `6cb8612` (70,689 presences), synthetic diagnostics and one interpretation per source. Counting returned SQL field values, the earlier lookup used 112,110,661 bytes. Day one verified 84 and deferred 55. A same-day restart downloaded no further bodies. Day two verified all 139, including two rotational rechecks. A subsequent unchanged pass returned 50,730 bytes. The exercise measures this lookup locally, excludes transport overhead and establishes no production totals.

### Letture riservate del 28 dicembre 2026

Il [controllo per impronta e ruolo](../../src/white_list_archive/parsers/reviewed_mutable.py) riguarda solo tre corpi già associati. Le altre versioni rimangono soggette alla verifica della compatibilità. La nuova lettura conserva lo stato della fonte, la posizione fisica e il riferimento all’originale. Le date del documento restano ignote. La serie di settembre e il registro diffuso non cambiano.

* Per Lodi le due griglie di sette colonne conservano distintamente le intestazioni, compresa quella della sezione VIII. Le 269 appartenenze settoriali producono 169 osservazioni con confronto conservativo di denominazione, sedi, identificativo, date e marcatori. Le otto righe delle domande restano separate. La coincidenza di un identificativo non autorizza da sola il raggruppamento. La prova indipendente confronta dimensioni e SHA-256 dei CSV letti direttamente con le ricevute della raccolta.
* Per Milano la [rilettura mirata](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52349370052) ha conservato il corpo da 12.128 byte e ottenuto 992.522 byte, identici alla lettura diretta. Si confrontano le dieci sezioni e le celle dei due lettori HTML. Una riga su 4.292 contiene un byte non decodificabile nella denominazione. Il lettore riservato mantiene il riferimento alla sezione 4, riga fisica 127 e trattiene la riga senza spostare le successive. Le 4.291 righe integre sono confrontate su tutte le colonne e ricondotte a 2.665 osservazioni. Nessun carattere sostitutivo entra nei dati di ricerca.

La prova operativa richiede la rilettura privata dei risultati. Le osservazioni così ottenute restano candidate. Le misure di validità formale non dimostrano titolarità. Per una regressione ripristinare il blocco con una PR, senza modificare le versioni già conservate.

### Ripresa dopo un errore indipendente (#225, #808)

Nelle esecuzioni del [22](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/45085381845)
e del [30 novembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/46331012599)
l’errore nella scrittura di Ascoli ha fatto saltare la validazione dei
contratti, il caricamento dell’indice e i candidati della partizione zero.
La gestione dedicata delle scritture è già attiva. La stessa dipendenza
implicita dall’esito di tutti i passi precedenti poteva ancora interrompere
la lettura dell’archivio dopo un errore in un controllo storico puntuale.

Il [trasformatore](../../.github/workflows/transform-reviewed-captures.yml)
mantiene negativo il controllo fallito. Se l’ambiente dei lettori è pronto,
verifica comunque i contratti. Archivio e candidati richiedono entrambi i
contratti superati, l’indice del commit robot congelato e un job non annullato.
Se il commit è già nel checkout non serve una seconda richiesta a GitHub.
Le letture usano le proprie prove di acquisizione. Il controllo SQL positivo è
necessario per le scritture. L’interpretazione SQL e il recupero degli snapshot
richiedono anche l’esito positivo dei controlli obbligatori precedenti.
Conservare il blocco se mancano le prove. Nessuna modifica alle autorizzazioni
o alle regole di riuso dei lettori. Come per ogni variazione del workflow,
la chiave conservativa dei candidati cambia alla prima esecuzione.

Per ogni partizione il [riepilogo](../../scripts/transform_outcomes.py) legge
solo gli aggregati. Distingue archivio, SQL, nuove quarantene, rifiuti riusati e
tentativi non verificati. Un esito mancante o incoerente rende negativo il
controllo del riepilogo, lasciando leggibili i risultati indipendenti. La
quadratura non cambia l’esito dei lettori. Per le osservazioni e gli allegati
verificare separatamente il [bilancio per tentativo](automatic-candidate-extraction.md#bilancio-riproducibile-di-un-tentativo).

Verifica di regressione con `pytest -q tests/test_transform_outcomes.py tests/test_database_preflight.py tests/test_candidate_balance.py`.
I 24 artefatti aggregati delle tre esecuzioni seguenti forniscono il confronto
per le quattro partizioni. Le coorti dei candidati variano tra esecuzioni.

| Esecuzione del 28 dicembre 2026 | Serie con rilettura in archivio | Estrazioni su nuovi tentativi | Rifiuti nuovi | Rifiuti riusati | SQL |
|---|---:|---:|---:|---:|---|
| [52349695581](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52349695581) | 9/12 | 20/24 | 3 | 0 | omesso |
| [52375523767](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52375523767) | 12/12 | 22/24 | 0 | 0 | omesso |
| [52393971951](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393971951) | 12/12 | 17/24 | 7 | 14 | omesso |

I tentativi nuovi includono rispettivamente uno, due e zero allegati da
esaminare. Nessuna promozione. Dopo l’integrazione controllare il primo
tentativo ordinario, i singoli passi e gli artefatti dello stesso tentativo.
Per annullare la modifica usare un revert revisionato senza eliminare le prove.
