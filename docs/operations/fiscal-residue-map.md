# Mappa delle osservazioni fiscali irrisolte

Il [controllo](../../scripts/fiscal_residue_map.py) riguarda la selezione del
[job 162264947051](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52453476519/job/162264947051)
del 29 dicembre 2026, tentativo 1, revisione
`425bc6593014f582998ae0949f5066ee643ebbf6` di #1028. Il
[censimento fiscale](../../src/white_list_archive/semantic/fiscal_audit.py)
ha esaminato 85.088 presenze, 188 serie e 106 autorità. Il dettaglio copre
anche le [sei ricevute](fiscal-receipt-details.md). La graduatoria
`fiscal_queue` misura la copertura di quel controllo. Qui si esamina il
contenuto dei campi rimasti irrisolti in 76 autorità.

Il [riscontro di #1050](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52471007896/job/162322410518)
ha confermato 1.019 osservazioni nei gruppi già esaminati e 833 al di
fuori, su 1.852. La CI distinta è stata ripristinata da #1056.
L'osservatore facoltativo consente di ripetere la mappa una sola volta
per tre approfondimenti sui gruppi selezionati in memoria.

| Controllo | Gruppo della mappa | Marcatore con `[residue-map]` |
|---|---:|---|
| [DOC e DOCX](fiscal-word-cells.md) | 98 Word | `[word-cells]` |
| [Due lettori HTML](fiscal-html-cells.md) | Tetto di 55 nella famiglia tabelle, solo quattro serie esaminate | `[html-cells]` |
| [Glifi PDF](fiscal-pdf-fields.md) | 31 delle 538 presenze PDF fuori dalle prove precedenti | `[pdf-fields]` |

Confrontare ogni risultato col proprio denominatore. Il mancato riscontro
in un gruppo lascia disponibili le prove indipendenti e impedisce di
considerare riuscito l'intero job. I tre lettori possono essere eseguiti
insieme. Separare le prove dei glifi dalla ripetizione delle geometrie
per non richiedere due volte le stesse copie. Non trasferire queste
conclusioni a selezioni successive.

## Perimetro e prove pregresse

Un'osservazione è irrisolta se il campo fiscale o i suoi valori strutturati
sono presenti e nessuna sequenza è riconoscibile secondo `measure`.
Si conservano separati i ruoli, le edizioni e le ripetizioni. Il risultato
atteso sullo stesso ingresso è 1.852. La misura include già le conferme dei
212 numeri di [Verona](../../scripts/fiscal_final.py) preceduti da IT,
delle 93 celle di [Pesaro e Urbino](fiscal-spacing.md) e delle 19 celle del
[recupero mirato](fiscal-residual.md). Il prefisso IT resta nella fonte
e non qualifica il numero come CF o IVA.

| Prova mirata in #1028 | Irrisolte attese | Criterio di appartenenza |
|---|---:|---|
| `pdf_literals` | 821 | Tutti gli irrisolti delle [sei serie PDF](pdf-literals.md). Le letture coincidevano per 807 osservazioni, 14 richiedevano riesame |
| `xlsx_short` | 137 | Una a dieci cifre ASCII nell'estratto esatto dei [nove fogli](fiscal-display.md) |
| `pdf_short_alpha` | 48 | Solo le domande di Bergamo sottoposte al confronto della banda di 15 caratteri |
| `pdf_cell_review` | 13 | Campi individuati dal criterio originale delle celle mirate e rimasti irrisolti dopo il controllo |
| **Già comprese nelle prove mirate** | **1.019** | I riscontri riguardano il testo. Anche la concordanza letterale può lasciare il campo irrisolto |
| **Fuori da queste prove** | **833** | Classificazione ulteriore sullo stesso dettaglio, inclusi gli altri casi delle medesime edizioni |

La mappa ricalcola l'appartenenza riga per riga. Non attribuisce a una
presenza un esito desunto dai totali di una serie. Tra le 833 possono
esserci ulteriori riscontri documentali, segnalati da
`recheck_projection`. Un'osservazione già corretta esce dal residuo.

Le altre popolazioni restano distinte. Per 464 posizioni almeno un valore
riconoscibile fallisce il controllo formale. Il rapporto distingue
`failed_only` e `failed_with_valid` perché la stessa presenza può avere
anche un valore valido. Le 209 posizioni senza campo comprendono 95
domande di Vicenza prive della [colonna fiscale](../../scripts/fiscal_workbooks.py)
e 114 altre assenze nella proiezione da riesaminare. Per queste ultime
controllare il campo originale, il tipo di dato e l'eventuale esclusione
strutturale. Le 21 sospensioni per formule, conflitti o prova documentale
restano un gruppo unico. Nessun valore è preso dalle iscritte per
completare una domanda.

## Scelta dei prossimi controlli

I volumi sono vincoli ricavati dai saldi aggregati del job di riferimento.
Il nuovo job deve ancora confermarli e misurare le cause. Per evitare
differenze identificanti si raggruppano intere autorità. Le serie con
ruoli in formati differenti rimangono nel gruppo misto. I formati si
riferiscono esclusivamente al selettore vincolato e ai relativi lettori.

| Famiglia | Fuori dalle prove mirate | Prima verifica utile |
|---|---:|---|
| PDF | 538 | Confrontare cella, ancore e glifi su due motori. Iniziare dalle sequenze integre separate da un possibile a capo. Fra le coppie da esaminare ci sono Perugia e Modena |
| Fogli XLSX, XLS e ODS | 123 | Brescia ha 80 irrisolti sulle due serie del 15 dicembre. Verificare tutte le occorrenze con il [lettore di dicembre](../../src/white_list_archive/parsers/brescia_openxml.py), un secondo lettore, tipi, stili e testo visualizzato |
| Word DOC e DOCX | 98 | Confrontare le letture DOC di Chieti e Pescara e le celle OOXML di Bolzano. Controllare anche paragrafi e celle unite |
| Tabelle HTML, JSON e CSV | 55 | Biella ha 43 irrisolti. Verificare sulla stessa versione la quarta cella, i nodi di testo e i ritorni a capo del [lettore HTML](../../src/white_list_archive/parsers/biella_html.py) con un secondo parser |
| Autorità con formati diversi | 19 | Rispettare il lettore e la colonna di ogni ruolo. Conservare il solo aggregato quando il dettaglio è raro |

Le verifiche indicate sono proposte. La mappa opera soltanto sulle
proiezioni già disponibili. `priority` ordina le sole cause visibili,
a parità di causa dai gruppi più piccoli. Nessuna graduatoria usa
conteggi oscurati.

1. `literal_probe` richiede un solo campo ASCII, senza altre componenti
   o conflitti osservati. Una sequenza di undici cifre o sedici caratteri
   può superare il controllo formale usando esclusivamente i caratteri
   presenti, con un prefisso esplicito o una separazione interna.
   L'ipotesi richiede due lettori della stessa cella e tutte le sue
   ripetizioni. Non si aggiungono cifre, non si assegna una natura
   fiscale e non si conserva il valore provato.
2. `short_digits`, `long_digits` e `short_alpha` richiedono il confronto
   della trascrizione con la fonte. Per i fogli verificare anche la resa
   effettiva. Mai completare zeri o calcolare caratteri mancanti.
3. `mixed_cells`, `split_review`, `no_digits` e `other_format` richiedono
   il controllo dei confini e del testo, mantenendo distinti note,
   componenti ed eventuali etichette. Le cause descrivono l'estratto
   disponibile. Non attribuiscono l'anomalia al produttore o al parser.
4. `recheck_projection` rinvia ai confronti già svolti nei supplementi
   di Brindisi, Savona, Teramo, Taranto, Potenza e delle
   [griglie documentali](../../scripts/documentary_fiscal.py) fuori dal
   primo gruppo. Riutilizzare le prove e approfondire soltanto i punti
   rimasti incerti.

Il rapporto espone una sola partizione per gruppo. Una voce positiva deve
raggiungere dieci anche escludendo le serie già profilate. Si proteggono
le differenze, i complementi e le ultime voci ricavabili per sottrazione.
`pooled` raccoglie i casi oscurati con eventuali altre categorie.
Le chiavi assenti possono essere nulle o oscurate. `literal_probes` è
`null` se un gruppo aggregato potrebbe contenerne. Nessuna ricostruzione
del dettaglio o conclusione sulla pubblicabilità è ammessa.

## Riproduzione e arresto

Nel [job protetto](../../.github/workflows/national-fiscal-audit.yml)
`protected-pairs` usare `[residue-map]` sul push di integrazione in main.
Dopo `_fiscal_reviews` e solo con le prove precedenti complete, chiamare
`report = fiscal_residue_map.review(path, current, supplement, checks)`.
Il registro locale deve corrispondere al manifesto autorizzato. La
[selezione storica](../../scripts/reconcile_successors.py) applica le
esclusioni strutturali di Pordenone e isola l'intestazione staccata di
Ferrara. Livorno è l'unica delle sei serie PDF fornita dal supplemento.
Si verificano di nuovo le occorrenze, le celle del nome e del campo
fiscale e il profilo dei valori sulle righe in memoria.
Le due funzioni di correzione ricevono copie private dei soli gruppi
selezionati. L'audit ordinario conserva i propri input immutati.

Per ricostruire i vincoli usare `companies.digest(companies.encode(obj))`.
`SELECTION` riguarda l'elenco ordinato delle serie. `FAMILIES` associa
ogni chiave di fonte al gruppo. `NATIONAL` copre le due tabelle
`authorities` e `selected` della prova di riferimento. `DIAGNOSTICS`
copre in ordine tre dizionari per serie con i seguenti valori.

- PDF diagnostici con numero di osservazioni, irrisolti e cause del rapporto `Fiscal residual`.
- Nove XLSX con numero di osservazioni, irrisolti e campi brevi del rapporto `Fiscal display`.
- Cinque PDF mirati con osservazioni, irrisolti finali, conferme, candidati e controlli di troncamento.

Esigere `fiscal_residue_map.complete(report)` e il successo del job.
In caso di errore il modulo restituisce soltanto la fase sospesa e i
vincoli fissi. Bloccare la prova per selezione, evidenza, saldo nazionale,
partizione o protezione incompleti. Registrare in #808 solo revisione,
job, tentativo e rapporto aggregato. Nessuna lettura aggiuntiva dal
deposito, scrittura privata, interrogazione SQL o diffusione. Per ritirare
il controllo rimuovere l'innesto con una PR verificata.

Prova locale su selezione pubblica e casi sintetici con
`python -m pytest -q tests/test_fiscal_residue_map.py tests/test_fiscal_audit.py tests/test_fiscal_spacing.py tests/test_fiscal_residual.py tests/test_fiscal_display.py tests/test_fiscal_pdf_literals.py tests/test_verona_fiscal.py tests/test_documentary_fiscal.py`.

Il [riscontro sulle celle di Brescia](brescia-cells.md) approfondisce
una parte della famiglia dei fogli esclusa dalle nove prove precedenti.
Usare solo gli originali già verificati nella medesima esecuzione. Non
sottrarre casi dal saldo nazionale sulla base di questa diagnostica.
