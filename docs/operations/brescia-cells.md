# Brescia · riscontro dei campi fiscali del 15 dicembre 2026

Per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759)
il [job 162264947051](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52453476519/job/162264947051)
su `425bc65` ha contato 80 campi valorizzati senza identificativo
riconoscibile in 3.187 osservazioni. I campi valorizzati erano 3.186 e
quelli con almeno un identificativo riconoscibile 3.106. Il controllo
ordinario non ha rilevato recuperi automatici. Il [nuovo riscontro](../../scripts/fiscal_brescia_cells.py)
riguarda le 80 osservazioni insieme. Esclude assenze e valori già
riconoscibili, anche in caso di esito formale negativo.

| [Coppia selezionata](../../data/publication/archive_trials/brescia-2026-12-15.json) | Byte XLSX | Osservazioni | Righe fisiche associate |
|---|---:|---:|---:|
| Iscritte | 298.430 | 2.191 | 3.543 |
| Domande | 107.571 | 996 | 997 |
| Totale | 406.001 | 3.187 | 4.540 |

Le ripetizioni per settore e le righe duplicate della stessa domanda
restano nel proprio gruppo. La coppia è esterna alle [nove serie di
#1028](fiscal-display.md). Sono esclusi il registro storico di settembre
e le [edizioni successive](brescia-successors.md).

## Riproduzione nel job protetto

Il marcatore `[brescia-cells]` sul push revisionato a main richiede il
controllo in `protected-pairs`. Passare a `fiscal_brescia_cells.run(originals, records)`
le due copie in memoria già verificate da [replay](../../src/white_list_archive/semantic/brescia_replay.py),
con chiavi `brescia-listed` e `brescia-applicants`, e la sola lista di Brescia
prima di concatenare gli altri supplementi. Il modulo non richiede accessi
aggiuntivi, file temporanei, credenziali o scritture. Il salvataggio
preesistente del replay resta separato.

1. Ricontrollare le impronte del confronto approvato, delle serie correnti,
   dei byte e dei gruppi completi, compresi ruolo, edizione e ordine.
   Ripetere il [lettore verificato](../../src/white_list_archive/parsers/brescia_openxml.py)
   con le coordinate di servizio e verificare profilo, contratto originario,
   contenuto di ogni osservazione e assegnazione univoca delle 4.540 righe.
2. Ricontrollare foglio e intestazioni in ciascuna sezione. Per ogni
   occorrenza degli 80 campi confrontare nome e cella fiscale sulla stessa
   riga tramite openpyxl con formule e valori salvati e tramite OpenXML
   diretto. Verificare anche stringhe condivise, riferimenti, tipi,
   formati cellulari, di riga e di colonna. L'eccezione già verificata
   per la colonna del nome non sposta mai la colonna fiscale. Nessuna
   ricerca di cifre in sedi, date, nomi o altre celle.
3. Contare un solo esito per osservazione. Conservare il veto se le
   occorrenze differiscono per valore letterale, tipo, intestazione o
   riscontro del formato. Nessuna esecuzione di formule o macro.

| Esiti di `outcomes` | Limite della prova |
|---|---|
| `short_number`, `long_number`, `short_text`, `long_text` | Sequenza numerica più corta o più lunga di 11 cifre. Il testo conserva gli zeri letterali. Un numero lungo può aver già perso precisione nel foglio. Il suffisso `_style_review` indica una resa da verificare. |
| `xml_leading_zero`, `explicit_mask`, `inherited_mask`, `short_text_with_mask` | Distinguere zeri nella serializzazione numerica, maschera di undici zeri della cella, maschera di riga o colonna e testo con maschera. Per un eventuale seguito verificare separatamente la resa della stessa cella. Nessun riempimento. |
| `literal_cf`, `literal_vat`, `literal_pair` | Intera cella leggibile e controllo formale superato. Per le cifre serve una qualifica univoca nella cella o nell'intestazione. Il codice alfanumerico richiede forma e carattere di controllo. Una coppia richiede due valori distinti qualificati separatamente. Nessuna prova di identità. |
| `unqualified_number`, `multiple_or_mixed`, `check_failed`, `cf_length_review`, `vat_length_review` | Rispettivamente numero di tipo incerto, valori o ruoli ambigui, controllo fallito e lunghezza anomala con etichetta esplicita. Mai separare una sequenza continua di cifre. |
| `spacing_hypothesis` | La sola rimozione di spazi interni darebbe un esito formale positivo. Rimane un'ipotesi. |
| `anchor_review`, `header_review`, `reader_disagreement`, `repeat_disagreement`, `formula`, `visibility_review`, `style_review`, `other_storage`, `other_text` | Controllo sospeso per ancoraggio, disaccordo, formula, visibilità, formato o contenuto non qualificabile. |

## Lettura del risultato e ripresa

Usare `complete(report)` prima di registrare il rapporto. Verifica
`status=compared`, le cardinalità della tabella, `reviewed=unresolved=80`
e il perimetro dei soli aggregati. Il totale `members` riguarda entrambe
le serie complete. L'unica partizione riguarda le 80 osservazioni.
I conteggi da 1 a 9 e gli eventuali complementi ricostruibili restano
`null`. Non interpretarli come zero. Sono esclusi dettagli per ruolo,
valori, coordinate, impronte individuali e messaggi dei lettori.

Un esito completo attesta l'esecuzione tecnica, anche con casi sospesi.
Rimangono invariati record, conteggi nazionali e regole di rilascio.
`writes`, `corrections`, `approvals` e `publications` restano a zero,
`publication_approved` resta falso. In caso di errore conservare soltanto
la fase `held_selection`, `held_records`, `held_positions`, `held_cells`
o `held_summary`. Non attribuire risultati a una prova mancante.
Registrare in #808 revisione, run, tentativo e soli esiti verificati.
Per il ripristino omettere il marcatore o proporre un revert revisionato.

La prova locale usa le impronte pubbliche e fogli sintetici anche a
cardinalità piena. Le cause sugli originali richiedono il job protetto.

Lo stesso push avvia la CI e il confronto protetto. Nei test simulare
esplicitamente anche l’assenza di un evento prima di invocare il lettore.
Con i quattro marcatori della prova #1050, verificare separatamente il
rifiuto da `static-and-db` e l’ammissione da `protected-pairs` sul
repository e sulla revisione esatti. Non usare l’evento del runner
come fixture e non attenuare il controllo del job in produzione.

```sh
python -m pytest -q tests/test_fiscal_brescia_cells.py tests/test_brescia*.py tests/test_fiscal_audit.py tests/test_fiscal_display.py
```
