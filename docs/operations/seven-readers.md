# Riscontro riservato delle sette coppie del 28 dicembre 2026

Il [censimento delle acquisizioni](changed-pins.md) e la [PR #993](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/993)
individuano 14 allegati. Il [job 162065571803](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393971955/job/162065571803)
su `493953d`, stato robot `2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a`,
ha rilevato un fermo di lettura per entrambi i ruoli delle sette autorità.
I conteggi seguenti sono la base fisica di quel job. Le presenze distinte e
il numero di imprese non sono determinabili da questi conteggi.

| Autorità | Prima acquisizione dei due file | Iscritte, pagine / righe di griglia | Domande, pagine / righe di griglia | Verifica prioritaria |
|---|---|---:|---:|---|
| Messina | 18 dicembre | 9 / 862 | 4 / 213 | Date delle istanze esterne alla tabella |
| Prato | 22 dicembre | XLSX, n.d. | DOC, n.d. | Fogli, formule e separatori del documento legacy |
| Foggia | 22 dicembre | 24 / 488 | 42 / 852 | Nove colonne nelle iscritte, 43 righe vuote nelle domande |
| Cuneo | 23 dicembre | 146 / 443 | 5 / 42 | Intestazioni e date per settore fuori dalle griglie |
| Genova | 24 dicembre | 117 / 708 | 20 / 94 | Ampiezza variabile, possibili celle unite |
| Siracusa | 24 dicembre | 91 / 450 | 23 / 112 | Scadenze, domande e continuazioni di note |
| Catanzaro | 28 dicembre | 86 / 1.713 | 37 / 289 | Ripetizioni per sezione e celle identificative |
| **12 PDF** | | **473 / 4.664** | **131 / 1.602** | **604 pagine e 6.266 righe** |

Solo per Foggia domande è attestato il segnale di data sul margine del PDF.
Per gli altri 13 allegati la data ufficiale resta ignota. Una nuova acquisizione
degli stessi byte conserva la prima osservazione.

## Come leggere la prova

Il job protetto `successors` in [Reviewed edition preparation](../../.github/workflows/reviewed-successors.yml)
riusa lo stato congelato e l'archivio. Seguire la [procedura della coda](operational-queues.md).
Dopo i controlli documentali e la rilettura autenticata, se il lettore della
serie si ferma, [seven_readers.py](../../scripts/seven_readers.py) vincola la
diagnostica a ruolo, registro, parser, URL, data e sua origine, dimensione e SHA-256.
Le misure sono aggregate in `sources[].layout` per ruolo. L'impronta
`diagnostic_sha256` si ricalcola con `configuration_sha256` sull'oggetto senza
questo campo. Il commit del job identifica anche le dipendenze del misuratore.

- Per ogni PDF verificare l'intera sequenza di righe per pagina e l'istogramma
  delle larghezze. La somma di `structure` deve essere `grid_rows`, come la somma
  di `agree_all_cells`, `cell_disagreement` e `rows_without_full_geometry`.
  La seconda lettura Poppler usa i rettangoli di pdfplumber e ignora gli spazi
  nel confronto. Gli spazi vuoti concordi entrano nel totale. Una griglia o una
  pagina senza testo non dimostra l'assenza di posizioni.
- `under_header` conta le righe non vuote sotto un'intestazione con colonne
  individuate una sola volta nella stessa tabella. `header_and_row_agree`
  richiede anche che entrambi i lettori concordino sull'intestazione e sulla
  riga. Restano da verificare titoli, continuazioni, annotazioni e stati.
  `column_signals` elenca per ampiezza e colonna le celle non vuote, quelle
  contenenti almeno un possibile identificativo e quelle con data di calendario
  isolata, anche in assenza di intestazione riconoscibile.
- Per Messina domande confrontare le date esterne alla griglia nella stessa
  fascia verticale. Anche una data concorde nei due lettori può cadere in
  più fasce sovrapposte. Verificare separatamente il numero di date univoche
  per riga e il riscontro sui rettangoli di denominazione e sede tramite
  `applicant_date_profile`. Per Cuneo la prova usa separatamente le intestazioni e le
  date nelle fasce storiche, con riscontro entro tre punti. Una data può
  riferirsi a un solo settore. Il numero di intestazioni e quello delle righe
  in griglia hanno denominatori diversi.
- Per Prato iscritte confrontare le due letture openpyxl, formule e valori
  memorizzati. Verificare celle unite, righe con dati aggiuntivi, intestazioni
  e denominatore di ogni foglio. Per le domande il DOC è analizzato tramite
  antiword. I gruppi di sette campi sono ipotesi logiche. Controllare i
  separatori e i token rimasti senza assegnazione. Nessuna coordinata fisica
  viene dedotta dall'ordine. Nessuno dei due formati ha una seconda lettura
  indipendente con un altro motore.
- `identity_slots` è il denominatore dei controlli formali, inclusi campi
  mancanti, non testuali, multipli e irrisolti. `one_formal_token` indica un
  solo token riconosciuto con controllo formale positivo. Restano indeterminati
  il tipo giuridico, la titolarità e la pubblicabilità.

## Quando passare al lettore di edizione

Riprodurre le prove sintetiche con `python -m pytest -q tests/test_seven_readers.py`.
Dopo l'integrazione controllare il job protetto sul commit, revisione dei robot
e selettore correnti. Una prova mancante o un cambio di originale richiedono
un nuovo riscontro. Ogni misura resta in `repair_source_reader` con
`qualified=false` e `distribution=false`.

Prima di predisporre un lettore della nuova versione occorre bilanciare
intestazioni, settori, righe valide, continuazioni, righe prive di contenuto e
residui. Riesaminare sullo stesso allegato le date, gli stati e le eccezioni,
senza ereditare quelli delle edizioni precedenti. Per entrambi i ruoli servono
record con localizzatori univoci, impronta, nome, provenienza, stato e date
coerenti, verifica del lotto e versione del lettore. Riprodurre il digest della
proposta nazionale sul selettore e sulla revisione esatti. Un lettore riservato
deve segnalare `requires_production_reader_review` prima del confronto nazionale.
Mantenere separati i controlli e le autorizzazioni di ciascun prodotto.
