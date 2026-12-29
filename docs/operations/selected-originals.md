# Disponibilità delle fonti della selezione pubblica

Il [riscontro del robot](national-pipeline-state-and-next-actions.md) cerca
l'impronta di una serie tra le acquisizioni registrate. Il nuovo
[controllo degli originali](../../scripts/fiscal_originals.py) verifica
quello che è effettivamente rileggibile nel deposito primario. Un indice che
riporta una cattura non garantisce da solo la leggibilità dei byte. Un oggetto
letto correttamente per impronta non ricostruisce la ricevuta, l'indirizzo o
la data di acquisizione che mancano nell'indice.

La selezione oggetto di questa prova è la copia di `presenze.json` verificata
sul [rilascio del 29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52448326030/job/162250022990).
Il comando la ricalcola dai file di pubblicazione ammessi e richiede
`3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09`.
Il denominatore è di 188 serie relative a 106 autorità. Due ruoli di una
stessa autorità possono puntare allo stesso documento. Un insieme di più
documenti può invece concorrere a una sola serie.

## Criteri e misure

| Base di approvazione | Serie | Controllo richiesto |
|---|---:|---|
| Byte | 177 | Dimensione e SHA-256 dei byte selezionati. Le due serie di Sondrio richiedono anche le due ricognizioni di catalogo e i rispettivi conteggi. |
| Insieme di documenti | 5 | Verifica di ciascun membro nell'ordine fissato e dell'impronta dell'insieme. Comprende i sette membri di Ferrara, dieci di Pordenone, dieci di Ragusa e due gruppi di Salerno. |
| Contenuto | 6 | Verifica del corpo del documento e dell'impronta del contenuto riprodotto per le due serie di Aosta, Potenza e le due di Taranto. Varese richiede due serie di dieci PDF e i relativi indici. |

- Per **183 serie** il piano verifica 207 riferimenti a 204 oggetti distinti.
  Tre oggetti condivisi tra ruoli a Biella, Mantova e Monza e della Brianza
  vengono richiesti una sola volta. Il piano fissa 140.602.588 byte e il
  digest dell'elenco ordinato delle coppie di impronta e dimensione.
  Una dimensione incompatibile o una nuova selezione fermano la prova
  prima del primo accesso al deposito.
- Di questi 204 oggetti, 192 ottengono il limite di lettura dalle ricevute
  nell'indice [506e681](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/506e681e4b7ac85ac57ede4c2845612c982216d1).
  Dieci usano il contratto di Ragusa. Due si basano sui controlli di
  [Lodi](../sources/lodi-operational-check-2026-09-27.md) e
  [Milano](../sources/milano-source-transition-2026-09-21-fe508.md).
  L'impronta candidata proviene sempre dalla selezione o da un componente
  già ammesso per quella stessa versione.
- Per le **cinque serie rimanenti** i confronti di
  [Salerno, Sondrio e Varese](documentary-depth-2026-12-26.md) richiedono
  136, 6 e 24 ricevute rispettivamente, comprese le pagine di navigazione e
  i riscontri ripetuti. Il controllo riutilizza la ricostruzione dell'ordine
  delle richieste senza interpellare i siti. Questi 166 riscontri non sono
  166 documenti unici. Non sommarli ai 204 oggetti.
- La correzione di due intestazioni a Pordenone resta applicata esclusivamente
  alla versione autorizzata. Le 401 righe della selezione storica corrispondono
  a 399 presenze del registro corrente.

## Riproduzione

Dalla radice di un clone con la revisione di `robot-state` già disponibile,
controllare il piano senza richiamare servizi esterni.

```sh
PYTHONPATH=src:scripts python - <<'PY'
import fiscal_originals as f
pairs, sizes = f.plan(f.selection(), f._configs(), f._sizes(f._index()))
contract = f.digest(f.json.dumps(sorted(sizes.items()), separators=(",", ":")).encode())
assert contract == f.OBJECT_PLAN
print(len(pairs), sum(map(len, pairs.values())), len(sizes), sum(sizes.values()))
PY
pytest -q tests/test_fiscal_originals.py
```

Per una nuova verifica dei byte sulla stessa selezione usare una sola volta
il marcatore isolato `[original-evidence]` nel messaggio del push autorizzato
su main. Si applicano i vincoli del job `review-914` in
[National fiscal audit](../../.github/workflows/national-fiscal-audit.yml).
Non è un controllo periodico. Le credenziali esistenti di `evidence-archive`
restano nel processo di lettura. I lettori che analizzano il contenuto girano
in processi separati senza credenziali. Il controllo non scrive sul deposito,
non elenca chiavi, non usa SQL, non contatta le amministrazioni e non produce
artefatti con dati individuali.

Conservare il riepilogo `Selected originals`, il riferimento al job e il
commit. `direct_objects` e `verified_direct` contano oggetti distinti nel
primo gruppo, `direct_bytes` solo i byte verificati, `paired_receipts`
interi gruppi di catalogo riprodotti. `by_basis` conta le sole serie
verificate. `held` mantiene l'elenco delle serie non dimostrate con la
classe di impedimento. Un errore di lettura o impronta, di riproduzione
semantica o di catalogo conserva gli altri esiti e provoca un esito negativo.
Ripetere solo a causa identificata e risolta. Un esito negativo non dimostra
che l'originale sia andato perduto. Il controllo non certifica un backup
indipendente, la completezza dell'estrazione o la pubblicabilità delle righe.

Per il ripristino basta rimuovere con PR il controllo facoltativo e i relativi
filtri. Non occorre ripristinare dati o modificare una selezione pubblicata.

## Uso nel cruscotto

Il [riscontro nazionale](../../research/national_readback.py) accetta una prova
facoltativa `--proof` di tipo `originals`. Verificare su GitHub esecuzione,
tentativo e job `review-914` riuscito su main, SHA e marcatore. Conservare nel
JSON `run`, `attempt`, `job`, `revision`, `checked_at` con fuso orario,
`kind` uguale a `originals`, `conclusion` uguale a `success`, `files` con le
due impronte effettive di `presenze.json` e `registry.json` e `summary` con
l'oggetto integrale dopo `Selected originals`. L'identità delle impronte va
accertata per il commit eseguito. Il file locale da solo non autentica il job.

Il [controllo](../../research/national_evidence.py) accetta unicamente un
riepilogo completo per questa selezione e riscontra ogni serie, registro,
ruolo, base, impronta, territorio e volume. In caso di successo,
`autorita.csv` riporta `serie_rilette` e `serie.csv` riporta
`originale_verificato` con il metodo impiegato. Il cruscotto mostra
separatamente i riscontri del robot e quelli del deposito. Il mancato
riscontro da parte del robot rimane tale anche dopo una rilettura riuscita.
In caso di errore conservare la diagnosi separatamente e non usare la prova
per classificare le serie. Il cruscotto senza questa prova mantiene
invariato lo schema precedente.
