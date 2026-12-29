# Riscontro indipendente delle 13 quarantene del 29 dicembre · #765

Il [lettore riservato](../../scripts/recover_current_holds.py) riguarda solo le
13 ricevute del [tentativo 52421045221-1](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52421045221/attempts/1).
Riproduce la [selezione di 47 chiavi](current-holds.md) e confronta i risultati
con la [prima misura protetta](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52429719113/job/162185863926)
su `55369265981b874faf080d2dd2cc0f81174daf95`. La tabella riporta solo quella
misura. Il codice `partizione.indice` conta da zero. Le due letture di Udine
riguardano impronte diverse. I due documenti di Perugia appartengono a
versioni distinte. Le denominazioni delle serie restano ipotesi.

| Indice | Ipotesi | Estensione | Coppie iniziali | Sospensioni iniziali |
|---|---|---:|---:|---:|
| 0.2 | Sassari, misto | 4 fogli | 482 | 8 |
| 0.4 | Viterbo, domande | 17 pagine | 17 | 0 |
| 0.10 | Cosenza, misto | 10 pagine | 0 | 331 |
| 1.0 | Firenze, iscritte | 10 fogli | 975 | 8 |
| 1.2 | Perugia, domande | 187 pagine | 1.045 | 232 |
| 1.5 | Roma, domande | 143 pagine | 2.034 | 250 |
| 1.6 | Perugia, iscritte | 218 pagine | 69 | 1.742 |
| 2.0 | Fermo, domande | 1 foglio | 61 | 8 |
| 2.2 | Trento, iscritte | 290 pagine | 62 | 3.162 |
| 2.4 | Udine, iscritte | 66 pagine | 1.460 | 9 |
| 2.5 | Udine, iscritte | 64 pagine | 1.423 | 8 |
| 2.6 | Avellino, iscritte | 10 pagine | 331 | 122 |
| 3.15 | Parma, elenco operativo | 2 pagine | 0 | 53 |
| Totale | 13 documenti | 1.007 pagine e 15 fogli | 7.959 | 5.933 |

L’unità è l’ancoraggio fisico sottoposto a esame. Le 13.892 occorrenze
comprendono anche ripetizioni, frammenti e possibili allegati estranei.
La validità formale di un codice e la sua presenza nella stessa riga della
denominazione non certificano un’identità, un’impresa distinta, il tipo di
codice o un’appartenenza alla White List.

## Prove richieste

1. Ricostruire la coorte dai due riferimenti Git congelati. Verificare
   partizione, indice, fase, dimensioni e SHA-256 per ciascuna delle 13
   impronte distinte. Rileggere la ricevuta una sola volta nella finestra
   UTC del job, con verifica dell’impronta, dell’errore originario, del
   manifesto e dei byte dell’archivio. Riprodurre il rifiuto. Riscontrare
   esattamente il numero di coppie e sospensioni e l’impronta di tutti i
   contatori fisici e dei motivi della prima misura.
2. Sui tre XLSX confrontare la lettura openpyxl con il contenuto XML dei
   fogli e delle stringhe condivise. Controllare indirizzi, celle letterali,
   sede presente e visibilità. Escludere formule, errori, celle unite nei
   campi esaminati e codici numerici privi del testo letterale.
3. Per Roma, Udine, Avellino e Viterbo confrontare sulla stessa pagina
   pdfplumber e Poppler. Le due estrazioni usano le stesse regole di fascia.
   Occorrono contenuto univoco nella pagina e due rettangoli di testo
   concordanti. Ciascun bordo può differire di tre punti PDF al massimo e
   i rettangoli devono sovrapporsi. Un progressivo da solo non dà credito.
4. Sulle tre griglie di Perugia e Trento richiedere un’intestazione esplicita
   nello stesso documento, sette celle, la medesima geometria orizzontale
   entro 1,5 punti e il riscontro indipendente dei testi nelle celle di
   denominazione, identificativo, sede e date. Escludere celle incomplete,
   date incoerenti, più codici e indizi di popolazione contrastanti. Una pagina
   senza tabella, un’altra intestazione o un cambio della griglia interrompono
   il riuso dell’intestazione. Nessuna unione di frammenti.
