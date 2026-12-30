# Grosseto, verifica di due cartelle di lavoro per ruolo

La [selezione di settembre](../sources/grosseto-operational-check-2026-09-19.md)
usa il 19 settembre 2026 come giorno di osservazione. Il 5 dicembre alle
08:29:49 UTC entrambe le versioni candidate erano state acquisite. Le domande
hanno un campione di parole insufficiente per il confronto standard. Il
[controllo](../../scripts/fiscal_grosseto_grid.py) confronta per intero le
quattro griglie senza abbassare quella soglia. Nessuna delle date di cattura,
dei nomi delle cartelle o delle singole domande sostituisce la data
dell'edizione.

| Ruolo | Byte selezionati | Righe per sezione | Gruppi selezionati | Byte candidati |
|---|---:|---:|---:|---:|
| Iscritte | 61.019 | 762 | 406 | 61.967 |
| Domande | 13.878 | 35 | 12 | 13.678 |

Prima della lettura si controllano la revisione in esecuzione e cinque
ricevute indipendenti di una sola visita completa nell'indice
`506e681e4b7ac85ac57ede4c2845612c982216d1`. I vincoli comprendono i due
URL di settembre, i due di dicembre, la pagina ufficiale, gli indirizzi
risolti, le dimensioni, le impronte e i ruoli. Il confronto delle etichette
della pagina resta distinto dal valore delle celle.

1. Leggere il solo foglio visibile `Foglio1` con openpyxl e riscontrare
   ogni cella con il valore e il tipo XML. Controllare calendario, indirizzi,
   dizionario condiviso, disaccordi ed eventuali righe nascoste.
2. Rendicontare tutte le righe, comprese quelle vuote, i titoli, le
   intestazioni e i marcatori. Le dieci sezioni possono essere vuote. Conservare
   i casi irrisolti. Formule, contenuti inattesi e sezioni fuori sequenza
   impediscono di attestare un confronto completo.
3. Per la griglia selezionata richiedere la riproduzione delle posizioni
   fisiche e di ciascun raggruppamento del lettore approvato. Confrontare
   separatamente le occorrenze tipizzate per sezione e le combinazioni di
   attributi con le rispettive sezioni. Preservare le molteplicità. La
   sola denominazione non stabilisce un collegamento. Una differenza tra
   gruppi non dimostra l'ingresso o l'uscita di un'impresa.

## Diagnosi dello stop di #1046

Nel [job protetto 162283577192](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52459156371/job/162283577192) della
[prima prova](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/1046)
l'indice ha confermato cinque acquisizioni e la pagina ufficiale ha dato
un collegamento univoco per ciascun ruolo, senza data d'edizione esplicita.
Entrambe le serie si sono fermate a `selected_grid`. Quel codice comprendeva
l'apertura dello ZIP, le letture XML e openpyxl e la scansione delle sezioni.
Le versioni candidate non erano ancora state esaminate.

Sulle due strutture sintetiche si riproduce lo stesso blocco aggiungendo
soltanto la configurazione di stampa standard. Si riproduce anche con una
cella stilizzata `t="s"` priva del puntatore al testo condiviso nel margine
di stampa, sia senza `v` sia con `v` vuoto. Il riepilogo del primo job non
permette di attribuire agli originali una di queste cause.

### Controlli sulla cartella di lavoro

- Rimangono i limiti di 64 elementi ZIP e 8.000.000 byte espansi. Si rifiutano
  elementi cifrati, duplicati, sovrapposizioni di nomi e percorsi esterni.
  Oltre alle parti XML e alle loro relazioni è ammessa solo la presenza di
  un'impostazione di stampa nel [percorso numerato già riconosciuto](../../src/white_list_archive/acquisition/worksheet_titles.py).
  Si richiedono un'unica dichiarazione di tipo OOXML per quella parte,
  un'unica relazione interna di stampa dal foglio e il corrispondente
  riferimento esclusivo in `pageSetup`. Un conflitto, una seconda parte
  binaria o un collegamento ambiguo fermano la lettura. Il codice non apre
  né esegue il contenuto binario.
- Una cella stilizzata senza valore può essere vuota solo se XML e openpyxl
  concordano sulla coordinata e sul vuoto, lo stile è esplicito e presente
  nella tabella degli stili e non vi sono formule o contenuti ulteriori.
  Il riferimento numerico zero seleziona il primo testo condiviso. Anche
  nel margine il valore rimane soggetto ai controlli sulle righe e sulle
  colonne ulteriori. Un indice mancante non diventa mai zero.
- Ogni coordinata XML dev'essere incontrata esattamente una volta nel
  posto atteso. Una coordinata non dichiarata può contenere soltanto il
  vuoto del lettore. Restano vincolanti la copertura di tutte le righe,
  le intestazioni, l'ordine delle sezioni e la riproduzione integrale del
  lettore approvato. Le divergenze impediscono il confronto completo.

### Esiti distinti

Ciascuna versione di ciascun ruolo viene letta una sola volta dal deposito.
`series` conserva la prima etichetta di errore per ruolo e le misure
effettivamente disponibili. Un errore non nasconde il risultato dell'altra
versione e non genera intersezioni stimate. In `diagnostics` ogni ruolo
presenta i due campi `selected` e `candidate`.

