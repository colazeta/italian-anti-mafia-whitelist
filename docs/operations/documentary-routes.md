# Controlli sulle 2.421 presenze documentali

La [prova v2](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/53013394000/job/164148510799)
ha isolato 2.421 occorrenze su nove serie. Il confronto riguarda la stessa
selezione di 85.088 presenze e 188 serie. Le denominazioni riconosciute
dal filtro societario (872) e le conferme fiscali singole (1.901) possono
riguardare le stesse righe. Le quantità misurano occorrenze, anche quando
un'impresa compare più volte.

| Autorità | Presenze | Consultabili | Da verificare |
|---|---:|---:|---:|
| Venezia | 1.750 | 662 | 1.088 |
| Terni | 383 | 0 | 383 |
| Savona | 466 | 134 | 332 |
| Vicenza | 360 | 38 | 322 |
| Rovigo | 327 | 31 | 296 |
| Totale | 3.286 | 865 | 2.421 |

## Riproduzione

Usare una sola volta il marcatore isolato `[documentary-routes]` nel
messaggio di integrazione su main. Il job esistente `protected-pairs`
dell'audit fiscale opera nell'ambiente evidence-archive. Riusa la lettura
nazionale, verifica la versione dell'indice e le pagine di consultazione
e confronta tutti i byte della ricostruzione con la ricevuta v2 conservata.
Il confronto si arresta se cambiano la selezione, i saldi o le prove.
Una nuova edizione richiede una nuova verifica del perimetro.
Ripetere solo se cambia una prova o si corregge il programma.

Per le verifiche sintetiche eseguire
`pytest -q tests/test_fiscal_documentary_routes.py tests/test_fiscal_documentary_recovery.py`.

## Come leggere il risultato

Ciascuna delle due distribuzioni copre le stesse 2.421 occorrenze. Leggerle
separatamente. La prima verifica in sospeso determina la categoria.

1. `source_hold`, `field_review` e `name_review` riguardano rispettivamente
   le eccezioni di lettura, il campo fiscale e il filtro sulla denominazione.
2. `visible_overlap` indica un possibile riscontro nei prodotti consultabili.
   `national_overlap` segnala più occorrenze del numero, della denominazione
   normalizzata o del nome senza forma societaria. Controllare le fonti
   prima di collegare due posizioni. Le varianti servono solo a sospendere
   il confronto. Conservare grafia, zeri iniziali, ruolo e stato originali.
3. `privacy_review` richiede il riesame della denominazione integrale.
4. Per la consultazione separata, `physical_review` richiede la verifica
   indipendente delle celle, del ruolo, della data e delle soglie di gruppo.
   Per l'indice societario verificare anche la forma del campo fiscale
   (`index_field_review`), lo stato attestato (`status_review`) e il resto
   della proiezione (`projection_review`). `index_review` riunisce i casi
   quando il dettaglio rivelerebbe un gruppo piccolo.

Il log contiene solo aggregati nazionali. `pooled_review` comprende anche
una categoria complementare. L'intersezione `both_flags` si mostra solo
se tutte e quattro le combinazioni contano almeno dieci occorrenze.
Il controllo opera in memoria e non genera schede. Restano necessari i
controlli di riuso e le decisioni sul prodotto e sulla versione esatta.
La [decisione su Savona](../publication/societa/supplements/savona-2026-12-23.md)
riguarda le schede già ammesse. Per le altre serie valgono i limiti delle
[decisioni documentali](../publication/consultazione/2026-12-30-celle.md).
In caso di regressione ripristinare il codice con una PR di revert,
conservando la ricevuta v2 e gli originali.
