# Rovigo · verifica dello scarto nelle iscritte del 26 dicembre 2026

Il [censimento del 26 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51872649357/job/160373262821)
sulla [revisione baab1ea5](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/baab1ea5b6373919326ecb2a1b2a49f72af80d97)
ha verificato gli originali del 21 dicembre. I lettori nativo e DocBook
contano 297 e 292 righe fisiche, di cui 291 e 290 candidate. Le 291
coincidenze fisiche senza vincolo di posizione includono l'intestazione.
Il confronto alla stessa distanza dall'intestazione non trova alcuna
candidata identica. La differenza fra i preamboli da sola non spiega il
risultato. Non è ancora noto se le celle differiscano o siano solo spostate.

## Confronto indipendente

Sulla stessa coppia di originali, verificare nel censimento protetto il
campo `intake.physical.listed.rovigo_ordered_review`. Resta separato da
`rovigo_listing_review`, che mantiene il vincolo di posizione. Entrambi
richiedono la conferma del ruolo e un'unica intestazione identica a otto
celle. Le righe si confrontano per intero, con le stesse colonne, dopo
la sola normalizzazione degli spazi. Il nuovo confronto procede così.

1. Calcolare quante candidate coincidono anche senza il vincolo di posizione,
   rispettando la molteplicità. Questo dato serve solo alla diagnosi.
2. Verificare che ogni riga dopo l'intestazione sia una candidata e che
   DocBook ne abbia esattamente una in meno.
3. Contare le coincidenze consecutive partendo dalle due estremità.
   Se la somma è inferiore alla lunghezza della sequenza breve, lo scarto
   singolo non basta. Se è superiore, più omissioni alternative sono
   indistinguibili. Solo l'uguaglianza dimostra un'unica corrispondenza
   completa e ordinata per tutte le righe della sequenza breve.
4. Solo in quest'ultimo caso applicare i medesimi filtri su denominazione,
   codice univoco in tutte le celle di ciascuna lettura e data di iscrizione
   fra il 1° gennaio 2012 e il 21 dicembre 2026. La riga in eccesso non
   contribuisce alle chiavi, anche se può rivelare una ripetizione del codice.

La soglia di dieci protegge il conteggio delle chiavi. Le somme di chiavi
e righe trattenute devono ricostruire i totali delle candidate di ciascuna
lettura. I valori individuali restano in memoria. Questa verifica lascia
invariati il giudizio incompleto sulla griglia, il riesame delle domande,
le date di edizione, la copertura e la pubblicazione.
