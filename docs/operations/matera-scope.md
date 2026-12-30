# Matera, collegamenti storici e campi delle istanze · #765

La [coppia di Matera](edition-queue-reference.json) rimane in
`review_population_scope` per `mixed_attachment`. Il [controllo del
28 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52349888779/job/161914527451)
e il [riesame storico](audit-rimini-matera-2026-12-28.md) hanno già
confrontato denominazioni, codici e stati con luglio, le versioni intermedie
e il registro nazionale. Il [nuovo controllo](../../scripts/fiscal_matera_scope.py)
riguarda le pagine vicine alla prima acquisizione dei due file e la presenza
di campi procedurali confrontabili nelle righe delle due versioni correnti.

| Foglio nella prova del 28 dicembre | Righe fisiche con dati | Iscritte | Richieste | Aggiornamenti |
|---|---:|---:|---:|---:|
| Primo, indicato come `listed` nella ricevuta | 287 | 254 | 33 | 0 |
| Secondo, indicato come `applicant` | 100 | 0 | 33 | 67 |
| Totale | 387 | 254 | 66 | 67 |

Fra le 54 corrispondenze per denominazione e codice, 33 hanno stato di
richiesta in entrambi i fogli. Altre 21 riguardano un’iscrizione nel primo
e un aggiornamento nel secondo. Le 387 posizioni di origine rimangono
distinte. Il confronto non calcola un nuovo totale di pratiche o imprese.
La [selezione di luglio](../sources/matera-operational-check-2026-09-20.md)
resta di 248 iscritte e 90 richieste o aggiornamenti.

## Quali collegamenti erano osservabili

L’[indice congelato del 29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/506e681e4b7ac85ac57ede4c2845612c982216d1/state.json)
contiene per ciascuno dei due XLSX cento riferimenti con dimensione e
impronta invariate dal 16 ottobre. L’indice consente di scegliere le
ricevute. Per accertare il contenuto occorre rileggerle nel deposito.

| Pagina istituzionale archiviata, UTC | Uso della pagina |
|---|---|
| 15 ottobre 2026, 09:22:08 | Verificare i collegamenti alla precedente coppia di ottobre |
| 16 ottobre 2026, 09:13:14 | Verificare i collegamenti nel giro delle prime due catture correnti |
| 17 ottobre 2026, 08:46:41 | Controllare i due collegamenti nel giro successivo |
| 29 dicembre 2026, 00:45:54 | Verificare la stessa coppia sull’ultima pagina dell’indice congelato |

I primi due XLSX correnti sono stati acquisiti il 16 ottobre alle 09:13:22 e
09:13:25 UTC. Il tracciamento sistematico dei collegamenti inizia il 13
novembre. La rilettura diretta delle quattro pagine HTML verifica gli URL
effettivi anche prima di quella data. Per ciascuna pagina servono catalogo,
manifesto immutabile e byte corrispondenti all’indice. Due lettori devono
concordare sul testo visibile dell’unico collegamento alla risorsa esatta.
`previous_pair_only` e `current_pair_only` confrontano esclusivamente i
quattro URL dei due gruppi. Un collegamento mancante riguarda la singola
pagina osservata.

Le voci `edition_clue` e `publication_clue` distinguono rispettivamente
le espressioni di aggiornamento dell’elenco e quelle di pubblicazione.
`anchor` indica testo del collegamento e `context` un blocco vicino
contenente soltanto quel collegamento. I testi di altri link, i blocchi
nascosti, i nomi dei file e l’ultimo aggiornamento generico della pagina
restano esclusi. Una data impossibile o contraddittoria dà `ambiguous`,
una data successiva alla cattura dà `after_capture`. Il valore nullo
indica che manca un’espressione qualificata tra quelle riconosciute.

Il primo controllo non trovava date nelle etichette del 28 dicembre.
I riferimenti al 5 e al 15 ottobre nei nomi dei fogli restano indizi
interni separati. Anche se cambia la coppia visibile tra due catture,
l’ora di acquisizione resta un riferimento di osservazione. L’eventuale
data istituzionale esplicita richiede un riscontro dedicato per ciascun
allegato e per la sua popolazione effettiva.

## Quali campi si possono confrontare

