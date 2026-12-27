# Verifica dei sei PDF di dicembre

Il [censimento delle griglie](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50803414851/job/156783210527)
segue la [raccolta indipendente](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50802987321)
sulla revisione `29ccf467cdfc82c31f10fc609cc1a5d355d444d3`. Tutti e sei i lettori di settembre
si fermano sulle date successive. Il controllo riservato usa solo le sei impronte di dicembre,
le date documentate e la griglia completa per pagina.

| Prefettura | Edizione | Pagine iscritte | Pagine richiedenti | Controllo specifico |
| --- | --- | ---: | ---: | --- |
| Brindisi | 18 dicembre | 40 | 3 | Ordine delle dieci sezioni e colonne delle domande |
| Cagliari | 13 dicembre | 26 | 1 | Settori, identificazione dei numeri progressivi e domande in istruttoria |
| Lucca | 15 dicembre | 27 | 8 | Intestazioni, date e distinzione fra aggiornamento in corso e completato |

La verifica confronta tutte le righe della griglia, rileva segnali di dati fuori dalle tabelle
e distingue intestazioni, righe vuote e righe senza classificazione sicura. Le intestazioni
che contengono numeri o date da verificare richiedono un ulteriore passaggio. Per i registri
per settore, l'accorpamento richiede uguaglianza di denominazione, sede, identificativo,
date, annotazione e stato a meno di variazioni di maiuscole e spazi. Rifiutare i doppioni
all'interno della stessa sezione. Non utilizzare i totali della griglia come presenze.

Un controllo sospeso restituisce solo categorie ed eventuali quantità aggregate.
Per una coppia riconciliata compare `requires_production_reader_review`. Verificare i profili
e il confronto con settembre. L'azione `review_reader_contract` richiede il vincolo alle impronte
dei documenti e delle misure nel lettore di produzione prima di proporre la prova nazionale.
I lettori pubblici di settembre restano invariati. Nessun file di prova è autorizzato alla diffusione.


### Brindisi: riconciliazione delle eccezioni per pagina

Il [job successivo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50806457192/job/156793572324)
ha isolato una pagina senza griglia per le iscritte e due segnali di dati e un testo
non classificati per le richiedenti. Il conteggio globale non distingue un'intestazione
da una riga di domanda non riconosciuta. Per le due sole impronte di dicembre,
il secondo controllo produce per pagina il conteggio dei segnali di intestazione,
data e identificativo, e confronta le bande geometriche delle richiedenti con la
classificazione delle righe della griglia, anche per le classi non riconosciute.
Per la pagina senza tabella distingue segnali istituzionali e di firma da una
semplice numerazione, senza considerarli prova di assenza di dati.
Il profilo diagnostico è vincolato a originale, ruolo, data e impronta del codice.
Sono ammessi solo conteggi aggregati e categorie fisse: nessun testo, riga,
identificativo, data individuale o coordinata. Il risultato non modifica le
soglie di accettazione, non qualifica il lettore di produzione e non consente
una prova nazionale fino alla riconciliazione di tutte le eccezioni.


Il [secondo controllo protetto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50820895216/job/156843127436)
ha rilevato 29 candidate nelle bande delle richiedenti, tutte nella classe già riconosciuta.
A pagina 1 rimangono due righe di altra forma, una con segnale di intestazione;
a pagina 3 due righe di altra forma contengono segnali di data. La pagina 40
delle iscritte contiene 11 parole, un segnale di data e un'intestazione
istituzionale, nessun segnale di identificativo; questo non prova da solo
che non vi siano dati. I due profili sono vincolati alle impronte degli
originali. Il passo successivo verifica una grammatica chiusa di intestazioni
istituzionali, titoli della popolazione e date esplicitamente qualificate.
Una data isolata, un titolo di altra popolazione, una data diversa, parole
ulteriori o un identificativo non possono essere scartati. La grammatica
vale solo sulle pagine con le eccezioni delle due impronte già fissate,
e non fornisce la data dell'edizione. Un profilo di misura eventualmente
completo lega anche il digest delle osservazioni e dei due file del codice
privato; resta necessaria una distinta revisione del lettore di produzione.

### Brindisi and Ragusa — 21 December follow-up

Brindisi accepts a complete administrative heading after the exact dated
label as well as before it on the already pinned pages. Spaces around
numeric separators are normalised. The remaining text must match in full.

[Ragusa readback](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50828393886/job/156869237938)
verified all eleven links but no labelled anchor dates. In addition to
first-page qualification, count explicit date signals strictly above the
earliest table on each page. Missing geometry is unverified. Counts cannot
qualify the edition or override conflicting dates, role or coverage checks.

### 21 December 2026 · Physical coverage only

The [Brindisi replay](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50862399554/job/156987694213)
accounts for 856 listed slots (845 parsed sector rows, ten headers and one
empty slot) and 62 applicant slots (29 parsed rows, one label, 29 empty slots
and three quarantined rows). One tableless page remains separate. These are
physical rows before grouping and do not update company or population totals.

The [Ragusa geometry check](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50862399716/job/156987685636)
matches all eleven section and attachment pairs in the
[role check](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50828393886/job/156869237938).
Only the verified document geometry is reported. The date of the review is
not the edition date. Blank CSV fields mean unavailable, never zero.
These independent measurements do not promote protected source data or
change the release selector. Recheck all bindings before replacing a panel.

### National reconciliation route

Each register in the verified national census receives a reconciliation
route, including authorities awaiting their first partition check. Only
readers with fixed originals, known grid boundaries and recorded exceptions
may emit partial counts. An unmatched source remains on the existing route.
The private queue checks edition identity and balances the slot ledger before
showing a partial review next to the unresolved full review. The denominator
is parsed plus suspended physical rows. Empty slots, headings and ungridded
pages are reported separately. An absent measure has no rate. This route
does not authorise distribution or replace a full source trial.
