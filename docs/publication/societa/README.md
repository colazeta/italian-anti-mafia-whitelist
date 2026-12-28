# Indice delle società

Lo scopo è rendere verificabili le presenze delle società negli elenchi delle Prefetture per ricerca e monitoraggio civico. Ogni riga rappresenta un’osservazione della fonte. Una domanda non equivale a un’iscrizione. Un’assenza non consente deduzioni sullo stato di un’impresa.

## Supplemento di Savona · edizione del 23 dicembre 2026

La [decisione sulle 51 denominazioni](supplements/savona-2026-12-23.md)
è limitata alle 134 schede della stessa edizione, dopo controllo delle
esclusioni nazionali. La pubblicazione effettiva richiede la
[verifica della consegna](../../operations/savona-supplement.md).

## Regole attive per le denominazioni · 27 dicembre 2026

Il curatore ha richiesto la pubblicazione delle ragioni sociali integrali
per la ricerca, comprese quelle delle società di persone. Queste regole
prevalgono sui criteri lessicali storici riportati più avanti. La decisione
riguarda le edizioni verificate di seguito, con consultazione, ricerca locale
e scaricamento in JSON e CSV.

1. Leggere il campo della denominazione della fonte. Nomi e cognomi, iniziali,
   particelle come «di» e parole fuori dizionario non sono motivi autonomi
   di oscuramento. Conservare «unipersonale» e «a socio unico». Accettare
   anche SNC, SAS, società semplice per esteso e SAPA quando la forma è
   esplicita e univoca. Non ricavare identità o ruoli delle persone dal nome.
2. Il campo `source_name` conserva la grafia originale. `name` è il nome
   completo senza la nota o la forma breve separata. `annotation` riguarda
   soltanto indicazioni societarie esplicite come «in liquidazione».
   `abbreviation` conserva la forma breve dichiarata, senza inventare sigle.
   `single_member` indica la presenza della dicitura, senza accertare
   l'assetto societario. Nessuna annotazione modifica lo stato White List.
3. Verificare identificativo societario, forma, stato, campi misti e
   corrispondenza con l'edizione. Un codice non risolto o un riferimento
   separato a rappresentanti, contatti o indirizzi richiede riesame.
   Non pubblicare ulteriori colonne personali. Non propagare un nome da
   un'edizione all'altra, né accorpare presenze in base al nome.
