# Rilettura di cinque rifiuti del 28 dicembre 2026

Il [tentativo 52393971951-1](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393971951/attempts/1)
dell’[estrazione automatica](automatic-candidate-extraction.md) conta 72 consultazioni
di ricevute. Le 48 riutilizzate includono 14 rifiuti del ciclo precedente.
Fra i 24 tentativi nuovi, 17 hanno prodotto osservazioni e 7 sono stati
rifiutati. Campobasso e Chieti seguono la verifica Word separata.
I cinque originali rimanenti occupano in totale 3.023.476 byte.

| Ipotesi di serie | Partizione | Indice da zero | Coda | Byte | Fase da riprodurre |
| --- | ---: | ---: | --- | ---: | --- |
| Bergamo iscritte | 0 | 12 | corrente | 359.783 | `header_pdf` |
| Sassari combinata | 0 | 14 | storica | 162.784 | `registered_reader` |
| Catania iscritte | 0 | 15 | corrente | 207.114 | `catania_sheet` |
| Viterbo iscritte | 0 | 17 | storica | 739.491 | `header_pdf` |
| Ancona combinata | 1 | 13 | corrente | 1.554.304 | `registered_reader` |

## Procedura in sola lettura

Il codice congelato è `493953deba81b05bedb43168b60266f1772e3974`,
lo stato robot è `2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a`.
Con la cronologia completa, `scripts/review_five_candidates.py` confronta
i lettori coinvolti e ricostruisce le quattro sequenze nel loro ordine.
Verifica le impronte delle 48 chiavi riutilizzate, delle 72 chiavi distinte
e delle cinque posizioni con acquisizione, coda, serie, fase e tipo di errore.
Solo le cinque ricevute e le relative acquisizioni richiedono il deposito.

Il job protetto `review-914` esegue
`PYTHONPATH=src:scripts python scripts/review_five_candidates.py` sul
push in `main` con marcatore `[five-52393971951]` nel commit di integrazione.
Lo script verifica anche la corrispondenza tra SHA ed evento. Usa le
dipendenze del job e il solo deposito `evidence-archive`. Nessun contatto
con le prefetture, accesso SQL, artefatto o scrittura nel deposito.
La riproduzione del rifiuto usa un file temporaneo privato, rimosso all’uscita.

La scrittura della ricevuta deve appartenere al passo osservato il 28 dicembre UTC,
con entrambi i secondi estremi inclusi. Per la [partizione 0](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393971951/job/162065824907)
la finestra è 22:07:08–22:07:29, per la [partizione 1](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393971951/job/162065825929)
è 21:58:23–21:59:00. Servono rifiuto integro della revisione prevista,
fase ed errore coincidenti, zero record e nessuna approvazione. La verifica
include catalogo, manifesto, identificativo e ora di acquisizione, origine,
formato, dimensione e SHA-256. L’acquisizione non data l’edizione.

## Lettura e bilancio

- **Sassari** richiede la testata a 18 colonne in un unico foglio pertinente
  e visibile. Legge impresa, sede e campo fiscale sulla stessa riga.
- **Catania** controlla le celle fisiche di un solo foglio visibile, fino a
  10.000 righe e 12 colonne. Richiede la testata delle iscritte, nome e
  identificativo testuali in A ed E, sede in B e sezioni riconoscibili in D.
  Conta le formule senza usare gli eventuali risultati memorizzati.
  In entrambi i file, fusioni e righe nascoste nei campi esaminati impediscono il conteggio della coppia.
- **Viterbo** confronta pdfplumber e PDFium su ogni scheda. Richiede numero
  e totale delle pagine, prima iscrizione e scadenza coerenti, un solo
  identificativo e la stessa denominazione fra le etichette di sede e nome.
- **Ancona** richiede una sola tabella con testata esplicita di nove colonne
  per pagina. Confronta la geometria e il testo delle colonne 1 e 4 con il
  secondo lettore. Conta l’occupazione delle colonne di iscrizione e domanda
  senza attribuire lo stato amministrativo o applicare correzioni di altre edizioni.
- **Bergamo** verifica la stessa impronta del [riscontro precedente](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52385516415/job/162039992886)
  e le 139 pagine senza tabelle. I campi `pairs` e `held` restano `null`.
  La verifica delle fasce di testo è separata nella [PR #990](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/990).

Controllare la riga aggregata `candidate_five_review`. Il job richiede
`verified=5`, `reproduced=5`, `measured=5`, `writes=0` e `promotions=0`.
Per quattro documenti vale `examined = pairs + held` sulle posizioni fisiche
esaminate. Le coppie esigono un identificativo singolo formalmente valido.
Zero coppie è un esito possibile. Nessuna prova individuale viene salvata.
Un errore sospende il singolo caso e rende negativo il job dopo le altre
verifiche. Usare `hold`, `local_lines` e `diagnosis` per localizzare
la fase e la riga di codice, poi ripetere sugli stessi input dopo revisione.
I cinque rifiuti restano in vigore anche con bilancio riuscito.
Nessuna variazione al registro, alle ricevute o alle chiavi di riuso del robot.

Prova locale senza credenziali con `PYTHONPATH=src pytest -q tests/test_review_five_candidates.py`.
