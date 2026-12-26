# Latina · domande osservate il 25 dicembre 2026

Il [controllo del 25 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51864901770/job/160348362309)
e il [secondo controllo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51868871601/job/160360950289)
documentano i due originali archiviati. La [Prefettura](https://prefettura.interno.gov.it/it/prefetture/latina/evidenza/white-list)
distingue l’elenco generale dei fornitori dalle imprese che richiedono l’iscrizione. La
[verifica della coorte](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51869948818/job/160365379263) riguarda la sola seconda popolazione.
Le due impronte e i limiti di lettura sono fissati nel [lettore](../../src/white_list_archive/acquisition/paired_intake.py).

## Perimetro del conteggio

Le **202 domande documentate** rappresentano il sottoinsieme confermato da due
letture indipendenti. La fonte delle domande occupa 400.896 byte e ha impronta
`46d88a802bac3664f30bcff6f714f02420cdd987523db03517a480561ca9f764`. Il 25 dicembre è il giorno di osservazione.
La pubblicazione non attribuisce una data di edizione o un esito amministrativo.

Le due letture coincidono su 233 delle 243 righe fisiche, che comprendono anche
intestazioni e materiale escluso. L'intersezione posizionale delle chiavi datate è
pari a 202. La [verifica documentale](first-edition-review.md) richiede la stessa
geometria, intestazioni riconoscibili, sette celle, valori concordanti e una data
di domanda valida dal 1° gennaio 2012 al 25 dicembre 2026. Si eliminano ripetizioni
e varianti incompatibili dopo la normalizzazione di denominazione e identificativo.
Escludiamo le righe dubbie e l'intero elenco separato delle iscritte.

L'unico gruppo aggregato supera la soglia minima di dieci. Le schede minimizzate
non espongono identità, ordine, data individuale, settore, identificativo o
suddivisioni per stato. Nessun campo societario viene aggiunto. L’osservazione
deve essere sostituita quando verrà selezionata una nuova versione della fonte.

## Riproduzione e verifica

In ambiente riservato il [verificatore](../../scripts/check_latina_observation.py)
legge i due documenti originali e verifica il totale con la lettura nativa e
la conversione DocBook di antiword. Il controllo complessivo delle osservazioni
richiede `latina-listed.doc` e `latina-applicants.doc` nella cartella degli originali.
Il risultato atteso è 202. Per confermare la pubblicazione verificare entrambi
i file nazionali, le schede minimizzate, la ricerca e i cinque file di archivio.
