# Verifica delle undici denominazioni nelle altre sei autorità

La [prima verifica](selected-name-evidence.md) copre le nove schede di
Macerata e Cagliari. Le altre undici riguardano sette serie di sei autorità
nella selezione del commit `73c0436`. L'indice nazionale consultato il
29 dicembre 2026 contiene 20 omissioni su 79.728 schede. Il riscontro
pubblico riguarda i 22.238.078 byte con SHA-256
`9979542168bc86255434b5813adc9afc1db81d6de8840666e505d1a68847f8fc`
dopo il [rilascio di Savona](../publication/societa/supplements/savona-2026-12-23.md).
La decisione di Savona riguarda la sola edizione autorizzata.

| Serie e data 2026 | Omissioni / schede | Evidenza prima della rilettura protetta |
|---|---:|---|
| Avellino, iscritte 1 settembre | 2 / 383 | Un prefisso a rischio in CSV e una grafia esclusa dal filtro |
| Avellino, domande 1 settembre | 2 / 244 | Due prefissi a rischio in CSV |
| Bari, domande 31 agosto | 1 / 605 | Campo vuoto nell'estrazione storica |
| Catania, iscritte 6 novembre | 1 / 1.864 | Un marcatore ambiguo richiede verifica della delimitazione del nome |
| Chieti, iscritte 18 settembre | 1 / 759 | Campo vuoto nell'estrazione storica |
| Reggio Emilia, osservazione 21 dicembre | 3 / 1.000 | Tre celle sospese dopo il secondo controllo |
| Rimini, osservazione 21 dicembre | 1 / 426 | Una cella sospesa dopo il secondo controllo |
| **Totale** | **11 / 5.281** | **Sette schede storiche e quattro documentali** |

Sono schede già ammesse. I conteggi non misurano imprese distinte. Le
osservazioni del 21 dicembre conservano le date di iscrizione indicate in
fonte. Le 47 righe di Rimini esterne alla selezione rimangono escluse.

## Vincoli e metodo

[`fiscal_residual_names.py`](../../scripts/fiscal_residual_names.py)
controlla la singola serie in `presenze.json`, data, ruolo, numero di
presenze, dimensione e SHA-256 dell'originale. Nessuna acquisizione da URL
o altra edizione. Il registro storico deve avere SHA-256
`c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7`.
Per ciascuno dei cinque documenti storici l'estrattore convalidato deve
riprodurre tutte le righe della serie. Il confronto ricostruisce le schede
vuote con i campi ammessi e richiede l'impronta integrale già registrata.

- **Avellino**. pdfplumber e MuPDF leggono le stesse bande di testo nei
  due formati. Occorrono un solo allineamento fra codice e data entro
  quattro punti, un codice valido nel campo integro, la corrispondenza
  della scadenza o della data della domanda e la stessa grafia completa.
  Nessuna rimozione dei segni iniziali per aggirare il controllo CSV.
- **Bari**. Due lettori verificano la cella, il campo fiscale e la data
  nella stessa griglia. Se manca il testo si controlla l'interno della
  cella a 144 dpi, escludendo due punti di bordo. Un pixel di grigio sotto
  160 richiede esame visivo. La mancanza di segni scuri nel ritaglio lascia
  aperta la possibilità di segni chiari o vicini al bordo.
- **Catania**. openpyxl e la lettura diretta di OpenXML confrontano le
  celle della denominazione e del campo fiscale sullo stesso foglio.
  Sono escluse formule e celle unite. Il marcatore di indirizzo richiede
  lettura umana anche quando i due motori concordano sulla grafia.
- **Chieti**. antiword e Writer confrontano le ripetizioni nelle tabelle
  di sei colonne. Writer opera nella cartella temporanea con profilo
  isolato, macro e aggiornamenti esterni disattivati, senza ereditare
  le credenziali dell'archivio. Una differenza di molteplicità o degli
  altri cinque campi, una cella unita o un'istruzione sospende il riscontro.
  La concordanza sul vuoto riguarda soltanto il testo estratto.
- **Reggio Emilia e Rimini**. Il controllo riutilizza le griglie e i
  collegamenti già verificati dal job fiscale. Le
  [quattro coordinate documentate](operational-queues.md) devono ricostruire
  le schede vuote esatte. Si verifica l'impronta di tutte le coppie posizione
  e data, includendo la scheda intera per le omissioni. Per riprodurla
  sostituire ogni riga con nome dell'indice pubblico con un oggetto
  `position`, `listed`, mantenere integre le righe vuote e ordinare per
  `companies.encode`. Applicare SHA-256 a `companies.encode` dell'elenco.
  pdfplumber e MuPDF confrontano le celle del nome e della data nella
  stessa griglia, con tolleranza verticale di mezzo punto. L'accordo
  soltanto sui caratteri compattati resta distinto da quello letterale.

## Esecuzione e lettura

Nel blocco `[name-residue]` del [job esistente](../../.github/workflows/national-fiscal-audit.yml)
`protected-pairs` su push a main, dopo il bilancio fiscale, usare
`fiscal_residual_names.run(store, path, current, supplement)`. La verifica
usa le autorizzazioni già richieste da `evidence-archive`. Il rapporto
ammette esclusivamente contatori e categorie fisse. Non conservare né
stampare celle, impronte individuali, documenti o messaggi dei lettori.

`reviewed` conta le schede con un esito, incluse le divergenze.
`unverified` conta quelle senza esito. Verificare che la somma sia 11 e
che ogni serie rispetti il proprio denominatore. L'assenza del rapporto
lascia aperta la verifica anche se il job ordinario ha successo.

| Esito | Azione |
|---|---|
| `literal_review` | Rivedere la delimitazione, il significato e i vincoli di pubblicazione prima di preparare una proposta |
| `csv_prefix`, `syntax_hold`, `address_clue`, `mixed_field`, `embedded_value` | Conservare il testo completo in privato e verificare rischio CSV, caratteri, indirizzi o altri valori |
| `blank_both`, `blank_no_dark_marks`, `blank_ink_review` | Verificare visivamente il documento, iniziando dai segni scuri. Nessun riempimento con dati di terzi |
| `glyph_only_review`, `name_disagreement`, `anchor_disagreement`, `missing_boundary`, `unequal_boundary` | Riesaminare griglia, ancoraggio, righe sovrapposte e spaziatura nel solo originale selezionato |
| `unverified` | Distinguere selezione, registro, collegamenti documentali, lettura dell'originale e controllo fisico. Correggere il blocco prima di ripetere la prova |

Registrare in #808 commit, run, tentativo e soli conteggi. Nessuna
variazione di accesso, denominazioni pubbliche o criteri di riconciliazione.
Un eventuale rilascio richiede [valutazione separata](../publication/societa/README.md).
Per il ripristino usare un revert revisionato senza interventi sui dati.

Eseguire `python -m pytest -q tests/test_fiscal_residual_names.py tests/test_fiscal_name_evidence.py tests/test_documentary_fiscal.py tests/test_reggio_emilia_fiscal.py`.
I test usano la selezione aggregata e casi sintetici. Le evidenze delle
singole edizioni richiedono la prova protetta.

Per la verifica successiva di 16 schede sui PDF seguire il
[riscontro dei bordi e dei riferimenti di riga](name-boundaries.md).
Il confronto conserva l'esito originario anche se la seconda lettura concorda.
