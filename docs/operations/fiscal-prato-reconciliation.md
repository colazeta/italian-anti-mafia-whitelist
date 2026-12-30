# Prato, riscontro delle occorrenze fiscali nelle iscritte e nelle domande

Il [job di #1051](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52467907917/job/162312285455)
su `4a87231c871f8f7a1d6b9767b3d7a2109727c343` ha verificato i
[ruoli di Prato](prato-roles.md) per i due originali osservati il 22 dicembre
2026. La prova distingue tre problemi.

- Entrambi i ruoli hanno `fiscal_literals` e `checksums` verificati.
  `formal` resta aperto perché richiede anche un solo codice in ciascuna
  cella. Con l'intestazione mista l'ordine dei valori non assegna la
  qualifica di codice fiscale o partita IVA. La molteplicità dei valori
  non dimostra un errore nella cifra di controllo.
- Le domande superano `reconciliation`. Per le iscritte, a parità di celle
  lette e di copertura, il veto può dipendere dalla stessa riga ripetuta
  nella stessa sezione, da un codice presente in gruppi letterali diversi
  o da entrambe le cause. `multiplicity` e `role_separation` restano
  aperti nel rapporto precedente.
- Entrambe le edizioni restano `observation_only`. Il titolo delle iscritte
  risulta assente e quello delle domande coerente. Né la data delle singole
  posizioni né il nome del file stabiliscono il giorno dell'edizione.

## Prova in sola lettura

[Il controllo](../../scripts/fiscal_prato_reconciliation.py) vincola il
catalogo e le associazioni a `493953deba81b05bedb43168b60266f1772e3974`,
l'indice a `2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a` e l'impronta della
[coppia con le pagine](prato-roles.md) a
`eabb779501e5de1cd261bc84c92d2ff2a1ea2abf666492bb8b1b32c717bf038f`.
Controlla il piano intero prima di interrogare il deposito.
Ogni pagina e ogni allegato di serie richiedono due letture del catalogo
privato, per ricostruire e verificare la ricevuta, e una del contenuto.
In tutto sono dodici richieste di lettura applicative come per #1051.
L'integrità di ciascun oggetto si verifica prima del successivo. Nessuna
ripetizione applicativa dopo un errore. Nessuna nuova acquisizione.

Il processo isolato riceve i quattro oggetti una sola volta, senza
credenziali, con gli stessi limiti di #1051. Il confronto precedente
consegna le viste in memoria tramite `observer`, dopo il calcolo di ogni
esito. La proiezione `previous` deve riprodurre il rapporto completo del
job `162312285455`. Si confronta SHA-256 del JSON con chiavi ordinate,
separatori compatti e nessun ritorno a capo, pari a
`22621bb502c42ba5c4c3a83c2910aee3317a8cb86a0da409c9ebd59482974fd5`.
Una variazione anche di un solo stato blocca la nuova analisi.

Per le **iscritte** si confrontano le celle OpenXML e openpyxl nei dieci
fogli. Per le **domande** il lettore nativo MS-DOC attesta i confini
fisici, Antiword conferma la sequenza logica dei campi separati da barre
verticali. Per il DOC valgono gli spazi normalizzati dalla lettura di
#1051. Non è una seconda attestazione della geometria né degli spazi
originali. Si mantengono le cautele sui temporanei privati di Antiword.

Per ciascun ruolo le sette celle uguali formano un gruppo letterale.
Ogni occorrenza conserva in memoria impronta dell'originale, posizione,
intestazione, sezione e campo attività completo. L'espansione di tutti i
gruppi deve ricostruire esattamente la seconda vista sulle posizioni non
vuote (`round_trip`). Si verificano anche ordine, intervalli nel campo,
zeri e caratteri di controllo di tutti i codici (`ordered_literals`).
Una ripetizione entro la stessa cella, un valore non testuale o un codice
difettoso bloccano la verifica. Non si aggiungono cifre.

## Interpretazione del nuovo risultato

Una componente comprende tutti i gruppi collegati, anche indirettamente,
da un codice in comune. Serve a escludere concordanze spurie e a evitare
che ripetizioni o celle multiple gonfino il sostegno statistico. I gruppi
letterali restano separati. `checks` verifica condizioni sull'intero ruolo.

| Controllo | Significato di `checked` |
|---|---|
| `unique_section` | Nessuna ripetizione delle stesse sette celle entro una sezione. |
| `one_literal_per_token` | Ogni codice appartiene a un solo gruppo letterale del ruolo. |
| `party_cells` | Denominazione e sedi coincidono nella componente. |
| `fiscal_members` e `fiscal_text` | Coincidono rispettivamente l'insieme dei codici e l'intero campo, ordine compreso. |
| `calendar_days` e `calendar_cells` | Coincidono rispettivamente i giorni espliciti e le celle di data con il tipo letto. |
| `status_cells` | Coincide la cella dell'aggiornamento o dell'esito. Il vuoto resta vuoto. |

Per le iscritte `causes` distingue `same_section`, `party_cells`,
`fiscal_members`, `fiscal_text` a parità di insieme, `calendar_days`,
`calendar_notation` a parità di giorni, `status_cells` e `combined` per
più ragioni nella stessa componente. `isolated_sectors` conferma la
presenza di ripetizioni identiche in sezioni distinte senza altri gruppi
collegati, conservando tutte le attività e le posizioni.

`cross_role_literals` riguarda esclusivamente il testo. `no_common_token`
indica che nessun codice compare in entrambi i documenti.
`shared_first_four` richiede le stesse prime quattro celle per tutti i
gruppi di ogni componente comune. `shared_with_differences` indica
componenti comuni con differenze in quei campi, anche quando una coppia
al loro interno coincide. `mixed` indica entrambe le situazioni.
Una corrispondenza non attesta identità, cambio di ruolo o evento.

I risultati non riportano conteggi, posizioni, stringhe sorgente o impronte
di singole righe. La soglia è `MIN_GROUP`, dieci componenti. Si oscurano
insieme motivi e controlli di un ruolo se una classe non vuota è sotto
soglia, comprese le occorrenze isolate, le ripetizioni per settore e ogni
combinazione di divergenze. `causes` vuoto segnala oscuramento. Per
`isolated_sectors` occorrono la soglia e il relativo complemento. Per il
confronto fra ruoli si richiedono due parti esclusive sufficienti e la
soglia per ciascuna classe comune non vuota. `review` lascia il controllo
aperto anche quando manca sufficiente sostegno per esporre il risultato.

## Esecuzione e limiti

Per la verifica locale in un checkout completo bastano l'indice Git e
[le prove sintetiche](../../tests/test_fiscal_prato_reconciliation.py).

```sh
PYTHONPATH=src:scripts python -c 'import fiscal_prato_roles as p; p.frozen_inputs(); print(p.INPUTS)'
python -m pytest -q tests/test_fiscal_prato_reconciliation.py tests/test_fiscal_prato_roles.py tests/test_prato_sources.py tests/test_rovigo_intake.py
```

Il confronto degli originali richiede il job protetto `review-914` su push
a `main` del repository di origine. Nel messaggio di testa usare una sola
volta la parola isolata `[prato-reconciliation]`. La presenza contestuale
di `[prato-roles]` blocca entrambi i comandi prima dell'accesso al deposito.
Servono checkout completo, dipendenze di pubblicazione e archiviazione e
verifica di Antiword prima di esporre le credenziali di lettura. Eseguire
`PYTHONPATH=src:scripts python scripts/fiscal_prato_reconciliation.py`.

L'unica riga ammessa è `prato_reconciliation_review` seguita dal JSON a
schema chiuso o da `unavailable` con uscita non nulla. Registrare lo SHA
e il collegamento al job. Una prova completata può mantenere verifiche
aperte. `attribution` resta sempre `review`. Nessuna assegnazione di
identificativi o date, fusione di posizioni, scrittura in archivio,
variazione di quarantena, approvazione o pubblicazione.
