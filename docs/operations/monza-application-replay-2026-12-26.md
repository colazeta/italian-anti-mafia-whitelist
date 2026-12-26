# Monza e della Brianza · controllo delle domande iniziali

Il [riscontro sulle due versioni](../sources/mantova-monza-directory-2026-12-26.md)
ha individuato 56 righe di ottobre in cui compare la data di domanda e restano
vuote le due colonne di permanenza e iscrizione. Il controllo dei pixel e il
confronto fra pdfplumber e PyMuPDF comprendono anche le tre righe discordanti
del resto dell'elenco. Il [censimento delle pagine](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51875676598/job/160382935474)
da solo riconosce le intestazioni, senza contare domande.

Nel censimento protetto leggere `sections.application_review` per
`monza-e-della-brianza`. Il controllo usa la stessa copia verificata,
senza scaricarla di nuovo. Richiede pagina istituzionale, collegamento,
prima osservazione, controllo corrente, dimensione e impronta esatte.
Il rilevamento dei titoli resta disponibile anche se la griglia cambia.

Per riprodurre le 56 righe con pdfplumber e PDFium servono 220 pagine
con intestazioni concordanti, 421 righe e le stesse sette celle su ciascuna
delle 56 righe dopo la sola rimozione degli spazi. Occorrono inoltre
denominazione, sede, settore e codice a undici cifre con controllo valido.
La data deve esistere ed essere compresa fra il 1° gennaio 2012 e la
prima osservazione del collegamento, il 13 novembre 2026.

I duplicati si cercano sull'intera tabella, comprese le letture discordanti.
La denominazione senza punteggiatura e il codice senza gli zeri iniziali
possono solo far sospendere un caso. Nessuna correzione del codice.
Il conteggio filtrato compare da dieci casi in su, soltanto dopo la
riproduzione del gruppo originario. Il controllo non pubblica righe né
accerta la pendenza delle domande. Per il registro servono ancora il riesame
del risultato e la verifica della distribuzione.
