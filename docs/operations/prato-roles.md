# Prato, due originali osservati il 22 dicembre 2026

Il [job di #993](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393971955/job/162065571803)
lascia entrambi i ruoli in `review_layout` con verifica della data aperta.
La diagnostica di #990 censisce fogli, formule e separatori. Il confronto
dei cinque gruppi di PDF di #1043 lascia fuori questi due documenti Office.
Qui si verifica se i valori dei due allegati sono riproducibili nella stessa
posizione e sotto la propria intestazione. Restano sospese le decisioni
sull'edizione, sugli identificativi e sulla distribuzione.

| Ruolo | Pagina, byte | Allegato | Byte | SHA-256 dell'intero originale |
| --- | ---: | --- | ---: | --- |
| Iscritte | 80.751 | XLSX | 72.469 | `149dbf22d358902aaf21f518aa0062292e1ab42539d58564a9e8929cebb338bb` |
| Domande | 81.045 | DOC | 101.376 | `d422e8b02f2d1b252e56afb9efb7f028936a49de30d3a206b5fe7e5e48daf179` |

L'indice di #993 registra 18 ricevute di scoperta distinte per ciascuna
impronta, comprese le ultime due del controllo del 28 dicembre. Le 17 per
ruolo del [censimento precedente](changed-pins.md) riguardano lo stato
`49baf59`. Le due nuove ricevute **di serie** sono distinte da quelle di
scoperta. Il nome del DOC richiama il 21 dicembre. Nessun nome di file,
data individuale, metadato di Office, orario del robot o documento dell'altro
ruolo può attribuire la data d'edizione.

## Riproduzione

Si possono verificare le associazioni dell'indice in un checkout completo
senza credenziali o accesso alle copie riservate.

```sh
PYTHONPATH=src:scripts python -c 'import fiscal_prato_roles as p; p.frozen_inputs(); print(p.INPUTS)'
python -m pytest -q tests/test_fiscal_prato_roles.py tests/test_prato_sources.py tests/test_rovigo_intake.py
```

[Lo script](../../scripts/fiscal_prato_roles.py) usa catalogo e vincoli di
`493953deba81b05bedb43168b60266f1772e3974` e stato robot
`2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a`. Ricalcola SHA-256 sul JSON
compatto delle due liste ordinate
`[ruolo, pagina, bytePagina, shaPagina, URLprecedente, URLnuovo, byteAllegato, shaAllegato]`.
Il risultato atteso è `eabb779501e5de1cd261bc84c92d2ff2a1ea2abf666492bb8b1b32c717bf038f`.
Questa verifica conferma il riferimento, mentre la rilettura autenticata
rimane riservata al job.

Su push a `main` nel repository di origine usare una sola volta il marcatore
isolato `[prato-roles]` per il job protetto `review-914`. Servono il checkout
completo, le dipendenze di pubblicazione e archiviazione e `antiword`
disponibile prima di esporre le credenziali di lettura. Eseguire
`PYTHONPATH=src:scripts python scripts/fiscal_prato_roles.py`.
Il comando verifica repository, evento, ramo, job e revisione. Rilegge una
volta ciascuna delle due pagine e ciascuna delle due copie di serie,
verifica manifesti, URL, ricevute, dimensioni e impronte. Non contatta le
prefetture e non rilegge le edizioni precedenti. Il processo di confronto
riceve i quattro oggetti su standard input senza ambiente del fornitore e
con limiti di memoria, tempo e dimensione. Antiword usa file temporanei
privati rimossi al termine.

## Come interpretare `prato_roles_review`

Il [lettore](../../scripts/fiscal_prato_cells.py) conserva celle e posizioni
soltanto durante il confronto. Espone stati di verifica per ruolo, senza
testi, coordinate, conteggi di sottogruppi o impronte individuali.

- **Celle.** `readback` distingue corrispondenza, coordinate o larghezze
  diverse, valori diversi, tipi non supportati e lettura incompleta. `openxml_cells` confronta
  OpenXML e openpyxl per foglio, riga e colonna. Rilegge relazioni,
  stringhe condivise o in linea, tipo e calendario delle date numeriche.
  I numeri non diventano identificativi testuali. Formule, campi nascosti,
  celle unite sui dati, valori esterni e indirizzi duplicati impediscono la
  conferma completa.
- **DOC.** Il lettore nativo MS-DOC segue il testo corrente e le proprietà
  del paragrafo per distinguere una cella finale vuota dal termine della
  riga. `native_and_docbook` richiede le stesse celle in Antiword.
  `native_and_pipes` confronta i valori con gruppi logici di sette campi e
  separatore. In questo caso soltanto MS-DOC attesta i confini fisici.
  Una nuova sezione dopo un paragrafo non eredita la prima intestazione.
- **Ruoli e date.** `anchor` richiede un solo collegamento visibile coerente
  verso l'allegato. `title` e `header` verificano separatamente il titolo
  e l'intestazione locale. `edition` confronta un'indicazione esplicita sul
  collegamento con quelle nei margini, confermate dai due lettori.
  Intestazioni e piè di pagina di Office possono segnalare conflitti.
  `edition_alignment` confronta i giorni espliciti solo quando disponibili
  e attribuibili separatamente. `different_day` segnala una differenza dal
  giorno di prima osservazione. `observation_only` lascia la data aperta.
- **Riconciliazione.** `partition` controlla la copertura della tabella,
  `cells` la corrispondenza completa. `identity`, `dates`, `activities` e
  `literal_status` verificano separatamente le colonne. Un esito vuoto
  resta vuoto. `identifiers` confronta tutte le occorrenze per posizione,
  incluse ripetizioni e residui fuori colonna. `fiscal_literals` richiede
  il campo intero senza materiale estraneo. `checksums` ne verifica i
  singoli codici e `formal` richiede anche un solo codice. Nessun controllo
  stabilisce titolarità o natura fiscale.
- **Ripetizioni.** `reconciliation` raggruppa le sette celle letteralmente
  concordi e ricostruisce tutte le posizioni. Le sole ripetizioni ammesse
  provengono da sezioni distinte del foglio delle iscritte. Restano in
  verifica le ricorrenze dello stesso codice in gruppi discordi.
  `multiplicity` e `role_separation` oscurano con `review` gruppi piccoli
  e relativi complementi sotto `MIN_GROUP` (10). Il confronto tra ruoli
  richiede copertura e riscontro formale completi. Non fonde posizioni.

`index_hold`, `receipt_hold` e `reader_hold` danno uscita non nulla.
Il fallimento di un lettore conserva il riscontro dell'altro ruolo.
Un'esecuzione completata può riportare controlli di merito aperti.
Registrare revisione e collegamento al job insieme ai soli stati
aggregati. Nessuna scrittura in archivio, attribuzione di date, modifica
delle quarantene, autorizzazione o pubblicazione è prevista.