| Campo | Interpretazione |
|---|---|
| `stage` | `original` per l'identità dei byte. `zip_open`, `zip_limits` e `members` per il contenitore. `workbook_links`, `sheet_xml`, `content_types`, `relationships` e `print_binding` per i riferimenti. `shared_strings`, `styles`, `cell_coordinates` e `column_visibility` per le parti XML. `workbook_open`, `sheet_shape`, `row_reader`, `cell_address`, `cell_value` e `grid_balance` per i due lettori. `section_scan` e `selected_parser` per i controlli documentali. `measured` indica una misura terminata, anche in presenza di riserve. |
| `package` | `xml` oppure `print_settings` dopo i controlli sulla configurazione. |
| `styled_blanks` e `empty_shared` | Presenza o assenza di vuoti stilizzati riscontrati e, separatamente, del caso `t="s"` senza puntatore. |
| `coverage` | `covered` o `held` secondo il saldo delle righe, le dieci sezioni e la molteplicità dei gruppi. |

`unverified` indica una misura mancante. I segnali non contengono valori
di cella, coordinate, messaggi di errore o impronte individuali.

## Verifica e limiti

Le prove sintetiche si eseguono con
`PYTHONPATH=src python -m pytest -q tests/test_fiscal_grosseto_grid.py tests/test_grosseto_parser_semantics.py`.
Per verificare
l'indice locale in un clone con la revisione del robot disponibile usare
`PYTHONPATH=src:scripts python -c "import fiscal_grosseto_grid as f, subprocess as s; print(f.verify_index(s.check_output(['git', 'show', f.REVISION + ':state.json'])))"`.
L'esito richiesto è 5. La prova in archivio richiede un push autorizzato
su main con il marcatore isolato `[grosseto-grid]` una volta nel messaggio
e il job protetto `review-914` già disponibile. Il comando resta
`PYTHONPATH=src:scripts python scripts/fiscal_grosseto_grid.py`.

Conservare il riepilogo aggregato `grosseto_grid`, la revisione, il job e
il tentativo. Il comando restituisce successo soltanto con le cinque
ricevute, i due ruoli confermati dai collegamenti, le quattro misure
complete, la concordanza dei due lettori storici e il saldo delle
intersezioni per entrambi i ruoli. In assenza di `complete_comparison`
per un ruolo le relative differenze restano non disponibili.
Il controllo non registra nuovi legami fra documento e serie, non aggiorna
il selettore, non scrive sul deposito e non attribuisce date o titoli
amministrativi. Il ripristino avviene tramite PR sul solo controllo.

## Confronto delle occorrenze con nota priva di classificazione

Nel [secondo controllo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52475651156/job/162337617864)
del 29 dicembre 2026, tentativo 1, revisione
`8560d1f46927f46ff9e9f8845810ef8c4956f311`, sono state misurate le quattro
griglie. Tutte contengono impostazioni di stampa. Entrambi i lettori
storici coincidono. Le domande hanno 35 e 32 occorrenze settoriali, 28
identiche. Delle 768 righe settoriali delle iscritte candidate, 761 superano
il controllo. Per le altre sette il vocabolario della nota è insufficiente.
Il job ha dato esito negativo. La pagina conferma i due ruoli ma resta
senza data d'edizione esplicita.

Il [controllo successivo](../../scripts/fiscal_grosseto_notes.py) preserva
questo esito. Usare il solo marcatore `[grosseto-notes]` nel job
`review-914` per il confronto di Grosseto. Se è presente anche
`[grosseto-grid]`, i due comandi si fermano prima di aprire il deposito.
Sui cinque oggetti letti una volta ciascuno, il riepilogo JSON completo
di #1055 deve coincidere con l'impronta SHA-256
`d1b3db1c219baec6e55e74c74ac2444332802f5cb0afd34cd7594384730a56be`
della serializzazione UTF-8 a chiavi ordinate, senza spazi superflui.

Su entrambe le versioni delle iscritte si controllano di nuovo contenuto
e tipo delle celle XML rispetto a openpyxl. Una seconda scansione usa
gli indirizzi delle dieci intestazioni e le due righe non vuote che le
precedono per ricostruire gli intervalli dati. Ogni occorrenza ammessa
dal primo lettore deve ricomparire nella stessa sezione, alla riga esatta,
con tutti gli attributi del gruppo. Per ognuna delle sette note si
controllano a parte le sei celle precedenti. Il testo della nota resta
nella settima cella, senza assegnazione di stato. Si confrontano i
multinsiemi per sezione e per sequenza delle sette celle tipizzate, incluse
ripetizioni e spazi. L'intersezione riguarda occorrenze documentali.
Non misura identità, nuovi ingressi o cessazioni.

Il riepilogo `grosseto_notes` esce solo dopo il riscontro di tutte le 762
e 768 occorrenze. L'intera ripartizione è oscurata quando un gruppo o
un complemento, anche rispetto alle 761 già classificate, è inferiore a
dieci. Il successo attesta la copertura fisica. Rimangono fermi il veto
sulla classificazione di stato, la data non determinata e i vincoli di
pubblicazione. Nessuna scrittura o acquisizione esterna.

```sh
python -m pytest -q tests/test_fiscal_grosseto_grid.py tests/test_fiscal_grosseto_notes.py
```
