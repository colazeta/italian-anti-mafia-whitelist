# Operational continuity

Read the [standing Codex mandate](codex-mandate.md) at every restart. Since 28 December 2026 Codex is the sole operational coordinator. The former Work cycle is paused.

[Live iteration log · #808](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/808) · [Roadmap](national-pipeline-state-and-next-actions.md) · [Open PRs](https://github.com/colazeta/italian-anti-mafia-whitelist/pulls) · [Actions](https://github.com/colazeta/italian-anti-mafia-whitelist/actions)

For work selection and retry decisions use the [31 December execution order](codex-mandate.md#ordine-di-esecuzione--31-dicembre-2026). Resume blocked work when its documented condition changes.

## Technical support from 31 December 2026

The old Work orchestration remains paused. The owner reactivated its task as
technical support only, at 01:15 Europe/Rome and every three hours for up to
50 minutes. Codex retains orchestration, history, database operations and
release. Both check #808, active jobs and PRs before editing and merging.
Reserve authority, edition and paths in #808 with expiry. Earliest live claim
wins. Open PRs remain assigned. Work selects free technical tasks by recoverable volume and may integrate
tested technical changes only. Follow the [backend audit](backend-audit.md)
for edition transitions. Codex owns the private Brescia comparison and release.
Record the input revision, change in totals by role, open blockers and exact
retry condition in #808 before moving to another free scope. Do not start a
second capture, publication or scheduler.

## Resume without chat history

1. Read AGENTS.md and the latest #808 entry. Verify current main, open PRs, active runs and history/pending-* per #795. Match work by authority, source version and purpose before starting a branch. Reuse an existing PR when possible.
2. Compare the last verified release with the intended change. Keep source capture, diagnostic comparison, reviewed data, merge and deployed release separate. An empty run list means unverified.
3. At every iteration update the log below via #808, including blocked and no-change cycles. Edit the existing cycle comment for retries and post-merge results. Add one comment per substantive change. For identical no-op cycles update the last checked timestamp. Update this file in the same PR when durable decisions, recovery steps or ownership change. Keep history-only PRs single-file.
4. Record only aggregate evidence and public links. Never paste source records, credentials or private logs. Follow AGENTS.md for exact-head checks, review, rollback and deployment verification.

### Iteration entry

- UTC time / cycle ID / owner / issue / objective
- Base SHA / PR and head / checks and run links / skipped checks
- Verified delta and exclusions / integrated SHA and main CI / deployed revision and smoke test
- Blocker or decision / next reproducible check / rollback

## Sessione Vibe `5da7c7` · 29 dicembre 2026 · 19:33 UTC

Il mandato diretto del titolare assegna a questa sessione la responsabilità tecnica, metodologica e operativa. Nessuno scheduler è stato aggiunto e il ciclo Work resta in pausa; non vengono modificati i branch o le decisioni degli altri agenti. Snapshot di partenza: `main` `c5f68a0f15b8972f8939dba0067d8030a29a3c83`, robot-state `3bbdf54405d841585ac3b3ac0d30a8e37b35e398`, ciclo verificato `52522304099-1`.

### Integrazioni completate e verificate

- **#1070 · colonne documentali e accesso alle fonti.** Base `91f53820c450e80c21e55948bcfd8c8a1274cdf7`, head `8983289a085a22a0a82271713cf89d7e0461e65b`, merge `3f049bacbb0b15337295ab2e57db52a505249add`; il subject conserva i marcatori autorizzati `[access-sources] [documentary-columns]`. Sul head esatto: 396 test + 13 subtest, 24/24 test pilota e diff check superati. [CI main](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52586760515), [audit fiscale e protected-pairs](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52586760428), [preparazione](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52586760599) e [code operative](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52588124059) verdi.
- **#1018 · pannello identità storico.** Base `3f049bacbb0b15337295ab2e57db52a505249add`, head `e6f89b15c10d09806d7d290e90a25aae744ddf60`, merge `dfdaf9f43cbcc965cee33b39607cf7df5db4a9a6`. Test 25/25 sia sul head esatto sia sul merge locale con il main corrente. [CI main](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52591206431), [identity audit](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52591206580), [preparazione](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52591206452) e [code operative](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52592589983) verdi.
- **#1057 · lettura offline delle serie.** Base `dfdaf9f43cbcc965cee33b39607cf7df5db4a9a6`, head `1c58dd687311898ff51e72bf187a3c5b69d4f00a`, merge `c5f68a0f15b8972f8939dba0067d8030a29a3c83`. Test 327/327 sul merge locale, diff check superato e binding reale `series_readers.plan()` di 188/188 serie, 106 autorità e 85.088 presenze. [CI main 52594075946](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52594075946) verde; documentazione raggiungibile da `codex-transition.md`.

### Delta misurati ed esclusioni

#1070 ha conservato nel nuovo oggetto privato 1.197 presenze strutturate su 9 serie, con 199 CF, 65 partite IVA e 933 valori non tipizzati aggiunti. Il risultato aggregato è `retained_private`, con `reused=false`, `newly_valid=0`, `binding_approved=false`, `publication_approved=false` e `publications=0`: **nessun delta pubblico attribuibile**. I campi non sono imprese o presenze aggiuntive e non autorizzano diffusione.

#1018 misura chiavi candidate, non identità legali risolte:

| Misura aggregata | Selezione corrente | Storico, 8 registri |
|---|---:|---:|
| Registri / osservazioni | 1 / 74.505 | 8 / 81.978 |
| Righe collegate / chiavi distinte | 46.610 / 41.538 | 50.957 / 41.411 |
| Chiavi / righe multi-autorità | 301 / 687 | 301 / 728 |
| Chiavi / righe ripetute nella stessa serie | 0 / 0 | 3.653 / 8.665 |
| Chiavi con varianti del nome | 425 | 437 |

Questi conteggi non equivalgono a imprese uniche, continuità amministrativa o eventi giuridici. #1057 è **offline-only**: nessun delta ai dati pubblici o al deploy è stato identificato.

### Rilettura indipendente del prodotto pubblico

Snapshot locale del ciclo `52522304099-1`, controllato alle 13:03:10 UTC: 7 pin locali. Poiché Python `urllib` è stato disconnesso due volte, un trasporto `curl` limitato ha verificato byte per byte **9/9 file pubblici** e completato `consultation.online` e `access_audit.partition`, senza modificare dati.

| Indicatore live verificato | Valore |
|---|---:|
| Presenze | 85.088 |
| Schede / con denominazione / senza denominazione | 79.771 / 79.751 / 20 |
| Presenze minimizzate | 5.317 |
| Serie / autorità rappresentate / parziali | 188 / 106 / 32 |
| Autorità con schede | 88/106 |
| Selettore storico | `public-data-51875676598-1` |

SHA-256 verificati: `presenze.json` `3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09`; `minime.json` `73dc05ac60ec9d71f239ed7ec28f4cb48f37cae933ea5ed5e0f04dc537490135`; `registry.json` `c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7`.

### PR bloccate e condizioni di sblocco

| PR | Stato verificato | Prossimo controllo ammissibile |
|---|---|---|
| #1011 | 107 test sul merge locale, ma review automatica non completata per limite d'uso | Ottenere una review effettiva sull'head, poi rieseguire CI e controllo del merge |
| #1023 | `workflow-readback.md` non raggiungibile da indice o documento padre | Aggiungere il collegamento richiesto e rieseguire la CI sul nuovo head |
| #1040 | Review automatica con rilievi non risolti | Risolvere i rilievi e ottenere una nuova review; nessun merge nello stato attuale |
| #1061 | Test di rete OK sull'head esatto, ma merge locale rosso su `navigation #method` dopo #1068 | Aggiornare il test per la lettura di `minime.json`; verificare nuovo head e merge con main |
| #1071 | Bozza di un'altra sessione che modifica regole normative di processo | Riesame dedicato del titolare e degli agenti interessati; non integrare da questa sessione |
| #1036 | Proof su quattro shard privati; timeout 20→30 minuti e `max-parallel: 2` | Approvazione esplicita per quota/costo prima del lavoro remoto e del merge |

Anche #1002 va riesaminata prima dell'uso: il suo riferimento alle 5.360 presenze minimizzate è più vecchio del saldo live di 5.317.

### Automazione e limiti ancora aperti

- Schedule-health alle 18:38:25 UTC: finestra delle 16:17 ancora aperta, `seconds_elapsed=8485`, `observed_ids=[]`; finestra delle 04:17 avviata solo alle 12:38:26 (`first_seconds=30086`, run `52522304099`). Il giorno precedente la finestra delle 16:17 aveva `first_seconds=30014`.
- Campione settimanale transform: 5/5 fallimenti; ultimo `52182483412`, creato il 27 dicembre alle 22:39:01 UTC, `first_seconds=14161`. Il run [52526456614](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52526456614) ha fallito tutti e quattro gli shard con SQL non disponibile (`database_tls_verified=false`, `database_verified=0`) e nuove quarantene 5/6/5/2. Non è dimostrata una singola regressione software.
- Preflight privato Cosenza [52526456618](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52526456618): 7 richieste attese, 7 pendenti, 0 verificate, 7 errori diagnostici, `publication_ready=false`, `publications=0`.
- Replay [52498018383](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52498018383) / `replay-916` chiuso correttamente senza promozione: Chieti domande 17 richieste e 17 verificate, 3.147 boundary hold e 0 nuove coppie; Chieti iscritte `prior_pairs=8.596`, con indice `f9a07141a401706be51ab94e5e08cfc78a6e8028f6bda49dcb6d8874d4338035`.

Non sono stati introdotti rerun manuali, nuovi timer o accessi a nuove credenziali. Non ripetere job falliti senza nuove evidenze e non indebolire quarantene o gate di pubblicazione.

### Prossime azioni e rollback

1. Verificare questa revisione documentale single-file con i controlli di governance, diff check e CI sull'head esatto; registrare il merge e il main risultante in #808.
2. Ricontrollare le PR bloccate solo quando la rispettiva condizione è effettivamente risolta, usando head esatto e main corrente; commentare senza modificare i branch altrui.
3. Indagare ritardo dello scheduler e disponibilità SQL con le procedure protette esistenti; mantenere separati acquisizione, evidenza privata, riconciliazione e autorizzazione pubblica.
4. Proseguire la riconciliazione longitudinale e la risoluzione delle quarantene con evidenze aggregate e riproducibili. L'archivio nazionale non è completo.

Rollback mediante revert revisionato dei merge `3f049bacbb0b15337295ab2e57db52a505249add`, `dfdaf9f43cbcc965cee33b39607cf7df5db4a9a6` o `c5f68a0f15b8972f8939dba0067d8030a29a3c83`, preservando gli oggetti immutabili e senza force-push.

## Ripresa Persistent · 29 dicembre 2026

Concludere il percorso per fonte e autorità, con al massimo tre interventi
principali simultanei. Per le [tabelle Word di Chieti](word-continuations.md)
riusare le 485 coppie e per le [domande storiche di Campobasso](word-candidate-review.md)
le 36 già conservate. Tenere separati i risultati per documento da quelli
dei [campi fiscali delle edizioni selezionate](fiscal-word-cells.md).
Riprendere solo una parte fallita e soltanto con nuove evidenze o correzioni.

Per le 43 osservazioni di #1054 e #1066, distinguere la
[consegna protetta](access-eligibility.md#conservazione-della-proiezione-esatta) dalla
[decisione per la consultazione puntuale](../publication/consultazione/2026-12-29.md).
`Public retro portal` può mostrare queste schede solo sul prodotto esatto.
Verificare le pagine di ogni serie oltre al saldo di `minime.json`.
Per sospendere seguire la procedura nella decisione. L'indice scaricabile
e il registro dei confronti storici restano separati.

Per le domande di Rieti del 21 dicembre usare il [recupero per colonna](access-residue.md#rieti--due-colonne-fiscali).
Mantenere la proiezione storica e computare separatamente il tipo confermato
e le presenze prima prive di un codice formalmente valido.

Usare la [matrice del mandato](codex-mandate.md#matrice-di-accettazione)
per valutare gli interventi residui. La durata del ciclo esterno non è un
limite della sessione attiva. Verificare i contributi di altre sessioni anche
con Work sospeso. I riepiloghi datati sotto sono fotografie delle rispettive
coorti. Iniziare dall'ultimo commento verificato in #808.

- [Consegne e coorti fino alla #997](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/808#issuecomment-8168455764).
  Per il tentativo 52385071265-1 seguire la [ripresa protetta](automatic-candidate-extraction.md).
  Non trasferire letture fra le acquisizioni di una stessa autorità.
- [Rilascio Savona verificato](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/808#issuecomment-8168649888)
  su `7c16416e6f7c56c242bd3efeae253b2b918c63f5`. Prima di cambiare
  selezione applicare il [riesame del supplemento](savona-supplement.md).
  Il riscontro di qualità su robot-state può precedere una distribuzione.
  Confrontare impronte e revisioni, conservando la rilevazione precedente.
- Dopo [#1000](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/1000)
  consultare i [criteri di attivazione](schedule-health.md) prima di
  attribuire una mancata preparazione a un errore. Verificare sempre
  separatamente gli audit e le esecuzioni già accodate.
- Per #723 verificare prima lo stato degli accessi indicato dal
  [censimento](../research/national-semantic-census.md). Per le risorse
  non più accessibili eseguire il [riscontro sulle copie conservate](../research/archived-table-positions.md)
  su una sola selezione storica. Mantenere separati esito dell'accesso alla
  fonte, esistenza dei byte, ricevuta di cattura e localizzazione fisica.

- Per #759 ripartire dalla [prova delle due coorti](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52439244077/job/162217903079).
  Per la stessa selezione, i marcatori `[access-dossier]` e `[partial-sources]`
  sul merge riesaminato richiedono rispettivamente il [riesame delle due code](access-dossier.md)
  e il [riscontro delle serie ad accesso parziale](partial-sources.md).
  Il job `protected-pairs` prepara i prodotti pubblici una sola volta.
  Il secondo controllo comprende già quello di `[mixed-access]`.
  Un valore oscurato resta indeterminato. Anche con esito positivo,
  verificare separatamente il perimetro di riuso prima di ogni diffusione.

## Terni group isolation

[Capture evidence from #735](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51959544116/job/160649426035) verifies the byte-identical workbook captured on 26 December for the selection observed on 21 December. Keep both timestamps. Bind the catalogue receipt and exact digest before the group audit. Check #808 for the integrated result.

[Audit on 721c2f6](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52370791000/job/161986171435) confirmed all 327 Rovigo positions, including five identifier holds. The only remaining series at that point was Terni. The exact workbook contains formulas in names as well as fiscal cells. Keep the existing 383-group denominator. If any occurrence has a formula in column A or D, withhold both name and code for that entire group, even when another occurrence is literal. These groups count as inspected exceptions only. Do not treat them as resolved identifiers. Use the latest #808 results for counts.

## Cell-level exceptions after #969

[Verified balance](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52367773517/job/161975778893) confirmed Novara and left 710 pending. Rovigo has 42 documentary applications (#861) and only 37 accepted identifier cells. Preserve the five holds from #848 without guessing codes. Terni has formulas in the fiscal column. Audit the XML and workbook positions, discard all computed code values and hold the entire affected group on any conflict.

Read held_formula, held_conflict and held_documentary alongside pending, no_field and valid_rows. A held field has a verified negative decision, with no usable identifier attributed. Do not equate complete inspection with complete identification. Only the protected run linked in #808 establishes actual counts. No public promotion or status inference follows.

## Residual verification after #967

[Audit on 1162c48](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52365038231/job/161966422540) matched all 79,728 cards to audited series. Among 5,360 minimal positions, 4,130 had detailed coverage, 266 receipt only and 964 remained open. These are aggregate partitions, not person-level links. Recompute on main.

- Novara 254. [Independent recapture](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51960419292/job/160652169695) on 26 December matches the 21 December applicant selection byte for byte. Bind its exact catalogue receipt and timestamp. Never advance the reference date from this comparison.
- Rovigo 327. Use the approved single-gap algorithm directly, and keep applicant and listing results separate. Never import counts from the successor.
- Terni 383. The original XML and workbook reader agree on the cached seat used by frozen membership. Do not rely on that cache for fiscal evidence. Reject computed names. Isolate computed and conflicting identifiers from fiscal values.

## Recovery snapshot · 28 December 2026 · main 10c2921

Novara #960–961 is the latest comparison sequence, with #961 integrated. Check the protected follow-up and release evidence before reporting new coverage. No pending history branch returned at inspection. Recheck on resume.

| PR | Recovery test |
|---|---|
| #962 Rovigo | Verify both new DOC roles, exact-head CI and independent review. After merge check the protected source-only job separately. |
| #162 Milano, draft | Compare #955 with the September boundary. Verify the original bytes and registered-only sibling before revising counts. |
| #219 Reggio Calabria, draft | Compare both exact source versions with current bindings and row, page, status and identifier tests. Retain any unmatched evidence. |
| #495 Campobasso, draft | Confirm private database availability and workbook scope before retry. Respect the decision ledger. |
| #220 MCP | Compare current public interface with #218 and verify deployment capacity and endpoint before resolving conflicts. No paid dependency assumed. |

## Issue map at inspection

- Operations and release control — #808 coordination, #795 history, #67 main protection, #225 end-to-end publication, #163 immutable versions, #761 lag.
- Evidence — #380 authority coverage, #760 reconciliation, #762 parsers, #267 Catania and Perugia, #204 Taranto, #217 date anomalies.
- Research and access — #723 ontology, #763 identity, #759 individual access, #218 public interface, #764 progress dashboard, #765 maturity.

Reconcile this snapshot against live issues. Keep unresolved evidence when replacing a draft. Close only after documenting the equivalent integrated change or the remaining exclusion.

## 28 December · reconcile access and fiscal evidence (#759, #760, #764)

Baseline from [Pages](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52342903373/job/161893130553) and [protected fiscal audit](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52354338613/job/161929772872). 85,088 positions, 79,728 cards, 5,360 minimal. Fiscal evidence covers 80,080 detailed positions plus 266 receipt-only positions. 4,742 pending across 18 authorities. These are overlapping partitions.

On the protected national fiscal job read access_balance and fiscal_queue together. The former compares the exact national export and minimal file verified on Pages. Refresh both SHA-256 pins and byte limit together only after a new verified deployment. Null means unverified. A series with full detail can still contain invalid or missing identifiers. No individual linkage or publication approval follows from totals.

Replay the selected Terni, Mantova and Vicenza workbooks independently. Check Workbook held before claiming any reduction. For Vicenza applications no fiscal column is available. Preserve the observed identifiers without normalising numerical cells into inferred codes. For later editions verify the exact capture and selection again. Do not copy previous counts. Record post-merge results in #808.

Remaining baseline outside these three checks, ordered by volume — Como 413, Vibo Valentia 334, Rovigo 327, Oristano 302, Teramo 282, Rieti 277, Novara 254, Ragusa 251, Biella 248, Latina 243, Verona 214, Varese 199, Monza e della Brianza 165, Sondrio 159, La Spezia 65. Compare original bytes and scope before reusing any diagnostic on a later capture. #964 concerns Rovigo successors. Never replace the selected 285 and 42 using successor counts alone.

### Follow-up after #965

[First protected replay](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52363481303). Check the same job for Series held and Series audited on each successor. Additional candidates are Rieti 277, Novara 254, Ragusa 251, Varese 199, Monza e della Brianza 165, Sondrio 159 and La Spezia 65. Combined ceiling 1,370. The 13 La Spezia applications stay on their receipt. Ragusa uses the ten-section digest and the same application bytes observed earlier. Varese requires two independent ordered passes with the same semantic digest.

Outside both batches remain Como, Vibo Valentia, Rovigo, Oristano, Teramo, Biella, Latina and Verona. Check #808 for failed replays in addition to those eight. Only the protected fiscal_queue confirms the current balance.

### Selected originals and outstanding holds

#965 [protected result](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52363481303/job/161961150263) confirmed 80,972 audited. 2,046 minimal positions have detail, 266 receipt only and 3,048 pending. A further 1,068 pending already have cards. #966 extends seven checks. Subsequent totals belong in #808.

All 18 authorities now have a replay attempt. Verify the last protected job before reporting completed checks. Search Workbook held, Series held and Selected cohort held, then reconcile fiscal_queue against access_balance. The final eight use selected originals only, including the 21 December Teramo file. A digest read proves content equality only. It does not repair missing capture provenance. Terni seat and date caches reproduce the frozen A/B/E membership only. Never export those values from fiscal replay. Names and fiscal identifiers must be literal. DOC comparisons use the existing independent readers before accepting either role. No database or public release action follows.

The national audit uses existing main push triggers, UTC and evidence-archive read access for the additional checks. Word readers are installed before the protected step. No new scheduler. Revert via a reviewed PR. Recheck both evidence and access snapshots if any binding changes.

### Lecco successor source-only comparison (28 December)

The selected September pair contains 230 listed-series and 26 application-series observations. Both role-specific attachment URLs now have new, distinct captures in the 28 December robot-state (`82bd96a6e05a731057e0704d8095c5672abf5c04`), while the configured September originals still return the old bytes. Read the five pinned catalogue captures (landing, two current and two selected originals) in the existing protected External source review job. Compare only the date-anchor and full-cell agreement counts within the previously reviewed rectangle geometry; a prior denominator mismatch, uncertain layout, incompatible outcome or date is a hold, not an administrative event. Strict visible All.A/All.B update labels are separate from PDF margin date cues. The historic parser, selection, personal-field review and public release remain unchanged. No source edition is automatically promoted; next review depends on actual protected output.

The first Lecco protected run [52367209833](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52367209833/job/161976922242) verified the generic hub receipt but found zero links to either new PDF. The pinned robot-state `document_observations` explicitly assigns both new attachment discoveries to the role-specific `white-list-elenco-imprese-iscritte` page at 13:32 UTC on 28 December. Rebind the landing receipt to that exact same-cycle capture, keeping the strict two-reader visibility and exact-link gate unchanged. Count fragment-only locator matches separately as diagnostics, not accepted links. If the role-specific page still fails the exact link gate, stop without publishing, retain the September selection and resolve only the evidenced mismatch.

The corrected protected run [52370179601](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52370179601/job/161984031458) verifies both visible update labels dated 28 December 2026 on the exact landing. Current applicant: 23/23 full cells; listed: 246 date anchors, 245 strict full-cell agreements and one hold. Previous: 26/26 and 229/230, respectively. Do not equate exact physical anchors with a complete release, and do not infer disappearance of a prior application. The next comparison independently counts date-anchor vector rectangles through MuPDF, and classifies only the held cells using a third bounded text reading; it does not promote or repair any row, alter the frozen parser or approve publication. A discrepancy remains held even if a third engine agrees with one reader. Further acceptance is a separate review of denominator, semantics, provenance and lawful release.

The [independent geometry run](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52374948852/job/162000476913) matches all 246 and 23 successor date anchors, and all 230 and 26 historical anchors, one-to-one. The sole strict text disagreement in the listed series is the name cell in each edition; the third reader agrees exactly with the primary whole row. Keep the 245 strict rows separate from a corroborated, held first-cell-only row. Compare only exact non-name fields and literal prior name/identifier pair in process, classify differences without publishing values, and count historical-family status, date, activity and malformed-field exceptions. Do not repair, choose or publish a disputed identity or infer a procedural transition. Completion of this check is evidence for a later explicitly reviewed trial, not an edition or privacy approval.

### Vicenza · 30 dicembre 2026 · #760

Per la sola consultazione documentale del 28 dicembre, riprodurre su main
con `[access-sources] [access-candidates] [access-eligibility] [vicenza-sheets]`.
Restano obbligatorie la prova nazionale precedente e la proiezione esatta di
Varese. Per Vicenza il ruolo è quello dell'allegato delle iscritte, senza
stato individuale. Richiedere concordanza integrale di denominazione, codice
e due date con la coppia precedente, annotazione vuota in entrambe, veto
delle domande e filtri nazionali. Nessun campo trasferito tra osservazioni.
La ricevuta congiunta resta privata e non modifica la decisione vigente.
Prima del rilascio vincolare la nuova decisione e verificare entrambe le
serie e la partizione online. In caso di blocco conservare la versione #1068.

La [consegna protetta](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52716037871/job/163149786242)
ha confermato 38 schede di Vicenza e 43 di Varese. La [decisione del 30 dicembre](../publication/consultazione/2026-12-30.md)
vincola il rilascio congiunto. Attesi 79.809 consultabili, 5.279 minimizzate
e 89 autorità con schede. Verificare su Pages prima di accreditarli in #808.
Per il ritiro seguire la decisione e verificare anche la pagina di Varese.

### Vicenza · calcolo fiscale nazionale · #759

Dopo la verifica degli originali del 28 dicembre, il solo calcolo nazionale
struttura in memoria i 265 valori testuali già validi delle iscritte.
Le 95 domande restano senza campo. Nessun tipo attribuito, nessuna nuova
copia persistente, nessuna modifica alle schede. I confronti storici e le
prove di consultazione mantengono il supplemento grezzo. Per ripristinare
il calcolo precedente passare a main il supplemento originale tramite PR.

### Vicenza · recupero storico · #760 #225

Il controllo del robot del 30 dicembre conserva le impronte del 28. Per le
quattro coppie precedenti del 4, 9, 10 e 14 dicembre usare una sola volta
`[vicenza-history]` su main. Verificare in protected-pairs le date di
osservazione, i due totali per giorno ed eventuali coppie trattenute.
Solo le tuple del 28 senza riscontro nella coppia già confrontata possono
acquisirne uno. Un gruppo potenziale richiede ancora la prova nazionale
e la decisione di diffusione. Non sommare lo storico alle 360 presenze.
Nessuna nuova scrittura di originali o dettagli individuali.

### Vicenza · confronto aggregato per data · #1090

[Esito protetto del 30 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52774738691/job/163348260089)
su `3489cf745a9f80c37e9778195ef8bffa66253c3e`. La diffusione è limitata
ai totali per giorno di osservazione e ruolo. Le quattro coppie sono
vincolate a URL, cattura e impronta in vicenza_intake.HISTORY. La lettura
XML e delle celle verifica sezioni, duplicati e intervalli alla data,
con esclusione delle sovrapposizioni tra ruoli. Le domande concordano anche
con la lettura delle tuple datate. Nessun identificativo o stato diffuso.

| Dicembre 2026 | Presenze ammesse nell’elenco iscritte | Domande |
|---|---:|---:|
| 4 | 265 | 86 |
| 10 | 263 | 90 |
| 14 | 269 | 92 |

I due gruppi per data superano le soglie. Il 9 resta escluso per lettura
incompleta delle iscritte. Le tre coppie non danno un gruppo di almeno
dieci nuovi riscontri sulle tuple del 28. Nessuna deduzione sui singoli.
Nel registro di Vicenza e nel CSV storico affiancare le due osservazioni
[del 21 e del 28](vicenza-2026-12-28.md). Solo il 28 contribuisce al saldo
nazionale. Per ritirare il confronto ripristinare insieme vista e controllo
dei conteggi tramite PR e verificare la permanenza delle 38 schede.

### Nove serie documentali · 30 dicembre · #759 #760

Il calcolo nazionale rilegge la [ricevuta di #1070](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52586760428/job/162717541152)
solo per la selezione corrispondente. Controllare i 1.197 valori per
serie, testo, intestazione e molteplicità. Sono già compresi 265 di Vicenza
e i 358 trattati in #1073. L'incremento atteso rispetto a #1089 è 932
strutturati, di cui 199 CF e 65 IVA. Nessuna nuova validità o titolarità.
Per ritirare la modifica tornare alla sola misura #1089 tramite PR.

Per la consultazione separata richiedere una volta sul push main
`[access-sources] [access-candidates] [access-eligibility] [series-sheets]`.
Ricostruire Varese e Vicenza per impronta. Per La Spezia, Latina, Mantova
e Sondrio verificare ricevute e celle fisiche, due letture, ruolo, date,
conflitti nazionali, denominazioni e gruppi. A Latina verificare entrambe
le ricevute di catalogo. A Mantova l'istruttoria non data la domanda.
A Sondrio data di richiesta o rinnovo e scadenza non datano l'iscrizione.
Nessuno stato individuale dedotto. Escludere le serie oscurate.
La proiezione privata non autorizza alcuna pubblicazione. Vincolare le
decisioni e verificare online il prodotto intero prima di attribuire schede.

[Prova #1092](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52781986920/job/163372940650)
confermata su `b3c546e10779f14a43ad86ade4d292b6304bca53`. Calcolo nazionale a
80.489 campi strutturati, 7.478 CF validi e 2.039 IVA valide. La
[decisione per elenco](../publication/consultazione/2026-12-30-serie.md)
vincola 182 schede con le 81 precedenti incluse. Saldo atteso 79.910
consultabili e 5.178 minimizzate. Rileggere ogni pagina da Pages,
verificare le due versioni precedenti e registrare in #808 solo le
autorità e le serie effettivamente consultabili.

### Consegna delle serie documentali residue

Sul solo push protetto a main, usare insieme e da soli `[access-dossier]`
e `[dossier-sheets]`. Rileggere le 182 schede e la ricevuta delle 716
occorrenze di Terni. Confrontare le celle intere anche in presenza di
a capo tipografici nei nomi PDF e Word. Conservare solo la proiezione
integrale privata per contenuto, senza pubblicazione automatica.
Ogni estensione richiede una decisione sulla ricevuta esatta e il
riscontro delle pagine servite. Il revert non cancella le prove private.

### Grafie integrali nei PDF e identificativi letterali

Per Vibo Valentia e Ragusa non usare le chiavi compattate come
denominazioni. La coppia isolata `[access-dossier]` e `[original-sheets]`
sul push main recupera il testo dai rettangoli delle celle e ripete
i veti nazionali. Conserva solo l'eventuale prodotto integrale privato.
Il rilascio richiede il vincolo alla nuova impronta e il riscontro online.
Nel solo censimento fiscale strutturare i valori validi di cella intera
dei replay di Rovigo, Vibo Valentia, Novara e Ragusa. Nessuna attribuzione
di tipo agli undici caratteri numerici. Restano esclusi campi composti,
valori sospesi e righe senza riscontro.

La [quarta decisione](../publication/consultazione/2026-12-30-dossier.md)
estende da 182 a 194 le presenze per elenco. Per il ritiro parziale
riesaminare e ripristinare insieme decisione, ricevuta e client di #1093.
La prova successiva sui nomi PDF resta vincolata alla ricevuta di 194.

Il [primo tentativo di #1095](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52792016185/job/163408001554)
si è fermato prima della distribuzione. L'anteprima senza schede non
esercitava il messaggio di consultazione per un solo elenco. Verificare
anche il testo esatto, i tre collegamenti e il complemento minimizzato
nel test dello snapshot effettivo. Il saldo pubblico resta quello di
#1093 fino al riscontro online del nuovo rilascio.

La [quinta decisione](../publication/consultazione/2026-12-30-originali.md)
aggiunge 16 schede alla quarta, da distribuire insieme. Riconciliare
210 schede per elenco contro 182 già online. Il censimento privato
del medesimo job ha strutturato 1.129 campi preesistenti nelle quattro
coppie documentali, senza variazione dei valori validi.

### Celle intere delle serie ancora minimizzate

Il censimento nazionale rilegge le [prove di Terni](../sources/terni-directory-2026-12-26.md)
sulle 716 occorrenze. Struttura solo numeri validi che occupano l'intera
cella D. Non divulgare il numero di gruppi con valori multipli recuperati.
La coppia isolata `[access-dossier]` e `[bound-sheets]` sul push main
confronta sei serie di Terni, Rovigo, Verona e Novara con la base privata
di 210 schede. A Verona il numero serve solo per i confronti e richiede
anche la cella originale con prefisso. A Rovigo gli spazi esterni ai
valori Word non cambiano la sequenza interna. A Terni servono intestazioni
distinte e una sola riga del gruppo. Nessuna pubblicazione automatica.
Verificare il prodotto intero prima del rilascio, preservando la base.

Il [primo tentativo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52803802893/job/163447782928)
si è fermato sulla misura aggiuntiva di Terni. Ricostruire la ricevuta
dal supplemento originale e verificarne l'impronta integrale. Conservare
gli estremi esatti del numero anche in presenza di spazi esterni. La
consegna documentale privata usa il supplemento congelato separato. Un
errore del censimento lascia il job incompleto e vieta il rilascio.

Il [secondo tentativo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52806643009/job/163457481089)
ha confermato l'impronta integrale dei valori di Terni e preparato 294
schede. Il saldo fiscale ha impedito il rilascio. Separare le celle intere
dalle sequenze certificate con un solo numero distinto. Conservare tutte
le ripetizioni, senza classificare la sequenza come campo singolo. Ogni
gruppo non divulgabile rimane per intero nel saldo precedente. Rieseguire
la consegna su 210 e richiedere lo stesso prodotto da 294 prima del rilascio.

La [rilettura del 30 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52809111854/job/163465956500)
conferma la ricevuta di 294 e 311 campi strutturati a Terni. Sono sequenze
fiscali private, senza attribuzione di tipo o promozione a singole celle.
La [sesta decisione](../publication/consultazione/2026-12-30-celle.md)
estende di 84 schede il solo HTML per elenco. Riconciliare le sette pagine
precedenti byte per byte e le aggiunte per ruolo. Per il ritiro riesaminare
le componenti di #1096 e mantenere le prove di origine.

### Celle fiscali e consultazione dei fogli del 21 dicembre

Nella misura protetta di Oristano, Teramo e Rieti conservare in ordine tutti
i codici letterali validi delle celle già lette. Scartare l'intera sequenza
se resta una cifra, cambia il testo del codice o un controllo fallisce.
Nessuna nuova tipizzazione. Per Rieti la prova delle due colonne resta
separata dalla misura nazionale e comprende anche le celle numeriche.

Sul solo push approvato di main con `[access-dossier] [sequence-sheets]`
ripartire dalla consegna delle 294 schede. A Terni verificare l'intera
ricevuta delle sequenze e un'unica riga, anche per ripetizioni dello
stesso numero nella cella. A Rieti richiedere la ricevuta delle colonne,
una sola cella testuale con l'altra vuota e l'intestazione della data.
Per le domande di Novara e Rieti ammettere solo lo stato vuoto o diciture
procedurali intere riconosciute. Verificare anche i fogli delle iscritte
per escludere collisioni. L'eventuale oggetto privato non cambia il sito.
Omettere i marcatori per fermare la consegna. Per ritirare la misura
usare una PR di ripristino senza cancellare originali o ricevute.

### Serie miste del 9, 18 e 23 dicembre

La [rilettura del 30 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52817539306/job/163494692246)
ha strutturato altre 798 presenze senza cambiare i valori formalmente
validi. Non ha prodotto una nuova consegna per Terni, Rieti o Novara.

Per Venezia, Oristano e Savona usare sul solo push di main i marcatori
`[access-dossier] [partial-sheets]`. Sottrarre le 921 schede già ammesse
e conservare in privato le coordinate originali di tutte le 1.597 residue.
La ricevuta distingue 112 coppie isolate, 483 occorrenze per attività
con gli esiti e le sospensioni del confronto, e il resto senza nuovi
raggruppamenti. Non contiene denominazioni, codici, date individuali o
testi delle attività. Nessun collegamento tra edizioni.

Un eventuale secondo oggetto è limitato alle isolate con riscontro dei
campi e filtri di riservatezza superati. Tenerlo disgiunto dalle 294
schede per osservazione. Il giorno è quello di riferimento della fonte.
Nessuna variazione al sito senza decisione specifica e riconciliazione
della partizione mista. Omettere il secondo marcatore per sospendere il
deposito. Non cancellare le ricevute in caso di ripristino.

### Ragusa, sezioni delle iscritte

Il [deposito delle serie miste](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52820872867/job/163506004950)
ha conservato le 1.597 coordinate senza aggiunte alla consultazione.

Per Ragusa chiedere sul push approvato di main `[access-dossier]` e
`[ragusa-sheets]`. Riprodurre integralmente i 209 gruppi già selezionati
sulle dieci sezioni. Conservare tutte le coordinate per gruppo senza nomi
né codici. Le 42 domande servono solo per escludere collisioni. Richiedere
la stessa grafia e la conferma della cella in ciascuna sezione, senza
scegliere fra varianti o aggiungere presenze. Verificare anche la sede, il
codice e le due date. La consegna privata parte dalle 294 schede del
30 dicembre. Qualunque aggiunta richiede decisione separata e verifica
su Pages. Per sospendere omettere il secondo marcatore e tenere le prove.

### Consultazione del saldo nazionale

La [rilettura delle dieci sezioni](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52823793076/job/163515947742)
ha conservato le coordinate dei 209 gruppi di Ragusa senza estendere
la consultazione. La stessa prova è la fonte delle misure fiscali nazionali
del 30 dicembre nella [vista qualità](https://colazeta.github.io/italian-anti-mafia-whitelist/#quality).
Mostrarle solo sulla selezione esatta di presenze.json. Quando cambia,
aggiornare dati, impronta e fonte insieme dopo una nuova misura completa.

Il CSV di copertura segue il filtro delle autorità. Ogni riga corrisponde
a una serie, con ruolo, data e sua base, base dell'impronta e SHA-256 ove
disponibile. Sommare le schede dell'indice e quelle per elenco una sola
volta. La somma con le minimizzate deve restituire le presenze. Il filtro
di copertura integrale riguarda solo le presenze già pubblicate. Non
certifica l'esaustività degli originali. Per il ripristino ritirare le
modifiche del client e del test browser tramite PR, senza cambiare i dati.

### Vibo Valentia, domande osservate il 26 dicembre

Ripartire dai [208 accordi su 218](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52833654303).
Il push approvato su main con `[access-dossier] [vibo-sheets]` conserva
in privato le coppie di coordinate. La stampa generica corrobora la domanda,
senza aggiungere presenze. Richiedere la grafia originale in entrambi i PDF
e in entrambi i lettori, campi procedurali senza annotazioni, corrispondenza
delle date e del codice, unicità nazionale e controllo dei nomi. Ammettere
al confronto solo diciture intere di richiesta o istruttoria. Non attribuire
uno stato attuale. Le dieci discordanti restano escluse. Rileggere la
consegna completa prima della decisione sul solo HTML per elenco. Per
sospendere omettere il marcatore e conservare le ricevute.

La [settima decisione](../publication/consultazione/2026-12-30-vibo.md)
riguarda le 39 domande della consegna di #1108. Verificare su Pages 333
schede per elenco, 80.061 consultabili e 5.027 minimizzate. A Vibo verificare
due pagine distinte, 39 domande e 16 iscritte. Le nove pagine precedenti
devono restare identiche. Per il ritiro coordinato ripartire da #1104.

### Domande di Novara e Rieti

Il [rilascio di Vibo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52865232287)
è verificato online con 333 schede per elenco. Per Novara e Rieti chiedere
`[access-dossier] [paired-requests]` su push main approvato. Confrontare
le domande del 21 dicembre con i fogli successivi già archiviati, senza
trasferire campi fra edizioni. Le coppie di coordinate private richiedono
righe intere identiche per tipo e valore, senza duplicati. La consultazione
richiede anche data esplicita, diciture compatibili, cella fiscale univoca,
controlli nazionali e approvazione separata del prodotto. I confronti
non aggiungono presenze. Per sospendere omettere il secondo marcatore.

### Terni · due originali di dicembre

Novara e Rieti (#1110) hanno una ricevuta privata senza nuove schede.
Per Terni usare una sola volta su main `[access-dossier] [terni-pair]`.
Rileggere le 383 presenze e le 716 righe dalla ricevuta del 18 dicembre,
conservare le coordinate delle isolate con identica riga il 10 dicembre.
Per la consultazione richiedere anche sezione e intestazione concordi,
date compatibili, stato ordinario, controlli nazionali e riservatezza.
Restano sospese le ripetizioni. Nessun trasferimento di campi dal 10
dicembre. La base di 333 schede rimane online fino a decisione specifica.
Per sospendere omettere il marcatore e preservare le ricevute.

### Verbano-Cusio-Ossola, Trieste e Isernia · celle PDF

Per le 73 domande e le 39 e 42 iscrizioni rispettivamente, usare su main
`[access-dossier] [pdf-labels]`. Rileggere le date dalle ricevute private.
Confrontare nome, numero e data nelle celle originali. Nel solo nome
ricomporre gli spazi e gli a capo interni alla cella con entrambi i lettori.
Una seconda data, anche identica, impedisce la corrispondenza. Nessun
cambio al testo archiviato. Conservare separatamente i riscontri di
posizione e l'eventuale prodotto per elenco sulla base di 333 schede.
Sospendere omettendo il marcatore. Prima di ogni rilascio riconciliare
anche eventuali consegne concorrenti su Terni e le decisioni per fonte.

La [prima lettura](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52872968697/job/163682720257)
di Terni non ha raggiunto la soglia per una consegna. Per la ripresa
di `[access-dossier] [terni-pair]` usare la versione 2. Conservare in privato
le coordinate univoche A/B/E con i sette esiti di confronto indipendenti
dal campo fiscale. Per la consultazione occorre ancora la concordanza di
tutte le celle e delle sezioni. Riconoscere anche le abbreviazioni fiscali
intere come P.I. solo sulle sequenze già verificate, senza attribuire tipo.
Nessuna promozione delle corrispondenze parziali o dei gruppi ripetuti.

### Vibo Valentia · grafia dei campi alfanumerici

Il confronto PDF #1112 non ha prodotto consegne. Per Vibo riusare i due
lettori ordinari del censimento fiscale. La chiave storica è in minuscolo.
Per le 13 presenze con codice già formalmente valido ma non strutturato
richiedere lettura letterale concorde nella stessa cella, ruolo e unicità.
Conservare la grafia delle due letture nella sola misura privata. Tutte
e 13 o nessuna. Nessun nuovo codice valido e nessuna nuova scheda.
Verificare il saldo nazionale prima di aggiornare la vista qualità.
Per ritirare la modifica ripristinare insieme misura e riferimento pubblico.

### Saldi del 31 dicembre

La [rilettura delle 383 presenze](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52875178891/job/163690085525)
ha conservato le coordinate in privato. Nessuna aggiunta alle 333 schede
per elenco. Non ripetere il confronto sui due fogli senza nuove prove.
Il [censimento nazionale](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52876166910/job/163693377977)
conferma 331 campi strutturati a Vibo, 82.740 nazionali e 268 ancora da
strutturare tra quelli con codici validi. I validi restano 82.620.
Su Pages verificare il saldo di Terni nelle fonti del registro e le due
autorità nella qualità con il CSV di copertura invariato. Aggiornare le
misure solo con le relative impronte e prove. Per il ritiro ripristinare
test e client insieme. Nessuna modifica alle ricevute di consultazione.

### Monza e Brianza e Ragusa · riscontri sui PDF

Sul push main approvato usare una volta `[access-dossier] [paired-pdfs]`.
A Monza verificare le 116 iscrizioni e 49 domande del 27 ottobre con
il PDF del 29 dicembre (robot c246f002). Solo righe complete isolate con
le stesse sette celle. La colonna senza titolo vale solo per escludere
collisioni. Nessun trasferimento di significato, data o ruolo da dicembre.
A Ragusa rileggere i 209 gruppi delle dieci sezioni e le 42 domande.
Verificare la grafia delle celle anche con PDFium, mantenere tutti i
vincoli di settore, data, visibilità, soglia e riservatezza. Conservare
i riscontri in privato. Verificare separatamente il prodotto rispetto
alle 333 schede e il riuso prima del rilascio. Omettere il marcatore
per fermare la procedura e preservare le ricevute in caso di ritiro.

### Ragusa · campi compositi

Il [saldo del 31 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52876166910/job/163693377977)
comprende 251 presenze con almeno un codice valido e 242 campi strutturati.
Nel censimento ordinario recuperare insieme i nove campi doppi già riletti.
Conservare entrambi i valori e il loro ordine, senza assegnare un tipo al
numero né attribuire una singola identità. Escludere l'intero lotto in caso
di residui o verifiche discordanti. Attendere la misura su main prima di
aggiornare il dato nazionale. Il ripristino via PR non modifica gli originali.

### Monza e Brianza e Ragusa · consultazione per elenco

La [consegna protetta](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52936025945/job/163890286964)
è di 413 schede, comprese le 333 precedenti. Applicare la
[decisione del 31 dicembre](../publication/consultazione/2026-12-31-monza-ragusa.md)
solo a questo prodotto. Verificare su Pages le 20 iscrizioni e 10 domande
di Monza in pagine distinte e le 50 iscrizioni di Ragusa. Conservare le
dieci pagine precedenti byte per byte. Saldi attesi 98 autorità su 106,
80.141 schede e 4.947 minimizzate. Non attribuire un tipo fiscale ai numeri
di Monza. Per il ritiro ripristinare insieme client e decisione di #1115.
La [misura di Ragusa](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52937396997/job/163894838688)
conferma 251 campi strutturati su 251, compresi i nove doppi. Saldo
nazionale 82.749 strutturati e 259 validi da strutturare. Nessuna nuova
attribuzione fiscale o variazione dei valori formalmente validi.

### Rieti · domande del 21 dicembre e IVA

La [ricevuta di #1065](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52489916426/job/162385195371)
distingue 211 domande con IVA valida e 67 con CF valido sulle 277 di Rieti.
Nella [base del 31 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52937396997/job/163894838688)
Rieti ha zero IVA qualificate. La misura integrata delle sole presenze con
IVA è 2.039 + 211 = 2.250. Non sommare ai validi complessivi, non dedurre
l'incremento oscurato, non ricontare come recupero da fonte.

Verificare il saldo in Qualità e nel registro di Rieti. Sul push approvato
di main usare una volta `[access-dossier] [paired-requests]` rispetto alle
413 schede già verificate su Pages (#1123). Per gli interi IVA di Rieti
richiedere la ricevuta della prima cella e le stesse undici cifre native
anche nell'XML della seconda edizione. Restano tutti i controlli sulle
righe, le date, le intestazioni, la riservatezza e i conflitti. Per il
ritiro ripristinare il client e il relativo test, omettere il marcatore.

### Lucca · coppia acquisita il 29 dicembre

Il [censimento](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52929213491/job/163867820606)
su robot c246f002 e selettore public-data-51875676598-1 riproduce il pacchetto
`575422410460069fcf6355fb28c63706449e4fe15cdaa9ee6050037b6ce00c22`.
Le due voci corrispondono alle serie ordinarie in inventario. Aggiornare
solo i riferimenti di acquisizione. Il robot mirato deve conservare due
ricevute per le serie, distinte dalla scoperta. Verificare poi i profili
di iscrizioni e domande nella preparazione automatica. Il 29 dicembre
è in etichetta per le iscritte, il 18 dicembre ha riscontri concordi
per le domande. Nessun trasferimento dei dati o delle decisioni del
15 dicembre. Conservare la prova di quella versione e la selezione
pubblica. In caso di discordanza sospendere la coppia e ripristinare
via PR i riferimenti precedenti senza cancellare la cronologia.

Il [robot mirato](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52947577270)
ha acquisito entrambe le ricevute di serie su 24b00b1d. La
[lettura protetta](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52947871582/job/163930083274)
conferma 339 e 103 righe in griglia, inclusa un’intestazione per ruolo.
Confrontare le aperture prive di bordo con le righe del 15 dicembre
rilette dalla prova su 29ccf467. Tenere separati i frammenti non
riconciliati. Usare il confronto delle date con Poppler e il saldo
dei campi fiscali per decidere quali pagine riesaminare. Nessuna
abilitazione del lettore di produzione o modifica dei prodotti pubblici.
Per sospendere rimuovere il solo confronto privato di questa coppia.


## La Spezia · 2 January 2027

Work release under #808 and #759. [Decision](../publication/consultazione/2027-01-02-la-spezia.md) for 11 listed presences only. Verify 424 cards across 14 separate pages, 80,152 accessible presences, 4,936 remaining and the unchanged name index. Restore the former client and receipt together if verification fails.
