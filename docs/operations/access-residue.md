# Riesame riservato delle 18 serie residue senza schede

Questa verifica per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764)
distingue gli impedimenti tecnici dalle coppie di campi da riesaminare.
Le quantità seguenti descrivono la selezione congelata di dicembre 2026.
Solo il risultato di una prova protetta sulla revisione integrata misura le cause.

## Denominatori

Le 188 serie selezionate contano 85.088 presenze, 79.728 schede e 5.360
presenze minimizzate. Le 35 serie con minimizzazioni formano tre gruppi
disgiunti per chiave di serie.

| Gruppo | Serie | Autorità | Presenze del gruppo | Schede | Minimizzate |
|---|---:|---:|---:|---:|---:|
| [Primo riesame](fiscal-minimal-review.md) | 11 | 7 | 1.362 | 0 | 1.362 |
| Questo riesame | 18 | 14 | 2.401 | 0 | 2.401 |
| [Accesso parziale](mixed-access-review.md) | 6 | 3 | 2.518 | 921 | 1.597 |
| Totale delle sole serie con minimizzazioni | 35 | 22 | 6.281 | 921 | 5.360 |

Le prime due righe coprono 3.763 presenze di 19 autorità senza schede.
La Spezia e Vicenza figurano in entrambe, per ruoli diversi. Le domande
di Savona restano nel terzo gruppo perché l’autorità ha schede di iscritte.
Un totale di presenze non indica quante imprese siano distinte.

| Autorità | Iscritte | Domande | Osservazione di dicembre 2026 ed evidenza usata a monte |
|---|---:|---:|---|
| Isernia | 42 | — | [26, iscrizioni](isernia-observations-2026-12-26.md) |
| La Spezia | — | 13 | [26, tabella HTML delle domande](la-spezia-applications-2026-12-26.md) |
| Novara | 10 | 244 | [26 e 21, due fogli distinti](../../scripts/fiscal_remaining.py) |
| Ragusa | 209 | 42 | [26, raccolta ordinata delle sezioni e 21, domande separate](documentary-depth-2026-12-26.md) |
| Rieti | — | 277 | [21, colonne CF e IVA](../../scripts/fiscal_remaining.py) |
| Rovigo | 285 | 42 | [26, due letture Word e riserve sulla cella](rovigo-identifier-holds-2026-12-27.md) |
| Siena | 14 | — | [26, iscrizioni](siena-listings-2026-12-26.md) |
| Terni | 383 | — | [21, formule e conflitti tra celle](../../scripts/fiscal_workbooks.py) |
| Trieste | 39 | — | [26, sola sezione I](trieste-section-i-2026-12-26.md) |
| Verbano-Cusio-Ossola | — | 73 | [26, domande](verbano-applications-2026-12-26.md) |
| Vercelli | 85 | — | [26, iscrizioni](vercelli-listings-2026-12-26.md) |
| Verona | — | 214 | [26, tabella PDF delle domande](verona-applications-2026-12-26.md) |
| Vibo Valentia | 116 | 218 | [28, elenco generale e 26, domande separate](vibo-listed-2026-12-28.md) |
| Vicenza | — | 95 | [28, foglio privo di colonna fiscale](vicenza-2026-12-28.md) |

### Rieti · due colonne fiscali

Il [riscontro del 29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52485816731/job/162371397268)
copre 277 domande osservate il 21 dicembre. La proiezione testuale precedente
riunisce i due campi senza etichette ed esclude i numeri nativi. Include
242 presenze con almeno un identificativo formalmente valido, 67 con CF,
nessuna con IVA qualificata e 208 con almeno un numero valido di tipo
indeterminato. Questi gruppi possono sovrapporsi.

Il solo marcatore `[rieti-columns]` sul push approvato di `main` richiede a
`protected-pairs` di conservare in privato le celle dei due campi sulla stessa
copia XLSX e con la stessa ricevuta. Nessun nuovo accesso alla Prefettura.
Letture XML e openpyxl, intestazioni distinte e visibili, gruppi e ripetizioni
devono concordare. Per un intero si richiedono le undici cifre già presenti
nel valore XML, uguali alla lettura nativa, senza riempimenti, formule,
maschere o conversioni da decimali. Il controllo formale è specifico per
campo. Un CF alfanumerico nella colonna IVA non dimostra una partita IVA.
La copia privata contiene coordinate e valori verificati, senza ricopiare
denominazioni, sedi, recapiti o date delle domande.

