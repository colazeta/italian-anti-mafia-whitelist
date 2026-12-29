# Campi fiscali irrisolti nei PDF selezionati

Confronto sulla selezione di `e9efe88` del 29 dicembre 2026 con il
[job protetto 162143068381](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52417008283/job/162143068381)
di `e35f7d2`. La misura è `fiscal_audit.measure`. Una riga con un campo
fiscale valorizzato e nessun identificativo riconoscibile è irrisolta.
I codici riconoscibili ma formalmente errati, i campi assenti e i campi
sospesi hanno misure proprie. Ogni conteggio riguarda osservazioni, senza
attribuire identità o eventi amministrativi.

## Quattro autorità da diagnosticare

Il [controllo](../../scripts/fiscal_residual.py) distingue la lunghezza del
campo costituito interamente da cifre dalle altre anomalie. La soglia è
11 cifre. Le cause descrivono il valore estratto, senza attribuire la
perdita di caratteri all'amministrazione o all'estrattore.

| Serie | Irrisolti / osservazioni | Meno di 11 | Più di 11 | Altri formati |
|---|---:|---:|---:|---:|
| Roma, iscritte | 160 / 2.169 | 154 | 0 | 6 |
| Roma, domande | 207 / 2.259 | 193 | 6 | 8 |
| Caserta, iscritte | 43 / 950 | 41 | 2 | 0 |
| Caserta, domande | 124 / 1.208 | 118 | 6 | 0 |
| Pordenone, iscritte provinciali | 161 / 399 | 153 | 4 | 4 |
| Livorno, osservazione 21 dicembre | 126 / 155 | 126 | 0 | 0 |
| **Sei serie** | **821 / 7.140** | **785** | **18** | **18** |

Pordenone ha anche 32 domande, con zero irrisolti nel censimento di
riferimento. Il totale dell'autorità è 161 su 431. Le due intestazioni
strutturali restano escluse. Le sei serie derivano da PDF, inclusi i
dieci documenti settoriali di Pordenone. Nessuna maschera numerica di
un foglio elettronico è osservabile nei PDF. A Livorno il job ha verificato
la colonna fiscale, 98 valori di 10 cifre, 26 di 9 e due di 8. Queste
evidenze non consentono di aggiungere zeri. Per riesaminare una possibile
perdita in estrazione serve una seconda lettura completa della stessa
cella con i caratteri aggiuntivi effettivamente visibili.

## Cinque serie distinte per il recupero mirato

| Serie selezionata | Irrisolti / osservazioni | Campi da verificare | Altre sospensioni |
|---|---:|---:|---|
| [Frosinone](../sources/frosinone-operational-check-2026-09-13.md), iscritte 2 settembre | 24 / 761 | 20 | Quattro formati irregolari |
| Frosinone, domande 2 settembre | 2 / 475 | 1 | Un numero breve |
| [Crotone](../sources/crotone-operational-check-2026-09-11.md), domande 11 settembre | 5 / 180 | 4 | Un numero lungo |
| [Barletta-Andria-Trani](../sources/barletta-andria-trani-operational-check-2026-09-11.md), iscritte 11 settembre | 16 / 493 | 7 | Quattro campi composti, tre numeri brevi e due anomalie con etichetta |
| [Bergamo](../sources/bergamo-operational-check-2026-09-11.md), domande 27 agosto | 57 / 612 | 0 | 48 forme alfanumeriche di 15 caratteri in diagnosi, altri nove campi irregolari |
| **Totale** | **104 / 2.521** | **32** | **72** |

Tutte le edizioni sono del 2026. Le 32 possibilità risultano dal testo
storico, ancora da riscontrare fisicamente. Al punto di partenza 2.406
osservazioni delle 2.521 contengono almeno un valore formalmente valido.
Il controllo misura separatamente le variazioni di righe valide e
irrisolte sui soli gruppi verificati.

1. Vincolare metadati di selezione e configurazione, dimensioni e SHA-256
   del PDF conservato, oltre all'impronta di tutte le righe della serie
   nell'ordine originario. Il registro storico approvato ha SHA-256
   `c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7`.
   Senza il file si può riprodurre la stessa impronta con il parser approvato.
   Una copia indicata ma diversa blocca il riscontro.
2. Considerare solo il campo fiscale già estratto, privo di identificativi
   strutturati. A Frosinone e Crotone la colonna è fissata per ruolo. A
   Barletta-Andria-Trani occorre una singola etichetta esplicita nella
   cella intera, prima delle date, con ripetizioni concordi in tutte le
   sezioni. Escludere coppie, note, testo extra e numeri privi di qualifica.
3. Verificare su pdfplumber e MuPDF l'intera cella, l'allineamento verticale
   con nome e data entro mezzo punto e il testo delle ancore. Le due
   letture devono confermare tutti i caratteri nello stesso ordine.
   È ammesso l'a capo interno a una sola cella. Nessuna giunzione fra
   celle, campi orizzontali, pagine o edizioni. Controllare carattere finale
   o cifra di controllo. La sola validità formale è insufficiente.
