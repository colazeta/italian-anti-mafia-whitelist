# Riscontro delle date in otto serie PDF · #225

Il [censimento del 29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52418353699/job/162147787218)
ha segnalato quattro elenchi di iscritte con `review_dates`. La
[rilettura nella partizione 0](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52421045221/job/162157141905)
e la [coda successiva](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52422393547/job/162161297653)
conservano le otto impronte e i segnali per ruolo. L'esito complessivo del
tentativo 52421045221-1 è negativo. Le [13 quarantene](current-holds.md)
richiedono una verifica distinta. In particolare il PDF delle domande di
Roma in posizione 1.5 ha un'altra impronta rispetto al candidato in esame.

| Autorità e riscontro precedente | Presenze selezionate, iscritte | Presenze selezionate, domande | Pagine PDF selezionate, iscritte + domande | Segnale sulle domande candidate |
|---|---:|---:|---:|---|
| [L'Aquila](../sources/laquila-operational-check-2026-09-18.md) | 419 | 276 | 24 + 46 | `no_explicit_date` |
| [Asti](../sources/asti-operational-check-2026-09-10.md) | 284 | 17 | 39 + 6 | `label_only` |
| [Benevento](../sources/benevento-operational-check-2026-09-10.md) | 734 | 204 | 64 + 16 | `no_explicit_date` |
| [Roma](../sources/roma-operational-check-2026-09-15.md) | 2.169 | 2.259 | 168 + 142 | `no_explicit_date` |
| **Totale** | **3.606** | **2.756** | **505** | |

Le 6.362 presenze si riferiscono alle edizioni già selezionate al momento del
controllo. Rimangono da misurare le righe candidate. Per le otto serie
`different_tokens` segnala una differenza documentale. Da questo dato
non si ricavano imprese distinte, iscrizioni, cancellazioni o validità.

## Che cosa controllare

- **L'Aquila.** Il riferimento precedente dell'11 settembre è documentato
  sulla pagina comune. Tenere separato il suo aggiornamento dai titoli dei
  due allegati. Se manca un giorno documentale, occorre esaminare la prova
  di collegamento di ciascuna edizione alla pagina e la politica di datazione.
- **Asti.** Il 3 agosto era indicato per ciascun ruolo. Verificare se il
  segnale del 15 dicembre sull'etichetta delle domande trova un riscontro
  indipendente nelle iscritte. Controllare se il vecchio lettore ha trovato
  note di rinnovo o due vere date discordanti. Conservare il conflitto.
- **Benevento.** Il precedente riporta «iscritte al giorno 31 agosto 2026»
  e «richiedenti iscrizione al giorno 31 agosto 2026» su due pagine aggiornate
  il 1° settembre. Sulle formule storiche il lettore ordinario restituisce
  rispettivamente ambiguità e nessun giorno. Verificare la dicitura completa
  di ogni collegamento visibile e il calendario. Limitare `al_giorno` ai
  due titoli documentati e al rispettivo ruolo.
- **Roma.** Il 14 settembre era stampato con l'ora a piè di pagina.
  Verificare con pdfplumber e Poppler che ogni pagina di ogni versione
  presenti una sola data vicina all'unico orologio della fascia inferiore.
  Sono ammessi scarti fra data e ora entro il 15% della larghezza e il 2,5%
  dell'altezza. La posizione della data su tutte le pagine e nei due lettori
  deve rimanere entro l'1,5% in orizzontale e l'1% in verticale. Richiedere
  il giorno già documentato nell'originale selezionato e un valore unico
  nel candidato. Il confronto non stabilisce la data di pubblicazione.

## Riproduzione senza deposito

Il [diagnostico](../../scripts/fiscal_pdf_dates.py) usa il codice congelato
`04fa147cfc248882edd99177442c2d353bc51614`, lo stato dei robot
`506e681e4b7ac85ac57ede4c2845612c982216d1` e le coorti del
[21](edition-cohorts/2026-12-21.json) e [25 dicembre](edition-cohorts/2026-12-25.json).
Il selettore del censimento è `public-data-51875676598-1`. Per ogni ruolo
si fissano il riferimento selezionato, le pagine e l'impronta SHA-256
della sequenza ordinata di terne URL, dimensione e SHA-256 per pagina,
PDF selezionato e PDF candidato, serializzata in JSON ASCII compatto.

Con la cronologia necessaria di main e robot-state, Python 3.13, ambiente
di sviluppo e `pdftotext` eseguire dalla radice del repository

```sh
PYTHONPATH=src:scripts python -c '
from fiscal_pdf_dates import PINS, frozen_inputs
jobs = frozen_inputs()
assert jobs.keys() == PINS.keys()
sizes = {e["state"]["capture_id"]:e["state"]["byte_size"] for job in jobs.values() for e in job}
assert (len(jobs), len(sizes), sum(sizes.values())) == (8, 22, 10743023)
'
python -m pytest -q tests/test_fiscal_pdf_dates.py tests/test_replacement_evidence.py
```

Le 22 ricevute indicizzate corrispondono a sei pagine HTML e sedici PDF.
Le due pagine comuni si contano una volta ciascuna. I 10.743.023 byte
dichiarati nell'indice restano da verificare nel deposito. Le prove locali
usano HTML e PDF sintetici.

## Lettura protetta e ripresa

L'ingresso previsto per il job fiscale `review-914` richiede un push su
main del repository ufficiale e il marcatore isolato `[pdf-dates]` una volta
sola sul commit integrato. Verificare prima la disponibilità di Poppler.
Usare solo l'ambiente esistente `evidence-archive` con accesso in lettura.
Dopo l'eventuale collegamento del job, il comando è
`PYTHONPATH=src:scripts python scripts/fiscal_pdf_dates.py`.
Non avviare altre acquisizioni per completare un ingresso mancante.

Il processo principale rilegge catalogo, manifesto immutabile, ricevuta e
byte. Un figlio per autorità, privo delle variabili del deposito, verifica
di nuovo le impronte e limita la lettura a 180 pagine per PDF. PDFium
riproduce il [controllo ordinario](lettura-date-edizioni.md) sulle prime
sei e ultime quattro righe. Le righe ambigue sono contate una sola volta
per pagina, anche se ricadono in entrambe le fasce. Il riscontro delle note conserva la posizione di ogni riga
e le altre indicazioni di data. Due lettori indipendenti confrontano titoli
e date nelle fasce superiore del 16% e inferiore del 12%. La data della
pagina web, la cattura, il nome del file e le date di riga non alimentano
la data del documento.

Leggere solo `pdf_dates_review`. Una misura completa richiede `verified=22`,
`measured=8`, otto confronti `different_tokens` e la riproduzione dei segnali
originari, incluso il 15 dicembre per le domande di Asti. Una pagina
priva di testo lascia incompleta la misura. Controllare che `dates_assigned`, `approvals`, `publications`,
`archive_writes` e `quarantine_changes` rimangano tutti a zero.

- `blocked` localizza la fase interrotta. Riesaminare l'indice, la pagina,
  il PDF selezionato, il candidato o il confronto sulla stessa ricevuta.
  Un errore sulla pagina comune blocca entrambi i ruoli. Conservare le
  misure delle altre autorità.
- `original_signal` separa l'ambiguità dell'etichetta, del margine o di
  entrambi dal conflitto di due giorni espliciti. `ambiguous_lines` e
  `status_lines` misurano le righe segnalate e quelle compatibili con note
  di stato. `label_reading`, `dated_margins`, `clock_dates` e `page_update`
  tengono distinti gli indizi. Il riconoscimento di un titolo è parziale.
  Nessun titolo riconosciuto lascia aperta la verifica di ruolo.
- Per `relation` esaminare prima i disaccordi dei lettori o le pagine vuote,
  i titoli di altro ruolo, i problemi sulla base selezionata e ogni margine
  irrisolto. `later` indica soltanto un giorno successivo al riferimento
  selezionato ed entro la rilevazione del 29 dicembre. Anche un conflitto
  riprodotto correttamente può dare una misura completa.
- `role_dates` confronta i soli giorni univoci nel processo isolato. Segnala
  concordanza, differenza, disponibilità per un solo ruolo, nessuno o
  confronto parziale. Nessun giorno passa da una popolazione all'altra.

Conservare nel riscontro solo revisione, esiti e contatori. Nessun originale,
valore di riga, coordinata, estratto, identificativo di ricevuta o eccezione
del deposito va nei log. Anche con otto misure complete rimangono da decidere
separatamente data, contenuti, vincoli del lettore, perimetro di riuso e
ammissione per ciascun prodotto. Il controllo lascia invariati i dati
persistenti. Per ritirarlo è sufficiente rimuovere l'ingresso e il modulo
tramite una PR verificata.
