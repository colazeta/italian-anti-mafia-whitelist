# White List · Panel societario nazionale

**Uso riservato per ricerca indipendente.** L’unità di analisi è la presenza di un codice societario ammesso in una serie a una data. Si può studiare la continuità documentale senza collegamenti a fornitori commerciali. Il perimetro geografico è nazionale ma la profondità temporale varia fra territori. Evitare stime per l’intero Paese a partire dal sottoinsieme ripetuto.

## Riconciliazione storica per osservazione

[Controllo su GitHub Actions](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/workflows/identity-history.yml) · [Roadmap #723](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/723)

La regola `national-corporate-candidate-v1` lavora sulle selezioni nazionali verificate lungo la prima linea di discendenza di Git. Esclude i supplementi societari e le sole osservazioni documentali. Lo storico include la selezione corrente. Non sommare i due risultati. Vengono contati una volta ciascun file nazionale distinto e ciascuna versione di serie e data con le stesse righe. Le varianti concorrenti della stessa giornata restano sospese.

Per il primo perimetro societario occorrono un solo numero strutturato, undici cifre comprese eventuali cifre iniziali nulle, controllo formale positivo, conferma nel campo grezzo, coerenza di forma e denominazione, ammissione dell'intero gruppo da parte dei controlli societari. Un conflitto fra edizioni sospende anche i collegamenti precedenti. Il numero non viene classificato automaticamente come partita IVA o codice fiscale. I campi grezzi privi di riscontro rimangono in revisione. Nessun abbinamento per sola denominazione.

In ambiente privato `semantic.identity_panel.build_panel(inputs, secret)` riceve coppie di manifest e byte verificati di registry.json e la stessa chiave di studio di 32 byte. Restituisce edizioni, impronte, riferimenti pseudonimi alle osservazioni e decisioni versionate. La chiave WL1 è compatibile con il panel. Il campo privato `alias_ref` distingue le grafie ammesse della denominazione all'interno di una stessa chiave. Le varianti si datano tramite l'edizione e possono indicare anche semplici differenze tipografiche. Grafie uguali di imprese diverse non condividono il riferimento. Sono esclusi i nomi oscurati e i collegamenti sospesi. Ogni riferimento di revisione raggruppa possibili conflitti senza assegnare un’identità. Le relazioni in `edges` si collegano alle edizioni tramite `version`. La funzione `changes(previous, current)` espone entrambe le versioni delle decisioni cambiate e rifiuta confronti fra studi o regole diverse. Mantenere chiave e risultati di riga esclusivamente in ambiente privato.

Per campi numerici corti di nove o dieci cifre significative si cercano riscontri tra le osservazioni ammesse con numero completo. Si confrontano le cifre significative, l’autorità, il registro, la forma societaria e la denominazione normalizzata ammessa. Occorrono un’altra data e un’altra impronta della fonte. I riferimenti in `review_evidence` consentono la verifica sui due originali. La riga con il numero corto rimane sospesa, senza integrazione di cifre o assegnazione di chiavi.

Per riprodurre le sole misure aggregate da una copia completa del repository eseguire `PYTHONPATH=src python scripts/verify_identity_history.py`. Il job verifica dimensione, impronta, contratto e perimetro. Usa una chiave temporanea per ciascun conteggio e non conserva il grafo di riga. I conteggi piccoli sono oscurati insieme a una classe complementare. La misura delle chiavi ripetute richiede almeno due date della stessa serie. I codici candidati non certificano la titolarità fiscale.

## Come leggere i risultati

1. Per esplorare i conteggi aprire `White_List_longitudinale.html` in un browser anche offline. Aprire `manifest.json` per i conteggi della versione e le impronte SHA-256. I CSV sono UTF-8 con virgole, intestazioni e date ISO. `panel.sqlite` contiene le stesse tabelle. Aprirlo in sola lettura con SQLite 3.37 o successivo. Le tabelle prive di righe non vengono materializzate.
2. Partire da `edizioni`. I campi `serie` e `data` identificano insieme una cella osservabile. `autorita`, `registro` e `popolazione` ne definiscono il perimetro. La data è quella di riferimento delle fonti. Per Lodi, Milano e Potenza `data_osservazione=1` segnala un’osservazione della pagina dinamica. Una data di riferimento non prova la decorrenza di un provvedimento.
3. Collegare `presenze` a `edizioni` su entrambe le colonne. Per ogni `id_studio`, serie e data c’è una sola presenza. `righe` conserva la molteplicità, `stati` e `sezioni` le unioni dei valori distinti, separati da `|`. Le unioni perdono gli abbinamenti fra righe. Le sezioni sono codici della fonte e possono cambiare significato nel tempo. Un campo vuoto non prova l’assenza di attività.
4. In `attivita`, una riga identifica un codice di studio. `prima_data` e `ultima_data` delimitano le osservazioni disponibili. `serie_ripetute` conta le serie con almeno due date per lo stesso codice. Due serie diverse in date diverse non bastano. Nessuna deduzione su nascita, cessazione, diniego o rischio dell’impresa.
5. In `confronti` si confrontano date adiacenti di una stessa serie. `prima` e `dopo` contano codici distinti. `entrambe` misura l’intersezione, `solo_prima` e `solo_dopo` le differenze. `stati_diversi` conta i codici comuni per cui l’insieme degli stati cambia. La durata dell’intervallo è in giorni. Le somme su più intervalli possono ricontare gli stessi codici.
6. In `stati_registro` ogni confronto riguarda un solo registro in due date consecutive allineate. Occorrono esattamente due serie complementari oppure una serie combinata, con medesime chiavi nelle due date. Si parte dai soli codici con il solo stato `pending` nell’intero registro. Alla data seguente si distinguono `listed` esclusivo, `pending` esclusivo, altri stati (anche rinnovi e stati misti) e nessuna osservazione ammessa. La somma restituisce `solo_pending`. Un cambio osservato non prova l’esito di una specifica domanda o il tempo impiegato a deciderla.
7. In entrambe le tabelle, `esito` vuoto indica un confronto calcolato. `copertura` indica popolazioni non allineate, `serie_diverse` un cambio delle serie, `nessun_id` un’edizione senza codici ammessi e `varianti` versioni concorrenti. In questi casi i risultati non calcolati rimangono nulli. Il programma non salta le date intermedie per costruire un intervallo artificiale.

## Provenienza e limiti della selezione

`fonti` elenca le selezioni nazionali lungo la prima linea di discendenza Git e le edizioni societarie attive e storiche verificate. `fonte` è l’impronta del registro decompresso o del derivato societario. Si usa una sola copia per impronta nazionale. `provenienza` associa a ogni cella tutte le fonti effettivamente lette e le impronte delle versioni societarie ordinate. Si tratta di provenienza del derivato, senza collegamenti puntuali alle righe originali.

Il filtro richiede forma societaria ammessa (SRL, SRLS, SPA, SCARL o cooperativa), numero unico di undici cifre coerente con la fonte, cifra di controllo valida e controlli di contenuto. Questa verifica non certifica la titolarità fiscale. Il numero resta testuale e conserva gli zeri iniziali. Si omettono le identità con forme o denominazioni normalizzate visibili incompatibili in qualsiasi proiezione. Dove la denominazione è oscurata non si può verificarne la coerenza. Due codici diversi restano separati anche a parità di nome.

In `provenienza`, `righe_fonte` registra il totale prima del filtro di ogni singola versione. In `edizioni`, `min_righe_fonte` e `righe_fonte` indicano il minimo e il massimo osservati per serie e data. I totali del manifesto sommano rispettivamente questi minimi e massimi. La copertura usa il massimo come denominatore prudenziale. Una rettifica del totale fa conservare le due versioni anche quando tutte le righe societarie coincidono. I confronti temporali che toccano quella data restano sospesi per la serie interessata. `min_filtro` e `max_filtro` delimitano i conteggi delle versioni. Per versioni diverse nello stesso giorno si mantengono soltanto le righe esattamente comuni, con la molteplicità minima (`comuni`). `incluse` è il risultato dopo le esclusioni per conflitto, prima del raggruppamento per ID. Le differenze possono dipendere dalla selezione o da rettifiche. Non classificare il residuo come ditte individuali. L’indicatore a 16 caratteri in `ultimo_registro_nazionale` rileva soltanto una forma alfanumerica nei campi identificativi della più recente selezione nazionale, senza aggiunte locali. Non è un conteggio di persone.

`distinguibilita` raggruppa le intere sequenze di presenze senza ID. Alla coppia serie e data aggiunge in successione stati, forma, sezioni e molteplicità. Conta quanti ID sono soli o in gruppi di dimensione inferiore a 5 e a 10, inclusi i singoli. È un test di unicità entro il campione. Non misura la probabilità di reidentificazione e non autorizza la pubblicazione. Valutare separatamente collegabilità alle fonti, differenze tra uscite, perimetro di riuso e richieste di rettifica. Tenere privati anche i piccoli conteggi.

## Due verifiche riproducibili

```sql
SELECT COUNT(*) AS id_ripetuti
FROM attivita WHERE serie_ripetute > 0;

SELECT autorita, dal, al, giorni, solo_pending, poi_solo_listed,
       poi_solo_pending, poi_altri_stati, poi_non_osservati
FROM stati_registro WHERE esito = ''
ORDER BY poi_solo_listed DESC, autorita, dal;
```

## Come aggiornare lo studio

Usare un ambiente privato e una copia completa e pulita di `main` del repository `colazeta/italian-anti-mafia-whitelist`. Verificare preventivamente rettifiche, ritiri e condizioni di riuso anche per le vecchie edizioni. Un file presente in Git può essere superato. Sospendere la ricostruzione delle serie coinvolte in caso di ritiro. Non inviare dati o chiave a Git, Actions, log o servizi di pubblicazione.

```sh
umask 077
mkdir -p "$HOME/white-list-private"
PYTHONPATH=src python scripts/build_company_panel.py \
  --key-file "$HOME/white-list-private/White_List_chiave_studio.bin" \
  --previous "$HOME/white-list-private/White_List_longitudinale.zip" \
  --output "$HOME/white-list-private/panel-successivo.zip"
```

È necessaria la stessa chiave privata di 32 byte, con permessi `0600`. Il programma usa HMAC-SHA-256 con un dominio di studio versionato e conserva i primi 128 bit. Le collisioni fermano l’elaborazione. Confrontare `studio` nei manifest prima di unire risultati. L’opzione `--previous` verifica la corrispondenza della chiave con il manifest precedente. Ometterla al primo avvio. Aggiungere `--init-key` soltanto per iniziare uno studio indipendente con un nuovo percorso. Cambiando chiave cambiano tutti i codici. La chiave non serve per leggere i risultati. La ricostruzione completa può eliminare collegamenti in precedenza ammessi se emergono conflitti.

Senza cache si usano le copie di distribuzione vincolate ai manifest. Per una ripetizione offline aggiungere `--cache-dir` con la directory privata dei file `<sha256>.gz` nazionali e `<sha256>.json` locali. Tutti i byte sono riverificati. Un errore non sovrascrive il risultato precedente. Il comando produce soltanto un archivio privato e conteggi. L’indice pubblico segue la propria procedura separata.
