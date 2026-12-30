# Campi fiscali Word della selezione di settembre

Il [controllo privato](../../scripts/fiscal_word_cells.py) approfondisce
le 98 osservazioni Word fuori dalle verifiche mirate della
[mappa dei residui](fiscal-residue-map.md), su 1.852 irrisolti nazionali.
Il riferimento è il job 162264947051 di #1028. Il confronto riguarda
le stesse presenze, dopo le stesse correzioni già verificate. L'esito sul
testo non modifica la proiezione, il saldo fiscale o le decisioni di riuso.

| Edizioni 2026 | Righe fisiche | Presenze |
|---|---:|---:|
| [Chieti](../sources/chieti-operational-check-2026-09-18.md), DOC del 18 settembre | 1.529 | 936 |
| [Pescara](../sources/pescara-operational-check-2026-09-21.md), DOC del 16 settembre per le iscritte e del 4 per le domande | 1.096 | 642 |
| [Bolzano](../sources/bolzano-operational-check-2026-09-12.md), DOCX dell'11 settembre | 2.057 | 1.222 |
| Totale delle sei serie | 4.682 | 2.800 |

Le 98 posizioni sono state ricontate sulla proiezione pubblica verificata.
I quattro conteggi attesi della mappa sono 36 `short_digits`, 12
`long_digits`, 13 `split_review` e 37 `other_format`. Non vi sono
`literal_probe` in questo perimetro. Il job deve riprodurre sia la mappa
nazionale sia la composizione del gruppo prima di aprire gli originali.
Le altre serie Word non servono se queste sei esauriscono il saldo.

## Prova protetta

Nel job `protected-pairs` richiedere insieme `[residue-map]` e
`[word-cells]` sul push di integrazione verificato. Il chiamante abilita
l'osservatore solo per il marcatore richiesto e dopo i controlli previsti
per la mappa. Riutilizzare i gruppi già trattati, in sola lettura.

Il [job 162359760688](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52482337529/job/162359760688)
ha restituito `partial` sulle 98 osservazioni, con 12 in `native_review`
e 86 in `pooled`. Il secondo gruppo contiene intere categorie oscurate
e non indica quante letture siano riuscite. La prova sintetica riproduce
la perdita di un'intestazione DOC con un paragrafo interno alla prima
cella. Il riscontro sugli originali di settembre resta da verificare.

Per riprendere la prova richiedere soltanto `[residue-map] [word-cells]`.
Tenere separata la [richiesta sulle candidate](word-candidate-review.md)
`[word-52393971951] [word-sectors] [word-cells]`, riservata a `replay-916`.
La combinazione dei due comandi blocca la lettura fiscale.

```python
word = {}

def inspect_groups(current, groups, report):
    word.update(fiscal_word_cells.run(store, current, groups, report))

report = fiscal_residue_map.review(
    path, current, supplement, checks, inspect_groups=inspect_groups,
)
if not fiscal_residue_map.complete(report) or not fiscal_word_cells.complete(word):
    raise SystemExit("Word comparison incomplete")
```

L'osservatore riceve una copia del rapporto dopo la verifica della mappa.
Il suo valore di ritorno e i suoi errori non sostituiscono il rapporto
precedente. Verificare sempre entrambi gli esiti. Nel solo log protetto
si può registrare il risultato Word se `valid(word)` è vero, anche prima
dell'arresto per `partial`. Negli altri casi conservare soltanto la fase
di sospensione prevista. Nessun errore libero, dettaglio di riga o ruolo.

Il controllo vincola la configurazione delle sei fonti, la selezione
nazionale, ogni chiave con ruolo e giorno e le sei proiezioni ordinate
complete mediante `companies.digest(companies.encode(obj))`. Riesegue
`measure`, `_previous` e `_cause` sulle stesse presenze. Legge al più una
volta per impronta tramite `read_digest_verified`. Il contenuto deve
corrispondere allo SHA-256 già selezionato, alla firma del formato e alle
dimensioni note per Chieti iscritte e i due DOC di Pescara. Per gli altri
tre file manca un vincolo separato sulla dimensione esatta. Il limite
comune è 4 MiB. L'identità dei byte non attesta altre acquisizioni.

