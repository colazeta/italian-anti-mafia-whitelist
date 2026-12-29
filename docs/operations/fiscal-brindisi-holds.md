# Brindisi del 23 dicembre, verifica dei campi sospesi · #225

Il [confronto protetto 52445610937-1](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52445610937/job/162238989115)
ha controllato entrambe le popolazioni su `a547c3e3713e286560a085988c4a97ecba6affb3`.
Ha riconciliato 188 serie con 186 invariate. Il [metodo della prova](fiscal-successor-trials.md)
distingue la completezza delle schede, la confrontabilità dei campi e il controllo nazionale.

| Popolazione | Presenze del 18 dicembre | Prova del 23 dicembre | Esito registrato |
|---|---:|---:|---|
| Iscritte e rinnovi o aggiornamenti | 418 | 418 | Proiezione e confronto incompleti, conflitto da riesaminare |
| Domande | 30 | 32 | Proiettate 32 su 32, confronto completo e controllo dei conflitti superato |

Le 845 righe settoriali del primo PDF contribuiscono alle 418 osservazioni.
Il saldo delle domande non identifica nuovi soggetti. La [decisione sui conteggi](edition-progress/brindisi-2026-12-23.json)
resta limitata ai prodotti indicati. Le schede selezionate del 18 dicembre e le
eccezioni documentali di quella versione rimangono invariate. I valori oscurati
nella prova restano oscurati.

## Quale causa si può isolare

Con le condizioni di ingresso verificate da
[`_project`](../../scripts/fiscal_successor_trials.py) una presenza può
mancare dalla proiezione soltanto al controllo della denominazione letterale,
incluso il blocco dei riferimenti al rappresentante, o della fedeltà delle
date. La validità del codice, la scelta della forma societaria e le sezioni
non eliminano proposte in quel passaggio. Una violazione strutturale avrebbe
interrotto l'intero confronto. Il controllo nazionale avviene dopo e ha già
segnalato una divergenza. Anche se la fonte confermasse ogni campo, occorrerebbe
ancora una decisione sulla presentazione e un esame del conflitto nazionale.

Il [diagnostico](../../scripts/fiscal_brindisi_holds.py) verifica se il
contenuto che incontra questi vincoli è riproducibile anche nelle celle del
PDF. L'esito reale richiede una nuova lettura protetta. Le prove sintetiche
verificano il metodo, senza identificare il campo o la causa concreta di una
posizione della fonte.

## Prova vincolata

1. Confermare la revisione della prima prova e l'identità dei lettori
   pertinenti. Usare il selettore `public-data-51875676598-1` e gli otto
   prodotti del confronto precedente. Riusare `_trial`, `_products` e
   `_replay` per verificare la configurazione, le ricevute, i due originali
   e la [prova nazionale](../sources/brindisi-2026-12-23-d37d5716b57cc29a.md).
   L'interfaccia del deposito espone soltanto `get_object` e `read_verified`.
   Trattiene in memoria i byte verificati delle iscritte per la seconda lettura.
2. Richiedere l'impronta canonica
   `4841a617c83d78e23cd0c46a53cdab50d1675a5b1caa22eed62e3d8085772f0e`
   sui sette campi già oscurati restituiti da `_assess` nel job originario.
   Il confronto riguarda l'intero risultato. Non consultare né stimare
   le frequenze riservate. Qualsiasi variazione richiede il riesame della prova.
3. Verificare nuovamente entrambe le impronte delle osservazioni. Sul PDF
   delle iscritte di 2.487.931 byte il lettore di dicembre restituisce,
   separatamente dai dati, i riferimenti di pagina, griglia, sezione e
   rettangoli. Riconciliare tutte le 856 righe su 40 pagine, comprese dieci
   intestazioni e una riga vuota. Ogni contributo settoriale deve avere
   un riferimento fisico distinto, nell'ordine delle sezioni già osservato.
   Una stessa denominazione non collega due posizioni.
4. Sulle celle di denominazione, campo fiscale, iscrizione e scadenza
   confrontare il testo della griglia pdfplumber con le parole di PyMuPDF
   nelle stesse coordinate. Verificare il calendario delle date grezze e
   la loro corrispondenza con i valori letti. Preservare zeri, segni e
   maiuscole. Una colonna condivisa o una parola a cavallo di un confine
   richiede una verifica del perimetro.
5. Applicare alle singole osservazioni il predicato congiunto della prova
   iniziale. Conservare solo l'esito più prudente fra tutti i contributi
   delle osservazioni sospese. Nessun conteggio, elenco o impronta per
   campo, posizione o eccezione. Nessuna trascrizione correttiva, integrazione
   da altri ruoli o assegnazione dal 18 dicembre.

## Lettura del risultato e ripresa

La riga `Brindisi holds` contiene soltanto riferimenti di prova, denominatori
già documentati, indicatori fissi e un esito qualitativo. Con
`status=diagnosed` leggere `review` secondo la tabella, in ordine di priorità.

| Esito | Verifica da proseguire |
|---|---|
| `boundary_review` | Confermare i confini esclusivi della cella e della riga. |
| `text_review` | Controllare i segni, le ancore documentali o la corrispondenza delle date nelle letture originali. |
| `spacing_review` | Riesaminare la segmentazione. La coincidenza dopo rimozione degli spazi non consente di riscrivere il valore. |
| `policy_review` | I campi delle osservazioni sospese concordano nelle due letture dopo la consueta normalizzazione degli spazi. Riesaminare il vincolo di presentazione sul testo integrale della sola edizione corrente. |

`listed_projection` e `national_conflict` rimangono `held` in tutti i casi.
Le proposte aggiuntive, le eccezioni trasferite, le scritture, le
approvazioni e le pubblicazioni rimangono a zero. La seconda lettura usa
la geometria del primo motore. Un accordo testuale non prova l'identità
di un'impresa né l'autorizzazione al riuso.

Gli esiti `held_inputs`, `held_products`, `held_replay`, `held_prior_comparison`,
`held_locations` e `held_second_reader` identificano la fase non riprodotta.
Correggere il prerequisito e riprendere sugli stessi ingressi. Non
sostituire il PDF o la ricevuta e non ricavare informazioni dalle uscite
parziali. Nessun documento, estratto, coordinata, dettaglio di eccezione
o segreto deve passare nei log o negli artefatti.

## Esecuzione

Il passaggio previsto usa il job fiscale `review-914` nell'ambiente
`evidence-archive`, solo per un push sul ramo main del repository ufficiale
con il marcatore isolato `[brindisi-holds]` una volta sul commit integrato.
Prima dell'accesso riservato usare i [prerequisiti della prima prova](fiscal-successor-trials.md#prerequisiti-e-confini-della-prova-aggiuntiva),
la cronologia completa, gli stessi otto file in `$RUNNER_TEMP/selected` e
`PyMuPDF==1.26.6`. La revisione del checkout deve coincidere con quella
dell'evento. Il comando è
`PYTHONPATH=src:scripts python scripts/fiscal_brindisi_holds.py`.
L'API è `run(store, path)` con il percorso di `registry.json`. Non occorrono
connessioni SQL o nuove interrogazioni alle Prefetture.

Per la verifica locale in Python 3.13 con dati sintetici eseguire

```sh
python -m pytest -q tests/test_fiscal_brindisi_holds.py tests/test_fiscal_successor_trials.py \
  tests/test_brindisi_fiscal.py tests/test_fiscal_name_evidence.py
```

Per ritirare il controllo rimuovere con PR verificata il nuovo ingresso
e il modulo dedicato. Le prove, i lettori precedenti e le decisioni per
prodotto restano disponibili.
