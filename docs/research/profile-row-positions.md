# Dai profili di pagina alle prove di riga e di geometria · #723

L’[audit sulle copie conservate](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52425402240/job/162171544877)
ha misurato 13.274 osservazioni con la sola pagina su 74.505 nella selezione
storica `public-data-51875676598-1`. I sette profili di questo controllo
ne comprendono 2.277. Il [lettore privato](../../scripts/fiscal_page_profiles.py)
fissa le impronte del documento e dell’intera serie nel registro selezionato.
La tabella indica i denominatori su cui cercare prove più precise.

| Serie | Data di riferimento | Pagine | Osservazioni | Prova cercata |
|---|---|---:|---:|---|
| [Asti](../sources/asti-operational-check-2026-09-10.md), domande | 2026-08-03 | 6 | 17 | Riga di tabella |
| [L’Aquila](../sources/laquila-operational-check-2026-09-18.md), domande | 2026-09-11 | 46 | 276 | Riga di tabella |
| L’Aquila, iscritte | 2026-09-11 | 24 | 419 | Riga di tabella |
| [Avellino](../sources/avellino-operational-check-2026-09-10.md), domande | 2026-09-01 | 5 | 244 | Riquadro della data di domanda |
| Avellino, iscritte | 2026-09-01 | 9 | 383 | Riquadro della scadenza |
| [Benevento](../sources/benevento-operational-check-2026-09-10.md), domande | 2026-08-31 | 16 | 204 | Riquadro della data di domanda |
| Benevento, iscritte | 2026-08-31 | 64 | 734 | Riquadro della data di iscrizione |

La verifica locale della selezione di `48d8074` ha trovato contenuto univoco
per tutte le 712 osservazioni delle tre serie con griglia e per 1.562 delle
1.565 osservazioni delle altre quattro serie. I duplicati nelle iscritte
di Avellino conservano la pagina. Sono limiti superiori prima della rilettura
privata degli originali. Una geometria incerta può ridurre ancora il saldo.

## Confronto sulla stessa pagina

1. Eseguire il [replay ordinario](../../src/white_list_archive/semantic/locator_replay.py)
   sugli originali conservati e sul registro verificato. Solo per le chiavi
   di `PROFILES` passare il risultato integro a
   `refine(path, cfg, selected, existing)` nello stesso processo privato.
   Il file locale è riletto una volta e verificato prima di aprire il PDF.
2. Controllare per ogni osservazione ambito, data, versione del lettore,
   impronta, selezione completa e prova di pagina. Confrontare per pagina
   l’intero insieme delle righe, incluse le molteplicità. Si riscontrano
   denominazione, sedi, identificativo grezzo, attività, stato, esito e
   date con le trasformazioni del lettore approvato. Restano conservate
   le eccezioni testuali delle scadenze. Nessuna correzione di campi.
3. Collegare un riscontro soltanto se il contenuto è univoco nell’intera
   serie e la pagina coincide. Non usare l’ordinale per assegnare righe o
   geometrie. Una discordanza dei dati, del numero di occorrenze o della
   pagina, o una coordinata assegnata due volte, invalida la nuova prova.
4. Mantenere `precision=page` e la prova precedente in caso di contenuto
   ripetuto o geometria incerta. In caso di successo variano soltanto
   `precision`, `positions` e `rule`.

| Precisione | Regola | Lettura |
|---|---|---|
| `row` | `profile-table-row-v1` | `pN:tM:rK` conta pagina, tabella e riga restituita dalla griglia pdfplumber a partire da uno. La numerazione include intestazioni, righe vuote e righe escluse. |
| `geometry` | `profile-date-anchor-v1` | `pN:xX0-X1:yY0-Y1` ad Avellino e `pN:tM:xX0-X1:yY0-Y1` a Benevento. Riquadro effettivo della data, in millesimi di punto PDF arrotondati, con origine in alto a sinistra. |

La geometria individua il testo della data nella fascia verificata. Non
dimostra i bordi di una riga di tabella o le coordinate delle altre celle.
La data deve ricadere interamente nella sua colonna e nella fascia verticale,
senza testo estraneo nella cella. A Benevento l’ancora deve appartenere
a una sola tabella. Non usare la suddivisione automatica in righe dove
la griglia accorpa più osservazioni. Le iscritte di Asti appartengono
a un altro lettore con gruppi settoriali e restano escluse.

## Criteri di accettazione e ripresa

Eseguire `pytest -q tests/test_fiscal_page_profiles.py tests/test_locator_replay.py`.
Le prove locali usano PDF vettoriali sintetici. Per ciascuna serie verificata
nel controllo protetto, la somma di pagine residue, righe e geometrie deve
coincidere con il denominatore iniziale a pagina. Ogni miglioramento di
precisione sostituisce una pagina. Il totale delle osservazioni resta invariato.
Mantenere righe e geometrie separate anche nel prospetto nazionale.

Registrare in #723 e #808 soltanto revisione, run, tentativo e saldi
aggregati. Nessun dato di riga, indirizzo o coordinata nei log. Se manca
una prova, conservare l’ultimo esito verificato e qualificare il nuovo come
non verificato. Controllare le impronte, il profilo e il motivo del blocco
prima di riprovare, senza nuove acquisizioni. Nessun aggiornamento del
registro, delle identità o del sito. Per ripristinare il solo controllo
precedente usare una PR verificata, conservando i risultati ottenuti.
