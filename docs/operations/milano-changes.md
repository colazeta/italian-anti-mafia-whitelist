# Confronto delle tabelle di Milano · #162, #955, #1046

Il [riscontro](../../scripts/fiscal_milano_changes.py) usa le copie consegnate
dal controllo degli originali e il registro pubblico selezionato. Nessuna
richiesta ai siti o al deposito. Il confronto non cambia la
[proposta storica #162](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/162)
e non sostituisce la [prova dei byte originali](selected-originals.md).

## Ingressi distinti

| Chiave | Ingresso previsto | Byte | Prova di riferimento |
|---|---|---:|---|
| `selected` | Combinata del 21 settembre | 968.796 | [Confine osservato il 21](../sources/milano-source-transition-2026-09-21-fe508.md), 4.205 righe settoriali e 2.611 osservazioni |
| `registered` | Sola componente iscritta | 561.865 | Stessa impronta indicata il 21 e in #162, 1.464 identificativi. Solo corroborazione per quelle due versioni |
| `sep22` | Combinata del 22 settembre | 971.247 | #162, 4.215 righe settoriali e 2.615 osservazioni |
| `sep27` | Combinata osservata il 27 settembre | 972.493 | [Acquisizione conservata](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/36340494490), numero di osservazioni da misurare |
| `current` | Combinata controllata il 29 dicembre | 992.522 | Impronta `aeeaf45f…` già verificata in [#955](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/955) |

Le impronte complete sono in `PINS`, nel [piano degli oggetti storici](../../src/white_list_archive/acquisition/historical_object_audit.py)
e nel [lettore riservato](../../src/white_list_archive/parsers/reviewed_mutable.py).
Le date distinguono i controlli documentali. Nessuna diventa la data ufficiale
di edizione o un evento amministrativo. Il controllo del 29 dicembre riguarda
un corpo già noto. Nessuna copia nuova viene dedotta dal solo controllo.

La [prima lettura protetta di dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52350983873/job/161921464090)
ha misurato 4.292 righe settoriali, 4.291 integre, 2.665 osservazioni
e 2.653 identificativi formalmente validi. Questi risultati sono vincoli da
riprodurre. Non vanno sommati alla selezione di settembre.

## Cosa aggiunge il confronto

1. **Registro del 21 settembre.** Prima del confronto verificare il
   [manifest](../../data/publication/public_snapshot.json) del rilascio
   `public-data-51875676598-1`, l’intero `registry.json` da 113.124.950 byte
   e il blocco contiguo delle 2.611 osservazioni di Milano. Il blocco
   di 4.275.323 byte è identificato dall’impronta `SUBSET`. Il file pubblico
   usa il lettore versione 1. La verifica locale ha riscontrato 4.205
   posizioni fisiche distinte, 944 iscritte, 520 in aggiornamento e
   1.147 domande. I 2.600 valori formalmente validi comprendono 2.570
   numeri a undici cifre e 30 valori alfanumerici. I campi originali,
   le date esplicite, le sezioni, le attività e i locatori devono concordare.
   Se manca l’HTML del 21, il confronto con l’esportazione resta possibile
   e `selected_export` rimane `unavailable`.
2. **Lettura fisica.** Confrontare HTMLParser e libxml2 senza riparazioni.
   Verificare chiusure, dieci titoli nell’ordine atteso, intestazioni,
   larghezza effettiva di ogni cella, espansione delle celle unite e valori
   di ciascuna riga fisica. Occorrono lo stesso settore e lo stesso indice
   in entrambi i lettori. Richiedere i riferimenti di tutte le occorrenze.
3. **Stati, date e ripetizioni.** Una seconda interpretazione verifica
   la coppia di date di iscrizione e scadenza, la domanda datata o la
   dicitura esplicita di aggiornamento. Controllare calendario e ordine delle
   date. Per ciascun identificativo riscontrare denominazione, sede, stato,
   date e note attraverso i settori. Una sezione duplicata o un conflitto
   sospende il documento. Confrontare tutte le osservazioni e i locatori
   con il [lettore della combinata](../../src/white_list_archive/parsers/milano_webapp.py).
   Per il 27 settembre le cardinalità provengono dal secondo lettore.
   L’accordo non costituisce approvazione di un nuovo profilo.
4. **Riga trattenuta.** Mantenere il vuoto già documentato da
   [#955](transform-database-availability.md). Il carattere sostitutivo serve
   esclusivamente a controllare la geometria nel secondo lettore. Verificare
   in memoria se un’altra sezione dello stesso documento conferma numero
   valido, sede, diciture, date e nota identici. Le parti leggibili della
   denominazione devono concordare nelle stesse posizioni con un unico nome
   integro. Nessun completamento, cambio di indice o trasferimento da un’altra
   edizione. Il solo contributo possibile è nel conteggio aggregato
   `repeated_numeric`, una volta per numero valido con campi ripetuti
   concordi. Il rapporto omette l’esito individuale. L’eventuale gruppo
   interessato resta escluso dal confronto fra edizioni.
5. **Sovrapposizione.** Per `sep27` e `current` usare come riferimento le
   2.570 osservazioni con numero a undici cifre formalmente valido. Richiedere
   lo stesso numero letterale e lo stesso nome, con i soli spazi di
   impaginazione normalizzati. Escludere varianti discordanti nelle righe
   ripetute. Ogni coppia esatta contribuisce a una sola classe fra campi
   concordi, differenze di stato o date, differenze settoriali, differenze
   di sede o nota e più tipi di differenza. L’ordine delle righe non determina
   un abbinamento. Le differenze riguardano il contenuto pubblicato e non
   dimostrano cambi amministrativi o identità legali.

## Rapporto e ripresa

Usare `review(inputs, registry=path)` nel processo isolato del controllo
`[milano-recovery]` del job `review-914`. `inputs` contiene soltanto i byte
già verificati, con le chiavi disponibili della tabella. `path` indica il
solo JSON selezionato. Se il registro manca, gli ingressi HTML disponibili
restano verificabili in autonomia. Il chiamante verifica separatamente
provenienza e ricevute. Non inviare contenuti, oggetti intermedi, locatori o
eccezioni ai log.

- `versions` distingue `missing`, `checked` e i blocchi di impronta,
  struttura, lettura dello stato, riproduzione o confronto. `registry`
  distingue `missing`, `verified` e `unverified`. `registered_check`
  confronta solo le coppie letterali dell’elenco delle iscritte con la
  componente diversa dalle domande nel registro e nei due HTML pertinenti.
  Non importa date, stati o note dell’elenco separato.
- `measures` conta righe settoriali, osservazioni, validità formale,
  ripetizioni e stati. `comparison` riporta la sovrapposizione su 2.570.
  `null` indica un dato oscurato o un confronto privo del registro.
  `coverage` distingue il conteggio esatto, quello oscurato e la fascia
  `2500_to_2570`. Quest’ultima viene usata su tutto l’intervallo per
  evitare di segnalare per differenza poche esclusioni. Si proteggono
  gruppi positivi sotto dieci, somme parziali, complementi e piccole
  differenze rispetto ai margini storici e agli altri conteggi mostrati.
- `safe_for_log(report)` controlla schema chiuso, stati, tipi, saldi
  e protezione degli aggregati. `complete(report)` richiede inoltre
  controlli conclusi sugli ingressi disponibili e assenza di divergenze
  di riscontro. Accetta gli ingressi dichiarati mancanti. Il chiamante
  impone i documenti obbligatori e le relative ricevute. Un caso fallito
  lascia visibili le prove indipendenti sugli altri ingressi.

Per riprodurre le prove sintetiche dalla radice del repository eseguire

```sh
PYTHONPATH=src python -m pytest -q tests/test_fiscal_milano_changes.py \
  tests/test_reviewed_mutable.py tests/test_milano_parser_semantics.py tests/test_milano_refresh.py
```

Il riscontro reale richiede il job protetto e la sua revisione esatta.
Una nuova prova è utile dopo un cambiamento verificato degli ingressi o
una correzione della causa del blocco. Nessuna scrittura, associazione
di fonti, promozione o modifica a #162. Ripristino via revert revisionato.