In `Rieti columns`, dopo il deposito condizionale e la rilettura integrale,
`added_cf` e `added_vat` contano le presenze prima prive del rispettivo tipo
valido. `newly_valid` conta quelle prima prive di qualsiasi identificativo
valido. Non sommare le tre misure. Un valore nullo protegge un gruppo o il
suo complemento. Una rilettura della stessa prova non genera un incremento.
Il recupero non modifica la proiezione congelata, il ruolo documentale o le
condizioni di pubblicazione. Conservare il riferimento alla prova in #808.
Per interrompere il percorso omettere il marcatore e preservare la prova.
| Totale | 1.183 | 1.218 | 9 serie per ruolo |

Il trattino indica un ruolo esterno a questo riesame. La data di osservazione
non stabilisce né la data di edizione né la situazione amministrativa attuale.

## Letterali strutturati di Sondrio e Varese

Il marcatore `[structured-literals]`, presente una sola volta nel push approvato
di `main`, attiva una proiezione privata aggiuntiva per le sole serie di Sondrio
e Varese già riconciliate da `fiscal_remaining.paired`. Una duplicazione del
marcatore interrompe il controllo. Le altre autorità non cambiano.

Una riga viene arricchita soltanto se il valore restituito dal reader è una
stringa di undici cifre, coincide integralmente con `identifier_field_raw` e
supera `companies.valid_number`. Il testo originale resta invariato e il campo
`identifiers` contiene il solo letterale, senza assegnare un tipo CF o IVA.
Valori numerici nativi, spazi, checksum non validi o forme diverse bloccano il
job invece di essere corretti o ignorati.

Sul saldo di riferimento, il criterio di accettazione per tutte le 358 righe è:
`structured` e `confirmed_single` +358, `raw_only` e `recoverable` −358, con
`valid_rows`, `cf_valid` e `vat_valid` invariati. Sono criteri da verificare nel
job protetto, non un incremento già misurato. Non cambiano presenze, schede,
autorizzazioni o prodotti pubblici.

```bash
PYTHONPATH=src:scripts python -m pytest -q \
  tests/test_fiscal_structured_literals.py tests/test_fiscal_audit.py \
  tests/test_depth_sondrio.py tests/test_depth_varese.py tests/test_review_varese.py
```

## Riproduzione nel job fiscale

Nel passaggio esistente `protected-pairs` richiamare
[`review(path, current, supplement)`](../../scripts/fiscal_access_residue.py)
con il marcatore esplicito `[access-residue]`, dopo il riscontro fiscale delle
[sei ricevute](fiscal-receipt-details.md). Prima della fase protetta servono
solo `registry.json` e `minime.json` nella stessa cartella, con dimensioni
e SHA-256 della [selezione comune](mixed-access-review.md). La lettura
nazionale verifica l’impronta delle serie ricavate dal registro. Il prospetto
minimizzato deve riprodurre le stesse serie, date, ruoli e quantità.
Il calcolo riusa il supplemento in memoria senza nuovi accessi alle fonti,
al deposito o al database. Nessuna modifica alle proiezioni esistenti.

L’[audit fiscale di riferimento](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52425402240/job/162171544877)
copriva 3.497 dettagli e 266 sole ricevute sulle 19 autorità senza schede.
Sottraendo i 1.362 dettagli delle prime 11 serie restano 2.135 dettagli
di 12 serie. Il controllo riproduce i seguenti saldi sui campi originari.

- 1.985 celle con testo, 129 senza campo disponibile e 21 trattenute dal lettore.
- Fra le 1.985, 1.764 con almeno un valore riconoscibile e 221 irrisolte.
- Fra le 1.764, 1.753 con almeno un controllo formale positivo, 89 con valori
  multipli e 14 con almeno un controllo negativo. Sono indicatori sovrapponibili.

Per Verona si accettano il formato originario e quello con il solo valore
strutturato corrispondente al testo dopo `IT`, quando supera il controllo
formale. Non si mescolano i due formati nella medesima serie. La replica
del saldo storico usa una vista temporanea senza questo arricchimento.
Il confronto nazionale conserva il campo letterale e gli eventuali valori
strutturati. Non si trasferiscono verifiche fiscali di altre serie.

