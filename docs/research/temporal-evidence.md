# Riscontri sulle date di fonte

[Verifica automatica](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/workflows/temporal-evidence.yml) · [Anomalie cronologiche #217](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/217) · [Censimento #723](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/723)

Il controllo confronta la distribuzione verificata `public-data-36342687206-1` con quella selezionata. Ogni distribuzione si verifica con dimensione, SHA-256 e contratto prima di contare le osservazioni. Si tengono separati gli anni esterni all’intervallo 1900–2100 per domande e scadenze e le domande pendenti datate dopo il riferimento dell’elenco. Si misura l’intersezione, includendo una sola volta ogni osservazione nel totale unico. Una normale scadenza futura resta ammessa. Le anomalie di calendario sono distinte dai conflitti fra campi del censimento semantico.

Per Bari, Bergamo, Caserta e Roma si richiedono le impronte dei PDF originali. Il lettore riproduce l’edizione completa e si verifica il collegamento con il valore grezzo della cella, il localizzatore e il dato proiettato. Poppler cerca indipendentemente la data nella pagina corrispondente. Il testo di pagina conferma la presenza della data nella pagina, mentre l’attribuzione alla riga dipende dal lettore. Una data presente nella fonte può essere errata. Nessuna correzione automatica dell’anno.

Per Agrigento si rilegge l’elenco delle domande, controllando ordine, numerosità per pagina e corrispondenza tra campi di fonte e osservazioni. La verifica della coppia su pagine consecutive mantiene separate entrambe le osservazioni.

Per riprodurre le verifiche con Python, pdfplumber e pdftotext eseguire `PYTHONPATH=src python scripts/review_temporal_evidence.py`. I documenti restano temporanei. I conteggi per le fonti ancora da esaminare restano distinti dai riscontri ottenuti.