4. La finalità è collegare l'osservazione alla fonte e ricostruire le
   variazioni storiche. L'omissione di cognomi in una ragione sociale
   riduce la verificabilità e può confondere imprese diverse. L'indice
   rende i nomi più facilmente reperibili e riutilizzabili. La presenza
   documentale riguarda l'impresa, senza valutare i soci. Per segnalazioni,
   riesame e correzione si applicano i [criteri di riuso](../criteri-riuso.md)
   e il [canale di rettifica](https://colazeta.github.io/italian-anti-mafia-whitelist/#privacy).
   Questa istruzione editoriale non certifica la conformità giuridica.

Le integrazioni non sostituiscono le osservazioni prive di una corrispondenza
verificata. I file storici restano riproducibili con i criteri originari.

### Presenze di fonte senza collegamento automatico · 27 dicembre 2026

Il curatore ha esteso il perimetro alle denominazioni delle imprese
individuali, anche quando il campo contiene soltanto un nominativo.
La consultazione serve a verificare la singola presenza alla data indicata.
Un nome coincidente non autorizza un collegamento tra imprese o persone.

- Si conserva la denominazione leggibile della riga, anche per forme
  ignote, lasciando vuota la forma giuridica se non determinabile.
- L'identificativo interno combina serie, data e ordinale nella proiezione
  verificata. Non identifica un soggetto e non segue l'impresa nel tempo.
- Si mantengono separati i valori numerici di 11 cifre riconosciuti nel
  campo della fonte, con etichetta solo se esplicita, zeri iniziali e
  indicazione di controllo formale. Non si scelgono codici tra più candidati.
  I codici fiscali personali alfanumerici restano fuori da questa nuova
  proiezione pubblica. Il riesame della diffusione integrale rimane aperto.
- Le varianti conservano osservazioni separate. Una riga già rappresentata
  viene sottratta una sola volta. Le corrispondenze ambigue sono rinviate.
- Stato dell'edizione e dicitura di fonte sono distinti. Si conserva
  la dicitura riconosciuta quando isolabile, altrimenti il valore del
  campo source_status, anche se non classificabile. Nessuna deduzione
  sugli esiti attuali o sulle cause. Il testo libero resta nella fonte.
- Il CSV aggiunge id_presenza, codici_fonte e stato_fonte. In JSON
  position riguarda le osservazioni aggiuntive, source_codes contiene
  valore, etichetta e verifica formale. Le righe precedenti restano valide.

[Verifica per edizione](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52104897615/job/161114381012).
18.338 osservazioni dalla base, 2.168 dalle sostituzioni. 318 da riesaminare.
Le 7.808 presenze documentali restano distinte. La prova della base è
`7d40de1e7f372ccc214ef841bafa09bbb9a831db12134992eb643b886dfaff81`.
Il derivato integrato contiene 7.484 record, 2.311.061 byte, impronta
`ea6330d60faefd3664e0610a57372be153cd6c0c294b68264e047bc782692261`. La ricostruzione iniziale
confronta il precedente indice verificato prima di pubblicare il nuovo.
Il precedente indice è necessario per una riproduzione storica.

### Annotazioni e confronto con le presenze minime

La parola «via» prima della forma giuridica è ammessa nella denominazione,
salvo segnali di un civico o indirizzo. La dicitura «già» con una precedente
denominazione societaria riconoscibile alimenta `previous_name`. La data di
liquidazione conserva la precisione dichiarata in `annotation_date` (anno
o data ISO). La dicitura «legale rappresentante» seguita dal nominativo
nel medesimo campo è un'annotazione, senza aggiungere una persona al
registro né importare recapiti o codici. `annotation_type` distingue le
annotazioni e `source_name` conserva la lezione della fonte. Il CSV aggiunge
denominazione_precedente, tipo_annotazione e data_annotazione in coda.

[Verifica del 27 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52100285379/job/161099485442).
Sull'indice precedente 28.991 presenze minime comprendono 7.692 sole
osservazioni documentali e 21.299 righe residue. La corrispondenza usa
serie, edizione, codice, stato, date, sezioni e molteplicità. I conteggi
indicano una sola causa per riga. I marcatori lessicali sono indizi.
480 proposte dalla base, impronta `da7118551cbc14039916062e6c545a39aedb48ac72a9ec77eac134e88d093281`.
Il derivato integrato contiene 5.316 osservazioni, 1.580.222 byte,
impronta `c6b5f54d05bb272eced57300b34995b52efab7f59bf16d797232de741369ae23`.
Delle 483 proposte complessive, 475 riguardano il residuo in esame prima
della riconciliazione. Le altre possono completare schede già presenti.

### Varianti della stessa impresa

Nelle serie invariate del registro pubblico già verificato, una grafia
diversa in un'altra edizione non cancella la denominazione di una riga
già pubblicata. Per completare la scheda si richiede una sola osservazione
in quella serie, data e codice, con piena concordanza di forma, stato, date
e sezioni e con i consueti controlli sui campi misti. Il testo proviene
esclusivamente dalla riga corrispondente. Non si aggiungono presenze e
non si attribuisce alla variante il valore di denominazione corrente.

Per le righe ripetute del registro di base si ammette anche un gruppo
con identica denominazione letterale e piena corrispondenza dei campi
sopra elencati, comprese le molteplicità. Si conservano tutte le righe.
La prova ha recuperato 16 nomi. Nelle quindici serie sostitutive si
ammette la sola corrispondenza singola. La nuova verifica sostituisce
il derivato da 4.942 osservazioni e aggiunge 35 denominazioni.

### Prove della decisione

- [Registro di base](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52091587932/job/161071437694).
  Derivato ordinato per osservazione con impronta
  `d9effc875d7f5b0774c095d7b725a12368cd92ccef6dc7d1d562adb9a9da5cde`.
- [Quindici serie sostitutive](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52094395915/job/161081440287).
  Le 4.977 osservazioni del derivato di 1.485.017 byte sono vincolate
  alle otto prove già selezionate e all'impronta
  `0ea4c7537e57263b81cde0f8c2ce1fde2ba7fe4f7cb40bad9480383318a11c30`.
  La verifica su main precede la pubblicazione. Le righe già rappresentate
  vengono aggiornate nella stessa edizione. Il totale delle osservazioni
  aggiuntive si misura nel registro ricomposto, dopo i controlli incrociati.

- [Integrazione delle sei serie parziali](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52096252798/job/161087032158).
  Il derivato corrente include le 4.977 osservazioni precedenti e 336
  completamenti di schede esistenti di Oristano, Savona e Venezia.
  Sono 162 corrispondenze singole e 174 ripetute con testo identico e
  piena concordanza degli attributi e delle molteplicità. Per queste sei
  serie sono vietate aggiunte di righe tramite questo passaggio.
  Totale 5.313 osservazioni, 1.579.207 byte, impronta
  `0571b20882f1d1a58934e3eef89243005958d5cf9fb7c1f479191014b1be25b8`.

## Controlli storici delle proiezioni di partenza

1. Partire soltanto da versioni del registro approvate e verificate o da un riesame privato integrale con versioni, fonti, impronte, conteggi e controlli nazionali vincolati. Conservare entrambe le popolazioni anche se una produce zero righe ammissibili.
2. Richiedere forma societaria esplicita e univoca in coda alla denominazione, fra SRL, SRLS, SPA, SCARL e cooperative riconosciute. Escludere forme personali, titolarità esplicite, contesti contrastanti e campi misti. Accettare un solo identificativo numerico di undici cifre coerente con la colonna originale, salvo etichette note, con cifra di controllo valida e senza conflitti di identità nel perimetro esaminato. Questo controllo non certifica l’esistenza dell’impresa o la titolarità fiscale.
3. Separare denominazione e altri campi societari. Un singolo marchio, anche simile a un nome, può essere parte integrante della denominazione. Collegamenti a persone, iniziali associate a parole non riconosciute e combinazioni ambigue comportano l’omissione dell’intero campo, senza inventare abbreviazioni. L’euristica può eccedere o mancare singoli casi. Gli identificativi di società rimangono informazioni collegabili. Riesaminare segnalazioni e sospendere i casi dubbi.
4. Limitare i campi agli stati documentali ammessi, alle date normalizzabili, alle sezioni numerate esplicite e ai riferimenti di edizione e fonte. Nessuna sede puntuale, nota, recapito, identificativo personale, riferimento interno, testo grezzo o fingerprint individuale. Nessuna deduplicazione per nome. La selezione è parziale e va confrontata con il totale della fonte.

## Prova protetta

Ogni nuova prova calcola in memoria la proiezione delle sole serie esaminate. Il riepilogo è limitato a numerosità, dimensione e impronta SHA-256 del documento complessivo. Una proiezione non disponibile lascia aperta la revisione societaria senza interrompere gli altri esiti della prova. Per ricalcolare una prova preesistente, aggiungere una richiesta in `checks/` con il nome del trial, la sua impronta canonica e l’impronta del programma. Il controllo non pubblica righe e non modifica il selettore del registro. Qualsiasi distribuzione successiva richiede una decisione distinta per il derivato.

[Privacy e rettifiche](https://colazeta.github.io/italian-anti-mafia-whitelist/#privacy) · [Criteri di riuso](../criteri-riuso.md) · [Procedura di verifica](../../operations/archive-delivery.md)

## Pubblicazione nazionale

L’[indice](https://colazeta.github.io/italian-anti-mafia-whitelist/#societa) è una vista separata. Il [JSON nazionale](https://colazeta.github.io/italian-anti-mafia-whitelist/data/companies.json) contiene tutte le serie ammesse. Il CSV comprende i risultati filtrati anche oltre la pagina visibile. Leggere gli identificativi come testo. Per Lodi, Milano e Potenza la data delle serie (campo `data_fonte` nel CSV) indica il giorno in cui l’archivio ha osservato la fonte dinamica. Per queste serie la data di edizione ufficiale non è accertata. I codici distinti non costituiscono un censimento delle imprese. Il [registro nazionale](https://colazeta.github.io/italian-anti-mafia-whitelist/#registry) e i suoi cinque file conservano le proprie date e condizioni. Le versioni storiche possono contenere dati personali.

Il portale ricalcola tutte le serie del registro ad ogni pubblicazione. Verifica prima il file di partenza contro il selettore approvato. Può sostituire insieme più serie con una versione societaria verificata, anche quando il registro completo è ancora in esame. Una combinazione di serie più vecchie e più nuove nello stesso gruppo richiede riconciliazione. Quando il registro raggiunge o supera tutte le date della coppia, prevale il registro. Se uno stesso codice appare con denominazione omessa in una serie si omette il campo nelle altre occorrenze. In caso di forme o identità incompatibili si escludono le osservazioni interessate.

### Edizioni successive

1. Usare il percorso di [verifica protetta](../../operations/archive-delivery.md). Leggere la ricevuta del job riuscito sulla revisione esatta di main. Verificare anche la provenienza delle serie, le condizioni proprie della fonte, la copertura di tutte le popolazioni e le eventuali eccezioni. Il solo esito tecnico non autorizza distribuzioni.
2. Per i casi coperti dalle indicazioni del titolare, documentare i risultati in `editions/<prova>.md` con URL della verifica, SHA-256 del derivato, fonti, limiti, motivazione e riesame. Vincolare in `editions/<prova>.json` la scheda, il filtro e la prova, riportando esattamente il riepilogo prodotto dal job. Esempio [Taranto, 11 dicembre](history/taranto-2026-12-11.md). Tenere una sola decisione attiva per ciascuna serie e conservare la storia in Git. Cambiamenti ai criteri richiedono un nuovo confronto. Non copiare autorizzazioni per altre categorie di dati.
3. Il solo workflow Pages esistente verifica prima le copie pubbliche di distribuzione. Solo in loro assenza e solo su main, ripete la lettura protetta. Separare le credenziali dell’archivio dalla pubblicazione su GitHub. Anche il file intermedio è pubblico, limitato ai byte societari esatti autorizzati. Nelle richieste di modifica la simulazione può usare le precedenti date pubbliche quando manca il nuovo file. Nessuna deroga in produzione.
4. Contare un aggiornamento dell’indice solo se il controllo HTTP sul sito conferma i byte previsti, le dimensioni, le coperture e l’interfaccia. Confrontare risultati sostanziali con l’ultima versione verificata. Una ricompilazione senza cambiamenti vale zero. Riportare a parte i progressi dell’indice e quelli del registro. Un problema lascia la pubblicazione precedente come ultimo esito valido. Se un dato risulta errato o identificativo, intervenire anche sulle copie pubbliche controllate e documentare il riesame.

Per le nuove decisioni con una ricevuta aggregata in `review_receipts/`, il coordinatore autentica il job e conserva solo i campi necessari alla scheda. Il controllo esistente del portale riproduce `company_review.py` sul checkout con la storia Git completa prima del merge e, per un nuovo asset, nel job protetto prima della distribuzione. Verifica che la parte istruttoria sia invariata e che la decisione separata e il suo digest coincidano. Questo controllo non sostituisce il riesame del riuso, non crea un worker e non attribuisce approvazioni.

Per le verifiche di riuso e le richieste di rettifica si applicano i [criteri del progetto](../criteri-riuso.md). Nessun automatismo conferisce una licenza generale sulle fonti o autorizza la pubblicazione dei dati personali esclusi.


### Edizione del 27 dicembre 2026 · società unipersonali

Su indicazione del curatore si aggiungono le 373 osservazioni verificate nella
[prova del portale](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52024958416/job/160857720109).
La decisione riguarda solo le serie nazionali invariate del registro pubblico
con impronta `c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7`.
L'impronta delle righe ordinate con chiave e data di edizione è
`436c2ac1efd44f286c25935028d68c84a9752645791e0c7d92fdad4527f83646`.

La dicitura finale «unipersonale» o «a socio unico» non contraddice una forma
SRL, SRLS o SPA esplicita e univoca. Si mantengono gli altri controlli sui
campi e sull'identità. L'identificativo societario consente di collegare la
presenza alla fonte per ricerca e verifica. Restano consultabili forma,
stato documentale, date e sezioni riconosciute. La denominazione originale
resta nella fonte. Il formato dell'indice non ammette questi suffissi nel
campo nome e rimuoverli falserebbe la denominazione. Non si aggiungono nomi
di soci, indirizzi, note o recapiti. Non si desume chi sia il socio.

Le 15 serie già sostituite sono escluse. Le ulteriori sostituzioni ritirano
le righe precedenti senza estendere questa decisione ai nuovi dati. Un diverso
registro di base richiede un riesame. Si applicano i canali di rettifica e
le verifiche di riuso dell'indice. Riferimento operativo #759.


### Riesame delle denominazioni del 27 dicembre

La decisione successiva per le medesime 373 presenze estende il controllo
sul nome alla dicitura finale «unipersonale» o «a socio unico». L'indice
mostra la denominazione originale completa quando la parte che precede la
dicitura supera le verifiche di pubblicazione del nome e tutte le occorrenze
dello stesso codice nel registro coincidono. Le altre denominazioni restano
da verificare. La verifica delle precedenti edizioni usa il filtro storico.
La ricerca per nome e lo scaricamento usano la stessa stringa della fonte.


### Integrazione delle edizioni sostitutive del 27 dicembre 2026

Il curatore ha richiesto la pubblicazione delle 13 osservazioni aggiuntive
delle serie sostitutive già esaminate. [Riscontro delle otto prove e delle
15 serie](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52082876980/job/161043635867).
Il derivato integrativo di 2.341 byte ha impronta SHA-256
`fd7b21bad78ddd233bd2d7376850b66976a8d5600f1770b4894652906c25b69a`. Il controllo su main rigenera gli stessi byte
dagli originali conservati prima di distribuirli. L'integrazione riguarda
esclusivamente le righe con forma societaria esplicita, qualificatore
unipersonale, identificativo valido e univoco nella verifica di origine,
senza conflitti di identità rilevati nel rispettivo gruppo.

Si applicano le finalità di ricerca e verifica documentale e le limitazioni
delle otto schede di riuso. Per confrontare con l'edizione sono disponibili
chiave di serie, data, identificativo societario, forma, stato documentale
e campi temporali e settoriali riconosciuti. Resta esclusa la denominazione
in attesa di un riscontro specifico sul campo. Nessun dato su soci, sedi
o recapiti. Si applicano i canali di rettifica dell'indice.

La distribuzione del supplemento è distinta dal conteggio nel registro.
L'indice verifica l'edizione ancora selezionata e tiene fuori i codici già
rappresentati o con forme in conflitto. Le righe di un'edizione sostituita
non confluiscono nella successiva. La versione storica rimane documentata.


### Forme interne e riesame per campo del 27 dicembre 2026

Il curatore ha richiesto il recupero dei nomi e delle forme societarie
esplicite nelle presenze escluse. Questa decisione aggiorna i punti 2 e 3
per le sole edizioni e osservazioni verificate. Il qualificatore unipersonale
può seguire la forma e una forma univoca può precedere la denominazione.
Il parser verifica la posizione senza spostare o abbreviare il nome pubblicato.
Una parola di attività riconosciuta può accompagnare un marchio. Restano
sospesi i riferimenti a persone, le combinazioni ambigue e i conflitti.
Per differenze di sola grafia a parità di parole normalizzate si conserva
il testo letterale di ciascuna serie se univoco. Nessuna inferenza sul socio.

- [Registro di base](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52086172902/job/161054026183).
  Le 103 osservazioni aggiuntive sono vincolate all'impronta delle colonne
  diverse dal nome `4b96b46a54fe917e71865d1b71c424f9d13e9a1579ae743bdc7bf09b5fe4d56d`.
  La denominazione richiede inoltre prefisso verificato e accordo letterale.
- [Serie sostitutive](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52086106814/job/161053984270).
  Il nuovo supplemento di 5.339 byte e impronta
  `234f170993c6b7ae92575695b68bb5d2851fd212082f4a93df39dd7d0478490c`
  sostituisce le precedenti 13 righe con 28, fra cui le stesse 13 con
  otto nomi verificati. Le altre 15 sono nuove osservazioni con prefisso.
  Si applicano gli stessi vincoli di selezione, rettifica e controllo
  del codice della decisione precedente.

#### Società di persone

Le 6.110 segnalazioni di SNC, SAS o SS sono occorrenze testuali. SAPA è
separata. Stato e sezioni vengono ora verificati indipendentemente dal nome.
I conteggi sulle sezioni riguardano attività richieste riconoscibili, senza
attribuire un'iscrizione. Le sigle ambigue richiedono riscontro nella fonte.

| Campo | Trattamento nel riesame |
|---|---|
| Forma e fonte | Registrare separatamente il marcatore e il ruolo della serie. Verificare che la sigla appartenga al soggetto. |
| Stato e date | Conservare i valori documentati. Distinguere domanda, iscrizione e rinnovo. Verificare il rischio di identificazione prima della pubblicazione per riga. |
| Sezioni | Separare richieste e sezioni di iscrizione. Misurare la leggibilità indipendentemente dal nome. |
| Denominazione | Segnalare riferimenti a soci e titolari. L'assenza di parole di collegamento non prova l'assenza di nomi personali. Non troncare il testo originale. |
| Codice | Controllare la titolarità dell'impresa. La sola cifra di controllo è insufficiente. |
| Sedi, note e contatti | Conservare nell'originale. Nessuna estensione del perimetro di diffusione. |

Questo passaggio produce un bilancio aggregato per le società di persone.
Una decisione ulteriore è necessaria per la diffusione di nuove righe di
questa categoria. Non sommare questi conteggi al totale nazionale.


### Dicitura Società Benefit

Per il medesimo registro di base si ammette la dicitura letterale finale
«Società Benefit» dopo SRL, SRLS o SPA esplicita e univoca. Si verifica la
denominazione completa con gli stessi criteri sui riferimenti personali,
senza cancellare la dicitura. Sono esclusi alias, forme concorrenti e
identificativi con testi discordanti. Una dicitura non costituisce una
verifica autonoma della qualifica giuridica.

La [prova sulle serie invariate](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52087461856/job/161058139053)
ha identificato 67 candidate e verificato 64 righe, di cui 48 con nome.
L'impronta di chiavi, date e campi autorizzati è `ec402aff280bcb64144a17256c96422e619e92b79ab9cb82c72a8b9015784923`.
Le serie sostituite e i codici già presenti non vengono aggiunti.
Restano le finalità e i criteri di rettifica e riesame dell'indice societario.

## Salerno · dati osservati il 26 dicembre 2026

[Prova su 136 acquisizioni](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52110944813/job/161133574629).
Selezione dei campi di fonte secondo le regole del 27 dicembre per ricerca
e verifica delle singole presenze. Le 696 iscrizioni e 348 prime istanze
sostituiscono altrettanti conteggi minimi. Le quattro istanze non risolte
rimangono conteggiate. La data di osservazione non è una data di edizione.
Una prima istanza con stato vuoto non attesta un procedimento in corso.
L'ordinale si riferisce alla griglia delle 2.119 prime istanze, comprese
quelle già riscontrate fra le iscritte. I settori non moltiplicano le righe.

La proiezione conserva denominazione, codice numerico senza attribuirgli
una tipologia, date e sezioni. Escluse sedi e note. Nessuna pubblicazione
dei 414 periodi storici o dei 340 stati discordanti tramite questa decisione.
La classificazione documentale della fonte rimane invariata. Il derivato
di 431.820 byte è vincolato a entrambe le impronte di fonte e al digest
`8966f590aa3af9310679163df7bb65113808841c0d910ebd061e7ac16bc934bd`.
Per una rettifica rivalutare anche gli asset già distribuiti.

### Revisione della spaziatura

La [rilettura successiva](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52114352759/job/161144397747)
conferma 696 iscrizioni e 351 prime istanze con denominazione consultabile.
Il confronto tra le due letture avviene sulla grafia originale. Solo per
tre prime istanze sono stati uniformati gli spazi nella resa del nome.
Resta una riga con un possibile indicatore di recapito nel campo nome.
Il derivato sostitutivo di 432.984 byte ha impronta
`1af13c1104bf8097f380e760ff129c8b9d82333f5821e3f701003b60905edb19`.
Il totale resta 1.048. Nessuna nuova valutazione sullo stato corrente.

### Edizioni con una, due o tre presenze residue · 27 dicembre 2026

La selezione parte dall'indice con impronta
`0872cec34e6629384972f142ec01e142ec014314108ff837c1cdf66ae2e1fbc7`.
Le 41 osservazioni di 25 autorità sono già comprese nei totali. Le serie
sostitutive e Salerno richiedono un riscontro distinto. Ogni riga è vincolata
a serie, edizione, ordinale e impronta integrale dei campi pubblici.
Si riportano le denominazioni del registro già distribuito, comprese
sigle, punteggiatura e caratteri incerti. Per ditte e società di persone
si conserva la denominazione di fonte, senza altri riferimenti a persone.
Sono esclusi codici, recapiti, sedi e note. La forma può rimanere vuota.
La presenza descrive l'edizione e non certifica lo stato attuale.

A Pistoia le righe 13 e 33 contengono più record nella cella del nome.
Si usano i frammenti della prima impresa solo dopo riscontro con il codice
e la data della domanda. A Barletta-Andria-Trani la riga 463 è integrata
dalla 328 della stessa serie sulla base del codice e di entrambe le date.
Gli stati restano separati. A Caltanissetta si esclude dalla visualizzazione
la nota sulla denominazione precedente senza modificarne l'originale.
Per rettificare una decisione, riesaminare l'originale e la proiezione
prima di sostituire l'impronta. Una nuova edizione non eredita la decisione.

### Salerno · completamento della prima istanza residua

La [rilettura delle 136 risorse](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52148547382)
conferma 696 iscrizioni e 352 domande. La regola contestuale sulle sigle e sui
campi separati si applica alle sole prime istanze, con verifica della forma.
L'impronta del derivato di 433.410 byte è
`6d4f40c6e8e8ffcd39a5d8696f9a818fa104e122b978ed9adb22df0cb308b90f`.
Nessuna variazione al numero di presenze o allo stato riportato.

### Serie sostitutive · confronto delle grafie del 27 dicembre 2026

Il [riscontro sulle edizioni archiviate](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52150962582)
ha restituito 12 corrispondenze letterali su 13 righe residue. Una riguarda
Brindisi, una Cagliari, tre Lucca e sette Brescia. La grafia precedente serve
a verificare il contenuto della cella. Date, stato e posizione provengono
esclusivamente dall'edizione selezionata. A Cagliari è esclusa la sede inserita
nel campo del nome. Nessun identificativo è aggiunto. Per la riga senza
corrispondenza resta la visualizzazione minimizzata. Il derivato di 3.303 byte
ha impronta `b0b8e7d40ee4a3e0a788302e31942bd39ccc2ef20a3a766f91b7891045d6bae3`.

### Rettifica di Pordenone e revisione delle serie con 4–6 residui

Nel registro nazionale del 27 dicembre 2026 la serie degli iscritti di
Pordenone del 1º settembre passa da 401 a 399 osservazioni. Le righe 139 e
140 (V pagina 1 riga 2, X pagina 1 riga 3) contengono intestazioni in tutti
i campi, comprese le date. L'esclusione è vincolata all'impronta del gruppo di
documenti. L'archivio storico, la sua estrazione e gli ordinali sono invariati.
Il totale nazionale passa da 83.268 a 83.266.

La revisione rende consultabili 49 presenze già conteggiate. Per le domande
di Pordenone la riga 27 riprende la denominazione della riga 288 della serie
degli iscritti, dopo verifica univoca di codice, sede e data di edizione.
I due stati restano indipendenti. La riga 417 di Chieti conserva le date e la
denominazione vuota. Il fascicolo e il CSV distinguono i due casi.
Le sigle, i cognomi e i segni tipografici sono ammessi per le sole righe
verificate. Sono separati i residui di codifica di Modena, le annotazioni
sulle denominazioni precedenti e la sede concatenata di Pordenone. Nessun
nuovo identificativo, recapito o indirizzo è trasferito alle schede.
Per una rettifica riesaminare la singola riga e la relativa impronta.

### Cagliari, iscrizioni del 13 dicembre 2026

Il supplemento di 13 osservazioni comprende le 12 già verificate e una
scheda senza denominazione. Il confronto con la versione precedente
conferma il codice e la data di iscrizione della sola posizione residua.
Le due grafie non sono riconciliate. Non si presume un cambio di nome.
Date, attività e stato derivano esclusivamente dalla versione corrente.
La verifica vincola l’intera scheda alla sua impronta, senza trasferire
identificativi. Riscontro riservato del 27 dicembre, run 52156485608.

### Residui ordinari del 27 dicembre 2026

Il confronto riguarda 143 posizioni. Le 140 schede aggiunte mantengono
la data, lo stato e le attività della propria osservazione. Ogni riga
è vincolata all’edizione e all’impronta della proiezione completa.
Nessun nuovo codice, indirizzo o riferimento al rappresentante.

| Prefettura | Schede | Nomi visibili | Residui |
| --- | ---: | ---: | ---: |
| Catania | 8 | 7 | 0 |
| Imperia | 8 | 8 | 0 |
| Napoli | 8 | 8 | 0 |
| Ravenna | 8 | 8 | 0 |
| Avellino | 6 | 2 | 3 |
| Roma | 17 | 17 | 0 |
| Macerata | 23 | 15 | 0 |
| Bari | 28 | 27 | 0 |
| Pescara | 34 | 34 | 0 |

La domanda 1 di Catania è collegata per codice e sede alla sola riga 949
degli iscritti della stessa edizione. A Macerata 12 nomi sono recuperati
per codice e sede. A parità di date prevale il nome univoco. In mancanza
di date identiche è necessaria la concordanza di tutti i nomi disponibili.
Le cancellazioni riportate a Imperia restano distinte dalle domande pendenti.

Ad Avellino il 1 settembre 2026, 130 delle 383 righe degli iscritti contengono
più identificativi. Le 127 già consultabili sono segnalate nel fascicolo e nel
CSV. Le righe 19, 80 e 87 rimangono minimizzate. Non attribuire la data della
riga a singole imprese senza riconciliazione con il PDF. Nessuna espansione
del denominatore sulla sola base del numero di identificativi.

### Seconda lettura di Avellino, edizione del 1 settembre 2026

Il riscontro 52163994136 integra la prima revisione. Le ultime tre righe
sono ora consultabili solo per la denominazione allineata alla data di
scadenza. La corrispondenza tra data e codice è univoca in entrambi i
sensi. La fascia del nome è limitata a metà della distanza dal codice più
vicino e a quattro punti al massimo. L’impronta del testo sulla stessa
linea coincide con quella del segmento recuperato dalla riga storica.

| Ordinale storico | Pagina | Posizione fra i codici rilevati nella pagina | Scadenza |
| --- | --- | --- | --- |
| 19 | 1 | 41 | 15/09/2026 |
| 80 | 3 | 43 | 28/05/2027 |
| 87 | 3 | 54 | 22/12/2026 |

Nessuna attività o codice viene trasferito dalla riga aggregata.
Restano da separare le altre imprese nelle fasce multiple. Il conteggio
delle date non misura il numero delle imprese. Le 127 segnalazioni della
prima revisione restano attive. Totale recuperato nelle nove Prefetture
143 schede, 129 denominazioni. Nessun incremento del totale nazionale.
