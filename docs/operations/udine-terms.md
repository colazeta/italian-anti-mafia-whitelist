# Udine, verifica delle denominazioni nelle celle intere · #765

Il [riscontro di #1039](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52449446110/job/162251667501)
su `b3c62f86ab5ccf3021fc8e4d44e86f96dfe91230` ha lasciato in sospeso
le [363 discordanze di Udine](udine-grid.md). Il solo gruppo esplicito
`other_name_text/ambiguous` conta 252 occorrenze. I restanti 111 casi
rimangono raggruppati ed esclusi dal nuovo esame. Le 2.520 coppie già
riscontrate e le 17 sospensioni iniziali restano immutate.

Il [lettore in sola lettura](../../scripts/fiscal_udine_terms.py) riproduce
la selezione delle 47 chiavi e dei 13 rifiuti di `52421045221-1`. Riusa
i byte delle sole due letture verificate per le posizioni 2.4 e 2.5
(66 e 64 pagine) e controlla le [due prove conservate](current-hold-recovery.md).
Prima del nuovo confronto esige che coincidano l'impronta di tutte le misure
di #1039 e quella dell'intero riepilogo, compresi gruppi e veti. Un errore
su una delle due versioni blocca il risultato complessivo.

## Ipotesi verificabile

La [verifica di settembre](../sources/udine-operational-check-2026-09-10.md)
documenta un elenco senza bordi. Serve come riferimento per il metodo.
Date, popolazioni ed eccezioni di quella verifica valgono per i suoi documenti.
Nel [lettore della fonte](../../src/white_list_archive/parsers/udine_positioned.py)
la fascia di una riga comincia 3,5 punti prima della quota dell'identificativo.
La riga precedente può proseguire fino a 0,6 punti prima della medesima quota.
L'intervallo comune può quindi misurare 2,9 punti. Una diversa metrica
del carattere può far leggere a Poppler l'inizio della denominazione seguente
anche nella riga precedente. Un PDF sintetico riproduce questo caso. La sua
frequenza nei due originali richiede la prova protetta.

1. Ricavare separatamente gli ancoraggi da pdfplumber, da Poppler con
   `-bbox` e da Poppler con `-raw -bbox`. Quest'ultimo verifica la segmentazione
   usando lo stesso motore. Confrontare le posizioni fisiche nei due versi,
   con un solo risultato entro tre punti. Accorciare la fascia al più fino
   all'inizio della successiva. Conservare senza variazioni testo e rettangoli
   originari di denominazione, sede, codice e due date.
2. Esigere firme, parole e rettangoli univoci, un solo codice letterale valido
   e date di calendario valide in ordine. Richiedere i cinque campi identici
   e disgiunti, con sovrapposizione fra lettori e scarto massimo di tre punti
   per ogni bordo. Separare le celle intere solo negli spazi fra rettangoli,
   senza omettere il testo intermedio.
3. Rileggere le celle intere con PDFium e PyMuPDF e i rettangoli interni
   anche con PDFium. Esigere il testo esatto con il trattamento degli spazi
   già in uso. Per ogni carattere diverso dallo spazio richiedere un solo
   glifo di uguale valore nei due motori con origine entro 0,1 punti per asse.
   Glifi invisibili, duplicati, generati, legature e problemi di codifica
   impediscono il riscontro. Nessuna correzione, ricostruzione o unione.
4. Verificare che ogni parola in eccedenza sia letta una sola volta nella
   denominazione seguente, alla stessa posizione negli altri flussi. Ripetere
   il controllo delle cinque celle intere anche sulla riga adiacente.
   Solo `next_row_overlap/exact` dà un riscontro aggiuntivo. Le divergenze
   residue, comprese `native_only_poppler` e `native_only_raw`, restano sospese.

Restano i limiti ordinari di 2.500.000 byte e 150 pagine e quelli diagnostici
di 8.000.000 byte e 400 pagine sui due documenti vincolati. Sono richiesti
indice PDFium valido, assenza di riparazioni PyMuPDF e pagine senza rotazione
con dimensioni concordi entro 0,25 punti. Restano i massimi di 20.000 parole
e 250.000 caratteri per pagina e di 50.000.000 byte per l'XML di Poppler.

## Esecuzione e lettura

Il comando `PYTHONPATH=src:scripts python scripts/fiscal_udine_terms.py`
richiede il job protetto `review-914`, il marcatore isolato `[udine-terms]`
una sola volta nel push su `main` del repository ufficiale e la coincidenza
di evento, `GITHUB_SHA`, `HEAD` e `origin/main`. Servono cronologia completa,
dipendenze del job, `pdftotext` e PyMuPDF 1.26.6. `run(store)` legge dal
deposito riservato. Nessun contatto con le fonti o accesso SQL.

Il solo riepilogo `udine_terms_52421045221` riporta revisione, prova precedente
e impronta complessiva. Verificare `disputed = 363`, `carried_pooled = 111`,
`inspected = 252`, `previous_verified = 2520` e `original_holds = 17`.
Vale `exact + pending = 252`. Se uno dei saldi è tra uno e nove, entrambi
restano nulli e `combined` mostra soltanto le cause riunite. Il raggruppamento
oscura anche i piccoli residui ricavabili per differenza. Nessun dettaglio
per pagina o soggetto. `writes = promotions = bindings = approvals = 0`.
Un riscontro resta in memoria e riguarda un'occorrenza fisica. Rimangono
aperti identità, tipo fiscale, edizione e appartenenza alla serie.

In caso di `unavailable` e uscita 1 verificare le prove originarie e ripetere
sullo stesso perimetro. Per il ripristino omettere il marcatore o rimuovere
il controllo tramite PR verificata. In #765 e #808 registrare soltanto
revisioni, job e saldi aggregati. Prove locali con PDF sintetici.

```sh
PYTHONPATH=src:scripts python -m pytest -q tests/test_fiscal_udine_terms.py \
  tests/test_fiscal_udine_grid.py tests/test_recover_current_holds.py \
  tests/test_current_holds.py tests/test_recover_candidate_cells.py \
  tests/test_udine_parser_semantics.py
```