I lettori sono quelli già installati dal job Linux. Un processo alla
volta riceve i byte su standard input, senza credenziali nell'ambiente,
con 90 secondi di CPU, 110 secondi di tempo totale e 1 GiB di spazio
virtuale. Un file anonimo in memoria rende compatibili i lettori che
richiedono un percorso. Soltanto conteggi a larghezza fissa transitano
nella pipe privata di ritorno. Nessuna chiamata alla fonte, scrittura
persistente, modifica SQL, approvazione o distribuzione.

## Interpretazione

- I parser storici devono riprodurre l'intera proiezione e le coordinate
  prima del confronto. Le ripetizioni per settore restano distinte fino
  alla verifica di tutte le occorrenze. Nome e sede devono avere contenuto
  alfanumerico. Devono coincidere anche le altre ancore della stessa riga
  dopo la sola pulizia degli spazi prevista dal parser.
- Nei DOC si confrontano antiword e il testo nativo della storia principale
  MS-DOC. Si verificano gli estremi di riga, le proprietà di paragrafo,
  i confini di colonna e gli indicatori di unione. La terza cella di
  Chieti iscritte e la quarta delle altre serie devono corrispondere
  all'intestazione fiscale. Solo per l'intestazione «Ragione Sociale» si
  conservano i paragrafi interni della prima cella documentati da un
  singolo `sprmPFInTable` diretto e affermativo per ciascun ritorno.
  Restano sospesi nomi su più paragrafi, proprietà indirette o discordanti
  e tabelle annidate. Le domande di Pescara includono la continuazione
  fisica già documentata. Si verifica che il campo fiscale sia vuoto
  e si sospende la riga precedente senza prendere testo dalla continuazione.
- Nei DOCX si confrontano coordinate e celle fisiche di python-docx con
  la lettura diretta di `word/document.xml`. Si controllano gli intervalli
  della griglia rispetto all'intestazione e la quarta cella. Nei settori
  di Bolzano le prime sei celle definiscono il gruppo storico. Le colonne
  successive di aggiornamento restano soggette ai controlli del parser.
- `same_text` richiede la stessa trascrizione, salvo spazi ASCII esterni,
  con lo stesso testo nativo in ogni ripetizione. `run_spacing` segnala
  solo spazi introdotti dalla giunzione storica tra frammenti alfanumerici
  adiacenti, quando i due lettori vedono lo stesso testo continuo. Nessuna
  attribuzione di tipo fiscale, ricostruzione di zeri o validazione
  dell'identità. Il controllo non certifica la resa grafica di Word.
- `layout_review`, `anchor_review`, `reader_disagreement` e
  `repeat_disagreement` trattengono rispettivamente geometria o testo
  strutturato incerti, ancore insufficienti, disaccordo fra lettori
  e difformità tra ripetizioni. `archive_review`, `projection_review`,
  `native_review` e `worker_review` isolano le prove tecnicamente
  bloccate. Proseguire sulle altre copie, mantenendo `partial`.
- `series`, `rows`, `members` e `unresolved` sono denominatori fissi.
  `evidence` contiene una sola partizione delle 98 osservazioni. Se un
  esito positivo in una categoria precedente scende sotto dieci, l'intera
  categoria confluisce in `pooled`, inclusi i complementi. I conteggi
  visibili sono quindi minimi documentati. Una voce assente può essere
  nulla o oscurata. `compared` richiede il completamento tecnico sulle
  sei serie e ammette disaccordi. Non equivale a un recupero.

Riprodurre le prove sintetiche con
`python -m pytest -q tests/test_fiscal_word_cells.py tests/test_fiscal_residue_map.py tests/test_chieti_parser_semantics.py tests/test_pescara_legacy_doc.py tests/test_bolzano_parser_semantics.py tests/test_legacy_positions.py tests/test_edition_positions.py tests/test_rovigo_intake.py`.
Le prove locali non sostituiscono la verifica degli originali nel job
protetto. Per ritirare il controllo rimuovere l'osservatore Word e la
relativa condizione di attivazione con una PR verificata.
