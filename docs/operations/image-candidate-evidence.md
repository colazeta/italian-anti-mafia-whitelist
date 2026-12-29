# Riscontro ottico di due allegati in quarantena

La [verifica delle 14 ricevute](automatic-candidate-extraction.md#verifica-delle-14-quarantene-del-28-dicembre-2026)
di [52385071265, tentativo 1](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52385071265)
ha isolato due PDF con immagini e senza griglie. Il
[primo riscontro](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52391733839/job/162057742269)
fornisce le misure di partenza. Nella
[seconda prova](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52411527115/job/162124489362)
entrambi sono rimasti in `image_review_required` con zero coppie conservate.
Il job complessivo ha registrato due errori su 14 tentativi. I nomi di serie
qui sotto identificano le ipotesi all'origine dei tentativi.

| Serie ipotizzata | Byte | Pagine con immagini | Pagine con testo PDF | Pagine senza griglia |
|---|---:|---:|---:|---:|
| `pordenone-provincial-applicants` | 138.387 | 3/3 | 0/3 | 3/3 |
| `parma-operational` | 1.390.050 | 3/3 | 1/3 | 3/3 |

## Esecuzione riservata

[Il modulo](../../scripts/image_candidate_evidence.py) riusa la ricostruzione delle
48 chiavi in ordine e seleziona due soli casi tra i 14 rifiuti. Controlla serie,
registro, ipotesi di popolazione, partizione, errore, dimensione e impronta.
Richiede per entrambi la ricevuta immutabile nella finestra del job originario
e la rilettura autenticata di manifest e byte. Il totale dei due originali è
1.528.437 byte, esclusi i metadati. Nessun contatto con le prefetture, invio
a servizi OCR, accesso SQL, scrittura nel deposito o modifica alle quarantene.

Usare il percorso dedicato del job `replay-916` di
[National fiscal audit](../../.github/workflows/national-fiscal-audit.yml)
su push in `main` con il solo marcatore `[images-52385071265]`.
Servono le credenziali di lettura già presenti nell'ambiente `evidence-archive`,
l'installazione Python del job e i pacchetti Linux `tesseract-ocr`,
`tesseract-ocr-ita` e `tesseract-ocr-eng`. Conservare nel resoconto le versioni
installate, il commit e il collegamento al job. Verificare che il percorso
sia incluso nei filtri del workflow prima di attivarlo.

- Ogni originale deve ancora avere tre pagine con le caratteristiche in tabella.
  Si confrontano le dimensioni di pdfplumber e PDFium entro un punto, con lati
  da 180 a 1.500 punti, massimo 64 immagini e 32 milioni di pixel sorgente per
  pagina. La rasterizzazione in grigio è limitata a 216 dpi, 3.000 pixel per
  lato e sei milioni di pixel complessivi per pagina.
- La prima lettura usa l'italiano in modalità blocco di testo. La controprova usa
  l'inglese con testo sparso. Sono due configurazioni dello stesso motore.
  L'immagine passa a Tesseract tramite ingresso anonimo in memoria. Ogni lettura
  usa un solo thread, al massimo 22 secondi, 6 MB di PNG, 384.000 byte di TSV e
  2.500 parole. Il processo non eredita le credenziali.
- I contatori `observed_*` descrivono indizi della lettura italiana.
  Per `agreed_*` occorrono parole uguali salvo maiuscole, confidenza di almeno
  85 su entrambe le letture e corrispondenza univoca dei rettangoli con rapporto
  intersezione/unione di almeno 0,60. La confidenza del motore non è una
  probabilità calibrata di correttezza. `native_matches` confronta separatamente
  il testo incorporato con la lettura italiana sulla stessa area.
- Una possibile intestazione richiede un'etichetta di denominazione e una fiscale
  con fasce verticali sovrapposte e colonne distinte. Solo in presenza di una
  coppia unica si contano i token formalmente plausibili sotto la colonna
  fiscale. Restano esclusi frammenti, ricostruzioni e collegamenti a nominativi.
  Le parole da comunicazione amministrativa sono rilevate separatamente.
  Un segnale misto richiede verifica della pagina. Un titolo isolato, il nome
  del file e l'assenza di parole leggibili non provano il tipo di allegato.

## Criteri di verifica e ripresa

Controllare l'aggregato `candidate_image_evidence`. Richiedere due ricevute
verificate, due misure, sei pagine, zero promozioni e zero coppie conservate.
Per ciascuna ipotesi verificare l'uguaglianza
`italian_words = low_confidence + high_without_match + shared_words`.
I conteggi riguardano parole e indizi visivi, mai posizioni, aziende o eventi.
Il limite del messaggio complessivo è di 6.000 caratteri. Non esportare testo,
immagini, coordinate, indirizzi o messaggi di errore dei lettori.

Un errore blocca il documento interessato e determina esito negativo del job.
Ripetere solo dopo la correzione della causa. Senza errori tecnici resta
obbligatorio il riscontro visivo privato prima di classificare un allegato,
ricostruire colonne e ruoli o proporre lettori. Mantenere separati i ruoli
ipotizzati a Pordenone e le popolazioni miste di Parma. Un revert revisionato
rimuove solo la diagnostica.

Prove locali con PDF e token sintetici, inclusi casi discordi e ambigui.

```sh
PYTHONPATH=src python -m pytest -q tests/test_image_candidate_evidence.py \
  tests/test_candidate_receipts.py tests/test_recover_candidate_cells.py
```
