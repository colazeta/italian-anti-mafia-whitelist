# Riscontro delle celle HTML di Biella e Como

Il [lettore](../../scripts/fiscal_html_cells.py) verifica le colonne fiscali
delle quattro serie selezionate il 14 e il 15 dicembre 2026. La popolazione
di riferimento è quella del [job 162322410518](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52471007896/job/162322410518)
su `5cf45c8954958e5ea76bf5c34f51b75259f7e348`. Le edizioni di novembre
nel registro storico e le pagine successive restano separate.

| Edizione e ruolo | Presenze | Righe fisiche attese |
|---|---:|---:|
| [Biella](../../data/publication/archive_trials/biella-2026-12-14.json), iscritte | 133 | 239 |
| Biella, domande | 115 | 115 |
| [Como](../../data/publication/archive_trials/como-2026-12-15.json), iscritte | 396 | 396 |
| Como, domande | 17 | 17 |
| Totale | 661 | 767 |

## Esecuzione

Sul push verificato di integrazione in `main`, inserire una volta i marcatori
isolati `[residue-map] [html-cells]`. Il job `protected-pairs` usa le stesse
autorizzazioni di lettura e le stesse quattro richieste ai percorsi di
archivio della procedura ordinaria. Controllare job, evento, repository,
riferimento, SHA ed esito del confronto prima di registrarlo in #759 e #808.
Nessuna nuova richiesta alle Prefetture. Nessuna dipendenza da SQL.

1. Conservare in memoria le risposte già lette da
   [fiscal_final](../../scripts/fiscal_final.py). Le due acquisizioni di
   Biella hanno identificativi diversi ma lo stesso contenuto. Verificare
   tutti i percorsi e le tre impronte di dimensione e contenuto. Non
   promuovere una copia verificata per impronta a ricevuta di catalogo.
2. Richiedere l'intera [mappa nazionale](fiscal-residue-map.md) e la sua
   impronta `3859a3fd19b37ce2f6aece64b4f751fd7e1bddb7c837365f5ac1ff6550a996c4`.
   Verificare chiavi, ruoli, versioni selezionate, semantica integrale
   delle quattro proiezioni e separazione dalle prove anteriori.
3. Per ciascuna serie ripetere l'estrazione in un processo con ambiente
   vuoto, unico ingresso in memoria, limite di 35 secondi CPU e 55 secondi
   complessivi. Riutilizzare la [localizzazione per contenuto](../../src/white_list_archive/semantic/archived_positions.py)
   senza assumere le sue impronte storiche di novembre. Una presenza
   settoriale può avere più posizioni. Confrontarle tutte.
4. Usare il secondo lettore HTML di lxml, già disponibile con python-docx,
   senza eseguire script o caricare risorse esterne. Contare le tabelle e le
   righe vuote, mantenere i caratteri dei frammenti contigui e trattare
   `br` come spazio. Richiedere identità delle righe, intestazione e colonna
   corretta. Celle unite, segni di testo nascosto, oggetti incorporati o
   varianti tra ripetizioni mantengono il riesame. La verifica riguarda
   il sorgente e non certifica la resa grafica dei fogli di stile.
5. Il processo restituisce venti byte di soli conteggi interni. Il chiamante
   controlla la somma di ogni classe per serie. Nessuna riga, coordinata,
   stringa libera o frequenza individuale raggiunge il log.

## Interpretazione

Il riepilogo `HTML cells` ha `status=compared` soltanto dopo tutte e quattro
le prove. `all_rows=literal` richiede accordo anche sulle ripetizioni, sui
campi vuoti e sui valori che non superano un controllo formale.
`prior_short_class=literal_underlength` richiede la copertura di tutta la
classe di 42 numeri corti già esposta per le tabelle nella mappa di #1050,
con identica sequenza di una a dieci cifre ASCII in ogni occorrenza.
`review` sospende la rispettiva conclusione. Nessun nuovo conteggio
su sottogruppi piccoli o complementi. Un valore letteralmente breve non
autorizza ad aggiungere zeri né a ricostruire un identificativo.
Il confronto non modifica censimento, identificativi o pubblicazione.

Un esito mancante o fuori schema blocca la prova e lascia intatto il
precedente censimento. Per riprendere correggere la causa documentata e
ripetere sulla stessa selezione verificata. Per omettere il solo confronto
HTML non includere il marcatore aggiuntivo. Ripristino del codice mediante
PR di revert revisionata.

```sh
python -m pytest -q tests/test_fiscal_html_cells.py tests/test_fiscal_field_readers.py tests/test_fiscal_residue_map.py tests/test_archived_positions.py
```
