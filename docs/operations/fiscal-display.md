# Valore salvato e formato dei campi fiscali brevi in XLSX

[Verifica in sola lettura](../../scripts/fiscal_display.py) sulle nove
serie del selettore di `e9efe88` con campi fiscali di una a dieci cifre
ASCII fra gli irrisolti del [censimento](operational-queues.md). La misura
`fiscal_audit.measure` richiede un campo valorizzato privo di identificativi
riconoscibili. Sono esclusi valori riconoscibili ma formalmente errati,
assenze, sospensioni e numeri trovati in altri campi.

| Edizione 2026 | Osservazioni | Irrisolte | Di cui numeriche brevi | Colonna fiscale |
|---|---:|---:|---:|---|
| Arezzo, iscritte 10 settembre | 332 | 18 | 17 | D |
| Campobasso, iscritte 11 agosto | 323 | 26 | 26 | F |
| Catania, iscritte 6 novembre | 1.864 | 45 | 41 | E |
| Sassari, combinata 31 agosto | 478 | 6 | 4 | C |
| Firenze, iscritte 9 settembre | 539 | 2 | 1 | D |
| Fermo, iscritte 22 maggio | 174 | 11 | 6 | D |
| Fermo, domande 22 maggio | 75 | 5 | 5 | D |
| Grosseto, iscritte 19 settembre | 406 | 34 | 28 | D |
| Imperia, iscritte 18 settembre | 142 | 11 | 9 | D |
| **Nove serie** | **4.333** | **158** | **137** | |

I restanti 21 campi comprendono 14 valori numerici lunghi e sette altri
formati. Le 137 osservazioni sono distinte dai
campi brevi in PDF e dai documenti Word. I conteggi
della tabella derivano dal registro storico con SHA-256
`c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7`.
Le categorie di formato richiedono la rilettura protetta dei nove originali.

## Criteri e limiti del confronto

Per ogni serie controllare l'impronta integrale dei metadati di selezione,
la configurazione, il gruppo di record, il ruolo, l'edizione e la dimensione
e impronta del file conservato. Per sei serie si riusano le
[coordinate già verificate](../../src/white_list_archive/semantic/office_positions.py).
Per le altre tre si ripete il parser verificando la corrispondenza integrale.
Sassari e Imperia conservano i riferimenti di foglio e riga. Catania usa
l'unico foglio approvato con intestazioni, righe dalla 3 alla 1.866 e
piede verificati. In tutti i casi si ricontrollano nome e campo fiscale
della stessa riga. Nessuna ricerca nelle sedi o nelle colonne adiacenti.

Openpyxl apre copie in memoria con formule e con valori salvati. Il riscontro
indipendente sul contenuto OpenXML confronta relazioni dei fogli, riferimenti
di cella, tipi, stringhe condivise, valori, formule e formati. Non esegue
formule o macro. La verifica riguarda soltanto la colonna fiscale. Per
esempio, una formula nella colonna delle scadenze di Catania non aumenta il
conteggio dei campi fiscali con formula.

Il rapporto separa le osservazioni dalle occorrenze fisiche ripetute per
sezione. Ogni occorrenza contribuisce una volta a ciascuno dei conteggi
`storage`, `formats` e `visibility`. `outcomes` conta una sola decisione
tecnica per osservazione. Ogni discordanza fra le ripetizioni resta sospesa.

| Evidenza | Interpretazione e passo successivo |
|---|---|
| `plain_short_number`, `short_text` | Valore breve anche nel documento letto. Nessuna cifra aggiuntiva comprovata |
| `explicit_mask_requires_display` | Il formato numerico specifica esattamente undici zeri. Verificare su due lettori indipendenti la resa effettiva nella stessa cella dell'originale |
| `text_even_with_mask` | La cella contiene testo. La maschera numerica da sola non ne cambia il contenuto |
| `xml_leading_zero_review` | La serializzazione numerica ha zeri iniziali. Verificare separatamente il testo visualizzato |
| `formula_cached_number`, `formula_cached_text`, `formula_uncached` | Conservare la distinzione fra formula e risultato salvato. Nessun ricalcolo |
| `format_review`, `format_disabled`, `inherited_style`, `conditional`, `hidden`, `suppressed`, `merged` | La resa richiede un controllo separato di stile e visibilità |
| `other_storage` o discordanza | Riesaminare il tipo di cella, l'ancora, i lettori e tutte le ripetizioni |

Nessuna ricostruzione dalla lunghezza o dalla cifra di controllo. La lettura
concorde di metadati e valore salvato non prova la resa visiva. Il modulo
non genera identificativi, non muta le misure e non conferisce accesso.

## Prova e ripresa

Nel [job protetto esistente](../../.github/workflows/national-fiscal-audit.yml)
`protected-pairs` usare `fiscal_display.review(store, current, path=path)`.
Il registro approvato e la selezione sono quelli della stessa esecuzione.
Nessuna connessione SQL o nuova acquisizione. Il rapporto contiene soltanto
conteggi e categorie. Verificare `reviewed + unverified = 137` e i saldi
delle occorrenze per ciascuna serie. Se il rapporto manca, il controllo
rimane non verificato. Per una serie sospesa individuare il blocco in
`selection`, `original` o `workbook` prima di ripetere la prova.
Registrare in #808 revisione, run, tentativo e soli aggregati. Per il
ripristino usare un revert revisionato senza interventi sui dati.

Eseguire `python -m pytest -q tests/test_fiscal_display.py tests/test_office_positions.py tests/test_locator_replay.py tests/test_edition_positions.py`.
Le prove locali usano metadati pubblici e fogli sintetici.
