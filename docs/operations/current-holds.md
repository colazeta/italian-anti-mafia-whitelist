# Verifica dei 13 rifiuti del 29 dicembre 2026

Riferimenti [#225](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225),
[#765](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/765) e
[procedura ordinaria](automatic-candidate-extraction.md). La prova riguarda
solo il [tentativo 52421045221-1](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52421045221/attempts/1).
Il trasformatore risulta fallito. Codice `04fa147cfc248882edd99177442c2d353bc51614`,
robot `506e681e4b7ac85ac57ede4c2845612c982216d1`.

## Popolazione

Dalle 47 riletture verificate nei riepiloghi, 23 esiti sono riusi. Comprendono
15 letture positive, sette rifiuti preesistenti e un allegato da esaminare.
I 24 nuovi tentativi comprendono 11 estrazioni private (4.048 righe) e
13 rifiuti (11 autorità, 12 serie ipotizzate, 13 impronte distinte). Le
2.141 righe sospese nelle griglie dei successi hanno un altro denominatore.
Nessuno dei 13 documenti ha la stessa impronta dei 14 rifiuti del tentativo
52385071265-1 o dei sette nuovi del 52393971951-1. I due rifiuti di Udine
riguardano documenti distinti della stessa serie.

| Partizione e job | Candidati | Letture | Nuovi tentativi, indici da zero | Indici dei nuovi rifiuti |
|---|---:|---:|---|---|
| [0](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52421045221/job/162157141905) | 629 | 12 | 2, 4, 6, 8, 10, 11 | 2, 4, 10 |
| [1](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52421045221/job/162157141952) | 218 | 12 | 0, 2, 4, 5, 6, 11 | 0, 2, 5, 6 |
| [2](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52421045221/job/162157142053) | 331 | 7 | 0, 2, 3, 4, 5, 6 | 0, 2, 4, 5, 6 |
| [3](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52421045221/job/162157142020) | 213 | 16 | 2, 5, 11, 13, 14, 15 | 15 |

Per riprodurre le ipotesi, usare `python research/candidate_balance.py 52421045221 1`.
Dai riepiloghi `transform_triage` della corsia `unbound` prendere le serie
raggruppate per autorità, popolazione e lettore, i motivi e i conteggi.
Per ogni partizione di N letture l’ultima è il sesto tentativo. Enumerare
le combinazioni di cinque indici fra i primi N−1 e riprodurre
`candidate_extract._scheduled_jobs` alla data UTC congelata, incrementando
i contatori di coda solo negli indici di tentativo. Fra 462, 462, 6 e
3.003 combinazioni rispettivamente, una per partizione rispetta insieme
le quattro letture correnti e due storiche nuove, le autorità tentate, i
profili dei nuovi successi, le molteplicità dei nuovi rifiuti e la presenza
dei rifiuti riusati nelle letture restanti.

`scripts/review_current_holds.py` ricontrolla l’impronta delle 47 chiavi
ordinate con ID della cattura, coda e ruolo nel tentativo. Sono obiettivi
di lettura. Solo una ricevuta integra e coerente con la finestra del job
può confermare la corrispondenza privata.

## Cause ed evidenze

| Fase | Documenti | Controllo |
|---|---:|---|
| Lettore registrato | 1 | Sassari rifiuta la configurazione senza data. Verificare le celle fisiche con il lettore di #1001 |
| Intestazione PDF | 8 | Trento e le due Udine superano il limite ordinario di 2.500.000 byte. Perugia domande supera 150 pagine. Verificare anche Perugia iscritte, Viterbo e Roma domande, Avellino iscritte |
| Intestazione XLSX | 2 | Controllare le celle letterali e i titoli di Firenze iscritte e Fermo domande senza usare valori di formula |
| Contratto di uscita | 2 | Verificare il rifiuto per lotto vuoto su Cosenza e Parma, contando anche pagine di testo e immagini |

Il job della partizione 2 ha già riscontrato il PDF di Perugia domande da
1.910.724 byte sul pin di novembre. Le 187 pagine contengono 186 tabelle e
1.300 righe di sette celle. La verifica ripete quel profilo, richiede indizi
di popolazione su ogni pagina, l’intestazione iniziale e, per ogni coppia,
sede e data nella stessa riga. L’ipotesi di Perugia iscritte appartiene a
un’altra versione completa. Non costruire una coppia di edizione da questi
due rifiuti.

Il profilo Fermo della partizione 0 sugli stessi 76.612 byte rileva 230
righe nel corpo, di cui una vuota, 160 con il solo ordinale, 68 candidate e
una fuori contratto per formula. La lettura della cache rimane diagnostica.
Il conteggio delle coppie non certifica le 69 righe condizionali.

## Esecuzione e lettura

Per il solo controllo locale eseguire `pytest -q tests/test_current_holds.py`.
Con gli oggetti Git congelati disponibili è possibile anche verificare il
numero dei soli obiettivi con
`PYTHONPATH=src:scripts python -c 'import review_current_holds as h; print(len(h.cohort()))'`.
Il risultato atteso è 13. Non stampare il contenuto del gruppo.

Per la lettura riservata usare il job protetto esistente, con cronologia dei
due riferimenti, dipendenze di pubblicazione e deposito e `pdftotext` per
Cosenza. Il comando è `PYTHONPATH=src:scripts python scripts/review_current_holds.py`.
L’accesso è limitato a metadati,
ricevute e contenuti già conservati. Ogni caso richiede istante di deposito,
revisione, stato, fase ed errore esatti, conferma del manifesto e della
cattura, dimensioni e SHA-256 dell’originale. Le sole chiavi del deposito
non dimostrano l’istante del tentativo.

- `verified` conta le ricevute e gli originali confermati.
- `reproduced` conta i rifiuti riprodotti dai lettori sugli stessi byte.
- `measured` conta le seconde letture con esito misurabile, anche a zero.
  Richiedere tutti e tre i valori pari a 13 e `writes=promotions=0`.
- `pairs` conta coppie letterali denominazione e identificativo con controllo
  formale e ancoraggio fisico. `held` misura gli ancoraggi respinti nel
  singolo documento. Pagine senza coppie, tabelle assenti, frammenti,
  ripetizioni per settore e ambiguità di ruolo richiedono ancora esame.
  Nessuna stima di imprese o posizioni amministrative deriva dai conteggi.
- `receipt_or_original`, `reader` e `unconfirmed_layout` lasciano sospeso
  il singolo caso. Conservare il riepilogo anche in caso di esito negativo
  e riprendere solo dopo la verifica della causa.

I limiti locali di 8.000.000 byte e 400 pagine riguardano il secondo esame
delle sole impronte congelate. Restano invariati limiti ordinari, code,
chiavi di riuso, selettori e decisioni. Nessun campo individuale esce dal
processo. Nessuna quarantena viene rimossa. Per il ripristino basta
ritirare il collegamento al lettore tramite PR e conservare le prove pregresse.

## Ripresa protetta

Nel workflow fiscale esistente il job `review-914` esegue
`scripts/review_current_holds.py` soltanto al push della revisione integrata
su main con `[review-52421045221]`. L'ambiente `evidence-archive` usa le sole
letture già previste, con cronologia completa, ripristino delle ricevute e
verifica degli originali. Nessun calendario né interrogazione degli enti.
Richiedere `candidate_review_52421045221` con 13 verifiche, riproduzioni e
misure, nessuna scrittura o promozione. Una misura di celle non ammette
una posizione. In caso di scarto mantenere anche gli esiti delle altre
ricevute. Riesaminare il codice corrispondente alla fase che si è fermata
prima di chiedere il medesimo controllo con una nuova revisione.

Il [confronto delle quattro serie lunghe](paired-edition-alignment.md) è una
misura indipendente. Anche se richieste sul medesimo push, le due prove
usano processi distinti e riportano separatamente esiti e scarti. Il
[recupero Word](word-candidate-review.md) riguarda un altro tentativo e un
altro job. Nessun contatore si somma fra questi tre perimetri.