Rileggere la [ricevuta originale](../../scripts/matera_timeline.py) con
impronta `3364fad525dce5d74e787cef948ec27dd74676b1a794f1e973a75daae2e6d2b5`
e verificare revisione, profilo, tre acquisizioni e assenza di approvazione.
I due XLSX della prima osservazione hanno ricevute distinte da quelle del
28 dicembre e gli stessi contenuti vincolati. Riscontrare tutte le 387
posizioni, usando le intestazioni effettive e le letture XML e openpyxl
sulla stessa cella. Restano esclusi campi nascosti o uniti, formule
calcolate e numeri privi di formato data. Le costanti testuali esatte e
le date Excel esplicite richiedono riscontro nel file XML.

- `files` distingue colonne riconosciute e misure per stato, comprese
  le date di inizio e scadenza, il loro ordine, la data di presentazione,
  il protocollo e i settori. Una colonna di iscrizione non sostituisce
  quella di presentazione. Nessuna data di riga qualifica l’edizione.
- `overlap.requests` distingue campi confrontabili, discordanti e verificati
  sulle stesse 33 richieste. `all_fields` esige codice, denominazione e
  stato letterali concordi, uguale data di presentazione, protocollo
  testuale coincidente e unico in ciascun foglio e stessi settori espliciti.
  Anche un esito pieno è un riscontro documentale. Non unire le righe.
- `overlap.distinct_statuses` misura su 21 riferimenti quanti presentano
  sia la coppia ordinata di date dell’iscrizione nel primo documento sia
  la data dell’istanza nel secondo. Conservare separatamente i due stati.
- `partial` sostituisce ogni copertura intermedia. Le uniche cifre
  ammesse sono zero e il totale del gruppo già noto. Questa precauzione
  protegge i gruppi piccoli ricavabili combinando le misure dei due
  fogli e delle loro intersezioni. Nessun campo individuale, data di
  riga o protocollo compare nel riepilogo.

## Esecuzione e decisione successiva

La funzione `run(store)` opera in sola lettura. Il comando
`PYTHONPATH=src:scripts python scripts/fiscal_matera_scope.py` richiede il
job `review-914` in `evidence-archive`, cronologia completa e dipendenze
ordinarie. Sul push del repository ufficiale a `main` occorre il marcatore
isolato `[matera-scope]` una volta, con commit dell’evento, `GITHUB_SHA`,
`HEAD` e `origin/main` coincidenti. Nessun accesso alle amministrazioni,
nuovo deposito, SQL o aggiornamento delle selezioni.

Nel riepilogo `matera_scope_161914527451` richiedere quattro pagine
verificate, ricevuta riletta, due file misurati e i due confronti completi.
`complete` indica il completamento tecnico. `edition_verified` e
`publication_approved` rimangono falsi, `bindings = promotions = writes = 0`.
Una lettura mancante conserva le misure indipendenti e restituisce
stato 1. Riprendere dalle ricevute fissate. Registrare in #765 e #808
solo revisione, job ed esiti aggregati.

Se mancano campi che distinguano le pratiche o un riferimento esplicito
di edizione, occorre una fonte istituzionale che chiarisca separatamente
questi due punti. Un eventuale lettore per popolazione dovrà conservare
la provenienza delle richieste presenti in entrambi i fogli e le
osservazioni con stati differenti. Rimane in vigore il [blocco degli
allegati misti](../../src/white_list_archive/acquisition/population_scope.py).
Per il ripristino rimuovere soltanto il controllo aggiuntivo con PR
verificata.

```sh
PYTHONPATH=src:scripts python -m pytest -q tests/test_fiscal_matera_scope.py \
  tests/test_matera_review.py tests/test_matera_timeline.py tests/test_matera_parser_semantics.py \
  tests/test_edition_pipeline.py tests/test_novara_dec08_local_context.py tests/test_dec03_landing_review.py
```

## Ripresa di una misura interrotta

La [prima esecuzione](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52456138917/job/162273700320)
ha confermato i quattro controlli dei collegamenti e riletto la ricevuta.
I due file hanno restituito `fields_unverified`. Quel segnale non permetteva
di distinguere un problema di indirizzo da uno di contenuto o di visibilità.
Il job è fallito e non ha certificato alcun campo.

