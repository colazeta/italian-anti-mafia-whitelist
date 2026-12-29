# Localizzazione delle osservazioni storiche oltre la singola pagina

Per [#723](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/723)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764).
Il [primo riscontro in archivio](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52425402240/job/162171544877)
ha lasciato 13.274 osservazioni con la sola pagina su 74.505 dello storico.
La [verifica](../../scripts/fiscal_row_precision.py) rilegge 25 PDF su
23.476.769 byte. Fra le 13.378 osservazioni di quelle serie, 104 domande
di Genova hanno già una riga di griglia e vanno preservate integralmente.

| Famiglia | Serie | Da riesaminare | Evidenza richiesta |
|---|---:|---:|---|
| [Profili di pagina](profile-row-positions.md) | 7 | 2.277 | Riga oppure rettangolo di una data |
| [Griglie e sezioni](grid-row-positions.md) | 8 | 2.101 | Tutte le righe settoriali o le etichette concordanti |
| Napoli | 2 | 4.830 | Progressivo stampato e valori, con indicazione delle eccezioni riesaminate |
| Ancona e Pesaro e Urbino | 2 | 1.061 | Numero della tabella, intestazioni incluse nel riferimento di riga |
| Cagliari e Agrigento | 2 | 906 | Riga di griglia delle domande o delle iscritte |
| Cosenza e Forlì Cesena | 2 | 2.083 | Area misurata sul primo frammento di testo del blocco |
| Genova e Gorizia | 2 | 16 | Due griglie più un termine intermedio o un solo identificativo isolato |
| Totale | 25 | 13.274 | Denominatore della prova |

La [terza famiglia di lettori](../../scripts/fiscal_row_anchors.py) considera
le copie con la stessa impronta del registro originale. Il confronto
usa i valori delle celle e la stessa pagina, conserva le ripetizioni e
vieta il criterio della sola successione dei record. Le occorrenze con
firma non univoca restano a pagina. A Napoli è il numero **stampato**
nell'originale a distinguere anche due proiezioni uguali. Le correzioni
approvate in precedenza rimangono riconoscibili dalla regola applicata.
Per Ancona una riparazione tra celle adiacenti mantiene il solo
riferimento di pagina finché le coordinate non sono provate.
Il riferimento di blocco o di riga non certifica ogni singolo campo.

Le pagine, tabelle e righe sono numerate da uno, incluse intestazioni e
righe bianche. `p3:t2:r5` denota la quinta riga della seconda griglia
della terza pagina. Le coordinate `p3:x1000-2500:y500-2000` sono in
millesimi di punto PDF, da sinistra e dall'alto. Una localizzazione composta
può richiedere più ancore su una o più pagine. Il credito è per osservazione.
Il risultato di base è immutabile. Cambiano solo precisione, regola e
coordinate di una copia in memoria. I campi `parser` e `version` indicano
il lettore della selezione iniziale. La versione della regola aggiuntiva
e lo SHA del codice eseguito identificano la rilettura.

## Riproduzione

Richiedere `[row-precision]` sul messaggio del merge autorizzato nel
consueto job `protected-pairs`. Usare soltanto la selezione bloccata
`c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7`
e il deposito già configurato. La rilettura aggiuntiva richiede solo i
permessi in lettura delle copie verificate in `evidence-archive`. Non
genera nuove richieste alle amministrazioni. Il processo di elaborazione
riceve solo una cartella temporanea protetta, il registro e le variabili
indispensabili agli eseguibili. Sono attivi al massimo due lettori e un
limite di dieci minuti. Nessun file privato è caricato come artefatto.

Su una copia privata locale con i PDF già nominati secondo SHA-256,
lo stesso Python 3.13, pdfplumber 0.11.9 e Poppler si esegue dalla radice

```sh
PYTHONPATH=src:scripts python scripts/fiscal_row_precision.py /private/registry.json /private/originals
python -m pytest -ra tests/test_fiscal_row_*.py tests/test_fiscal_page_profiles.py tests/test_fiscal_grid_anchors.py tests/test_national_readback.py
```

Per ciascuna serie confrontare `mapping_sha256`, impronta dell'intera
mappa locale indicizzata dal localizzatore del record e codificata in
JSON UTF-8 compatto con chiavi ordinate. Conservare solo i saldi pubblicabili,
le impronte e i riferimenti alla prova. In caso di discordanza riesaminare
lo stadio riportato. Ripartire dai medesimi input senza cancellare la
precedente lettura. Una serie interrotta non attribuisce crediti alle altre.

Richiedere 25 riscontri su 25, 104 righe invariate e quadratura delle 13.274
tra `rows`, `geometry` e `remaining_pages`. Una coordinata incompleta mantiene
il record a pagina. Il [cruscotto](../../research/national_readback.py)
accetta la prova facoltativa `kind=refinement` solo insieme alla misura
`semantic` della stessa selezione. Usare lo stesso involucro della prova
`archive` con `result` ricavato da `Row precision` del job verificato.
Nessuna variazione al numero delle presenze, al registro o alla pubblicabilità.
Un revert mediante PR rimuove il controllo senza modificare gli originali.
