# Riscontro dei bordi e delle ancore delle denominazioni sospese

Il [job protetto 162200227218](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52433966400/job/162200227218)
su `64ca8ef` ha distinto 20 omissioni su 79.728 schede. Il
[controllo aggiuntivo](../../scripts/fiscal_name_boundaries.py) riguarda
16 omissioni nelle 3.506 schede di cinque serie. Mantiene i vincoli
della [prima lettura](selected-name-evidence.md) e delle
[altre sei autorità](residual-name-review.md).

| Metodo | Serie | Schede senza denominazione | Occorrenze | Riscontro precedente |
|---|---|---:|---:|---|
| Perimetro | Macerata, iscritte del 21 agosto | 8 / 1.274 | 13 | Rettangolo assente, almeno un lato non dimostrato in tutte le occorrenze |
| Perimetro | Bari, domande del 31 agosto | 1 / 605 | 1 | Delimitazione assente |
| Ancore | Avellino, iscritte e domande del 1º settembre | 4 / 627 | 4 | Una discordanza e tre blocchi CSV |
| Ancore | Reggio Emilia, osservazione del 21 dicembre | 3 / 1.000 | 3 | Una discordanza e due campi con altri valori |

Le edizioni sono del 2026. Le altre quattro omissioni restano ai
controlli precedenti. Il prefisso CSV di Cagliari era già stato
riscontrato entro quattro bordi. Catania richiede la verifica del
contenuto di una cella Excel, Rimini una revisione della sintassi.
Per Chieti la divergenza riguarda una tabella DOC, con dimensione e
impronta diverse dalla [coorte Word del 28 dicembre](word-candidate-review.md).
Non trasferire la prova di quell'edizione.

## Criteri di attribuzione

Si vincolano le cinque selezioni e i rispettivi originali per lunghezza
e SHA-256. Per le quattro serie storiche si riproduce l'intera proiezione
con l'estrattore approvato. Le 2.506 righe devono coincidere con il
registro di riferimento. Le schede sospese sono individuate dalla loro
impronta completa, inclusi campi ammessi e data. Per Reggio Emilia si
riusa la prova del supplemento documentario e si verifica l'intero
elenco ordinato delle posizioni e delle date.

A Macerata l'insieme dei campi fiscali, date, sedi e stato delle otto
schede ricorre in **nove** osservazioni storiche. Il confronto aggiunge
la pagina e la sezione letterali già presenti nella provenienza. Con
queste ancore si distinguono tutte le 13 occorrenze fra le 2.150. Ogni
chiave deve presentarsi una sola volta. Il riscontro locale sul registro
non attesta la presenza di un testo in una zona priva di confini.

## Perimetri

Dopo il controllo delle ancore, per ogni zona senza rettangolo si
esaminano solo i quattro lati attesi. Nessuna lettura di testo né
ritaglio dell'interno di una zona aperta o condivisa. PDFMiner e MuPDF
controllano i segmenti vettoriali sull'intero intervallo, con tolleranza
di mezzo punto. MuPDF e PDFium rasterizzano indipendentemente una
striscia larga un punto, a 576 dpi, escluse le annotazioni e due punti
agli angoli. Un tratto è continuo nella singola immagine solo se ogni
sezione trasversale contiene un pixel di grigio sotto 160.

- `gap` richiede assenza di tratto per entrambi i lettori vettoriali e
  assenza di pixel scuri nei due ritagli. `outside_open`, `inside_open`,
  `horizontal_open` e `multiple_open_edges` distinguono la posizione
  o la molteplicità dei lati aperti.
- `interrupted_rule`, `render_review`, `raster_outline` e
  `grid_disagreement` richiedono il controllo visivo della griglia.
  La rasterizzazione non dimostra l'esistenza di una cella esclusiva.
- Le ancore aperte o discordanti, i margini insufficienti e le celle
  estese o sovrapposte restano sospesi senza esaminare le strisce.

Si contano una volta la scheda e separatamente tutte le occorrenze.
`repeat_disagreement` indica che i riscontri della stessa scheda sono
diversi. Anche un perimetro apparente completo lascia invariata la
sospensione. Non si può desumere la denominazione da una riga contigua.

## Ancore