La ripresa rilegge una sola volta ciascuno dei due originali nel deposito e
ripete anche la lettura di #765 in memoria. Esige la corrispondenza delle
387 posizioni, colonna e stato inclusi, con la ricevuta già congelata.
Se un file fallisce, `previous_reader` riporta l'esito di questa ripetizione
e `check` identifica il controllo interrotto. Nessuno dei due attribuisce
una causa certa. Il riepilogo esclude riferimenti di cella, valori delle
righe, indirizzi di memoria ed eccezioni. Con una verifica incompleta
rimangono obbligatori l'uscita in errore e il blocco degli incroci tra file.

Una seconda serializzazione della fixture sintetica di 287 righe conserva
l'area dichiarata A1:J288 e le celle valorizzate, ma lascia solo sette
colonne fisiche. Il confronto della larghezza fisica con quella dichiarata
respingeva anche questa copia. Ora restano obbligatorie le dimensioni
dichiarate di entrambe le versioni e l'esatta concordanza degli estremi
fisici XML e openpyxl. Soltanto nel primo file possono mancare le celle
finali mai scritte delle tre colonne accessorie delle note. Nessun campo
viene creato per riempire il margine. La causa sui due originali va
accertata separatamente nella prova protetta.

## Ripresa del controllo delle date di #1047

Il [job 162292918164](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52462010039/job/162292918164)
ha verificato le quattro pagine e la ricevuta. Il lettore precedente ha
riconfermato le 387 posizioni di origine. Entrambi i file si sono fermati
a `calendar`, con `overlap` indisponibile. Il 16 ottobre compare nel
contesto del collegamento alle iscritte, senza un indizio corrispondente
per le domande. Il riferimento rimane circoscritto al collegamento che
lo contiene.

Sui due fogli sintetici completi si riproduce lo stesso arresto con un
seriale Excel intero scritto in notazione esponenziale e con una data
OOXML a mezzanotte contenente millisecondi nulli. Il controllo precedente
riconosceva soltanto alcune grafie equivalenti. Anche una piccola frazione
di giorno arrotondata a mezzanotte provoca lo stesso arresto. Il rapporto
storico non identifica quale rappresentazione o eventuale discordanza
riguardi gli originali.

### Quali prove deve superare la data

1. Prima di leggere i campi procedurali si verificano le posizioni fisiche,
   le intestazioni, la visibilità, i dati di identità, gli stati e i saldi
   del foglio. Per ciascuna cella si controllano la stessa coordinata nel
   foglio XML, la lettura originaria e il valore openpyxl senza valutare
   formule. I dati sono già in memoria.
2. Una data testuale richiede giorno, mese e anno a quattro cifre nella
   forma con barre ammessa dal lettore storico. Le sole formule utilizzabili
   sono stringhe costanti nell'involucro esatto già previsto per luglio.
   Non si usa il risultato memorizzato. Una formula calcolata non attesta
   una data. Una formula indiretta non verificata o una discordanza fra le letture blocca
   la verifica.
3. Un numero diventa un riscontro di calendario soltanto se il lettore
   restituisce una data, lo stile XML concorda con il formato effettivo e
   mostra giorno, mese e anno e il seriale decimale è un intero esatto.
   Si verifica l'origine temporale dichiarata dalla cartella, con i sistemi
   Excel 1900 e 1904. Il calcolo indipendente e la riconversione devono
   coincidere. Restano esclusi numeri grezzi, durate, formati incompleti,
   frazioni di giorno e il falso 29 febbraio 1900. Nessun arrotondamento
   produce una data.
4. Per il tipo XML `d` si confrontano la data ISO completa o la mezzanotte
   esplicita, anche con una parte frazionaria di soli zeri. Scarti di
   calendario, fusi orari non verificabili o letture non concordi non danno
   luogo a una correzione.
5. Il giorno della prima osservazione distingue inizio e presentazione
   anteriori, coincidenti o successivi. Non si usa un evento successivo
   per attestare una situazione precedente. Una scadenza può essere
   successiva all'osservazione. La coppia d'iscrizione richiede entrambe
   le date nell'ordine corretto.

### Diagnosi e limiti del rapporto

