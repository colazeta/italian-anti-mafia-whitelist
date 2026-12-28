# Portale di ricerca riservato

La versione WSGI è separata dal sito Pages. Copre le sezioni della piattaforma e i relativi download. Solo /healthz restituisce un segnale di disponibilità privo di dati. Non modifica GitHub Pages, i file delle release o le copie già distribuite.

## Avvio in un ambiente autorizzato

Usare un checkout pulito di main con Python 3.13. Preparare i file pubblici prima di montare i segreti. La preparazione usa la versione online del portale pubblico e controlla le cinque impronte del selettore. Ripetere il build a ogni aggiornamento. Conservare il checkout fuori dai percorsi serviti da altri server.

```sh
python scripts/prepare_private_portal.py
python tests/test_private_portal.py
```

Per una sessione locale isolata impostare WL_ACCESS_KEY nel gestore di segreti con almeno 32 byte casuali codificati in esadecimale. Non usare dati personali o credenziali esistenti. Il nome utente è ricerca. Non inserire la chiave in chat, nel codice, nei log o negli URL. Usare un solo operatore. Per revocare l'accesso ruotare la chiave e riavviare il processo. Chiudere la sessione del browser per eliminare l'autenticazione HTTP memorizzata. Impostare WL_SERIES_FILE sul file compresso riservato fuori dal checkout. In assenza del file o con impronta diversa la pagina e il download della Spezia restano indisponibili.

Con accesso autorizzato in sola lettura, recuperare esclusivamente l’oggetto history/v1/observations/476ae762f587f6bc6e29cc6d6ae8e08d124cafc2767afb6b8d5de4eb89c67fa9.json.gz indicato dalla [ricevuta](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52269220333/job/161641739034). Il server controlla i 2.652 byte decompressi e la relativa impronta. Non fornire al server le chiavi dell'archivio. Non includere l'oggetto nei file di build o nelle release.

Con un server WSGI di produzione come Gunicorn installato, avviare in locale con:

```sh
gunicorn --bind 127.0.0.1:8000 scripts.private_portal:application
```

Per l'hosting remoto usare solo HTTPS con terminazione TLS fidata, limitazione dei tentativi, nessun accesso diretto al processo e nessuna registrazione delle intestazioni di autenticazione. Verificare che lo schema WSGI rifletta HTTPS. Non accettare intestazioni di inoltro da client non fidati. Vietare la cache condivisa. La cartella public-site non deve essere servita direttamente dal servizio riservato.

## Verifica e ripristino

Il [blueprint](../../render.private.yaml) usa `generateValue`. La
[specifica Render](https://render.com/docs/blueprint-spec#generating-random-secrets)
prevede 32 byte in Base64. Il portale accetta la codifica canonica completa,
compreso il carattere finale `=`, e confronta la credenziale esatta senza
normalizzarla. `tests/test_private_portal.py` esegue il controllo preavvio con
chiavi sintetiche e verifica il comportamento con e senza serie. Il vecchio
filtro rifiutava il formato documentato con 503 anche senza credenziali,
interrompendo il controllo prima di Gunicorn. La riproduzione locale non
identifica la causa di un arresto remoto privo di log applicativi.

Per distribuire una correzione conservare due revisioni raggiungibili. Prima
fissare in `scripts/start_private_image.py` la revisione verificata del portale,
poi aggiornare in `render.private.yaml` sia la revisione del launcher sia il
suo SHA-256. Verificare che le due revisioni rimangano accessibili dopo il
merge. Controllare il piano del servizio gratuito esistente prima della
sincronizzazione manuale. Evitare la creazione di un secondo servizio o
modifiche ai segreti. Dopo il deploy verificare lo stato live, il segnale
200 su `/healthz` e separatamente le risposte delle rotte protette.

Provare senza credenziali /, /data/registry.csv, /research/la-spezia e /research/la-spezia.json. Atteso 401 con chiave configurata, 503 se assente. Con credenziali valide verificare la navigazione e le 13 domande sul file esatto. I numeri non verificati richiedono un riscontro prima del collegamento commerciale. La pubblicazione protetta non autorizza ridistribuzione.

Prima di sostituire Pages censire anche le release pubbliche e i processi che dipendono dagli URL esistenti. La rimozione del portale pubblico richiede un passaggio separato. Per disattivare il servizio privato rimuovere la chiave, fermare il processo e smontare il file. Non rimuovere l'originale dall'archivio.

### Avvio dell’immagine precompilata

Il [tentativo successivo alla correzione della chiave](https://dashboard.render.com/web/srv-dcp3k84ipgvc739fc1n0/deploys/dep-dcp8pkuq1p3s73bcasfg)
si è fermato prima del primo messaggio Python. Se il programma dopo
`python3 -c` arriva come argomento letterale, le virgolette esterne lo
trasformano in una stringa inerte. Il test esegue il codice con questa
convenzione, simula il download e verifica la chiamata del launcher.
Mantenere `-c` subito dopo l’eseguibile e il testo del programma senza
virgolette esterne. Non eseguire il campo YAML come comando della shell locale.
Verificare il riscontro HTTP dopo ogni avvio.
