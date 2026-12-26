# Sondrio, Varese e Salerno · verifica del 26 dicembre 2026

Il registro dei robot conserva i rinvii delle pagine istituzionali. I controlli
sulle destinazioni esterne descritti qui sono campionari. Non è stato verificato
un archivio protetto completo per nessuna delle tre autorità. Nessuna presenza
viene aggiunta al registro.

## Sondrio

I [due collegamenti della Prefettura](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/1b6985648a8e56cbe7a7276d70c76b37b4bd4249/state.json#L121962-L121979)
portano a fogli distinti. Le viste HTML pubbliche identificano le richiedenti
e le iscritte. Le intestazioni distinguono la data di presentazione dell’istanza
dalla richiesta di iscrizione o rinnovo e dalla scadenza. Le griglie osservate
hanno 30 e 40 colonne e rispettivamente 34 e 394 righe dopo l’intestazione.
Nella seconda vista si trovano valori anche fuori dalle colonne descritte.
I due lettori HTML concordano sulle celle della risposta acquisita.
La vista non sostituisce la verifica del foglio originale e dei suoi filtri.
L’esportazione del file originale non è stata verificata.

## Varese

L’[indirizzo di consultazione](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/1b6985648a8e56cbe7a7276d70c76b37b4bd4249/state.json#L536401-L536404)
apre una vista con dieci collegamenti a PDF di sezione. La vista delle
richiedenti contiene anche riferimenti ad aggiornamenti. In entrambe compare
l’avviso di servizio momentaneamente sospeso.

Due scaricamenti del [PDF della sezione I](https://prefetturavareseit.serversicuro.it/whitelist/wl_sezioniPdf.php?sez=1)
riportano orari di elaborazione distanti 22 secondi. Entrambi misurano 16.735
byte. Le impronte SHA-256 sono `376fd8ebf16bbb3963179948c73c078f936993d25b249f5ab0d2cad0ddebdcb1`
e `0ac43c1a41fd0eae3ccf8ca4934c895cc8a30fb8de484f1256e3ea94dc8137ef`.
Ciascun lettore ritrova le stesse quattro tabelle nelle due copie. Su 116 righe
di corpo, tre presentano differenze fra lettori. Un’impronta diversa richiede
quindi la conservazione di entrambe le copie e il confronto delle celle.
La riconciliazione fra sezioni e la verifica delle date restano aperte.

## Salerno

I [due rinvii](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/1b6985648a8e56cbe7a7276d70c76b37b4bd4249/state.json#L323848-L323851)
distinguono le domande dall’indice di dieci settori. La prima pagina contiene
40 righe e ne dichiara 2.119 su 53 pagine, contro le 2.115 del
[controllo precedente](../sources/salerno-linked-web-lists-2026-12-08.md).
Il settore 3 dichiara 490 righe e ne espone altrettante. Si tratta di
occorrenze. Sommare i settori conterebbe più volte le imprese presenti in più elenchi.

## Acquisizione e verifica offline

Usare un ambiente riservato con Python 3.12, lxml, pdfplumber e PyMuPDF.
Lo [script](../../scripts/check_external_tables.py) richiede una scelta esplicita.
I seguenti comandi illustrano la raccolta di Sondrio e la successiva rilettura.
Per le altre fonti sostituire la chiave e scegliere una cartella nuova per ciascuna.

```sh
python scripts/check_external_tables.py sondrio CARTELLA --acquire
python scripts/check_external_tables.py sondrio CARTELLA --replay IMPRONTA
```

Conservare separatamente il valore `receipt` restituito dal primo comando.
La rilettura controlla il manifest tramite questa impronta e verifica in ordine
l’indirizzo atteso, i byte, il formato previsto e il digest di ogni risposta.
La cartella privata contiene gli originali, comprese eventuali copie parziali
se la raccolta viene interrotta. Una raccolta incompleta non produce il manifest.
La procedura non modifica robot, calendario o criteri di pubblicazione.

| Chiave | Massimo di richieste | Controllo |
| --- | ---: | --- |
| `sondrio` | 6 | Due letture delle viste HTML pubbliche dopo il riscontro dei due rinvii conosciuti sulla pagina ufficiale |
| `varese` | 24 | Due letture della pagina ufficiale, dell’indice e di tutte le sezioni, con confronto separato per ciascun lettore |
| `salerno` | 75 | Fino a 60 pagine, dieci settori, nuova verifica di indice, prima e ultima pagina |

Solo HTTPS su destinazioni prestabilite, senza autenticazione o reindirizzamenti.
La raccolta prevede un secondo di pausa fra richieste, 8 MiB per risposta e
128 MiB complessivi. Si interrompe prima di avviare altre richieste dopo 15 minuti.
La modalità offline non effettua richieste. Ogni esito positivo resta
`diagnostic_only`. Un cambiamento delle griglie, una divergenza fra acquisizioni
o una verifica fallita richiedono un riesame. L’eventuale avviso di sospensione,
i valori fuori intestazione e le divergenze tra lettori PDF sono segnalati
separatamente e impediscono di usare il risultato per un conteggio pubblico.

## Controllo su GitHub Actions

[External source review](../../.github/workflows/external-source-review.yml) si
esegue quando il controllo entra in main o cambia il lettore. Si può anche
selezionare una singola autorità. Non aggiunge un calendario. Il processo
usa una cartella temporanea privata e ripete la lettura locale prima di
eliminare le copie. Nei log rimangono soltanto i risultati di struttura.

| Esito | Significato |
| --- | --- |
| `diagnostic_only` | La struttura prevista è stata verificata e la rilettura ha riprodotto i risultati. Restano da esaminare le anomalie indicate. |
| `unverified` | La fonte o la sua struttura non supera il controllo. `files_checked` indica quante risposte sono state salvate prima dell’interruzione. |
| `reader_error` | Il processo è fallito o la rilettura non concorda. Il job segnala un errore anche se le altre autorità sono state esaminate. |

L’esito del job descrive l’esecuzione del controllo. La disponibilità dei dati
va verificata per ciascuna fonte. Nessun risultato modifica l’archivio privato,
il registro, i conteggi delle presenze o la mappatura dei ruoli.


## Passaggio successivo per Salerno: conservazione protetta

Il percorso del worker esistente **External source review**, per Salerno,
diventa una doppia acquisizione diretta con conservazione tramite l'archivio
privato già designato. Il primo passaggio conserva ciascuna risposta sotto
la chiave di scoperta, verifica il catalogo e rilegge gli originali byte per
byte dal deposito. Il secondo acquisisce nuovamente tutti i membri. Solo
i membri che coincidono con la precedente scoperta già verificata, per
posizione, ruolo, localizzatore, dimensione e SHA-256, ricevono una distinta
ricevuta di serie. I membri diversi restano sotto la chiave di scoperta:
sono versioni distinte e non ereditano il binding precedente. Il confronto
di entrambi i ruoli richiede anche il superamento delle verifiche di struttura,
paginazione, intestazioni, conteggi dichiarati e rilettura degli estremi.

Ogni passaggio è limitato a 75 risposte, 8 MiB per risposta e 128 MiB
complessivi. Restano conservate le acquisizioni già riuscite anche se
un'altra fallisce. Il secondo confronto riparte dagli originali riletti
dal deposito, non dai soli file temporanei. Non si aggiungono credenziali,
privilegi, servizi, calendari, dipendenze da Neon o accessi SQL. Il solo
worker su main utilizza l'ambiente evidence-archive esistente; nessun
artefatto con originali o righe. I log contengono esclusivamente metadati
di ricevuta (ruolo, posizione, impronte, dimensione, identità della cattura)
e l'esito aggregato. Nessuna data di edizione viene inferita.

Una raccolta completa e identica con `complete_role_pairs=true` consente di
riprendere le ricevute per il controllo documentale delle righe, degli
identificativi, delle date, degli stati e delle ripetizioni fra settori.
Non autorizza la pubblicazione, non certifica la validità corrente e non
alimenta automaticamente il registro. Una difformità o acquisizione parziale
mantiene aperta la verifica di questa coppia; i due insiemi di originali
non vanno sommati. Il percorso Sondrio e Varese resta diagnostico e separato.

## Verifica separata delle prime osservazioni

Il controllo iniziale resta diagnostico. La modalità `observations` del
[worker](../../.github/workflows/external-source-review.yml) verifica tre gruppi
circoscritti al 26 dicembre. È anche attivata dalle modifiche ai quattro
lettori di osservazione. Il worker esegue le prove sintetiche prima di
accedere all'archivio. I processi che contattano i siti e leggono le tabelle
non ricevono le credenziali del deposito. Le verifiche sono indipendenti.

- Per [Salerno](../../scripts/review_salerno.py) si recuperano le due
  [ricevute del settore 3](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51941053949/job/160591476528)
  in posizione 55, corrispondenti alla **sezione I**. Le due copie devono coincidere
  con le impronte del catalogo, l'URL e il documento esatto. Occorrono date di
  iscrizione e scadenza coerenti e una cella di aggiornamento vuota.
- Per [Sondrio](../../scripts/review_sondrio.py) si utilizzano le due risposte
  HTML del foglio delle richiedenti, alle posizioni 1 e 4. Le celle fuori
  intestazione interessano l'altro foglio. Un controllo separato confronta la
  vista con l'esportazione Excel, incluse le righe escluse. È un riscontro
  aggiuntivo locale. Il worker conserva la vista HTML senza seguire reindirizzamenti.
- Per [Varese](../../scripts/review_varese.py) si controllano entrambe le copie
  dell'indice. I collegamenti che attiverebbero l'avviso sono commentati.
  Solo i PDF di sezione I, posizioni 2 e 14, entrano nel confronto. Si conservano
  gli originali separati e si richiedono due orari di generazione distinti.
  Il confronto copre entrambe le letture di ogni cella e i testi prima del
  taglio ai margini. La verifica geometrica esclude le sovrapposizioni.
  L'impronta semantica comprende anche le righe escluse.

Per Sondrio e Varese si conservano le 6 e le 24 risposte sotto le rispettive
chiavi di scoperta, senza attribuzione automatica alla serie. La rilettura
offline ripete il controllo della struttura su ogni risposta e il conteggio
sia sugli originali sia sulle copie rilette dal deposito. Ogni gruppo richiede
due lettori, controllo delle date, codice numerico con cifra di controllo e
ricerca di conflitti su tutte le righe della tabella, anche quelle scartate.
Nessuna somma fra settori. Nessun gruppo inferiore a dieci. I soli risultati
sono ricevute, impronte, numero di righe e conteggi candidati. L'approvazione
richiede una decisione distinta e la verifica della distribuzione.
