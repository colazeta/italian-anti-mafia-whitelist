# Metodi di lettura e prossima azione per autorità

La [cronologia](series-freshness.md) e il [riscontro nazionale](codex-transition.md)
possono associare il lettore della singola serie, la coda operativa
[#225](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225)
e i [tempi di riscontro per prodotto](product-timings.md). Il risultato è
un prospetto locale aggregato. Nessuna riga individuale viene esportata.
I controlli non eseguono nuovi prelievi dalle amministrazioni né operazioni SQL.

## Lettori e perimetro documentale

Il [riscontro dei lettori](../../research/series_readers.py) con
`--readers` mantiene l'indicatore originario `lettore_configurato`, che
riguarda una corrispondenza diretta con il catalogo pilota. La nuova
colonna `lettore_selezione` riguarda invece la selezione di presenze
dell'[audit degli originali](selected-originals.md). Le due misure si
sovrappongono. La seconda controlla l'impronta nazionale, la serie, il
registro, il ruolo, l'indirizzo, la versione e la base di calcolo. Rifiuta
una modifica del selettore o due nomi di funzione incompatibili. Una nuova
selezione richiede il riesame delle corrispondenze prima di abilitare l'opzione.

Per le configurazioni iniziali, le sostituzioni adottate e le prove
parziali si verificano modulo e funzione disponibili per il lettore.
Quando il documento fornisce soltanto la prova di una prima osservazione,
il metodo è il controllo originale di censimento o il controllo specifico
sul documento o sul gruppo di documenti. Queste ultime due classi restano
esterne al conteggio degli estrattori configurati. Un riscontro parziale
non attesta l'estrazione completa.

Per riprodurre il risultato usare il commit di analisi. `modulo_lettore`,
`funzione_lettore` e `sha256_modulo_lettore` descrivono il codice
esaminato localmente. La sua disponibilità non attesta la sua esecuzione
storica né quella delle dipendenze. `prova_lettore` indica la configurazione
o il criterio. `righe_attese_configurazione` e `scarto_documentato`
permettono di ricondurre le differenze alle intestazioni escluse e ai
perimetri documentali parziali. Non dedurre perdite di righe da una
differenza di perimetro. Consultare le ripartizioni e i limiti in
`riepilogo.md`, `indicatori.json` e nei dettagli del cruscotto.

## Ricevuta per una preparazione riuscita

Usare la radice del progetto, Python 3.13 con le dipendenze di AGENTS e
una cartella privata esterna al repository. Acquisire i file dello stesso
ciclo robot come nella [procedura nazionale](codex-transition.md). Salvare
anche lo SHA del ramo corrispondente in `ref`. Verificare su GitHub il job
`reconcile` di **White List operational queues** avviato dopo il push su
main di **Reviewed edition preparation**. Il comando usa solo `gh api` con
lettura di Actions. Non inserire token nella riga di comando.

```sh
PYTHONPATH=src python research/queue_receipt.py "$SNAPSHOT" "$JOB_ID" "$PRIVATE/queue.json"
PYTHONPATH=src python research/national_readback.py "$SNAPSHOT" "$PRIVATE/riscontro" \
  --readers --queue "$PRIVATE/queue.json" --jobs "$PRIVATE/product-jobs.ndjson"
```

La raccolta riconosce unicamente un job terminato con successo, dopo la
preparazione riuscita, nello stesso repository e sulla stessa revisione.
Rifiuta un nuovo tentativo attribuito a quello precedente, un'altra
revisione di checkout o dei robot, una modalità di attesa, un'operazione
di distribuzione e contatori non riproducibili. Verificare l'esito separato
dei workflow interessati. La ricevuta non certifica la riuscita di altri job.

Se il client non può leggere il log originale, usare `--reviewed-log PERCORSO`
con la copia esaminata del medesimo job, completa delle righe di riscontro
con orario UTC. Si possono togliere righe estranee e colonne diverse da
quelle ammesse dal [riduttore](../../research/queue_receipt.py). Non
aggiungere valori, righe o orari mancanti. Il riduttore ricontrolla sul
servizio i metadati dei run e del job anche in questo caso. La provenienza
di un estratto locale rimane responsabilità del revisore. Conservare log e
copie parziali fuori dal repository, senza pubblicarli. Se il riscontro è
incompleto omettere `--queue` e segnalarlo.

## Riproduzione e interpretazione

Il [controllo della coda](../../research/queue_readback.py) richiede
esattamente un'azione per coppia autorità e registro del catalogo pilota e
una per ciascuna altra autorità. Gli ambiti esterni al pilota possono avere
presenze pubbliche. L'azione proviene dal job, non è una nuova lettura
dell'originale. Si ricostruiscono le età dalle prime acquisizioni complete
delle esatte impronte dei due ruoli, le uscite rispetto alla coda di
riferimento, i percorsi per prodotto e i saldi di avanzamento con i dati
di coorte e le decisioni in Git. La coda viene ordinata prima di ricevere
il dettaglio sulla verifica fisica. Per ricalcolare l'ordine si risale
alla fase originaria per le sole azioni successive di quella verifica.
Anche senza `--jobs`, una ripresa di prova deve corrispondere al file
versionato per la stessa autorità e lo stesso registro, alle due impronte
per ruolo e ai vincoli di popolazione. La presenza di quella prova da sola
non dà credito di validazione né di pubblicazione.

`azioni.csv` conserva separati il registro amministrativo e l'esito
del prodotto integrale, delle schede e degli aggregati. L'età è in ore
intere dalla scoperta completa. Il filtro del cruscotto conta autorità con
almeno una coppia in attesa da 48 ore. Gli indicatori contano invece coppie.
Una coppia fuori dalla coda per controllo incompleto non vale come consegna.
Gli intervalli con le ricevute dei job usano gli orari dei singoli passaggi.
La validabilità non si deduce dal termine di un job. Non attribuire
d'ufficio ritardi alle amministrazioni o all'archivio.

In caso di errore conservare la ricevuta precedente separatamente. Per
escludere soltanto questi moduli omettere i relativi argomenti e usare una
nuova directory di uscita. Nessun aggiornamento dello stato robot o di Pages.

```sh
PYTHONPATH=src python -m pytest -q tests/test_series_readers.py tests/test_queue_readback.py \
  tests/test_product_timings.py tests/test_national_readback.py tests/test_series_freshness.py
```
