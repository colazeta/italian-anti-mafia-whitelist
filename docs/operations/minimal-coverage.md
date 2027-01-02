# Presenze minimizzate per serie e prove disponibili

Per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759),
[#760](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/760)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764).
Il [controllo](../../scripts/minimal_coverage.py) unisce i gruppi già ammessi al registro,
gli esiti del robot e la [ricevuta fiscale aggregata](minimal-coverage-proof.json).
Produce un prospetto per serie, conservando distinta la data di osservazione
dalla data della fonte. Le righe fisiche escluse prima della selezione,
le quarantene e le denominazioni mancanti nelle schede sono altri insiemi.

## Confronti successivi sulla selezione di Savona del 23 dicembre

Le 5.360 presenze minimizzate di 22 autorità restano conteggiate una volta
sola. Le 19 senza schede ne hanno 3.763 in 29 serie. Oristano, Savona e
Venezia hanno altre 1.597 minimizzate e 921 schede in sei serie. In totale
si tratta di 6.281 presenze su 85.088. Le altre 84 autorità non hanno
minimizzazioni nella selezione. Non sono conteggi di imprese uniche.

Con `--compared` il rapporto conserva la base originaria e verifica la
[prova aggregata](minimal-comparison-proof.json) dei due job protetti del 29
dicembre 2026, prima del controllo dei prefissi di Verona. Il codice impone
le impronte esatte di registro, presenze, schede e minime, le chiavi, l'edizione,
il ruolo e i saldi di ogni serie. Il vecchio conteggio delle sole ricevute
resta in `fiscal`. La [rilettura delle 266](fiscal-receipt-details.md) sostituisce
quel livello di prova in `compared_fiscal`. Le 5.360 hanno dettaglio di
lettura, comprese le formule bloccate e le righe prive di colonna fiscale.
Gli identificativi di queste ultime rimangono assenti.

| Prova | Serie su 35 | Presenze su 5.360 | Primo esito e prossimo controllo |
|---|---:|---:|---|
| [Primo confronto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52433966400/job/162200227218) | 11 | 1.362 | 1.178 coppie letterali isolate, 134 ambigue. Verificare provenienza e semantica dei singoli campi |
| [Serie miste](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52439244077/job/162217903079) | 6 | 1.597 | Riscontro delle 921 schede già ammesse fra 2.518 presenze. Verificare sulle copie originarie le 112 coppie isolate del residuo |
| [Serie rimanenti](access-residue.md) nello stesso job | 18 | 2.401 | 1.183 iscritte e 1.218 domande. Riesaminare il supporto documentale dei 198 casi `source_review` e il perimetro dei 70 `dossier_review` |

La partizione del prospetto riguarda le presenze. Le etichette dei confronti
usano criteri distinti. Non sommare i candidati, non assegnare alle persone i
conteggi di gruppo e non ricostruire i valori oscurati per differenza. Per ogni
serie `comparison` e `comparison_job` identificano la prova, `next_review`
l'azione sul gruppo e `recoverable_cards` resta nullo. Non risulta concessa
alcuna ulteriore autorizzazione. Servono ancora prove puntuali, riscontro di
assenza di doppio conteggio, perimetro e decisione per prodotto. Per il metodo
vedere il [primo confronto](fiscal-minimal-review.md) e le
[serie miste](mixed-access-review.md).

## Base storica del 28 dicembre, prima della rilettura delle sei ricevute

Le grandezze e le priorità della sezione seguente descrivono esclusivamente
il confronto originario, riproducibile anche senza `--compared`.


Il [ciclo del 28 dicembre 2026](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a/qualita.json)
e il [job protetto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52395802387/job/162071534411)
usano la [stessa revisione](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/493953deba81b05bedb43168b60266f1772e3974).
Le impronte di `presenze.json` e `minime.json` vincolano 188 serie di 106 autorità.
Su 85.088 presenze, 79.728 hanno una scheda e 5.360 sono minimizzate.
Queste ultime ricadono in 35 serie documentali. Per le 19 autorità senza
schede sono 3.763. Per Oristano, Savona e Venezia sono 1.597. Le altre
84 autorità non hanno residui nella selezione. Questo saldo non certifica
la completezza delle fonti.

| Verifica prevista al 28 dicembre | Serie su 35 | Presenze su 5.360 | Criterio |
|---|---:|---:|---|
| `check_literal_against_source` | 11 | 1.362 | Controllare sulle copie esatte la colonna, il ruolo, il nome e le possibili ripetizioni |
| `review_fiscal_cells` | 11 | 2.040 | Ripetere i controlli di celle, formule, valori multipli, letture dubbie e campi vuoti sul gruppo intero |
| `replay_receipt` | 6 | 266 | Riprodurre il dettaglio sulla medesima edizione. La sola ricevuta ha un diverso livello di prova |
| `reconcile_partial_access` | 6 | 1.597 | Riscontrare prima il sottoinsieme già ammesso per ciascuna edizione e ruolo |
| `absent_fiscal_column` | 1 | 95 | Le domande di Vicenza non hanno colonna fiscale. Nessun riporto dalle iscritte |

Il primo gruppo comprende le iscritte di La Spezia, le due serie di Latina,
Mantova, Monza e della Brianza e Sondrio, le iscritte di Varese e quelle di
Vicenza. Il [lettore di Vicenza](../../scripts/fiscal_workbooks.py) isola
le domande prive di colonna fiscale. A La Spezia rimangono distinte le
domande coperte dalla sola ricevuta. Per il dettaglio restante in ciascuna
di queste sette autorità, tutte le righe hanno un nome e un solo valore
riconoscibile e formalmente valido nel testo grezzo. Nessun campo strutturato
indipendente conferma l'identità. Partire dalle 65 iscritte di La Spezia
sulla copia originaria. Entrambi i percorsi della Prefettura hanno ora byte
diversi. Tenere separata la valutazione delle nuove versioni.

Il secondo gruppo riguarda Novara, Ragusa, Rieti, Rovigo, Terni, Verona e
Vibo Valentia. Comprende anche righe valide. Le prove per autorità non
consentono di assegnare gli esiti puntuali ai singoli ruoli per differenza.
Nelle tre autorità con schede il dato fiscale vale per l'intera popolazione
verificata. Nessun esito individuale viene attribuito al residuo.

Nelle sole 19 autorità prive di schede, 3.497 presenze hanno dettaglio
e 266 la sola ricevuta. Il dettaglio comprende 3.126 righe con un valore
riconoscibile, 221 con campo irrisolto, 129 senza campo rilevato e 21
trattenute. Fra le 3.126, almeno un valore supera il controllo formale in
3.115 casi. Il [criterio di conferma singola](../../src/white_list_archive/semantic/fiscal_audit.py)
non è raggiunto in alcuno dei 3.497 dettagli. Sul totale delle 22 autorità,
la ripartizione delle sole minimizzate è 5.094 con dettaglio e 266 con ricevuta.

La causa osservabile della minimizzazione è il perimetro documentale
ammesso per la serie. La diagnostica non ricostruisce la ragione personale
di un'omissione. `recoverable_cards` resta nullo. Non è determinabile
quante posizioni supereranno i controlli e la [valutazione di riuso](../publication/valutazione-riuso.md).
Il completamento delle denominazioni sulle schede autorizzate di Savona
lascia invariati i gruppi minimizzati.

## Evidenze degli originali

Il robot riscontra i byte esatti per 31 delle 35 serie, pari a 4.793
presenze minimizzate. Il nuovo prospetto lega le altre quattro serie al
[riesame delle copie](../../scripts/fiscal_remaining.py) svolto dal job protetto.

| Perimetro | Presenze | Prova distinta dal robot |
|---|---:|---|
| Sondrio, due viste | 159 | Il robot non trova le due impronte. Il job verifica i byte grezzi di due letture ordinate sulle sei acquisizioni a catalogo, comprese le pagine di rinvio |
| Ragusa, iscritte | 209 | Il prospetto ricompone l'impronta delle dieci sezioni ordinate e la confronta con la selezione. Il job ha riletto i file |
| Varese, iscritte | 199 | Le 24 acquisizioni comprendono due passaggi sull'indice e sui PDF. La verifica riguarda l'impronta semantica |

Le 567 presenze non aumentano il numero di catture dirette del robot.
La [procedura sulle copie esterne](documentary-depth-2026-12-26.md) e le
[ricevute a catalogo](../../scripts/depth_receipts.json) restano distinte dal
controllo dell'URL corrente. Una variazione di byte non dimostra una variazione
della posizione amministrativa.

## Riproduzione e aggiornamento

Con Python 3.13 dalla radice, usare una cartella temporanea riservata.
Per la verifica storica occorrono i quattro file dello stesso commit di
`robot-state` e i byte di `minime.json` verificati. Se il ref non è locale
recuperare prima la storia di `robot-state`. In assenza di `--minimal` il
comando legge il solo aggregato da Pages, sempre con impronta vincolata.

```bash
set -euo pipefail
umask 077
export PYTHONPATH=src
work=$(mktemp -d)
ref=2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a
for file in qualita.json qualita-stato.txt indicatori.csv state.json
do
  git show "$ref:$file" > "$work/$file"
done
curl -fsS https://colazeta.github.io/italian-anti-mafia-whitelist/data/minime.json > "$work/minime.json"
python scripts/minimal_coverage.py "$work" --minimal "$work/minime.json" > "$work/gruppi.json"
python scripts/minimal_coverage.py "$work" --minimal "$work/minime.json" --csv > "$work/gruppi.csv"
python -m pytest -q tests/test_minimal_coverage.py tests/test_access_audit.py tests/test_fiscal_audit.py tests/test_verify_quality_snapshot.py
```

Il controllo riusa la [verifica del ciclo](../../scripts/verify_quality_snapshot.py)
e ricalcola le evidenze del robot. Con accesso di lettura ad Actions,
finché il log è disponibile, confrontare anche la ricevuta senza salvarlo.

```bash
gh api repos/colazeta/italian-anti-mafia-whitelist/actions/jobs/162071534411/logs |
  python scripts/minimal_coverage.py "$work" --minimal "$work/minime.json" --verify-log > "$work/riscontro.json"
cmp "$work/gruppi.json" "$work/riscontro.json"
```

La ricevuta è valida soltanto per questa prova e per le due impronte.
In caso di variazione verificare l'esito del nuovo job sullo SHA esatto,
controllare i lettori e le celle prive di colonna, riprodurre le righe
aggregate e aggiornare in PR ricevuta, vincoli e test. Se manca una prova
conservare il rapporto storico e sospendere il confronto. Nessuna modifica
ai workflow, al deposito né al sito. Per ritirare la diagnostica basta
una PR di ripristino.

## Riprodurre il secondo confronto

Usare un ciclo contenente i quattro prodotti approvati esatti. Il ciclo
[506e681e](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/506e681e4b7ac85ac57ede4c2845612c982216d1)
è un riferimento compatibile. Le date del robot, dei riscontri sul sito e delle
verifiche protette sono distinte.

```bash
ref=506e681e4b7ac85ac57ede4c2845612c982216d1
mkdir "$work/secondo"
for file in state.json qualita.json qualita-stato.txt indicatori.csv; do
    git show "$ref:$file" > "$work/secondo/$file"
done
python scripts/minimal_coverage.py "$work/secondo" --minimal "$work/minime.json" --compared > "$work/confronto.json"
python scripts/minimal_coverage.py "$work/secondo" --minimal "$work/minime.json" --compared --csv > "$work/confronto.csv"
```

Per ripetere anche il controllo dei job, passare su standard input le sole
righe di checkout e le righe aggregate richieste dal log di ciascun job,
senza conservare altri dati. `--verify-comparison-job first` controlla il
primo job, `--verify-comparison-job remaining` il secondo. Entrambe le opzioni
includono `--compared` e devono produrre lo stesso JSON. Righe duplicate,
provenienza diversa, misure parziali o revisione cambiata fermano il confronto.
I log Actions possono scadere. La prova conservata vincola i due saldi
aggregati al relativo commit senza riprodurre le osservazioni private.
