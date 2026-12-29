# Istruttoria riservata sulle 268 presenze da riesaminare

Per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764).
La [prova del 29 dicembre, tentativo 1](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52439244077/job/162217903079)
sulla revisione `de8457f9f39b9043ebaada067fa8583fd7085260` ha distinto due
priorità nelle [18 serie residue](access-residue.md).

| Perimetro congelato | Presenze | Prova ancora necessaria |
|---|---:|---|
| `dossier_review` | 70 | Confrontare con la riga originale anche la data della [copia di ricerca](fiscal-receipt-details.md) |
| `source_review` | 198 | Verificare i tre campi sulla stessa riga della fonte |
| Altri esiti delle 18 serie | 2.133 | Seguire il [riesame precedente](access-residue.md) |
| Totale | 2.401 | 1.183 iscrizioni documentate e 1.218 domande documentate di 14 autorità |

Le 70 rientrano nelle 266 presenze delle sei ricevute. Le 198 rientrano
nelle restanti 2.135. Le [1.362 delle prime undici serie](fiscal-minimal-review.md)
e le [1.597 delle sei serie miste](mixed-access-review.md) restano esterne
all’istruttoria. Contribuiscono soltanto ai possibili conflitti nazionali.
Le 268 sono presenze da controllare. Il numero di imprese distinte e quello
di schede pubblicabili restano indeterminati.

## Prova protetta riproducibile

1. Solo sul push di integrazione in main con marcatore `[access-dossier]`
   usare il job fiscale `protected-pairs`. Prima delle credenziali preparare
   gli stessi tre prodotti pubblici del [confronto misto](mixed-access-review.md)
   accanto a `registry.json`. Prepararli una volta sola anche se si richiedono
   più verifiche. Impronte e dimensioni devono riprodurre la stessa selezione
   per tutti e quattro i file. Il saldo deve essere 85.088 presenze, 79.728
   schede e 5.360 minimizzate, su 188 serie.
2. Dopo i replay fiscali e la verifica delle sei ricevute nello stesso
   processo chiamare [`run(store, path, current, supplement)`](../../scripts/fiscal_access_dossier.py).
   Il controllo ripete il confronto delle 18 serie sul dettaglio nazionale,
   verifica il saldo fiscale e l’impronta degli esiti già divulgati, recupera
   in memoria solo le due code e verifica il numero di coppie isolate.
   Per riprodurre i 2.176 irrisolti del job di riferimento, una vista
   temporanea tralascia l’arricchimento dei 212 campi con prefisso `IT` di
   [Verona](verona-fiscal.md). La verifica dei conflitti mantiene intatti
   testo e valori strutturati correnti.
3. Richiedere le sei copie di ricerca vincolate per dimensione, SHA-256 e
   proiezione ordinata di nome e data. Confrontare anche le molteplicità
   dei campi fiscali del supplemento. Per la singola presenza la chiave
   completa di serie, nome e cella deve ricondurre a una sola data nello
   stesso ruolo. L’ordinale della proiezione non localizza una riga fisica.
4. Per le autorità interessate rileggere gli originali già conservati
   per il ruolo selezionato. L’altro ruolo entro queste 18 serie può solo
   segnalare conflitti. I controlli usano i medesimi byte, mai un successore.
   Non ci sono coppie eleggibili a Rieti, con due colonne fiscali, o nelle
   domande di Vicenza, prive della colonna. Il piano vincola URL, dimensioni
   e impronte di 25 originali per 16 serie, incluse in ordine le dieci sezioni
   delle iscrizioni di Ragusa. Il massimo aggiuntivo è di 9.430.368 byte di
   originali e 49.985 byte non compressi delle sei copie. Rileggere queste
   ultime è necessario perché il supplemento esclude le date individuali.
   Il controllo misura la concordanza dei contenuti. La provenienza della
   cattura e l’associazione con la pagina istituzionale richiedono le prove
   già documentate per ciascuna [serie](access-residue.md).
5. Utilizzare esclusivamente l’accesso di lettura già disponibile nel job.
   Nessuna richiesta alle Prefetture, interrogazione SQL, scrittura in archivio
   o produzione di artefatti. Riutilizzare i lettori installati e il profilo
   isolato temporaneo di Writer. Rilevare la durata effettiva nella prova
   protetta. Se il tempo disponibile è insufficiente, conservare il blocco
   e separare le diagnostiche al tentativo successivo.

## Prova sulla riga

| Fonte | Controllo privato |
|---|---|
| La Spezia, domande | Due lettori della tabella HTML, unica intestazione di ruolo, celle di nome, numero e data, esito vuoto |
| Siena e Isernia | Intestazione propria della griglia, colonna fiscale distinta dalla sede e data di iscrizione |
| Trieste sezione I, Vercelli, Verbano-Cusio-Ossola e Verona | Griglia della versione già verificata, ruolo e colonna della data, rettangoli distinti delle tre celle e seconda lettura esatta |
| Ragusa e Vibo Valentia | Controllo del ruolo, della riga e del testo integrale rispetto ai campi fiscali. Le grafie compattate o cambiate di maiuscole restano sospese se divergono dalla fonte |
| Novara e Terni | Stesso foglio, riga e colonne, accordo fra XML e lettore XLSX. Esclusione di righe nascoste, unite o con formule. A Terni confermare anche intestazione, scadenza e assenza di note |
| Rovigo | Due lettori per il ruolo. Per le iscritte allineamento integrale con una sola lacuna univoca, per le domande confronto nativo e Writer. Le sospensioni fiscali restano escluse |

