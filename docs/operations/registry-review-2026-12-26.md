# Registro nazionale e mappa delle fonti · 26 dicembre 2026

## Che cosa è consultabile

La [verifica delle 01.08 UTC](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51874815186/job/160381939225)
e la [rilettura indipendente](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51875438180/job/160382177568)
fissano lo stato osservato a quell’ora. Per i risultati successivi consultare
la ricevuta della distribuzione più recente e il [registro](https://colazeta.github.io/italian-anti-mafia-whitelist/#registry).
Una presenza è una riga di fonte ammessa nel prodotto. Un’impresa può avere
più presenze. L’assenza di una posizione non dimostra l’esclusione o la revoca.

| Misura | Valore verificato | Che cosa resta da fare |
| --- | ---: | --- |
| Mappa delle fonti sul portale | 102 autorità su 106 | Confermare la fonte delle prime domande in quattro territori |
| Regimi nella mappa | 106 su 110 | Verificare entrambi i ruoli in ciascun ambito |
| Registro nazionale | 80.153 presenze in 165 serie, 94 autorità | Ottenere la prima osservazione per 12 autorità |
| Storico selezionato | 74.505 presenze in 142 serie di 74 autorità | Aggiornare le edizioni separatamente dalla mappa |
| Copertura aggiuntiva | 3 autorità con sole società e 17 con sole osservazioni documentali | Estendere le 20 coperture parziali |
| Accesso per scheda | 47.585 societarie e 32.568 minimizzate | Mantenere separate ricerca nominativa e osservazioni senza identificativo |

Lo storico arriva al 12 novembre. Nel registro nazionale la data di edizione
più recente è il 18 dicembre. Per le stesse 74 autorità il registro sostituisce
le versioni precedenti con quelle ammesse in [otto verifiche](../../src/white_list_archive/publishing/presences.py).
Il saldo è di 33 presenze in più. Il totale nazionale si ricostruisce sommando
74.538 presenze per queste autorità, 922 societarie per le tre parziali e
4.693 documentali per le altre 17.

Le [218 domande di
Vibo Valentia](observations-2026-12-26.md) e le [13 della Spezia](la-spezia-applications-2026-12-26.md)
hanno data di osservazione 26 dicembre. Insieme portano il totale da 79.922
a 80.153 senza aggiungere righe alla ricerca societaria. Nel registro la
vista compatta conserva il totale anche se mostra una sola riga per gruppo
indistinguibile. Ogni gruppo si può espandere. I filtri per forma e sezione
si applicano alle sole schede societarie.

La mappa operativa e l’indice congelato hanno ricevute distinte. Alle 01.08 UTC
la mappa mostrava già [Mantova e Monza e della Brianza](../sources/mantova-monza-directory-2026-12-26.md).
L’indice della versione `public-data-51873348473-1` si fermava a 100 dopo
[Terni](../sources/terni-directory-2026-12-26.md). La selezione dell’indice
successivo deve conservare i due file del registro storico e lo storico delle
edizioni senza cambiare un byte. Non attribuire nuove presenze a questo passaggio.

## Dove riprendere

L’elenco delle [verifiche aperte](../../data/source_registry/pending_source_reviews.csv)
riguarda le fonti. Sul [controllo dei robot](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/1b6985648a8e56cbe7a7276d70c76b37b4bd4249)
risultano 84 controlli invariati, 10 con modifiche e 12 incompleti. Il numero
delle autorità senza presenze coincide per caso con quello dei controlli
incompleti. Solo Trieste appartiene a entrambi i gruppi.

| Autorità | Presenze nel registro | Passaggio necessario per la mappa |
| --- | --- | --- |
| Isernia | Assenti | Verificare una fonte corrente delle richiedenti. La pagina storica è del 2024. |
| Nuoro | Parziali | Ripetere il controllo ordinario interrotto da due risposte HTTP 403. Distinguere le nuove domande dagli aggiornamenti. |
| Rimini | Parziali | Cercare le prime domande. I dieci allegati di sezione ripetono 1.077 combinazioni già verificate nel documento generale. |
| Vercelli | Assenti | Individuare una pubblicazione delle domande o una colonna che ne identifichi il ruolo. La descrizione della procedura non basta. |

Le altre dieci autorità in attesa di una prima presenza sono Mantova,
Monza e della Brianza, Rovigo, Salerno, Siena, Sondrio, Trieste, Varese,
Verbano-Cusio-Ossola e Verona. Ricalcolare sempre questi gruppi da
`national_review` dopo la distribuzione. Gli allegati verificati per la
mappa richiedono un’istruttoria separata per il registro.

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

Per gli indirizzi usare la [verifica con provincia nascosta](../architecture/address-normalisation.md#withholding-the-reported-province).
Le proposte di comune rimangono private e non modificano le sedi originali.