Le altre 266 presenze **rientrano** nelle 2.401. Sono le sei serie di
Isernia, La Spezia, Siena, Trieste, Verbano-Cusio-Ossola e Vercelli.
Richiedere la verifica delle copie di ricerca e delle proiezioni di nome
e data nello stesso job. Il riesame ricontrolla per ogni serie i valori
strutturati rispetto alla cella e il numero di controlli positivi.
Il supplemento non contiene le date individuali o tutte le coordinate.
I saldi non sostituiscono la verifica delle singole righe originali.

## Cause e prossimo controllo

Assegnare una sola causa principale per presenza in quest’ordine.

1. `reader_hold` conserva le sospensioni per formula, conflitto o evidenza
   documentale incompleta. `no_fiscal_column` riguarda il foglio delle domande
   di Vicenza. `missing_literal` indica la mancanza di testo utilizzabile
   nel supplemento. Una cella numerica scartata dal lettore può rientrarvi.
   Verificare il tipo originario senza prendere dati da un altro ruolo.
2. `multiple` richiede il riesame della cella completa, anche per ripetizioni.
   `context_review` comprende i campi superstiti delle due colonne di Rieti
   e i valori con prefisso di Verona. `other_literal` conserva testi, codici
   alfanumerici e formati diversi dalle undici cifre letterali. `failed_number`
   sospende i numeri che falliscono il controllo. Nessuna correzione o
   attribuzione automatica del tipo fiscale.
3. `name_review` segnala campi estranei o denominazioni non verificabili.
   Confrontare le coppie rimanenti sulle 85.088 presenze con lo stesso
   [controllo nazionale](../../scripts/fiscal_minimal_review.py) degli altri
   due gruppi. `ambiguous` segnala possibili collisioni, `repeated` ripetizioni
   letterali senza altre collisioni. I segnali prudenziali possono solo
   sospendere il caso. Conservare tutte le occorrenze nei rispettivi ruoli.
4. Anche per le coppie isolate, `form_review` richiede una verifica della
   forma societaria e `name_hold` un controllo del testo integrale, degli
   eventuali collegamenti personali e della corrispondenza della forma.
5. Le coppie distinte residue con forma e testo ammessi dal filtro prudenziale
   sono priorità di verifica. Per `dossier_review` partire dalle proiezioni
   delle sei ricevute e ricontrollare corrispondenza fisica, data, ruolo,
   condizioni della fonte e dati personali. Per `source_review` ricostruire
   prima la prova puntuale sulla fonte. Le assenze di valori nel confronto
   possono celare altre corrispondenze. Nessuna delle due classi certifica
   identità, titolarità o ammissibilità della pubblicazione.

Un solo prospetto nazionale evita ripartizioni dei singoli gruppi.
Oscurare conteggi positivi e complementi inferiori a dieci, differenze
piccole dai saldi di riferimento e ulteriori celle per impedire sottrazioni.
`null` significa quantità non divulgata o non determinabile. Non diffondere
valori di riga, locatori o impronte individuali. Il filtro prudenziale
non sostituisce la [valutazione di riuso](../publication/valutazione-riuso.md).
I dati disponibili non certificano quante schede siano recuperabili né
quante attendano la sola decisione del titolare. `recoverable_cards` e
`decision_only_cards` restano indeterminati. Nessuna diffusione è autorizzata.

## Accettazione e ripresa

Solo `compared` con i saldi completi delle 18 serie e il controllo positivo
delle 188 serie nello stesso job costituisce evidenza. In caso di
`held_selection` riesaminare il registro, il prospetto minimizzato e la
copertura. Per `held_fields` verificare prima le ricevute e la forma dei
campi. Per `held_comparison` riesaminare in ambiente protetto i tipi e
la molteplicità. Non conservare risultati parziali. Una nuova selezione
richiede nuovi vincoli verificati. Per ritirare la diagnostica rimuovere
la chiamata tramite PR e mantenere le prove precedenti.

Prova locale su metadati pubblici e righe sintetiche.

```bash
python -m pytest -q tests/test_fiscal_access_residue.py tests/test_fiscal_minimal_review.py tests/test_fiscal_mixed_access.py tests/test_fiscal_receipt_details.py tests/test_fiscal_audit.py
```

Il marcatore `[access-residue]` sul push di integrazione in main attiva la
misura in `protected-pairs`, riutilizzando le letture del censimento. Il
job verifica esplicitamente le 2.401 righe delle 18 serie, le sei ricevute
per 266 osservazioni, i due ruoli e la mancata attribuzione di crediti o
autorizzazioni. Un errore mantiene il blocco e lascia consultabile l'esito
dell'altro confronto [sulle sei serie miste](mixed-access-review.md).
