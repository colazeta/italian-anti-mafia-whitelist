# Localizzazione delle osservazioni storiche oltre la singola pagina

Per [#723](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/723)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764).
Il [primo riscontro in archivio](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52425402240/job/162171544877)
ha lasciato 13.274 osservazioni con la sola pagina su 74.505 dello storico.
La [verifica](../../scripts/fiscal_row_precision.py) rilegge 25 PDF su
23.476.769 byte. Fra le 13.378 osservazioni di quelle serie, 104 domande
di Genova hanno già una riga di griglia e vanno preservate integralmente.

| Famiglia | Serie | Da riesaminare | Evidenza richiesta |
|---|---:|---:|---|
| [Profili di pagina](profile-row-positions.md) | 7 | 2.277 | Riga oppure rettangolo di una data |
| [Griglie e sezioni](grid-row-positions.md) | 8 | 2.101 | Tutte le righe settoriali o le etichette concordanti |
| Napoli | 2 | 4.830 | Progressivo stampato e valori, con indicazione delle eccezioni riesaminate |
| Ancona e Pesaro e Urbino | 2 | 1.061 | Numero della tabella, intestazioni incluse nel riferimento di riga |
| Cagliari e Agrigento | 2 | 906 | Riga di griglia delle domande o delle iscritte |
| Cosenza e Forlì Cesena | 2 | 2.083 | Area misurata sul primo frammento di testo del blocco |
| Genova e Gorizia | 2 | 16 | Due griglie più un termine intermedio o un solo identificativo isolato |
| Totale | 25 | 13.274 | Denominatore della prova |

La [terza famiglia di lettori](../../scripts/fiscal_row_anchors.py) considera
le copie con la stessa impronta del registro originale. Il confronto
usa i valori delle celle e la stessa pagina, conserva le ripetizioni e
vieta il criterio della sola successione dei record. Le occorrenze con
firma non univoca restano a pagina. A Napoli è il numero **stampato**
nell'originale a distinguere anche due proiezioni uguali. Le correzioni
approvate in precedenza rimangono riconoscibili dalla regola applicata.
Per Ancona una riparazione tra celle adiacenti mantiene il solo
riferimento di pagina finché le coordinate non sono provate.
Il riferimento di blocco o di riga non certifica ogni singolo campo.

Le pagine, tabelle e righe sono numerate da uno, incluse intestazioni e
righe bianche. `p3:t2:r5` denota la quinta riga della seconda griglia
della terza pagina. Le coordinate `p3:x1000-2500:y500-2000` sono in
millesimi di punto PDF, da sinistra e dall'alto. Una localizzazione composta
può richiedere più ancore su una o più pagine. Il credito è per osservazione.
Il risultato di base è immutabile. Cambiano solo precisione, regola e
coordinate di una copia in memoria. I campi `parser` e `version` indicano
il lettore della selezione iniziale. La versione della regola aggiuntiva
e lo SHA del codice eseguito identificano la rilettura.

## Conservazione e seconda verifica

Il [riscontro di #1024](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52435164117/job/162204300237)
sul commit `5107257b96fd6b6e6483c93422a16bd67a1837a5` ha verificato
25 serie su 25. Delle 13.274 osservazioni inizialmente a pagina, 8.465
hanno una riga di griglia e 4.575 un riferimento geometrico. Le altre
234 hanno ancora la sola pagina. Le 104 righe pregresse di Genova si
contano separatamente.

Il worker ripete quella lettura e confronta, serie per serie, i due
conteggi e l'impronta di tutta la mappa con `FIRST`. Anche uno scambio di
due coordinate a saldi invariati blocca la serie. Solo dopo tale confronto
esamina le ancore supplementari raccolte nello stesso passaggio pdfplumber.
La mappa di partenza resta immutata. Sulla copia possono passare da pagina
a geometria solo le osservazioni residue che soddisfano i criteri seguenti.

| Serie | Sole pagine di #1024 | Prova aggiuntiva |
|---|---:|---|
| Barletta Andria Trani e Brindisi, iscritte | 108 + 17 | Campo identificativo esplicito e due date in celle distinte, allineate nella stessa riga base di ogni sezione |
| Ascoli Piceno, iscritte e domande | 76 + 4 | Marcatore, denominazione, etichetta fiscale, identificativo univoco e, per le domande, sede nella pagina iniziale. Si confronta l'intero blocco anche se prosegue altrove |
| Asti, iscritte | 15 | Identificativo e data stampata nella stessa riga fisica. Per la domanda in istruttoria si richiede lo stato esplicito |
| Ancona, combinata | 10 | Campo identificativo univoco e date rimasti intatti nella griglia antecedente alla correzione di denominazione o sede |
| Avellino, iscritte | 3 | Firma ripetuta tre volte, resta a pagina |
| Gorizia, domande | 1 | Isolamento e misura della parola non dimostrati, resta a pagina |

Le sei serie sottoposte al nuovo controllo contengono 230 delle 234
osservazioni residue. Questo è il perimetro di esame. Le quantità
recuperate risultano esclusivamente dalla nuova esecuzione protetta.
Per Ancona, tre delle dieci correzioni coinvolgono anche il campo fiscale
e rimangono escluse dalla prova. Per le sezioni, ripetizioni, chiavi
ambigue o mancanza di una sola appartenenza impediscono l'avanzamento.
A Barletta Andria Trani nessuna continuazione può fornire identificativi,
date o uno stato diverso. Eventuali varianti di nome o sede rimangono tali.

PyMuPDF confronta sullo stesso contenuto riverificato il codice e l'origine
di ogni glifo non bianco richiesto, con scarto massimo di 0,1 punti per
asse e corrispondenza uno a uno. Glifi assenti, non visibili o duplicati
fanno conservare la pagina. Le due letture devono concordare per tutte le
occorrenze. Il nuovo rettangolo indica soltanto il campo identificativo
stampato. Per Ascoli individua il valore stesso sulla pagina già provata.
Nessun credito per una riga intera, per altre pagine o per una validazione
fiscale. Nessuna assegnazione dipende dall'ordine delle osservazioni.

Il formato del riscontro resta invariato. Per ciascuna serie la somma
delle regole `*-v2` in `rules` deve coincidere con l'aumento di `geometry`
e la riduzione di `remaining_pages` rispetto a `FIRST`. A parità di conteggi
l'impronta deve essere identica. Una diversa impronta iniziale richiede
l'esame della discordanza prima di accettare nuove coordinate.

## Rifiuto del controllo aggiuntivo ad Ascoli Piceno

Il [primo tentativo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52443589973/job/162232365535)
ha verificato i 25 originali. La condizione di rifiuto del secondo lettore
ha fermato il calcolo per le due serie di Ascoli Piceno. Quel messaggio
non distingue richiesta di password, conteggio pagine e riparazione automatica.
La misura nazionale resta quella della [prima mappa](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52435164117/job/162204300237)
finché non si completa una nuova esecuzione.

Il lettore ora comunica la causa esatta. Un documento bloccato o un
disaccordo sul numero di pagine arresta ancora il calcolo. Se PyMuPDF
ricostruisce una struttura, nessun campo della ricostruzione è utilizzabile.
Per le due serie di Ascoli la prova aggiuntiva può documentare questo
rifiuto con `supplement_veto` solo se tutte le condizioni seguenti sono vere.

1. La prima mappa della serie coincide integralmente con l'impronta di
   #1024. Restano 468 rettangoli e 76 sole pagine per le iscritte, 53 e 4
   per le domande.
2. PDFium e Poppler leggono separatamente gli stessi byte originali senza
   password e confermano le 110 o le 9 pagine attese. Conservare il
   riscontro strutturale di PDFium e la presenza di avvisi di Poppler.
3. Si conservano solo i risultati di #1024 per quella serie. La mappa deve
   restare identica e l'incremento dichiarato deve essere zero anche
   nell'importazione indipendente del cruscotto.

Un rifiuto documentato rimane un limite della precisione raggiungibile.
La prova non riscrive il PDF, non estrae informazioni personali nei log
e non amplia i diritti di accesso. Qualunque altro errore di lettura o
riscontro incompleto lascia la serie sospesa e il job fallito.

## Riproduzione

Richiedere `[row-precision]` sul messaggio del merge autorizzato nel
consueto job `protected-pairs`. Usare soltanto la selezione bloccata
`c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7`
e il deposito già configurato. La rilettura aggiuntiva richiede solo i
permessi in lettura delle copie verificate in `evidence-archive`. Non
genera nuove richieste alle amministrazioni. Il processo di elaborazione
riceve solo una cartella temporanea protetta, il registro e le variabili
indispensabili agli eseguibili. Sono attivi al massimo due lettori e un
limite di dieci minuti. Nessun file privato è caricato come artefatto.

Su una copia privata locale con i PDF già nominati secondo SHA-256,
lo stesso Python 3.13, pdfplumber 0.11.9, PyMuPDF 1.26.6 e Poppler,
eseguire dalla radice

```sh
PYTHONPATH=src:scripts python scripts/fiscal_row_precision.py /private/registry.json /private/originals
python -m pytest -ra tests/test_fiscal_row_*.py tests/test_fiscal_page_profiles.py tests/test_fiscal_grid_anchors.py tests/test_national_readback.py
```

Per ciascuna serie confrontare `mapping_sha256`, impronta dell'intera
mappa locale indicizzata dal localizzatore del record e codificata in
JSON UTF-8 compatto con chiavi ordinate. Conservare solo i saldi pubblicabili,
le impronte e i riferimenti alla prova. In caso di discordanza riesaminare
lo stadio riportato. Ripartire dai medesimi input senza cancellare la
precedente lettura. Una serie interrotta non attribuisce crediti alle altre.

Richiedere 25 riscontri su 25, 104 righe invariate e quadratura delle 13.274
tra `rows`, `geometry` e `remaining_pages`. Una coordinata incompleta mantiene
il record a pagina. Il [cruscotto](../../research/national_readback.py)
accetta la prova facoltativa `kind=refinement` solo insieme alla misura
`semantic` della stessa selezione. Usare lo stesso involucro della prova
`archive` con `result` ricavato da `Row precision` del job verificato.
Nessuna variazione al numero delle presenze, al registro o alla pubblicabilità.
Un revert mediante PR rimuove il controllo senza modificare gli originali.

## Nuova misura delle sole pagine di #1038

Il [riscontro del 29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52446782109/job/162242835016)
ha completato le 25 serie su `a6e949ead71160668614440a198deac5f0089809`.
Le righe rimangono 8.465, i riferimenti geometrici sono saliti da 4.575
a 4.678 e le sole pagine sono scese da 234 a 131 su 13.274. Restano
separate le 104 righe già disponibili. Per Ascoli Piceno entrambe le
mappe di #1024 sono rimaste identiche. PDFium ha segnalato un indice
non valido in entrambi i documenti e Poppler ha confermato il numero
di pagine senza avvisi. Il veto di PyMuPDF resta vincolante.

Il [controllo facoltativo](../../scripts/fiscal_row_residue.py) opera
nella medesima lettura protetta. Esige la riproduzione integrale del
riscontro precedente. L’impronta di `series` è
`3ca305ac055d9b4fc95b58bafca6dfe200023c4ed395c5b0b1f80fe358034dcf`,
calcolata sul JSON UTF-8 compatto a chiavi ordinate. Comprende le 25
impronte di mappa, le regole e i due veti. Ogni mappa residua viene
verificata anche localmente prima di controllare nuove coordinate.

| Serie | Sole pagine di #1038 | Controllo aggiuntivo |
|---|---:|---|
| Barletta-Andria-Trani e Brindisi, iscritte | 27 + 2 | Per ogni sezione un solo identificativo e due date letterali sulla stessa linea, nelle rispettive celle. Rimangono esclusi i gruppi ripetuti o ambigui e le continuazioni che alterano i campi |
| Asti, iscritte | 14 | Verifica della stessa terna di glifi per tutte le appartenenze, nella tabella con sezione e attività corrispondenti e dentro le tre colonne documentate |
| Ancona, combinata | 4 | Identificativo univoco nella sua colonna e data intatta. Per i campi fiscali interessati da una correzione pregressa servono anche una combinazione procedurale univoca nell’intero elenco, le date, le sezioni, lo stato e le celle vuote inalterate nella fascia della riga |
| Gorizia, domande | 1 | Unica occorrenza del codice su due pagine, separabile dalla punteggiatura usando i glifi effettivi |
| Avellino, iscritte | 3 | Verifica della firma identica ripetuta tre volte. Nessuna assegnazione |
| Ascoli Piceno, iscritte e domande | 76 + 4 | Diagnosi dell’indice sul PDF originale. Nessuna nuova coordinata |

Le sei serie fuori Ascoli comprendono 51 osservazioni. La nuova
geometria riguarda solo la prima data verificata o il codice a Gorizia.
Il riscontro dei glifi usa le stesse condizioni di visibilità, univocità
e scarto massimo di 0,1 punti del controllo precedente. PDFium deve
confermare anche l’indice e Poppler deve confermare la struttura senza
avvisi. Restano escluse le proposte già respinte al secondo controllo.
Nessun rettangolo può invadere un altro riferimento geometrico o riusare
una riga già localizzata. L’elenco completo delle pagine resta identico.
Ogni gruppo riceve al massimo un credito, solo dopo tutti i riscontri.

Per le altre 80 osservazioni il controllo aggiuntivo legge direttamente
`startxref` e la tabella classica dichiarata, senza ricostruzione né
estrazione di testo. Confronta le voci letterali, la tabella letta da
pdfminer e le intestazioni agli indirizzi dichiarati. `object_at_xref`
segnala un oggetto da verificare separatamente. `offsets_match` riguarda
solo gli indirizzi controllati. Anche in questo caso il veto rimane
integrale. Per riesaminare Ascoli serve una struttura verificata con
lettori indipendenti sugli originali, mantenendo distinte versioni diverse.

Sul push autorizzato usare insieme i due marcatori isolati
`[row-precision] [row-residue]`, una sola volta, nel job
`protected-pairs` del workflow esistente. Resta invariato il comando

```sh
PYTHONPATH=src:scripts python scripts/fiscal_row_precision.py --archive "$RUNNER_TEMP/selected/registry.json"
```

Il processo senza credenziali usa la stessa cartella temporanea, due
worker e il limite di 600 secondi. Il solo marcatore `[row-precision]`
riproduce il metodo precedente. Il riepilogo aggiuntivo `residue` riporta
l’impronta della prova precedente, gli esiti tecnici raggruppati sulle
sei serie e la diagnosi strutturale per Ascoli. Richiedere
`added + sum(held.values()) = 51`, `unchanged_veto = 80`,
`geometry = 4678 + added` e `remaining_pages = 131 - added`.
La verifica della nuova misura richiede l’esito protetto sul commit
integrato. I test sintetici non attestano un aumento sulle copie reali.
Per il ripristino omettere il secondo marcatore e mantenere le prove di
#1038. Nessuna nuova acquisizione, modifica del registro o pubblicazione.

## Verifica facoltativa delle occorrenze settoriali dopo #1042

Il [job 162302560187 del 29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52464946956/job/162302560187)
sulla revisione `76521373995d90c7dee3ef12688ff96aefb998c5` ha aggiunto
quattro geometrie, tre ad Ancona e una a Gorizia. Su 13.274 osservazioni
inizialmente a pagina si contano 8.465 righe, 4.682 geometrie e 127 riferimenti
alla sola pagina. Rimangono separate le 104 righe pregresse. I due documenti
di Ascoli Piceno hanno entrambi dato `missing_trailer`. Le 80 sospensioni
con veto restano intatte.

Delle altre 47 osservazioni, 27 riguardano Barletta-Andria-Trani, 14 Asti,
due Brindisi, tre Avellino e una Ancona. Gorizia è esaurita. Il
[controllo aggiuntivo](../../scripts/fiscal_row_sections.py) riguarda
solo le 43 osservazioni delle tre serie per sezioni. Le tre firme
ripetute di Avellino e il residuo di Ancona rimangono a pagina.

### Che cosa si può provare

La [verifica delle griglie](grid-row-positions.md) documenta 521 occorrenze
e 515 appartenenze distinte ad Asti, 1.013 e 999 a Barletta-Andria-Trani,
830 e 830 a Brindisi. Un'osservazione storica può riunire più occorrenze della
stessa sezione. La regola `section-complete-set-v4` individua **l'insieme
completo dei rettangoli degli identificativi stampati**. Una conferma vale
al massimo una geometria per osservazione. L'attribuzione di una singola
riga, il numero di appartenenze distinte e i dati amministrativi rimangono
quelli della prova precedente.

1. Riutilizzare le occorrenze già enumerate per #1042. Verificare l'impronta
   della mappa locale, il numero di osservazioni, le appartenenze distinte
   e tutte le occorrenze fisiche. Sono riesaminabili solo `repeated_section`,
   `ambiguous_key` e `incomplete_key`. Un codice condiviso con una posizione
   esclusa blocca l'intero gruppo. Restano esclusi anche i rinvii tra righe,
   i frammenti di continuazione, i campi cambiati e le proposte già respinte.
2. Richiedere un solo identificativo esplicito, denominazione e sede,
   eventuale sede secondaria, date, stato e nota. Ogni occorrenza deve
   corrispondere a una sola osservazione per contenuto. Solo dopo si
   confrontano attività, sezioni, pagine e molteplicità. Nessuna scelta
   per ordine, prossimità, numero di riga o rappresentante del gruppo.
   Quando due osservazioni hanno la stessa chiave ridotta, tutte le
   celle fisiche, incluse quelle vuote, devono concordare separatamente.
3. Per una data non normalizzata esigere il valore grezzo non vuoto
   già conservato nella selezione e la sua presenza letterale nella cella.
   A Barletta-Andria-Trani e Brindisi occorre anche la grafia già esaminata
   dal lettore della fonte. Ad Asti può trattarsi solo della scadenza.
   Almeno una delle due date deve essere valida. Nessuna ricostruzione
   di data, codice o informazione mancante.
4. PDFium conta tutte le occorrenze del codice su ogni pagina, comprese
   quelle fuori dalle tabelle. Controlla le sezioni e rilegge le celle
   complete. Solo le pagine candidate richiedono un'altra estrazione di
   griglia. Esigere tre celle separate e allineate per identificativo e date,
   testo integrale e glifi sulla stessa linea entro 0,1 punti. Ad Asti si
   verificano anche intestazione, attività e colonne della tabella.
   PyMuPDF conferma i glifi visibili alle stesse origini. Restano i controlli
   di struttura di PDFium e Poppler e il veto sulle riparazioni.
5. Confrontare gli insiemi completi, comprese le molteplicità, conservando
   le pagine già provate. Una sola occorrenza mancante o estranea, anche in
   un altro gruppo con lo stesso codice, impedisce tutti i riscontri
   collegati. Vige il divieto di riuso di righe o geometrie. Si controllano
   anche i glifi delle date rispetto alle geometrie precedenti.

### Esecuzione e lettura

Nel push autorizzato sul repository ufficiale e su `main`, usare una volta
ciascuno i tre marcatori isolati `[row-precision] [row-residue] [row-sections]`.
Il job `protected-pairs` e il comando `--archive` restano quelli di #1042.
Il confronto riusa le medesime copie temporanee senza acquisizioni, scritture
private o pubblicazioni. Restano due worker senza credenziali e il limite
di 600 secondi entro i 22 minuti del job. Per sospendere la prova aggiuntiva
omettere il terzo marcatore. I primi due riproducono il comportamento di #1042.

Sia il processo isolato sia il chiamante esigono l'impronta integrale di
`series`, `summary` e `residue` di #1042, pari a
`368377f321c5686d8193cdb6d3bce34d15b994695599659b8151308828b1719c`.
Il chiamante verifica anche il risultato completo di registro e ricevute,
`18d603589d46bf998010e7dbbadbbc9aa4cecda318bd163ef8bcaae7ccb165ba`.
Qualunque discordanza rende la prova indisponibile. Nessun risultato parziale.

Il riepilogo `Row precision` conserva la misura di #1042 e aggiunge solo
`sections`. Richiedere `reviewed = 43`, `carried = 4`, `unchanged_veto = 80`.
`advanced` indica se esistono geometrie aggiuntive e `measurement_sha256`
vincola le mappe complete. Quando visibili, `geometry = 4682 + added`
e `remaining_pages = 127 - added`. Le tre quantità restano nulle se il saldo
positivo o il complemento fra gli effettivi ammissibili è tra uno e nove.
La stessa protezione vale per una piccola differenza rispetto a insiemi
già documentati, soltanto quando è verificata l'inclusione in uno dei due
versi. La sola vicinanza numerica ai 17 casi di sezione ripetuta non prova
alcuna inclusione. Il nuovo riepilogo omette ogni ripartizione per causa,
gruppo e territorio. Nessuna coordinata, valore individuale o indicatore
di appartenenza interno viene riportato nel log.

Le [prove sintetiche](../../tests/test_fiscal_row_sections.py) verificano
anche l'invarianza all'ordine, lo scarto di gruppi incompleti, le collisioni,
i saldi oscurati e l'impronta precedente. Ripetere il comando di test indicato
sopra. Per misurare gli originali serve l'esecuzione protetta sulla revisione
integrata. Il nuovo blocco non cambia i conteggi importati dal cruscotto.
