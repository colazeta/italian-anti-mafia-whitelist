# Udine, riesame delle 363 discordanze del 29 dicembre · #765

La [prova di #1030](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52442121810/job/162227469908)
su `4789db4be166315479740e8d7f208ad9ee79bdcd` ha conservato 12.037 coppie
sui [13 rifiuti originari](current-hold-recovery.md). Dei 416 casi discordanti
363 riguardano due documenti distinti con la stessa ipotesi di serie. La
[prima misura](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52429719113/job/162185863926)
fissa gli ancoraggi da riscontrare. Gli indici di ricerca partono da zero.

| Partizione e indice | Pagine | Coppie iniziali | Già riscontrate | Discordanti | Sospensioni iniziali |
|---|---:|---:|---:|---:|---:|
| 2.4 | 66 | 1.460 | 1.278 | 182 | 9 |
| 2.5 | 64 | 1.423 | 1.242 | 181 | 8 |
| Totale | 130 | 2.883 | 2.520 | 363 | 17 |

Nella prova precedente nessun confronto tra rettangoli ammissibili ha superato
la tolleranza di tre punti PDF. Nessuna pagina aveva dimensioni discordanti.
Resta da misurare perché alcune firme mancavano già prima di quel confronto.
Il [lettore di Udine](../../src/white_list_archive/parsers/udine_positioned.py)
ricerca un identificativo fra le parole della fascia. Il [riscontro del 29 dicembre](../../scripts/recover_current_holds.py)
richiede una sola parola in tutta la fascia. Questa fascia, da 490 a 605 punti,
interseca la colonna secondaria e quella delle date. Anche il raggruppamento
verticale delle parole della denominazione cambia fra le due letture.
Queste differenze danno ipotesi verificabili. Solo il job protetto può
stabilirne la frequenza sugli originali.

## Metodo di controllo

Il [riesame in sola lettura](../../scripts/fiscal_udine_grid.py) ricostruisce
le 47 chiavi e i 13 rifiuti di `52421045221-1`. Legge esclusivamente le due
ricevute scelte, i relativi originali e le due prove conservate. Verifica
finestra del job, manifesto, dimensioni, SHA-256, rifiuto riprodotto e
impronta dell’intero profilo iniziale. Ripete il confronto di #1030,
ricostruisce il contenuto canonico dei due oggetti e ne verifica impronta
e rilettura integrale. L’assenza di una prova o uno scarto bloccano
l’intero risultato. Nessun recupero pregresso viene sostituito.

Le due estrazioni di pdfplumber e Poppler servono anche alla verifica più
stretta sulle sole 363 posizioni discordanti. Per ogni posizione il primo
ostacolo osservato distingue firma ripetuta, interferenze nella fascia
primaria, ordine delle parole, ancoraggio Poppler assente o ambiguo, codice
differente, interferenze nella seconda fascia, spaziatura o testo differente.
Gli altri casi restano classificati come ambigui o esclusi dai filtri.

1. Ricostruire separatamente ancoraggi, titoli di sezione e limiti di riga.
   L’indice entro pagina lega la prima lettura alla sua origine. Cercare
   nell’altra lettura una sola corrispondenza fisica, univoca in entrambi i
   versi entro tre punti. Escludere firme duplicate, parole riutilizzate,
   rettangoli ripetuti o sovrapposti tra campi adiacenti.
2. Richiedere la stessa denominazione nell’ordine del lettore originale,
   la stessa sede, un solo codice letterale formalmente valido e due
   date concordanti, valide e in ordine. Un’ulteriore parola nella fascia
   è ammissibile solo se coincide con una delle date oppure con un trattino
   interamente nella colonna secondaria. Richiedere un distacco di almeno tre
   punti dal codice e il riscontro del segno o della data in tutte le letture.
3. Per ciascun campo esigere sovrapposizione e scarto massimo di tre punti
   per ogni bordo fra i due lettori. Rileggere con PDFium i rettangoli
   completi di entrambi. Solo il testo esatto, con il trattamento degli spazi
   già usato nella prima estrazione, permette l’esito `exact`. Se Poppler
   differisce per sola spaziatura e PDFium conferma i testi originari su
   entrambi i gruppi di rettangoli, `spacing_only` resta sospeso. Nessuna
   ricostruzione di identificativi, correzione di testo o unione di righe.

Restano invariati i limiti ordinari di 2.500.000 byte e 150 pagine e quelli
diagnostici di 8.000.000 byte e 400 pagine sugli originali vincolati. Nessun
esame delle altre 53 discordanze o delle 1.439 sospensioni iniziali residue,
comprese le 17 di Udine. L’unità è l’occorrenza fisica. Rimangono da provare
separatamente identità, tipo fiscale, edizione e appartenenza alla serie.

## Esecuzione e lettura

`run(store)` richiede il deposito riservato in lettura. Il comando
`PYTHONPATH=src:scripts python scripts/fiscal_udine_grid.py` verifica il
push del repository ufficiale su `main`, il marcatore isolato `[udine-grid]`
una sola volta, il job `review-914` e l’uguaglianza tra evento, `GITHUB_SHA`,
`HEAD` e `origin/main`. Servono cronologia completa, dipendenze ordinarie
del job e `pdftotext`. Nessuna visita alle fonti o operazione SQL.

Il solo riepilogo `udine_grid_52421045221` indica la revisione, la prova
precedente e un’impronta unica delle 363 misure, legata a entrambe le prove.
Il controllo richiede `previous_verified = 2520`, `original_holds = 17`
e `inspected = 363`. `majority_cause` indica il primo ostacolo comune
a più della metà dei casi oppure resta nullo. `breakdown` riporta il primo
ostacolo e, per i casi pendenti, anche il motivo della nuova esclusione.

`exact + pending = 363`. Se un esito conta da uno a nove casi, entrambi
i saldi restano nulli e il riepilogo espone solo le cause riunite. Ogni
gruppo piccolo confluisce in `pooled`, insieme a un secondo gruppo se
il residuo fosse inferiore a dieci. Nessun dettaglio per pagina, posizione
o singola persona. `writes = promotions = bindings = approvals = 0`.
I riscontri aggiuntivi rimangono in memoria e non aumentano le 12.037
coppie conservate. Un errore produce `unavailable` e stato di uscita 1.

Per la ripresa verificare le due prove originarie e ripetere sullo stesso
perimetro. Per il ripristino rimuovere soltanto il controllo aggiuntivo
tramite PR verificata. In #765 e #808 registrare solo revisioni, job e
saldi aggregati. Prove locali con PDF sintetici e archivio in memoria.

```sh
PYTHONPATH=src:scripts python -m pytest -q tests/test_fiscal_udine_grid.py \
  tests/test_recover_current_holds.py tests/test_current_holds.py \
  tests/test_recover_candidate_cells.py tests/test_udine_parser_semantics.py
```
