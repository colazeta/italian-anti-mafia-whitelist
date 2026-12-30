# Avellino e Reggio Emilia · Caratteri delle ancore sospese

Il [job protetto 162269279655](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52454799785/job/162269279655)
su `8930e5ac1eb087332c613d077c6645e5b47e1b5f` ha completato il
[riscontro dei bordi e delle ancore](name-boundaries.md) di [#1044](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/1044).
Restano sospese tutte le sette schede considerate qui. Un disaccordo fra
lettori può riguardare un carattere del documento, un separatore inserito
dal lettore o una diversa delimitazione. Le sole frequenze del job non
permettono di distinguere le cause.

Le [prove sintetiche](../../tests/test_fiscal_anchor_glyphs.py) riproducono
lo stesso riepilogo di partenza con due costruzioni differenti. In una
si può provare l'esistenza di uno spazio codificato. Nell'altra la
sequenza dichiarata dal lettore non riproduce integralmente il contenuto
del rettangolo. Servono per verificare il metodo. La causa sui documenti
selezionati resta da accertare nel job protetto.

## Perimetro e controlli

[Il controllo aggiuntivo](../../scripts/fiscal_anchor_glyphs.py) riceve le
pagine già aperte e i testi delle sole ancore verificate da
[`fiscal_name_boundaries`](../../scripts/fiscal_name_boundaries.py).
Conserva i vincoli del [primo riscontro](selected-name-evidence.md) e
della [verifica delle omissioni residue](residual-name-review.md).
Non apre file o pagine web, non richiede un altro accesso al deposito e
non cerca denominazioni nelle righe adiacenti o in altre edizioni.

- Per Avellino si confrontano separatamente l'intero identificativo e la
  scadenza nelle iscritte, l'intero identificativo e la data di presentazione
  nelle domande. Si mantengono l'ancoraggio reciproco e la verifica della
  fascia nominale terminale. Le due aree devono condividere l'intervallo
  verticale e coincidere con le colonne già controllate.
- Per Reggio Emilia il confronto riguarda esclusivamente la cella della
  data nella riga e nella pagina già verificate. Si controllano la colonna,
  i lati comuni con le celle contigue e l'assenza di sovrapposizioni.
  Nessun prelievo nelle aree aperte, condivise o non attribuibili.
- PDFMiner tramite pdfplumber fornisce i caratteri posizionati. Si riproduce
  anche la prima lettura del campo con le regole originali delle parole o
  della tabella. MuPDF fornisce le origini e il contrassegno esplicito dei
  separatori sintetici entro lo stesso rettangolo. Per Avellino si usa anche
  la lettura delle parole di MuPDF già impiegata nel controllo precedente.
- PDFium fornisce origine, carattere, geometria e indicatori di generazione,
  mappatura Unicode e sillabazione. Uno spazio codificato può avere altezza
  nulla e larghezza positiva. Il solo spessore nullo è insufficiente.
  Un separatore generato richiede sia la dichiarazione del motore sia
  l'assenza di estensione fisica. Un fine riga terminale presente soltanto
  nel flusso richiede due punti generati consecutivi nella stessa posizione,
  la verifica del loro intervallo esatto e la corrispondenza integrale del
  flusso con il testo del rettangolo seguito da quei due caratteri.
- Si confrontano in ordine tutti i caratteri codificati e le loro origini
  entro mezzo punto. Una differenza fra due lettere, cifre o segni resta
  visibile anche se due lettori concordano. Il confronto che esclude gli
  spazi serve soltanto a distinguere una discordanza di spaziatura da una
  di contenuto. Nessuna stringa ricomposta diventa un valore della fonte.
  Il controllo formale usa il numero integro e il giorno di calendario
  nella grafia letta. Resta distinto dalla prova dell'identità.

## Interpretazione del rapporto

`Anchor glyphs` contiene una sola categoria globale di evidenza. In presenza
di più problemi vale il primo nell'ordine seguente. La categoria non si
estende alle singole schede. Nessun campo identifica una serie, una
posizione o il numero di casi coinvolti.

| Evidenza | Controllo da riprendere |
| --- | --- |
| `boundary_review` | Confermare i limiti esclusivi e i sistemi di coordinate prima di leggere la zona. |
| `glyph_review` | Verificare orientamento, caratteri, mappatura o indicatori di generazione mancanti o ambigui. |
| `different_glyphs` | I motori discordano su caratteri diversi dagli spazi. Conservare il disaccordo. |
| `space_disagreement` | I flussi codificati discordano sulla presenza di spazi. Non risolvere la differenza per maggioranza. |
| `origin_review` | Le origini risultano ambigue, replicate o non concordi. |
| `projection_review` | Almeno una delle letture complete non è riprodotta dal confronto dei caratteri o delle parole. |
| `baseline_review` | La rilettura delle ancore non spiega il precedente esito. |
| `shape_review` | Riesaminare il valore integrale e il controllo del formato fiscale o del calendario. |
| `encoded_space` | Lo spazio è presente nei caratteri codificati. Resta nel valore originario. |
| `generated_break`, `generated_spacing`, `stream_break` | Il confronto ha individuato separatori dei lettori o un fine riga del solo flusso. Restano valide le letture precedenti e tutte le sospensioni. |

`compared` attesta l'esecuzione del controllo, anche quando documenta un
limite. La prova incompleta produce `unverified` senza dettaglio.
Un'anomalia del controllo aggiuntivo lascia invariato il rapporto di #1044.
Le sospensioni per sicurezza CSV e per valori incorporati restano attive.
Nessun recupero di nomi, autorizzazione, scrittura o pubblicazione.

## Riproduzione

Nel job `protected-pairs` su push a `main` richiedere `[anchor-glyphs]` nel
blocco protetto della verifica `[name-boundaries]`. Mantenere i controlli
dell'evento, della revisione e delle autorizzazioni di `evidence-archive`.
Usare gli stessi ingressi verificati, con una sola esecuzione del controllo
dei bordi.

```python
audit = fiscal_anchor_glyphs.Witness()
report = fiscal_name_boundaries.run(store, path, current, supplement, witness=audit)
result = audit.finish(report)
```

Verificare il rapporto ordinario senza cambiare i suoi criteri. L'osservatore
richiede tutte le ancore, senza ripetizioni, la distribuzione precedente
delle sospensioni e l'impronta di `name_boundaries` del job indicato sopra.
Per riprodurre `PIN` calcolare SHA-256 del JSON con chiavi ordinate,
separatori compatti e codifica UTF-8. Richiedere
`fiscal_anchor_glyphs.complete(result)` prima di registrare il riepilogo.
In caso di errore segnalare solo la mancata verifica. Conservare per #808
la revisione e il riferimento all'esecuzione. Non esportare testi, caratteri,
coordinate, livelli per autorità, ritagli o impronte individuali.

```sh
PYTHONPATH=src python -m pytest -q tests/test_fiscal_anchor_glyphs.py tests/test_fiscal_name_boundaries.py tests/test_fiscal_residual_names.py tests/test_fiscal_name_evidence.py
```

La prova locale usa le dipendenze in [AGENTS.md](../../AGENTS.md).
Per sospendere il controllo aggiuntivo omettere il relativo marcatore.
Per rimuoverlo usare una PR revisionata, senza operazioni sui dati.
