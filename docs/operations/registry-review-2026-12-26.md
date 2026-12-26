# Registro nazionale e mappa delle fonti · 26 dicembre 2026

## Registro ricostruito

I valori seguenti derivano dalla ricostruzione locale del registro con i quattro nuovi
[controlli documentali](verify-first-observations.md). Le cinque impronte
dell'[archivio selezionato](../../data/publication/public_snapshot.json) coincidono.
Escludendo soltanto le quattro nuove serie si riproducono integralmente i file
`presenze.csv`, `presenze.json` e `minime.json` della
[verifica delle 01.34 UTC](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51877740755/job/160391036963).
Per confermare la versione pubblicata confrontare il
[registro](https://colazeta.github.io/italian-anti-mafia-whitelist/#registry)
e l'ultimo [controllo di produzione](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/workflows/public-pages.yml).

Una presenza è una riga di fonte ammessa nel prodotto. Un’impresa può avere
più presenze. L’assenza di una posizione non dimostra l’esclusione o la revoca.

| Misura | Valore ricostruito | Lavoro residuo |
| --- | ---: | --- |
| Mappa delle fonti e indice scaricabile | 102 autorità su 106 | Documentare le prime domande in quattro territori |
| Regimi nella mappa | 106 su 110 | Verificare entrambi i ruoli per ogni ambito |
| Registro nazionale | 80.998 presenze in 174 serie, 103 autorità | Ottenere la prima osservazione per tre autorità |
| Storico selezionato | 74.505 presenze in 142 serie di 74 autorità | Aggiornare le edizioni separatamente dalla mappa |
| Copertura aggiuntiva | 3 autorità con sole società e 26 con sole osservazioni documentali | Estendere le 29 coperture parziali |
| Accesso per scheda | 47.585 societarie e 33.413 minimizzate | Mantenere separate ricerca nominativa e osservazioni senza identificativo |

Lo storico arriva al 12 novembre. Nel registro nazionale la data di edizione
più recente è il 18 dicembre. Per le stesse 74 autorità il registro sostituisce
le versioni precedenti con quelle ammesse in [otto verifiche](../../src/white_list_archive/publishing/presences.py).
Il saldo è di 33 presenze in più. Il totale nazionale si ricostruisce sommando
74.538 presenze per queste autorità, 922 societarie per le tre parziali e
5.538 documentali per le altre 26.

### Che cosa ha modificato i totali

| Riscontro del 26 dicembre | Prime osservazioni ammesse | Totale ricostruito |
| --- | ---: | ---: |
| Prima delle undici aggiunte | | 79.922 |
| [Vibo Valentia](observations-2026-12-26.md) e [La Spezia](la-spezia-applications-2026-12-26.md) | 218 e 13 | [80.153](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51874815186/job/160381939225) |
| [Rovigo](rovigo-observations-2026-12-26.md) e [Isernia](isernia-observations-2026-12-26.md) | 285 e 42 | [80.480](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51876750838/job/160387406089) |
| [Mantova](mantova-applications-2026-12-26.md) e [Vercelli](vercelli-listings-2026-12-26.md) | 44 e 85 | [80.609](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51877175602/job/160389792720) |
| [Monza e della Brianza](monza-applications-2026-12-26.md) | 49 | [80.658](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51877740755/job/160391036963) |
| [Siena](siena-listings-2026-12-26.md), [Verona](verona-first-observation-2026-12-26.md) e [Verbano Cusio Ossola](verbano-applications-2026-12-26.md) | 14 iscrizioni, 214 e 73 domande | [80.959](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51930228986/job/160558240500) |
| [Trieste, sola sezione I](trieste-section-i-2026-12-26.md) | 39 iscrizioni riportate | 80.998 |

Le 1.076 osservazioni hanno data di verifica 26 dicembre. Nessuna aggiunge una
scheda nominativa o certifica lo stato attuale di un'impresa. Ogni gruppo va
sostituito quando entra una nuova edizione. Il [controllo locale per autorità](verify-first-observations.md)
consente di ripetere una verifica sui soli originali interessati.

La [verifica dell'indice](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51876857440/job/160388719210) per la versione `public-data-51875676598-1` ha confermato il passaggio da 100 a 102 autorità. Il repertorio ha
aggiunto [Mantova e Monza e della Brianza](../sources/mantova-monza-directory-2026-12-26.md)
dopo [Terni](../sources/terni-directory-2026-12-26.md). Cambiano i due
file delle Prefetture. Lo storico e i due file del registro di archivio
conservano le impronte precedenti. Questo passaggio da solo vale zero presenze.

## Dove riprendere

La [rilettura delle code operative](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51878249222/job/160391250557) e l’elenco delle [verifiche aperte](../../data/source_registry/pending_source_reviews.csv)
riguardano le fonti. Sul [controllo dei robot](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/1b6985648a8e56cbe7a7276d70c76b37b4bd4249)
risultano 84 controlli invariati, 10 con modifiche e 12 incompleti.
Le quattro autorità senza mappatura completa hanno ora presenze parziali.
Per ciascuna resta aperta la [verifica delle fonti delle prime domande](../sources/pending-source-reviews-2026-12-26.md).

| Autorità | Passaggio necessario per la mappa |
| --- | --- |
| Isernia | Verificare una fonte corrente delle richiedenti. La pagina storica è del 2024. |
| Nuoro | Ripetere il controllo ordinario interrotto da due risposte HTTP 403. Distinguere le nuove domande dagli aggiornamenti. |
| Rimini | Cercare le prime domande. I dieci allegati di sezione ripetono 1.077 combinazioni già verificate nel documento generale. |
| Vercelli | Individuare una pubblicazione delle domande o una colonna che ne identifichi il ruolo. La descrizione della procedura non basta. |

Il confronto tra le 106 autorità dell’indice e le 103 con presenze lascia aperte
tre autorità diverse da quelle della tabella precedente. Ricalcolarle
da `national_review.first_presence` a ogni distribuzione. Gli indizi del
[censimento protetto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51875676598/job/160382935474)
vanno ricontrollati se cambia la revisione dei robot o il selettore.

| Autorità | Verifica per una prima presenza |
| --- | --- |
| [Salerno](../sources/salerno-linked-web-lists-2026-12-08.md) | Verificare paginazione e conteggi a inizio e fine acquisizione. Riconciliare i dieci settori senza sommare le ripetizioni. |
| [Sondrio](sondrio-archived-landing-links-2026-12-07.md) | Verificare le destinazioni dei due collegamenti esterni e la disponibilità degli originali. |
| [Varese](../sources/varese-directory-2026-12-19.md) | Controllare che entrambe le viste siano operative, esaminare la paginazione e distinguere le prime istanze dai rinnovi. |

## Controlli ripetibili

1. Per le fonti aprire la [coda operativa](operational-queues.md) e controllare
   `source_review_alerts`. Leggere i documenti della stessa acquisizione e
   isolare le righe non concordanti. Verificare gli originali per ruolo anche
   in presenza di una vecchia serie congiunta.
2. Ricostruire l’[anteprima locale dell’indice](directory-preview.md) dai cinque
   file selezionati. Dichiarare ogni autorità attesa. Una differenza inattesa
   richiede una nuova verifica del perimetro.
3. Prima di integrare ulteriori modifiche che interessano la pubblicazione,
   controllare il job `preserve` di **Public registry candidate**. Attendere
   la sua conclusione se sta preparando una selezione ancora valida. Se gli
   input sono già cambiati, ripartire dalla revisione corrente. Un rilancio
   della vecchia revisione conserva la stessa base superata.
4. Per il rilascio del solo indice verificare che la proposta protetta
   aggiorni soltanto selettore e riepilogo di copertura, che le uniche
   differenze nei cinque file siano i due indici delle Prefetture e che
   l’impronta del CSV coincida con la verifica documentata.
5. Sul sito ricontrollare i cinque file, `national_presences_verified`,
   `minimal_verified`, `national_access` e `source_directory_verified`.
   Riconciliare i totali e provare la ricerca. Separare le verifiche di
   distribuzione dal censimento dei nuovi documenti. Se gli input di
   trasformazione sono cambiati, usare il successivo censimento compatibile.

Per gli indirizzi eseguire il [controllo unico](../architecture/address-normalisation.md#running-the-three-offline-checks-together)
con `--validate`. Su 74.505 righe la proposta di comune è disponibile in 61.295
casi, contro i 54.473 iniziali. Con la provincia nascosta, fra le 15.632
righe per le quali entrambi i metodi propongono un comune, le discordanze
rispetto alla provincia indicata scendono da 120 a 3. Sull'insieme più
ampio delle 18.230 proposte del nuovo metodo le discordanze sono cinque.
Ripristinando la sigla, il programma sospende tutti e cinque gli abbinamenti.
Questa prova verifica la coerenza con la provincia. Le proposte di comune
rimangono private e gli indirizzi originali restano invariati.