4. Per Bergamo confrontare i caratteri interni alla banda fiscale con
   il testo MuPDF della stessa zona, sulla geometria dell'estrattore.
   `both_short` indica due letture brevi. `extra_glyph_review`,
   `reader_disagreement` e `band_review` richiedono riesame fisico.
   Nessuna ricostruzione dell'ultimo carattere o uso di colonne adiacenti.
5. Aggiungere i soli valori verificati su una copia privata delle righe
   selezionate. Il campo grezzo, il registro storico e le altre serie restano
   invariati. La qualifica IVA esige l'etichetta della cella verificata.
   Non mutano `confirmed_single`, conflitti, molteplicità, sospensioni o
   righe con errori formali. Nessun collegamento tra imprese.

## Riproduzione e ripresa

Usare `apply, report = fiscal_residual.review(store, current, path=path, supplement=supplement)`
nel job `protected-pairs` del [workflow fiscale](../../.github/workflows/national-fiscal-audit.yml).
Solo `report` può essere registrato. Per la sola diagnosi senza archivio
privato passare `None` al posto di `store` e leggere `report["focus"]`.
Senza il supplemento verificato Livorno rimane `unverified`. Non avviare
nuove acquisizioni. Applicare l'eventuale funzione restituita una volta
sola alle serie attive con tutti i supplementi, separatamente dalla storia.
Rieseguire i test con `python -m pytest -q tests/test_fiscal_residual.py tests/test_fiscal_audit.py tests/test_documentary_fiscal.py`.

Nel rapporto ogni serie ha i saldi prima e dopo e gli esiti delle letture,
oppure `unverified` con la fase da controllare. `boundary`, `anchor`,
`cell`, `multiplicity` e `no_whole_cell` richiedono un riesame mirato
di griglia, allineamento, testo e ripetizioni. Un esito tecnico privato non
autorizza alcuna pubblicazione. Registrare in #808 revisione, run, tentativo
e conteggi aggregati. Per il ripristino usare un revert revisionato senza
interventi sui dati.

## Riesame della selezione nazionale

In ogni controllo protetto il [punto di integrazione](../../src/white_list_archive/semantic/brescia_replay.py)
registra i rapporti aggregati `Fiscal spacing` per [Pesaro e Urbino](fiscal-spacing.md)
e `Fiscal residual` per le altre serie. Il censimento usa solo le prove complete
per la selezione in esame. Le serie senza prova rimangono invariate.
La funzione di riconciliazione accetta al più una correzione per gruppo e
soltanto se il numero di identificativi letterali convalidati coincide con il
risultato dei due lettori. Non cambia l'originale, l'ordine, i dati storici,
i nomi, la pubblicazione o le associazioni di identità. Un controllo
formale non costituisce conferma singola stretta.

Per la [diagnostica dei fogli](fiscal-display.md) usare una volta
`[fiscal-display]` nel messaggio del merge pertinente. Esigere nel job
`protected-pairs` su main il riscontro di tutte le osservazioni attese.
Non viene ripetuta a ogni audit, perché non modifica i conteggi.
Nessun marcatore abilita acquisizioni, scritture o nuovi servizi.

## Integrazione e verifica nazionale

Il job protetto rilegge le cinque serie e il PDF di
[Pesaro e Urbino](fiscal-spacing.md) dopo il supplemento sulle ricevute.
Ogni controllo vincola il risultato a una sola edizione. Il riesame agisce
soltanto su copie in memoria di gruppi selezionati. Controllare le stesse
righe nello stesso ordine, gli altri campi invariati, la disgiunzione dei
gruppi e il saldo fra irrisolti e valori formalmente validi. Sono ammesse
soltanto le lettere e cifre già nella cella. Nessuna correzione di cifre.
La vista storica resta invariata.

In main, usare sul push di integrazione `[fiscal-display] [pdf-literals]`.
Il primo marcatore impone anche la copertura della selezione congelata e
richiede il controllo [dei 137 campi Excel](fiscal-display.md). Il secondo
attiva separatamente la lettura [dei 15 PDF](pdf-literals.md) per gli
821 casi irrisolti nelle sei serie diagnostiche. Queste due diagnostiche
non correggono il censimento. Confrontare i conteggi delle osservazioni
per codice di autorità e conservare distinti gli esiti formali, i campi
mancanti, i casi ambigui e le sospensioni. Nessun aggiornamento SQL.

Nelle successive esecuzioni ordinarie una selezione sostituita perde la
possibilità di usare la verifica precedente. Un errore tecnico su una
selezione ancora attiva blocca l'esito. Ripristinare gli originali o
ripetere in modo mirato dopo la correzione. Per ritirare il riesame
rimuovere l'innesto con una PR verificata, conservando le prove storiche.
