# Confronto delle quattro serie PDF oltre 180 pagine

La [coda del 29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52419509270/job/162151557056)
indica 21 coppie per 42 delle 142 serie dell'archivio selezionato. Il registro
delle presenze usa 188 serie. Le due popolazioni si sovrappongono. Prima di
istruire una sostituzione controllare il prodotto interessato come descritto
nelle [code operative](operational-queues.md).

Il [censimento protetto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52418353699/job/162147787218)
ha riconosciuto i ruoli delle coppie sulla revisione robot
`2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a`. Fra le otto coppie in
`review_dates_or_contents`, quattro serie hanno confronto `unverified`.
Ognuno dei quattro PDF precedenti supera già il limite ordinario di 180
pagine, anche prima della lettura della nuova versione. Possono esistere
ulteriori ostacoli nella lettura privata.

| Serie | Pagine nell'originale precedente | Byte precedenti | Byte candidati | Presenze selezionate alla verifica |
|---|---:|---:|---:|---:|
| Viterbo, iscritte | 237 | 684.901 | 736.229 | 237 |
| Perugia, iscritte | 225 | 2.291.838 | 2.213.800 | 1.020 |
| Perugia, domande | 187 | 1.925.053 | 1.878.756 | 1.243 |
| Barletta-Andria-Trani, iscritte | 211 | 1.949.183 | 2.008.878 | 493 |

Le 2.993 presenze quantificano le quattro serie già selezionate. Il nuovo
conteggio è sconosciuto. Le tre coppie, inclusi i due documenti complementari
che hanno già un confronto, rappresentano 3.097 presenze nel medesimo
registro. Le domande di Perugia e le iscritte di Viterbo coincidono con due
ricevute della [coorte delle quarantene](automatic-candidate-extraction.md).
Il confronto non risolve il rifiuto del lettore delle celle.

## Riproduzione

Con la cronologia necessaria di main e robot-state, dalla radice del
repository in Python 3.13 si possono verificare gli otto riferimenti
nell'indice senza accesso a servizi esterni.

```sh
PYTHONPATH=src:scripts python -c '
from paired_edition_alignment import PINS, frozen_inputs
jobs = frozen_inputs()
assert jobs.keys() == PINS.keys()
print(len(jobs), sum(x["state"]["byte_size"] for pair in jobs.values() for x in pair))
'
python -m pytest -q tests/test_paired_edition_alignment.py tests/test_replacement_evidence.py
```

L'indice atteso identifica quattro confronti e 13.688.638 byte dichiarati.
Il [modulo](../../scripts/paired_edition_alignment.py) controlla le coorti
già registrate, le due popolazioni, il registro, la pagina e le ricevute
della rilevazione congelata. La corrispondenza dei metadati non prova la
disponibilità degli originali nel deposito.

Solo nel processo protetto su main, con il deposito in lettura e Poppler
disponibile, invocare `paired_edition_alignment.run(store)`. Non stampare
i valori intermedi né le eccezioni. Il risultato contiene esclusivamente
contatori, revisione, serie ed esiti. Si riusano le verifiche di catalogo,
manifesto immutabile e byte per entrambe le versioni. Il processo figlio
accetta solo le otto impronte e dimensioni fissate. Legge al massimo 300
pagine per PDF. Restano invariati i limiti di formato, byte, testo e numero
minimo di token del confronto ordinario.

- `index_unverified`, `prior_unverified`, `candidate_unverified` e
  `comparison_unverified` individuano la fase da riprendere sulla stessa
  ricevuta. Conservare gli esiti delle altre serie.
- `completed_reads` conta le doppie letture terminate anche in caso di
  disaccordo. Le pagine prive di testo o con differenze fra PDFium e
  Poppler nel conteggio di ciascun token di undici cifre mantengono il
  confronto in `unverified`. Non pubblicare il testo né i token.
- Con letture concordi, `different_tokens` segnala soltanto una differenza
  documentale. Una coincidenza, una diversa frequenza o un campione
  insufficiente non dimostrano l'equivalenza delle tabelle. I token non
  identificano automaticamente un'impresa o una partita IVA.
- `margin_review` indica una segnalazione su almeno un margine della nuova
  versione. Confrontare le etichette delle pagine ufficiali e i margini
  delle fonti. Occorrono comunque la verifica delle date e dei ruoli,
  l'aggancio di acquisizione, il confronto fisico e una decisione distinta
  per ogni prodotto. Un nuovo stato dei robot non eredita la prova.

Il controllo non modifica lettori ordinari, code, prodotti o decisioni.
Nessuna data amministrativa, identità o nuova edizione è dedotta dal solo
confronto. La mancata osservazione non indica una cancellazione.

### Esecuzione controllata

La richiesta esplicita `[compare-52418353699]` sul commit integrato in main
attiva nel job fiscale `review-914` la modalità `--alignment` del
[comando di verifica](../../scripts/review_current_holds.py).
Controllare l'installazione di Poppler prima dell'accesso al deposito.
Richiedere `completed_reads = 4`, `approvals = 0` e `publications = 0`.
Anche con esecuzione riuscita esaminare per ciascuna serie il disaccordo
fra i lettori. Un errore tecnico restituisce uno stato di uscita negativo.
Preservare la revisione e le misure già ottenute per la ripresa.