`procedures.files` conserva gli esiti precedenti, incluso `check=calendar`
se il confronto delle date non si chiude. In `procedures.diagnostics.files`
le due versioni si leggono separatamente. Una volta confermati gli ancoraggi
si esaminano tutte le coordinate delle colonne con titolo univoco anche
dopo una discordanza di data. Le verifiche strutturali o d'identità che
impediscono la lettura rimangono vincolanti. I soli segnali supplementari
sono categorie per foglio e campo, senza conteggi, posizioni, testi o date
individuali.

| Segnale | Come interpretarlo |
|---|---|
| `previous_reader`, `check`, `scan` | Riproduzione delle posizioni, stadio raggiunto e conclusione del controllo delle date. `review` conserva i disaccordi. `unverified` indica una verifica non disponibile. |
| `headings` | Titolo univoco, assente o ambiguo. L'assenza non viene colmata usando un'altra colonna. Un titolo ambiguo esclude l'incrocio. |
| `calendar` → `source` e `format` | Si distinguono celle assenti o vuote, testi, formule letterali, calcolate o indirette, numeri grezzi, seriali, seriali esponenziali e date ISO. Il formato documenta separatamente il tipo confermato. |
| `calendar` → `validation` | `explicit` identifica una data corroborata. `missing`, `invalid`, `excluded`, `time_component` e `after_capture` non forniscono una data utilizzabile per l'evento. Le divergenze XML, di formula, stile, origine temporale, seriale o ISO e gli errori del lettore bloccano l'intero incrocio. |
| `calendar` → `timing` e `order` | `before`, `same_day` e `after` riguardano il giorno di osservazione. L'ordine di inizio e scadenza distingue coppie complete, invertite, incomplete e inizi successivi. |
| `diagnostics.overlap` | Distingue blocco preliminare, incrocio di identità, stati attesi, riscontri sulle richieste e verifica degli stati differenti. Per questi ultimi il confronto temporale segnala disponibilità e posizione della domanda rispetto all'intervallo d'iscrizione, senza attribuire una relazione amministrativa. |

Una misura incompleta mantiene disponibili le altre prove indipendenti.
L'incrocio richiede entrambi i fogli verificati, le 54 corrispondenze
e le due classi attese. Resta obbligatoria la soppressione di ogni conteggio
intermedio. Il marcatore, il comando, la distinta verifica delle pagine e
i blocchi su edizione, associazioni, promozioni e pubblicazione rimangono
invariati. Solo una nuova prova protetta può distinguere il caso effettivo
sugli originali.

### Formule indirette · 30 dicembre 2026

La [prova del 30 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52662510400/job/162974078419)
su #1053 ha verificato quattro pagine e riprodotto le due letture precedenti.
Su entrambi i fogli sono presenti formule indirette e il controllo delle
date segnala una discordanza. L’incrocio rimane sospeso.

Per individuare il lettore necessario, il riepilogo conserva
`indirect_formula` e indica soltanto le forme fisiche osservate.
Per le formule condivise distingue testo letterale, espressione, membro
senza testo e combinazioni mancanti o contraddittorie di indice, intervallo
e testo. Per le formule matriciali distingue testo letterale ed espressione.
Le tabelle dati e i tipi sconosciuti hanno etichette chiuse. La forma
locale non dimostra l’integrità del gruppo né la validità della data.
Non si espandono riferimenti, non si leggono risultati memorizzati e non
si espongono celle, formule o frequenze. Una formula indiretta non verificata
continua a impedire il confronto. Restano necessari i controlli sui due
fogli completi prima di valutare i rapporti fra le popolazioni.

### Verifica dei gruppi condivisi

La [prova #1074](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52663456025/job/162977208367)
ha isolato le forme condivise letterali e i relativi membri in entrambi
i fogli, senza confermare le date. Per la sola prova delle procedure,
`verified_shared_literal` richiede un’unica data letterale completa fra
virgolette, un solo capogruppo in testa e tutte e sole le celle dichiarate
nella stessa colonna. Il gruppo deve restare nelle righe di dati e non
intersecare altri intervalli di formula. Ogni membro deve essere privo
di testo proprio e avere lo stesso indice. La lettura XML conserva il
testo solo in testa. Openpyxl deve restituire la medesima formula letterale
per ciascuna cella. Non si usa il risultato salvato nel foglio.

Un solo disaccordo mantiene sospeso tutto il confronto. I lettori
precedenti, le impronte e le condizioni per l’incrocio restano invariati.
La verifica non istituisce date di edizione o equivalenze amministrative.
