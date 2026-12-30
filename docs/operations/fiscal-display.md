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

## Gerarchie di stile e ripetizioni dopo #1028

Il [riscontro del 29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52453476519/job/162264947051)
alla revisione `425bc6593014f582998ae0949f5066ee643ebbf6` ha riprodotto
tutte le nove serie con zero correzioni e zero rese visive verificate.

| Unità e dimensione | Esito della prima lettura |
|---|---|
| 137 osservazioni | 111 con stile di riga o colonna, 2 discordanti fra ripetizioni, 18 numeri brevi ordinari e 6 testi brevi |
| 195 occorrenze fisiche | 164 valori numerici brevi e 31 testi brevi |
| Formato di cella sulle stesse 195 occorrenze | 156 `General` e 39 `@` |
| Visibilità sulle stesse 195 occorrenze | 156 con stile di riga o colonna e 39 ordinarie |

Gli ultimi due saldi descrivono dimensioni diverse. L'uguaglianza dei
conteggi non permette di abbinare le celle. Il primo controllo classifica
come `inherited_style` anche una riga che modifica soltanto il carattere.
Il [secondo esame](../../scripts/fiscal_inheritance.py) riguarda le 111
osservazioni con stile e le due discordanti. Le altre 24 sono controlli.
Le 137 restano nel censimento originario, con gli stessi valori.

### Verifiche sulle 113 osservazioni

1. Usare le coordinate già legate alle registrazioni. Controllare ogni
   occorrenza sulla stessa coppia di cartelle aperte con openpyxl e sui
   componenti OOXML già disponibili. Confrontare le dichiarazioni XML
   con i modelli di stile letti da openpyxl tramite lxml, prima della
   rinumerazione dei formati personalizzati. Verificare anche la
   corrispondenza delle strutture caricate nei due libri.
2. Esaminare lo stile di cella, lo stile della riga con `customFormat`,
   ogni intervallo di colonne pertinente e lo stile predefinito.
   Legare `cellXfs` alla base `cellStyleXfs` tramite `xfId`. Distinguere
   i casi in cui `applyNumberFormat` è attivo, disattivato oppure omesso.
   Confrontare tutti i formati dichiarati, compresi quelli alternativi.
   Anche una maschera disattivata o di precedenza incerta impone il riesame.
   Righe nascoste, ambiguità fra intervalli, celle unite, condizioni o
   tabelle che coinvolgono la cella impediscono un riscontro favorevole.
3. Esigere esattamente le cifre ASCII dell'osservazione. Per un numero
   servono il valore intero e la stessa sequenza XML. Per il testo occorre
   un singolo nodo letterale diretto nella cella o nella tabella delle
   stringhe condivise. Conservare gli zeri già presenti. Separare le
   divergenze fra ripetizioni per valore, tipo, contenitore testuale,
   formato o visibilità. Richiedere la stessa sequenza in ogni occorrenza.
   Le due sospensioni precedenti rimangono in vigore, anche se la
   discordanza riguardasse solamente gli stili.
4. Confermare l'assenza di istruzioni di completamento solo quando
   tutte le dichiarazioni ammissibili sono `General`, `0` o `@`.
   Questi riscontri riguardano il contenuto e la formattazione dichiarata.
   Restano da verificare la resa a schermo, la larghezza effettiva, eventuali
   troncamenti e la notazione scelta dall'applicazione. Nessuna esecuzione
   di formule, simulazione di cifre, verifica per tentativi o correzione.

### Integrazione e ripresa

Nel job `protected-pairs` richiedere insieme i marcatori isolati
`[fiscal-display]` e `[fiscal-inheritance]` sul push in `main`. Chiamare
`report, inheritance = fiscal_inheritance.review(store, current, path=path)`
una sola volta. La funzione usa l'aggancio facoltativo del lettore
originario. Ogni originale viene richiesto al deposito una sola volta.
Per il primo rapporto conservare integralmente i controlli di #1028.
Per il secondo richiedere anche `fiscal_inheritance.complete(inheritance)`.
Il vincolo copre l'impronta del primo rapporto in tutte le sue dimensioni.

Richiedere `reviewed=137`, `occurrences=195`, `inspected=113`,
`controls=24` e `status=compared`. La tabella `outcomes` conta una sola
volta ogni osservazione in esame. La partizione `storage` distingue valori
numerici con stile di cella esplicito in tutte le ripetizioni oppure
con almeno uno stile implicito, testo letterale e differenze di tipo.
Le voci di riesame separano contenuto, visibilità, gerarchia di stile,
formato con una costante di undici cifre interamente fra virgolette,
maschera di undici zeri e altri formati. La costante appartiene al formato.
Nessuna parte di un codice di formato costituisce una cifra accertata del
campo fiscale.

Quando occorre proteggere piccoli gruppi, la sola partizione `format`
può riportare `no_padding_instruction` e `presentation_review` al posto
del dettaglio. Oscurare anche complementi, somme e piccole differenze con
i saldi divulgati. Un valore nullo rimane indeterminato. Nessuna seconda
tabella per serie, ripetizione o cella.

Richiedere `display_verified=corrections=recovered_identifiers=writes=0`,
`publication_approved=false` e `census_changed=false`. Se il nuovo controllo
restituisce `held_baseline`, `held_hierarchy` o `held_balance`, verificare
rispettivamente il rapporto precedente, la lettura delle cartelle e i saldi.
Il primo rapporto resta disponibile anche in caso di blocco del secondo.
Per il ripristino omettere il secondo marcatore o ritirare il controllo
aggiuntivo tramite PR verificata. Il pilota locale usa nove cartelle
sintetiche e riproduce i saldi complessivi, senza stimare gli esiti reali.

```sh
PYTHONPATH=src python -m pytest -q tests/test_fiscal_inheritance.py \
  tests/test_fiscal_display.py tests/test_fiscal_spacing.py \
  tests/test_office_positions.py tests/test_locator_replay.py tests/test_edition_positions.py
```

Il [bilancio degli irrisolti](fiscal-residue-map.md) colloca le righe dei
nove fogli nella selezione completa della stessa prova. Usa le due correzioni
già verificate e confronta separatamente i gruppi non ancora sottoposti a
controlli mirati. Un esito tecnico positivo lascia invariato il registro.
