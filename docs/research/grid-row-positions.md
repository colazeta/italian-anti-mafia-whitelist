# Dalla pagina alle righe e alle ancore dei PDF per sezioni · #723

Il [riscontro sulle copie conservate](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52425402240/job/162171544877)
ha contato 13.274 osservazioni con la sola pagina su 74.505 nella selezione
storica `public-data-51875676598-1`. Il [lettore privato](../../scripts/fiscal_grid_anchors.py)
riguarda le otto serie di `TABLE_PAGE_ONLY` in
[table_positions](../../src/white_list_archive/semantic/table_positions.py).
I denominatori indicano su quante osservazioni cercare una prova più precisa.

| Serie | Data di riferimento | Pagine | Osservazioni | Prova cercata |
|---|---|---:|---:|---|
| [Ascoli Piceno](../sources/ascoli-piceno-operational-check-2026-09-10.md), domande | 2026-08-11 | 9 | 57 | Etichetta di inizio |
| Ascoli Piceno, iscritte | 2026-08-11 | 110 | 544 | Etichetta di inizio |
| [Asti](../sources/asti-operational-check-2026-09-10.md), iscritte | 2026-08-03 | 39 | 284 | Data di iscrizione o rinnovo |
| [Barletta-Andria-Trani](../sources/barletta-andria-trani-operational-check-2026-09-11.md), iscritte | 2026-09-11 | 211 | 493 | Righe delle sezioni |
| [Brindisi](../sources/brindisi-operational-check-2026-09-11.md), domande | 2026-09-08 | 3 | 26 | Riga con identificativo nella fascia corretta |
| Brindisi, iscritte | 2026-09-08 | 39 | 385 | Righe delle sezioni |
| [Cremona](../sources/cremona-operational-check-2026-09-18.md), elenco misto | 2026-09-18 | 6 | 187 | Riga con marcature delle dieci sezioni |
| [Firenze](../sources/firenze-operational-check-2026-09-18.md), domande | 2026-09-09 | 9 | 125 | Data della domanda |

Nel registro verificato contro il manifesto di `d014f21` le 2.101 firme di
contenuto su 2.101 sono univoche entro la rispettiva serie. Si può cercare la
riga per 1.091 osservazioni e una geometria per 1.010. Solo il confronto
protetto con gli originali determina le osservazioni effettivamente migliorate.

## Confronto verificabile

1. Nel processo privato eseguire il [replay ordinario](../../src/white_list_archive/semantic/locator_replay.py)
   sugli originali conservati e sul registro verificato. Solo per le chiavi
   di `SOURCES` passare il risultato integro a
   `refine(path, cfg, selected, existing)`. Il lettore verifica ambito, data,
   versione, numero di pagine, SHA-256 dei byte e impronta di tutta la serie
   selezionata tramite `records_digest`. Lavorare sulla medesima copia in memoria.
2. Ricostruire il contenuto con le regole della rispettiva edizione. Il
   confronto include denominazione, sede, campo identificativo grezzo e,
   secondo la serie, date, attività, sezioni, stato e annotazioni. Scartare
   i progressivi dal confronto. Confrontare anche le molteplicità e le
   pagine di appartenenza. Una firma ripetuta conserva la pagina anche
   quando le ripetizioni compaiono su pagine diverse.
3. Per ogni osservazione esigere la verifica di tutte le appartenenze.
   Più righe sulla medesima pagina mantengono le singole coordinate.
   L’elenco delle pagine distinte deve coincidere con il riscontro
   precedente. Una discordanza, una coordinata riusata o un cambiamento
   dei denominatori invalida la nuova prova. In caso di ambiguità locale
   resta invariato l’intero riscontro a pagina del gruppo.
4. Per i soli miglioramenti cambiano `precision`, `positions` e `rule`.
   `grid-table-row-v1` restituisce `row` e `pN:tM:rK`. Pagina, tabella e
   riga della griglia pdfplumber partono da uno e includono intestazioni,
   righe vuote ed escluse. `grid-label-anchor-v1` e `grid-date-anchor-v1`
   restituiscono `geometry` e `pN:xX0-X1:yY0-Y1` con `:tM` dopo la pagina
   per Asti. Le coordinate in millesimi di punto PDF arrotondati, dall’alto
   a sinistra, delimitano solo il testo dell’etichetta o della data.
   I bordi della riga e le altre celle rimangono indeterminati.

## Limiti della prova

| Serie per sezioni | Occorrenze nel PDF secondo il lettore approvato | Sezioni distinte sommate sui gruppi selezionati | Osservazioni di gruppo |
|---|---:|---:|---:|
| Asti | 521 | 515 | 284 |
| Barletta-Andria-Trani | 1.013 | 999 | 493 |
| Brindisi | 830 | 830 | 385 |

Le differenze di 6 e 14 sono ripetizioni di appartenenze. Il numero di gruppi
coinvolti si determina rileggendo i PDF. Il lettore riproduce i raggruppamenti
storici ai soli fini del confronto. Mantiene a pagina i gruppi con sezioni
ripetute, i frammenti di continuazione a Barletta-Andria-Trani e le adesioni
multiple basate sul solo nome a Barletta-Andria-Trani e Brindisi. Per queste
due serie esclude anche i gruppi con denominazioni o sedi discordanti.
Ad Asti la voce in istruttoria senza data resta a pagina. Ogni data deve
appartenere a una sola tabella e ricadere nella propria fascia. Ad Ascoli
Piceno il blocco che richiede testo della pagina successiva conserva il
collegamento iniziale. A Firenze la data deve essere interamente nella sua
colonna. A Brindisi per le domande gli identificativi della griglia devono
coincidere con quelli della fascia di lettura.

## Accettazione e ripresa

Eseguire `pytest -q tests/test_fiscal_grid_anchors.py tests/test_table_positions.py tests/test_locator_replay.py`.
Le prove locali usano esclusivamente esempi sintetici. Nel riscontro privato
verificare per ogni serie che pagine residue, righe e geometrie sommino al
denominatore iniziale a pagina. Un gruppo vale una sola osservazione anche con
più coordinate. Mantenere distinti righe e riquadri nel bilancio nazionale.
Registrare soltanto revisione, run, tentativo e saldi aggregati in #723 e
#808. Nessuna coordinata, riga o informazione individuale nei log o negli
artefatti. In caso di errore conservare l’ultimo esito verificato e riesaminare
impronte, versione e causa prima di riprovare sulla stessa copia. Per il
ripristino usare una PR verificata. Nessuna variazione al registro, alle
identità riconciliate o alla pubblicazione.
