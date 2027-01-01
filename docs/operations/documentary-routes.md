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

## Secondo controllo dei campi

Il marcatore isolato `[documentary-fields]` sul push verificato di main
richiede la stessa ricevuta e la distribuzione completa della
[prima verifica](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/53203578418/job/164756051666).
Un cambiamento blocca il secondo controllo. Il percorso precedente rimane disponibile.

- Su 1.103 nomi si distingue il testo letterale dalle forme riconosciute,
  dalle qualificazioni, dalle società di persone e dai testi da rivedere.
  Nessuna riscrittura o attribuzione di identità.
- Su 645 campi fiscali si distingue l'assenza del campo dal conflitto,
  dalle letture multiple, dai problemi di formato e dai valori presenti
  soltanto nel testo. Si conta la prima causa, senza correggere le cifre.
- Su 61 posizioni si ricontrollano i documenti Word e i fogli di calcolo
  della serie selezionata, con riscontro della coppia letterale e della
  posizione, delle intestazioni e delle date. Sui PDF si verifica solo il
  formato del riferimento fisico nella proiezione già riletta. La verifica
  delle date e del ruolo rimane aperta. Anche per `fields_checked` restano
  da verificare lo stato esplicito, il riuso e le soglie del prodotto.

Ogni dettaglio nazionale in `checks` suddivide una sola categoria precedente.
Le tabelle non vanno sommate ai totali del primo controllo. Nessuna scrittura
su dati, ricevute o prodotti. In caso di errore omettere il marcatore e
riesaminare il vincolo che ha sospeso il controllo prima di riprovare.

## Recupero dei valori e riesame della forma societaria

Sul push verificato di main il solo marcatore `[documentary-literals]` attiva
il controllo. La [prova precedente](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/53206630883/job/164765743392)
fissa tre insiemi disgiunti. La selezione nazionale, la ricevuta v2 e le sette
categorie devono coincidere prima della proiezione. La funzione `project`
restituisce solo in memoria l'originale, il valore derivato, la versione,
il ruolo, i riferimenti fisici e il controllo ancora necessario per ogni riga.
La coppia chiave di fonte e numero progressivo vale solo nella versione
verificata. Il progressivo da solo non costituisce una prova.

| Gruppo | Occorrenze | Significato di `verified` |
|---|---:|---|
| Formato fiscale | 312 | Un solo valore numerico distinto, formalmente valido e attestato nella stessa cella. Restano tutte le ripetizioni e le posizioni dei caratteri. Nessuna assegnazione a CF o IVA. |
| Spaziatura | 164 | Denominazione riscontrata e normalizzata soltanto negli spazi interni o esterni alla stessa cella. |
| Forma letterale | 417 | Forma concorde fra i lettori della denominazione. Il nome trattenuto resta tale. |

Le regole operano su campi, indipendentemente dal territorio. I lettori
specifici devono prima dimostrare la posizione. Per i PDF si riusa la doppia
lettura dello stesso ciclo sui riferimenti univoci dell'intera serie.
Per i fogli si verificano XML e griglia, tutti i membri di ogni gruppo e
le celle escluse. Per Word si usa l'allineamento integrale dei due lettori
senza colmare il salto di riga. I ruoli sono separati.

`held` indica una prova di campo insufficiente. I motivi successivi alla
verifica di campo includono possibili sovrapposizioni visibili o nazionali,
tutela dei nomi e riesame semantico. Le sovrapposizioni non sono fusioni.
I sottogruppi piccoli sono riuniti con un complemento. Se anche il totale
di uno dei due esiti è piccolo, `verified_at_least` esprime soltanto un
limite inferiore prudenziale. Non derivarne un saldo esatto.

Prima di applicare le regole a un'altra edizione rigenerare la prova di
appartenenza e confrontare gli stessi ruoli sui due lati. La proiezione
non modifica la fonte, i conteggi fiscali ufficiali, le schede o CURRENT.
Nessuna nuova elaborazione se non cambiano la prova o la regola. Per
sospendere il controllo omettere il marcatore. Conservare le precedenti
ricevute e ripristinare il codice mediante PR riesaminata.

### Localizzazione delle sequenze fiscali

La [prova sui campi](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/53213435685/job/164787339295)
non consente di quantificare quante espressioni fiscali complete siano
univoche. Due ripetizioni identiche separate da una barra possono generare
undici segnali diversi dopo la rimozione dei separatori. Il controllo
nazionale resta prudenziale. Nessuna finestra tra due numeri fornisce
un identificativo.

Il solo marcatore `[documentary-spans]` riesamina le 312 espressioni senza
ripetere il riesame delle denominazioni. Verifica la posizione fisica e
gli intervalli completi del testo originale, in ordine e senza deduplicare.
Scarta formule, cifre ulteriori, numeri discordanti o formalmente errati.
Nelle celle su più righe ammette solo spazi fra le parti dello stesso
numero. Le etichette non riconosciute restano in verifica. Anche una
sequenza localizzata può restare bloccata dal confronto nazionale.

La ricevuta privata immutabile registra esclusivamente il riferimento
alla prova v2, la fonte, il progressivo e gli intervalli a base zero con
estremo finale escluso, con la modalità di lettura. Nessuna copia di
denominazioni o valori fiscali. Controllare la rilettura integrale e
ricostruire gli intervalli sulla stessa v2 prima di riusarli. La voce
`located` conta presenze con sequenze recuperabili, non valori distinti
o nuove conferme di campo singolo. Per i piccoli residui si espone solo
un limite inferiore. Nessuna modifica di proiezioni nazionali o permessi.
Per il ritiro omettere il marcatore e conservare l'evidenza storica.
