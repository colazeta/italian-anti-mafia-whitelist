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

## Milano. Quale copia è stata effettivamente ritrovata

La [rilettura del 29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52459156371/job/162283577192)
sul merge di #1046 è fallita. Ha verificato 203 dei 204 oggetti diretti
(139.633.792 byte), le 166 ricevute delle tre autorità con tabelle
ripartite per settore e 187 delle 188 serie. Per `milano-combined`
l'esito era `bytes_unverified`. Quel messaggio copriva anche errori
temporanei, autorizzazioni e difformità del contenuto.

Il [controllo mirato](../../scripts/fiscal_milano_recovery.py) distingue
le copie con cinque richieste ai rispettivi oggetti nel deposito privato.
Il piano delle impronte e delle dimensioni è vincolato a
`6be8877294c830206b5449e8e1cfaf18f92c87b928ff351b7e5a8811643f8a38`.
Non si consulta la pagina mutabile e non si elenca il contenuto del deposito.

| Chiave nella prova | Byte richiesti | Significato |
|---|---:|---|
| `selected` | 968.796 | [21 settembre](../sources/milano-source-transition-2026-09-21-fe508.md), osservazione selezionata, 2.611 presenze e 4.205 righe settoriali |
| `registered` | 561.865 | Riscontro coevo sulle sole 1.464 posizioni diverse dalle istanze pendenti |
| `sep22` | 971.247 | [Versione successiva](../../src/white_list_archive/acquisition/historical_object_audit.py), separata dalla selezione |
| `sep27` | 972.493 | Prima acquisizione visibile nell'indice fissato per questa prova |
| `current` | 992.522 | Ultima acquisizione dell'indice, 29 dicembre alle 00:49:05 UTC |

Per le ultime due si rilegge anche la ricevuta con manifesto immutabile.
Verificare origine, URL richiesto e risolto, risposta, identità della
cattura, impronta, dimensione e tutti i campi disponibili nell'indice.
I campi nulli del riferimento di settembre rimangono tali. Mai sostituire
un'acquisizione o la data con un riscontro vicino. La ricevuta può
essere valida anche quando il contenuto non viene recuperato. In quel
caso la combinazione rimane incompleta.

### Accettazione della diagnosi e azione successiva

- `verified` riguarda il singolo oggetto vincolato o la singola ricevuta.
- `key_not_found` richiede la risposta esatta `NoSuchKey` e HTTP 404
  su `GetObject`. Vale per quella chiave e quella lettura. Non esclude
  che una copia si trovi in un altro archivio.
- Per `access_denied` verificare i permessi di lettura già previsti.
  Per `transport` o `unavailable` controllare il servizio e attendere
  evidenze di un ripristino prima di riprovare. Per `integrity_hold`
  fermare il riuso e confrontare indice, ricevuta e oggetto nel deposito.
  Non sovrascrivere l'originale e non aggiornare le impronte per superare
  il controllo.
- Una diagnosi riuscita richiede un esito determinato anche sui tre
  ingressi anteriori al primo riferimento dell'indice, e la verifica
  positiva di oggetti e ricevute per entrambi i riferimenti nell'indice.
  Il [confronto in ambiente separato](milano-changes.md) deve riprodurre
  la selezione pubblica e controllare tutti gli ingressi ritrovati. Se
  manca `selected`, il confronto con le edizioni successive riguarda
  il registro esportato. Rimane aperto il recupero dei byte di settembre.
- Questa diagnosi non alimenta il numeratore della rilettura nazionale.
  Per passare da 187 a 188 occorrono la copia esatta, la nuova prova
  nazionale completa e la verifica indipendente del suo riepilogo.

### Esecuzione controllata

Usare un unico push attendibile su `main` con `[milano-recovery]`,
senza `[original-evidence]`. Il job `review-914` già esistente ripristina
prima il registro pubblico su manifest verificato e usa le sole credenziali
di lettura previste per `evidence-archive`. L'indice è quello della prova
nazionale. Il programma rifiuta commit, repository, rami o marcatori
diversi, passa al lettore soltanto byte con impronta e dimensione esatte,
senza credenziali d'ambiente, e rimuove i temporanei. Cercare
`Milano original` nel job e controllare entrambi i livelli del riepilogo.
Nessuna rettifica, promozione, pubblicazione o scrittura nel deposito.
Per il ritiro usare una PR che rimuova la chiamata e la sua preparazione.

```bash
PYTHONPATH=src:scripts pytest -q tests/test_fiscal_milano_recovery.py tests/test_fiscal_milano_changes.py tests/test_fiscal_originals.py tests/test_current_holds.py
```
