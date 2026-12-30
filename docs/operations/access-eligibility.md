# Perimetro riservato per la decisione sulla consultabilità

Per [#760](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/760).
Il [confronto #1045](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52457763356/job/162279026778)
sulla revisione `21021d7828d1399881e9101d812ba785771a653c` ha misurato
**43 osservazioni su 1.178 coppie isolate** per `also_explicit_status`.
Sono comprese nelle 1.362 presenze documentali del
[dossier precedente](access-candidates.md). Il controllo della soglia
riguardava un insieme più ampio. A parità dei conteggi nazionali la
sottrazione delle sole 43 può lasciare un piccolo gruppo o un piccolo
residuo. L'esito sul perimetro ristretto richiede una nuova prova protetta.

## Quesito per il titolare

Se l'intero perimetro supera la prova, valutare in privato l'utilità di
una **consultazione puntuale** che faciliti il reperimento della fonte
datata rispetto ai conteggi e al rinvio diretto già disponibili. Lasciare
invariata la consultazione se questi ultimi bastano.

| Aspetto | Confine del riesame |
|---|---|
| Unità e regola | Esattamente le osservazioni che soddisfano la misura precedente sulle stesse copie e sulla stessa selezione. Una ripetizione fisica fra sezioni pesa una sola volta. Nessuna deduzione su identità, continuità o posizione attuale. |
| Campi da motivare singolarmente | Denominazione letterale integrale, autorità, ruolo documentale, giorno qualificato come osservazione e URL ufficiale della selezione. Il collegamento può aprire l'intero documento con ulteriori informazioni o contenuti cambiati nel tempo. |
| Esclusioni | Lo stato esplicito è un requisito interno. Escludere stato individuale, date individuali, numeri fiscali, recapiti, sedi, note, sezioni, coordinate, collegamenti fra elenchi e cronologie personali. |
| Beneficio e rischi | Rendere riconoscibile la fonte di una presenza. Una denominazione può contenere dati personali, un'omonimia può danneggiare la reputazione e il collegamento datato può essere frainteso come attestazione corrente. Riesaminare ogni caso prima di decidere. |
| Canali | La prova resta interna. Nessuna facoltà di pubblicare pagine, aggiornare l'indice, consentire ricerca nazionale, creare file, download o API, indicizzare nei motori o assegnare licenze. Valutare separatamente i canali e la reale replicabilità, compresi i dati caricati dal browser. |

La proposta richiede un controllo del titolare sulle esatte fonti e
versioni. Applicare i [criteri di riuso](../publication/criteri-riuso.md)
e la [valutazione riservata](../publication/valutazione-riuso.md).
Documentare responsabilità, condizioni della fonte e diritti, finalità,
necessità, base giuridica ed eventuale bilanciamento, trasparenza, impatto,
destinatari, copie e durata. Nessuna decisione precedente si estende alle
43 osservazioni. La rilevazione resta separata da un'eventuale decisione
successiva sul prodotto esatto.

**Segnalazioni e correzioni rimangono da verificare.** Il job non consulta
la corrispondenza privata né controlla la disponibilità attuale della
fonte. Prima di ogni decisione verificare il recapito del titolare e
riscontrare in privato ritiri, rettifiche, limitazioni, opposizioni e
richieste pendenti. In caso di dubbio sospendere l'esame congiunto.
Definire chi riceve e risponde, la limitazione tempestiva, la rettifica
sulle copie e sugli indici, l'avviso ai destinatari ove dovuto, il controllo
online e la prova che il ripristino non reintroduca il dato. Un cambiamento
di fonte o perimetro richiede un nuovo confronto. Evitare segnalazioni e
dettagli individuali in issue, artefatti e log.

## Unica esecuzione protetta

Sul solo push verificato su `main` usare insieme, una sola volta,
`[access-sources] [access-candidates] [access-eligibility]`.
Il job `protected-pairs` riutilizza i controlli di
[Access candidates](access-candidates.md) e le 38 copie già verificate.
L'[integrazione](../../src/white_list_archive/semantic/brescia_replay.py)
richiede la prova aggiuntiva con un dizionario vuoto.

```python
eligibility = {}
report, candidates = fiscal_access_candidates.run(
    source, path, current, supplement, eligibility=eligibility
)
```

1. Conservare integralmente le verifiche di `report` e `candidates`. Le
   impronte SHA-256 dei rapporti aggregati con chiavi ordinate e separatori
   compatti sono `ce1f678345fd66a4fa8e6b75036c7da46395c1e1c226b2d94561c859cbbe4fd3`
   e `6339b59096d629a122ae057c8e6fe772550aa23824bf25dbbd62a9759c1b9419`.
   Nessuna impronta sulle righe del sottoinsieme.
2. Il [controllo](../../scripts/fiscal_access_eligibility.py) riusa in
   memoria le osservazioni fisiche positive. Confronta l'appartenenza
   esatta con i requisiti sui 1.178 riscontri e con la coppia letterale
   nella serie del supplemento. Conserva i veti nazionali e dell'indice,
   le ricevute, i due controlli del nome, le posizioni distinte, il ruolo,
   le date qualificate e il collegamento. Non associa per ordine. Controlla
   sostituzioni, correzioni strutturali e decisioni documentali codificate.
   Il test sul repository controlla separatamente le decisioni per edizione
   e i riferimenti espliciti nei documenti JSON di approvazione.
3. Per ogni serie ricontrollare la soglia di dieci sul gruppo e sul residuo
   positivo rispetto alla cella documentale, alle coppie isolate, al gruppo
   privato precedente e a quello con i riscontri documentali e di stato.
   Proteggere le differenze anche sulle serie già oscurate. Verificare che
   i saldi restino 1.362 e 85.088. Una possibile indicazione di ritiro o
   limitazione nella denominazione sospende l'intero perimetro. Il filtro
   lessicale può sbagliare e non dimostra l'assenza di controversie.
4. Richiedere `fiscal_access_eligibility.complete(eligibility)`. Solo se
   vero registrare l'oggetto chiuso. Se falso bloccare la prova aggiuntiva
   comunicando soltanto `held`. Rivedere le impronte e i saldi in ambiente
   protetto. Nessuna nuova lettura, proiezione, scrittura o approvazione.

Con `status=compared`, `checked=43` e `isolated=1178`, `technical_scope=whole`
consente di sottoporre l'intera proposta al riesame privato.
`technical_scope=null` trattiene la proposta in blocco, senza localizzare
la causa né ritagliare un gruppo alternativo. Entrambi sono esiti completi.
`rights_review`, `decision_only_cards` e `recoverable_cards` restano `null`,
`writes=0` e `publication_approved=false`. La prova non cambia le 79.728
schede e le 5.360 presenze minimizzate. Per disattivarla omettere il
parametro facoltativo e il relativo controllo mantenendo i due precedenti.

Prova locale con osservazioni sintetiche e metadati pubblici

```bash
PYTHONPATH=src python -m pytest -q tests/test_fiscal_access_eligibility.py tests/test_fiscal_access_candidates.py tests/test_fiscal_access_sources.py tests/test_fiscal_minimal_review.py tests/test_fiscal_access_dossier.py
```

## Conservazione della proiezione esatta

Dopo la [prova integrale #1054](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52477773532/job/162344609496)
il mandato del 29 dicembre 2026 consente di procedere alla pubblicazione
nei limiti del riesame e delle salvaguardie. Per vincolare il prodotto
agli stessi riscontri aggiungere una sola volta `[access-projection]` ai
tre marcatori, senza altri marcatori, sul push integrato in `main`.

Solo dopo tutte le verifiche e con `technical_scope=whole` il job usa
le stesse osservazioni in memoria. Ciascuna combinazione di autorità,
ruolo, giorno e URL deve identificare una sola delle 188 selezioni.
Conserva i quattro campi con la denominazione integrale, ordinando per
codifica canonica e mantenendo le molteplicità. L'oggetto privato segue
il percorso per contenuto delle osservazioni. La scrittura condizionata
e la rilettura integrale rendono ripetibile la consegna anche in caso
di concorrenza. Esigere `status=retained_private`, conteggio 43, byte,
SHA-256 del solo insieme e zero pubblicazioni. Non divulgare singoli
riscontri o partizioni. Un esito diverso sospende l'intero trasferimento.

L'oggetto resta separato dal sito. Prima della distribuzione servono
una valutazione di riuso per il prodotto e il canale esatti, la verifica
riservata delle segnalazioni e il vincolo alla ricevuta dell'intero
prodotto. Per fermare la conservazione omettere il quarto marcatore.
Un ripristino del codice non rimuove una copia riservata già scritta.