Le coordinate rimangono nel processo. Una riga esclusa, una ripetizione
tra sezioni o un segnale numerico abbreviato possono solo bloccare
l’abbinamento. Il confronto nazionale controlla anche il nome senza
suffisso societario e l’indice effettivamente consultabile, comprese
abbreviazioni, denominazioni precedenti e codici di fonte. Le lacune
nei campi di confronto possono nascondere altri conflitti. La verifica
formale di undici cifre non dimostra né il tipo né la titolarità.

## Interpretazione del riepilogo

Richiedere `status=compared`, `selected=2401`, `series=18`,
`receipt_rows=266`, `dossier_review=70`, `source_review=198`, `rows=268`,
`national_series=188` e `detailed=85088`, con `writes=0`,
`publication_approved=false` e `decision_only_cards` e `recoverable_cards`
nulli. Verificare il successo del censimento e delle sei ricevute sullo
stesso SHA e tentativo. Una sola causa principale è attribuita a ogni
presenza, nell’ordine della tabella.

| Esito | Azione successiva |
|---|---|
| `physical_review` | Verificare coordinate, molteplicità, visibilità e formule |
| `literal_review` | Confrontare le letture della stessa cella e la grafia del supplemento |
| `semantic_review` | Verificare intestazione, ruolo, data, intervallo e segnali di note o stati incompatibili |
| `conflict_review` | Riesaminare le altre occorrenze e i possibili conflitti, senza unire posizioni |
| `personal_review` | Riesaminare forma, testo integrale, termini non classificati e possibili riferimenti personali |
| `small_group_review` | Rivalutare il rischio di deduzione nella singola serie, comprese le presenze che rimarrebbero minimizzate |
| `privacy_review` | Denominatore per il riesame riservato del titolare, soggetto a controllo individuale delle fonti e del riuso |

Il filtro sul nome richiede la stessa forma in entrambe le letture
linguistiche, testo integrale, nessuna annotazione o abbreviazione e
almeno un termine di oltre due lettere nel vocabolario societario.
Il test lessicale non esclude l’identificabilità di una persona. Il
gruppo residuo e il suo complemento nella singola serie devono essere
nulli o di almeno dieci presenze. Il prospetto nazionale oscura piccoli
conteggi, complementi, ulteriori celle necessarie e differenze inferiori
a dieci rispetto a 70, 198, 266 e 268 anche per le somme ricavabili.
`null` non equivale a zero. Non disaggregare per fonte, ruolo o data.
Un esito `held_` sospende l’intera misura. Verificare nell’ordine i prodotti,
la selezione e i saldi, il confronto, le ricevute, gli originali e il
riepilogo. Nessuna prova sintetica stima il risultato sulle righe riservate.

## Scheda per il titolare

Per la sola coda `privacy_review` preparare un riesame unico sulla revisione
e sui byte verificati, distinguendo le condizioni specifiche di ciascuna
fonte. Se il conteggio è oscurato, determinarlo esclusivamente nel
perimetro riservato. Sono ancora aperte le seguenti verifiche.

- **Scopo e beneficio.** Verificare le presenze documentali e correggere
  errori di trascrizione. Distinguere le domande dalle iscrizioni e la
  data di osservazione dalla data individuale. Nessuna attestazione sullo
  stato attuale.
- **Campi e canali.** Confrontare in privato denominazione integrale,
  cella fiscale, ruolo e data. Mantenere i conteggi minimizzati sul sito,
  nella ricerca e nei download. Escludere sedi, recapiti e note. Valutare
  separatamente ogni proposta di estensione della consultazione e ogni
  esportazione, compresa la necessità del codice e della data individuale.
- **Rischi e condizioni.** Riesaminare manualmente nomi personali,
  collegamenti a titolari o soci, errori di attribuzione, collegabilità
  nazionale, gruppi piccoli e rischio reputazionale. Documentare condizioni
  e attribuzione di ogni fonte, finalità, base giuridica, trasparenza,
  durata, rettifica e opposizione secondo i [criteri](../publication/criteri-riuso.md)
  e la [valutazione di riuso](../publication/valutazione-riuso.md).
- **Rettifica e ripresa.** Usare il canale riservato previsto per le richieste.
  Ricontrollare il documento esatto e tutte le copie interessate. Conservare
  la storia delle prove. Ogni eventuale decisione dovrà vincolare campi,
  canali, versione e impronta del derivato con la procedura
  [dell’indice societario](../publication/societa/README.md). Il presente
  controllo non prepara alcun derivato pubblico. Per ritirarlo rimuovere
  l’invocazione con PR di revisione.

Prove locali con metadati pubblici e dati sintetici.

```bash
python -m pytest -q tests/test_fiscal_access_dossier.py tests/test_fiscal_access_residue.py tests/test_fiscal_minimal_review.py tests/test_fiscal_mixed_access.py tests/test_fiscal_receipt_details.py tests/test_fiscal_audit.py tests/test_verona_fiscal.py
```