Per Avellino occorre riconciliare in modo univoco l'intero campo
fiscale e la data pertinente nella stessa serie. Resta obbligatoria la
corrispondenza reciproca delle due ancore entro quattro punti. Per
Reggio Emilia si controlla la cella della data nella griglia documentata.
Su ciascuna area idonea PDFium aggiunge una terza lettura letterale,
senza correzioni di punteggiatura, maiuscole, spazi o valori.

`three_exact` indica concordanza sul testo dell'ancora. I casi
`third_matches_first`, `third_matches_second` e gli altri disaccordi
rimangono da esaminare. Il controllo registra separatamente i casi in
cui PDFium dichiara di aver generato spazi senza estensione fisica.
Il testo completo deve essere riproducibile, compresi gli spazi generati.
Nessuna votazione fra lettori. Nessun recupero del nome dai dati di
un'altra edizione.

## Riproduzione

Il marcatore esplicito `[name-boundaries]` su un push di main richiede la
corrispondenza tra SHA del job ed evento. Può accompagnare la
[prova indipendente sulle minimizzate](fiscal-access-sources.md).
Viene eseguita `fiscal_name_boundaries.run(store, path, current, supplement)`
nel job `protected-pairs` del [workflow fiscale](../../.github/workflows/national-fiscal-audit.yml).
Servono il registro di riferimento, la selezione, il supplemento già
verificato e i PDF presenti in archivio. PDFium è fornito da
`pypdfium2`, dipendenza di pdfplumber. Le copie temporanee necessarie ai
parser storici vengono eliminate al termine della lettura. Nessuna
scrittura in archivio o sul sito.

Esigere `reviewed = expected = 16`, `unverified = 0`,
`approvals = publications = 0`. I totali di `boundary_cards`,
`boundary_occurrences`, `anchors` e `disagreements` devono essere
rispettivamente 9, 14, 7 e 2. I lati possono essere meno di 56 se una
verifica preliminare impedisce il ritaglio. Un errore sospende la serie
e oscura il dettaglio del metodo incompleto anche per le altre serie.
Registrare in #808 solo revisione, job, tentativo e saldi aggregati.
Non registrare testi, caratteri, ritagli, coordinate o impronte individuali.

Le prove locali verificano casi sintetici e metadati aggregati.
Eseguire `python -m pytest -q tests/test_fiscal_name_boundaries.py tests/test_fiscal_name_evidence.py tests/test_fiscal_residual_names.py`.
L'esito sui PDF effettivi richiede una prova protetta.
Per il ripristino basta un revert revisionato del codice.

## Estremità della data nelle domande di Avellino

La [prima esecuzione](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52450625365/job/162255577612)
dopo #1033 ha verificato 14 su 16 e ha interrotto la prova fisica del
documento delle domande. I risultati parziali delle ancore restano oscurati.

Il lettore storico delle domande usa come limite destro dell'ultima colonna
850 punti, sufficiente per selezionare le parole. Questo limite convenzionale
può trovarsi oltre il foglio fisico. Con PDF sintetici larghi 841,89, 842 e
849,9 punti la lettura letterale originaria resta invariata, ma la seconda
misura rifiutava il rettangolo prima di leggere la data. Il controllo aggiunto
verifica prima il testo della fascia nominale completa. Solo per la data
terminale delle domande usa il bordo comune dei tre lettori se più stretto.
L'ancora deve essere interamente interna, senza contatto con l'estremità.
La fascia fisica e quella nominale devono ancora avere lo stesso testo. Restano
vincolanti l'identità di documento, gli assi, i limiti di riga e le prove
indipendenti. Nessuna correzione di testo o delle denominazioni che possono
essere interpretate come formule.

Ripetere la verifica sugli stessi cinque PDF, conservando il precedente
rifiuto. Il segnale aggregato `terminal_margin_outside_page` è vero solo se
il confronto completo ha effettivamente richiesto un rettangolo che prima
avrebbe superato il limite fisico, nullo se non è disponibile il gruppo di
ancore. Il solo successo del test sintetico non dimostra l'origine del rifiuto
sul documento istituzionale.

## Riscontro delle letture incomplete

Il [riscontro dei caratteri delle sette ancore](anchor-glyphs.md) usa gli
stessi oggetti e richiede il riepilogo esatto della prova #1044.
Il [controllo di Chieti, Catania e Rimini](name-literals.md) riguarda tre
casi distinti. Entrambi conservano i vincoli di pubblicazione e le letture
precedenti. Se una misura resta incompleta, il job termina con errore.