5. Oltre alle coppie iniziali, solo i 3.160 casi `layout` di Trento e i
   1.739 di Perugia iscritte possono essere riesaminati per una nuova coppia.
   Le dieci intestazioni trovate in ciascun documento consentono di
   verificare le pagine di prosecuzione. I 4.899 casi indicano il perimetro
   di esame. Nessun recupero è acquisito prima della rilettura privata.
6. Cosenza e Parma restano solo diagnostici. Confrontare i segnali di
   popolazione sul testo dei due lettori e contare forme della griglia e
   intestazioni. A Parma verificare gli indizi di elenco telefonico con
   [la regola esistente](../../src/white_list_archive/parsers/legacy_applicant_candidates.py)
   su entrambi i testi. Il nome del file non qualifica il documento.
   Conservare zero righe anche se uno dei due lettori trova etichette fiscali.

## Deposito privato e ripresa

La funzione `audit(store, cases)` opera in sola lettura. Il comando protetto
`PYTHONPATH=src:scripts python scripts/recover_current_holds.py` richiede il
job `review-914` di [National fiscal audit](../../.github/workflows/national-fiscal-audit.yml)
nell’ambiente `evidence-archive`, cronologia completa, dipendenze Python
ordinarie del job e `pdftotext` da `poppler-utils`. Il push su `main` del
repository ufficiale deve recare il marcatore isolato `[retain-52421045221]`
una volta. Lo SHA del push deve coincidere con commit dell’evento,
`GITHUB_SHA`, `HEAD` e `origin/main` al checkout. Nessun contatto con le
amministrazioni, accesso SQL, nuovo calendario o modifica del trasformatore.

Il [deposito immutabile](../../src/white_list_archive/storage/private_observations.py)
riceve solo le coppie confermate con posizione, metodo e impronte di
provenienza. Foglio, pagina, tabella e riga partono da uno. Nei PDF a fasce
la posizione comprende pagina e indice del lettore originale. La prova
fisica è la coppia di rettangoli dei glifi di denominazione e codice, in
millesimi di punto PDF da sinistra e dall’alto, nell’ordine sinistra, alto,
destra, basso. Le griglie riportano anche la posizione dell’intestazione.
Non copiare le altre celle. Nessuna associazione, decisione di edizione o
pubblicazione. Ogni rifiuto resta integro.

L’indirizzo dipende dal contenuto canonico, inclusi metodo versionato e
ricevuta. La revisione eseguita è nel resoconto del job. A parità di metodo,
input e prova, una nuova revisione trova lo stesso oggetto. Cambiamenti
sostanziali del criterio richiedono una nuova versione del metodo. Prima
rileggere il contenuto integrale. Se assente, creare solo con
`IfNoneMatch="*"` e rileggere integralmente. Un riscontro negativo blocca
quel documento e fa fallire il job. Le altre prove indipendenti proseguono.

## Accettazione

Nel solo riepilogo `candidate_recovery_52421045221` verificare i seguenti saldi.

- `verified = reproduced = measured = 13`, `failures = promotions = bindings = 0`.
- `prior = confirmed + disputed = 7959`. Le `disputed` restano sospese.
- `prior_held = additional + unresolved = 5933`. Le `additional` sono
  ulteriori coppie private sugli stessi documenti.
- `retained = confirmed + additional` dopo la rilettura integrale.
  `snapshots + without_agreement = 11`. `reused` è il sottoinsieme dei
  documenti privati già conservati. Una verifica tecnica senza concordanza
  lascia la serie aperta.

In caso di errore esaminare la fase del singolo documento e le impronte
prima della ripresa. Annotare in #765 e #808 solo revisione, tentativo e saldi
aggregati. Evitare righe, indirizzi, coordinate e messaggi privati nei log.
Per ripristinare il solo controllo precedente usare una PR verificata
conservando le prove già ottenute.

Prove locali con documenti sintetici e archivio in memoria.

```sh
PYTHONPATH=src:scripts python -m pytest -q tests/test_recover_current_holds.py \
  tests/test_current_holds.py tests/test_recover_candidate_cells.py
```
