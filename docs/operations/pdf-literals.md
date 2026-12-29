# Verifica dei caratteri fiscali sui PDF conservati

Il [controllo](../../scripts/fiscal_pdf_literals.py) approfondisce le
[sei serie con più anomalie](fiscal-residual.md) nel censimento di
riferimento. L'unità è l'osservazione della serie selezionata. Le
occorrenze settoriali di una stessa osservazione rimangono distinte
nella prova fisica. Il controllo non ricostruisce identificativi, non
modifica il censimento e non autorizza la pubblicazione.

## Perimetro congelato

| Serie | PDF | Pagine | Presenze | Irrisolte | Sole cifre, meno di 11 | Sole cifre, più di 11 | Altri formati | Occorrenze da verificare |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Roma, iscritte | 1 | 168 | 2.169 | 160 | 154 | 0 | 6 | 160 |
| Roma, domande | 1 | 142 | 2.259 | 207 | 193 | 6 | 8 | 207 |
| Caserta, iscritte | 1 | 89 | 950 | 43 | 41 | 2 | 0 | 43 |
| Caserta, domande | 1 | 68 | 1.208 | 124 | 118 | 6 | 0 | 124 |
| Pordenone, iscritte provinciali | 10 | 32 | 399 | 161 | 153 | 4 | 4 | 210 |
| Livorno, 21 dicembre | 1 | 8 | 155 | 126 | 126 | 0 | 0 | 126 |
| **Totale atteso** | **15** | **507** | **7.140** | **821** | **785** | **18** | **18** | **870** |

Questi denominatori sono obiettivi di verifica. Restano separati dagli
esiti sui PDF, da rilevare nel job protetto. L'insieme iniziale è quello
di `fiscal_audit.measure` con campo fiscale valorizzato e nessun
identificativo riconoscibile. Una sequenza di undici cifre non ha per
questo una qualifica fiscale certa. Un controllo formale positivo non
dimostra l'identità di un'impresa.

Le impronte della selezione e delle righe storiche sono quelle di
[`fiscal_residual.FOCUS`](../../scripts/fiscal_residual.py).
Su `75f448c` il registro congelato consente di riprodurre le prime
cinque serie con 6.985 osservazioni, 695 irrisolte e 744 occorrenze
da verificare. Livorno richiede le 155 righe del supplemento documentario.
Per ciascuna serie si controllano la configurazione, l'impronta e la
dimensione dei PDF e il numero delle pagine. La serie di Pordenone
richiede tutti i dieci documenti delle sezioni I–X. Un errore invalida
l'intera serie interessata, senza credito parziale.

## Riscontro fisico

- Roma usa le bande del lettore originale e riconcilia la combinazione
  esatta di denominazione, sedi e date letterali. Le 4.428 combinazioni
  storiche sono univoche entro ciascuna serie. La chiave esclude il campo
  da verificare e l'ordine delle righe.
- Caserta richiede anche il numero stampato nella prima cella e la
  corrispondenza delle intestazioni ripetute. L'unico spostamento già
  documentato nella colonna della sede secondaria resta escluso dalla
  diagnosi.
- Pordenone mantiene i riferimenti fisici delle 593 occorrenze, escluse
  le due intestazioni note. Ogni ripetizione deve riscontrare esattamente
  denominazione e date della presenza. Un disaccordo impedisce di
  confermare il gruppo.
- Livorno riusa le impronte della griglia e dei collegamenti di
  [`documentary_fiscal`](../../scripts/documentary_fiscal.py). Si
  ricontrollano i riferimenti del supplemento e le quattro celle
  originali, compreso il campo fiscale nella prima colonna.

I due motori leggono i caratteri del PDF nello stesso sistema di
coordinate, con verifica delle rotazioni. Si controllano il nome e
una data, oppure la sede quando manca la data a Roma o Caserta. La
banda verticale delle ancore ammette mezzo punto di scarto rispetto
al campo. Nella lettura fiscale si respingono caratteri generati,
invisibili secondo gli attributi di MuPDF o a cavallo dei bordi.
Lo scarto ammesso tra i centri dei glifi corrispondenti è di 1,5 punti
in orizzontale e 3 in verticale. Righe diverse e spazi geometrici
superiori a 2,5 punti richiedono riesame. La verifica riguarda il
livello testuale dei PDF. Non dimostra che ogni segno rasterizzato
sia visibile o che il contenuto amministrativo sia corretto.

## Esecuzione e lettura dei risultati

Chiamare `fiscal_pdf_literals.run(store, path, current, supplement)`
nel job `protected-pairs` del [workflow fiscale](../../.github/workflows/national-fiscal-audit.yml)
dopo la costruzione del supplemento e prima di qualsiasi correzione.
Il comando usa `PYTHONPATH=src:scripts`, Python 3.13, pdfplumber 0.11.9
e PyMuPDF 1.26.6. I soli accessi al deposito passano per
`read_digest_verified`. Il controllo lavora in memoria e non acquisisce
copie dai portali.

Registrare solo il dizionario restituito. Per ogni serie verificata
`same_glyphs + review = unresolved`. Il risultato `same_glyphs` attesta
l'accordo dei lettori con i caratteri già trascritti, anche quando il
campo resta anomalo. `confirmed_characters` conta i caratteri confermati
escludendo gli spazi, una sola volta per osservazione, suddivisi per
profilo. `by_shape` conserva separati i tre gruppi. `physical_outcomes`
conta invece le singole occorrenze. L'impronta `evidence_sha256` riassume
l'intera prova della serie, con le coordinate e i caratteri dei due
lettori. I dati sottostanti e le impronte individuali rimangono esclusi
dai log.

| Esito | Azione |
|---|---|
| `extra_glyph_review` | Riesaminare il testo aggiuntivo concorde nello stesso campo. Nessun completamento automatico. |
| `anchor_review`, `boundary_review`, `geometry_review`, `line_review` | Controllare ancore, bordi, coordinate e separazione delle righe. |
| `reader_disagreement`, `literal_review`, `membership_review` | Riesaminare le letture divergenti, la trascrizione o l'insieme delle sezioni. |
| `unverified` | Ripristinare la prova mancante indicata da `gate`. In fase di lettura, `check_lines` identifica solo le linee del codice da controllare. |

Verificare che `unverified_cases + unresolved = 821` e registrare in
#808 la revisione, il job, il tentativo e le eventuali esclusioni.
Una nuova selezione richiede nuove prove e un riesame delle impronte.
Per il riscontro locale eseguire `python -m pytest -q tests/test_fiscal_pdf_literals.py tests/test_fiscal_residual.py tests/test_fiscal_audit.py tests/test_documentary_fiscal.py`.
I test usano dati sintetici e metadati aggregati. Per il ripristino
basta un revert revisionato del codice, senza interventi sui dati.
