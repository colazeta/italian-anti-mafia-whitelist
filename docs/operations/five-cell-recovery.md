# Riscontro privato di quattro documenti del 28 dicembre · #765

La [prima lettura](other-five-candidates.md) dei cinque rifiuti non Word di
[52393971951-1](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393971951/attempts/1)
ha verificato cinque ricevute senza conservare coppie. Su quattro originali
il [job 162209821386](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52436807772/job/162209821386)
alla revisione `433fa04d89a2592f56b422ee9bb1d3090759c182` ha contato 3.341
posizioni fisiche, 3.043 coppie candidate e 298 sospensioni. Bergamo segue
la [PR #990](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/990).
Il nuovo [script](../../scripts/recover_five_cells.py) ricostruisce le 72
consultazioni e i cinque bersagli per verificarne l’ordine. Esclude Bergamo
prima di ogni accesso al deposito.

| Partizione e indice da zero | Ipotesi di serie | Coda | Byte | Riscontro aggiuntivo |
|---|---|---|---:|---|
| 0.14 | Sassari combinata | Storica | 162.784 | XML del foglio con intestazione a 18 colonne |
| 0.15 | Catania iscritte | Corrente | 207.114 | XML delle colonne A, B, D ed E |
| 0.17 | Viterbo iscritte | Storica | 739.491 | Fasce di testo e due rettangoli sulla stessa pagina |
| 1.13 | Ancona combinata | Corrente | 1.554.304 | Celle della griglia a nove colonne |

## Confini tra cicli

Le quattro impronte sono distinte e assenti dalle 48 consultazioni
[precedenti](automatic-candidate-extraction.md), dalle 188 serie selezionate
in `433fa04` e dai [13 nuovi rifiuti del 29 dicembre](current-holds.md).
Le precedenti verifiche su Sassari e Viterbo riguardano altri originali.
Nei 47 riscontri previsti per il 29 compaiono due riusi delle stesse chiavi.
Viterbo alla posizione 0.5 conserva anche l’acquisizione. Ancona alla 1.9
ha gli stessi byte ma un’altra acquisizione. La prova rimane ancorata alla
sola ricevuta e al manifesto del 28. I riusi non incrementano la copertura.

Per ripetere il confronto ricostruire gli ordini congelati in
`review_five_candidates.cohort` e `review_current_holds.cohort`. Nel primo
confrontare gli indici 0–11 di ciascuna partizione con le quattro impronte
in `PINS`. Nel secondo confrontare tutte le consultazioni prima del filtro
`HOLDS` distinguendo gli indici nuovi in `SCHEDULE`. Per ogni coincidenza
verificare separatamente `document_sha256`, `queue._key(identity)` e
`job["capture"]["capture_id"]`. Per la selezione nazionale usare le impronte
delle serie in `presenze.json` generate da `publishing.presences.exports`.
Un documento diverso può riportare la stessa impresa. Questo controllo
non confronta nominativi tra edizioni e non deduplica righe fisiche distinte.

## Criterio di conservazione

1. Verificare codice dei lettori, ricevuta nella finestra UTC del job,
   errore originario, acquisizione, manifesto e byte. Per le prove nuove
   riprodurre il rifiuto e confrontare l’impronta dell’intero esito del
   primo job, inclusi fase, lettore, linee di codice, profilo e motivi di
   sospensione. Ogni difformità blocca il documento.
2. Sui fogli verificare in modo indipendente da openpyxl la relazione del
   foglio, la testata, gli indirizzi, il testo completo delle stringhe
   condivise o in linea, la sede e, a Catania, le sezioni. Escludere celle
   fuse o nascoste, formule e codici numerici. Le formule di altre colonne
   non contribuiscono alla prova. Non leggere risultati memorizzati per
   completare i campi.
3. Sui PDF aggiungere PyMuPDF alle letture di pdfplumber e PDFium. A Viterbo
   richiedere identici marcatori di pagina, date ordinate, un solo campo
   fiscale e nome entro i confini certificati. I rettangoli del testo letti
   da pdfplumber e PyMuPDF devono sovrapporsi e ogni bordo deve concordare
   entro tre punti PDF. Ad Ancona rileggere la testata e confrontare nome,
   sede e codice nelle stesse celle delimitate, con geometria coerente.
4. Conservare solo le coppie della prima misura che superano il confronto
   sulla medesima posizione. Mantenerne il testo originario con le regole
   di spaziatura del primo lettore. Non aggiungere sede, date o attività.
   Gli indici di pagina, tabella, foglio, riga e colonna partono da uno.
   I rettangoli sono in millesimi di punto PDF da sinistra e dall’alto,
   nell’ordine sinistra, alto, destra, basso. A Viterbo delimitano le parole
   e ad Ancona le celle. Un codice formalmente valido non dimostra l’identità
   o la natura fiscale. Nessuna assegnazione di stato, collegamento di
   edizione, pubblicazione o modifica della ricevuta di rifiuto.

## Esecuzione e ripresa

La funzione `audit(store, cases)` opera in sola lettura. Il comando
`PYTHONPATH=src:scripts python scripts/recover_five_cells.py` richiede il
passo separato di `review-914` in [National fiscal audit](../../.github/workflows/national-fiscal-audit.yml),
ambiente `evidence-archive`, cronologia completa, dipendenze del primo job e
`PyMuPDF==1.26.6`. È riservato al push del repository ufficiale su `main`
con il marcatore isolato `[retain-five-52393971951]` una volta. Richiede
lo stesso SHA per evento, commit del push, `GITHUB_SHA`, `HEAD` e
`origin/main` al checkout. Le diagnostiche precedenti restano in sola
lettura. Nessuna richiesta alle fonti, scrittura SQL o produzione di artefatti.

Il deposito usa il [writer immutabile](../../src/white_list_archive/storage/private_observations.py)
solo sotto `history/v1/observations/`. Il contenuto canonico include metodo
versionato, ricevuta, acquisizione, riferimento alla prima verifica, profilo
e coppie confermate. La revisione eseguita è nel riepilogo. La creazione è
condizionata da `IfNoneMatch="*"` sulla chiave derivata dal contenuto. Prima
leggere una copia eventualmente presente e confrontare tutti i byte.
Controllare integralmente anche ogni creazione o collisione. Nessuna scrittura
per zero coppie. Nessun aggiornamento o cancellazione.

In caso di errore proseguire sugli altri documenti e rendere negativo il
job. Per la ripresa verificare `references` del job protetto e fissare in
`RETAINED` mediante PR la corrispondenza tra SHA-256 del documento in `PINS`
e SHA-256 della rispettiva prova. In questo modo la successiva verifica
ricontrolla ricevuta, originale e copia senza ripetere l’estrazione. Una
copia fissata mancante o diversa blocca la ripresa di quel documento.
Un cambiamento sostanziale del metodo richiede una nuova versione. Un
eventuale ripristino del codice conserva le prove già archiviate.

## Saldi da controllare

Nella sola riga `candidate_recovery_52393971951` richiedere `failures={}`,
`completed=verified=4`, `measured+preverified=reproduced+preverified=4`,
`snapshots+without_agreement=4`, `bindings=promotions=0`.
`preverified` conta le copie fissate rilette prima dell’estrazione e rientra
in `reused`. Una collisione concorrente verificata non prova chi abbia
creato l’oggetto. I saldi sulle posizioni devono rispettare
`examined=prior+held=3341`, `prior=confirmed+disputed=3043` e
`retained=confirmed`. Tutti i disaccordi restano sospesi, separati dalle
298 esclusioni iniziali. Un saldo tecnico può riuscire con zero recuperi.

Non produrre conteggi per fonte. Se un complemento è piccolo, i tre
contatori collegati sono insieme `null` dopo il controllo interno dei saldi.
Il riepilogo omette impronte di copie con meno di dieci coppie e i saldi
di posizione in caso di esito parziale. Annotare in #765 e #808 solo
revisione, tentativo, saldi aggregati e fasi da riprendere. Delle 298
sospensioni iniziali, 208 ricadono nel controllo formale del campo fiscale.
Il prossimo esame deve distinguerne struttura, leggibilità e validità sugli
stessi originali, senza ricostruire valori o trasferirli da altri cicli.

Verifica locale su dati sintetici e deposito in memoria.

```sh
PYTHONPATH=src python -m pytest -q tests/test_recover_five_cells.py \
  tests/test_review_five_candidates.py tests/test_recover_candidate_cells.py \
  tests/test_candidate_receipts.py tests/test_current_holds.py
```
