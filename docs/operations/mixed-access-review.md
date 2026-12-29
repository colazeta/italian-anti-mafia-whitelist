# Confronto delle schede e delle presenze minimizzate in sei serie

Per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764).
Questa verifica riguarda le due serie di ciascuna delle tre autorità con
accesso parziale. Le 1.597 presenze minimizzate fanno parte delle 5.360
nazionali e sono distinte dalle [1.362 delle altre undici serie](fiscal-minimal-review.md).

| Autorità ed edizione 2026 | Presenze selezionate | Schede | Minimizzate | Righe esterne alla selezione |
|---|---:|---:|---:|---:|
| Oristano, 9 dicembre | 302 | 125 | 177 | 70 |
| Venezia, 18 dicembre | 1.750 | 662 | 1.088 | 172 |
| Savona, 23 dicembre | 466 | 134 | 332 | 0 |
| Totale | 2.518 | 921 | 1.597 | 242 |

Nell’indice pubblico successivo al [supplemento Savona](savona-supplement.md)
509 schede hanno una combinazione unica di campi entro la loro serie.
Le altre 412 ricadono in 125 gruppi di Venezia con valori ripetuti.
Questi sono conteggi di schede. L’abbinamento riservato richiede una
prova ulteriore sulle osservazioni fisiche e sulle loro molteplicità.

## Prova protetta

Nel job fiscale `protected-pairs` su push in `main` con marcatore
`[mixed-access]` predisporre i quattro prodotti pubblici nella stessa
cartella prima della fase con accesso al deposito. Fissare dimensione e
SHA-256 anche per il download. Usare le versioni approvate seguenti.

| File | Byte | SHA-256 |
|---|---:|---|
| `registry.json` | 113.124.950 | `c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7` |
| `presenze.json` | 86.008 | `3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09` |
| `companies.json` | 22.238.078 | `9979542168bc86255434b5813adc9afc1db81d6de8840666e505d1a68847f8fc` |
| `minime.json` | 11.321 | `5e9b130d4217fb3b1bb024380bf5588ecec9128428ad8062babaf876c4da6c6a` |

Dopo la verifica delle ricevute fiscali chiamare
[`run(store, path, current, supplement)`](../../scripts/fiscal_mixed_access.py)
con il percorso del registro, le 188 serie e le letture private già in
memoria. Il controllo riusa il confronto nazionale di #1019, con verifica
del dettaglio di tutte le 85.088 presenze, e il bilancio di accesso delle
79.728 schede e 5.360 minimizzate. Le firme delle righe restano in memoria.

- **Oristano.** Il supplemento fiscale conserva solo la coppia di campi e
  i metadati della serie. Rileggere dal deposito i due ODS già acquisiti
  (78.645 byte complessivi), riscontrare le impronte delle proiezioni e
  associare le celle per foglio e riga. Verificare l’uguaglianza del
  multinsieme delle coppie con il supplemento. Escludere il foglio privo
  di testata. Le sezioni consentono di distinguere occorrenze ripetute.
- **Venezia e Savona.** Verificare in memoria le impronte delle copie private
  già rilette nel [job 162181758800](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52428473024/job/162181758800).
  L’ordinamento serve solo a riprodurre le ricevute. Richiedere le coordinate
  effettive di pagina e gruppo o riga, distinte nella serie, l’impronta del
  documento e il lettore della versione. Restano escluse le 172 righe di
  Venezia estranee alla selezione. Tutte le domande di Savona restano
  minimizzate senza assegnazione di uno stato individuale.
- **Abbinamento.** Confrontare separatamente autorità, registro, serie,
  edizione e ruolo. Richiedere denominazione originale della scheda
  (`source_name` quando presente), numero singolo formalmente valido,
  stato, sezioni e campi data coincidenti. Applicare alla lettura privata
  solo il trattamento degli spazi del lettore selettivo. Escludere righe
  discordanti fra lettori o con stato indeterminato. Per ogni combinazione
  pubblica devono coincidere entrambe le molteplicità. Una ripetizione
  dimostra il saldo del gruppo, senza assegnare alle schede singole coordinate
  arbitrarie. Un disaccordo sospende l’intera misura.

## Interpretazione e ripresa

La prova completa richiede `status=compared`, `series=6`, `selected=2518`,
`detailed=85088`, `cards=921`, `one_to_one=509`, `equal_multiplicity=412`
e `minimal=1597`. Ogni residuo riceve un solo esito, in ordine di priorità.

1. `reader_review` indica un disaccordo di lettura.
2. `field_review` trattiene un campo diverso da un solo numero letterale
   di undici cifre formalmente valido o in disaccordo con la lettura strutturata.
3. `name_review` richiede la verifica della denominazione o di un campo misto.
4. `ambiguous` indica possibili conflitti sul nome o sul numero nella
   selezione nazionale. La normalizzazione e i frammenti numerici possono
   solo escludere un abbinamento. Nessuno zero mancante viene ricostruito.
5. `repeated` conta tutte le occorrenze della coppia letterale ripetuta.
6. `source_hold` individua una coppia isolata con stato non accertato.
7. `single_pair` identifica le coppie isolate con stato espresso nella
   proiezione da sottoporre per prime al controllo della fonte e del riuso.

Il solo riepilogo aggregato delle sei serie oscura valori positivi inferiori
a dieci e complementi, con soppressione secondaria. `null` significa dato
oscurato o indeterminato. Il confronto non qualifica CF o IVA, non dimostra
l’identità dell’impresa e non attribuisce diritti di pubblicazione.
Esigere `recoverable_cards=null`, `publication_approved=false` e `writes=0`.

Per `held_products` o `held_selection` riesaminare file e copertura nazionale.
Per `held_evidence` controllare ricevute e copie private. Per
`held_multiplicity` e `held_comparison` riesaminare gli abbinamenti e i saldi
in ambiente protetto usando solo `local_lines` nel log. Una selezione nuova
richiede nuovi riscontri. Non sostituire le impronte per superare il controllo.
Il ritiro della chiamata via PR preserva tutte le prove precedenti.

Prova locale con celle sintetiche e metadati pubblici, senza credenziali.

```bash
PYTHONPATH=src python -m pytest -q tests/test_fiscal_mixed_access.py tests/test_fiscal_minimal_review.py tests/test_access_audit.py
```

## Riproduzione nel job protetto

Solo un push sul ramo principale con il marcatore `[mixed-access]` prepara
i tre prodotti nel percorso temporaneo di `protected-pairs`. Prima di
accedere all'archivio, controlla il registro sul manifest, acquisisce la
sola copia pubblica `data/companies.json` da Pages e ricostruisce le due
tabelle di conteggio. Le tre dimensioni e le tre impronte in `FILES`
sono obbligatorie. In caso di differenza, di file già presente o di
indisponibilità non si sostituiscono i prodotti. Occorre controllare il
rilascio e il perimetro autorizzato prima di scegliere una nuova revisione.

La verifica privata emette soltanto `Mixed access` con esito, dimensioni
aggregate e conteggi protetti. Un riscontro parziale rende il job fallito.
Il confronto [delle altre 18 serie](access-residue.md) è indipendente e si
può richiedere nello stesso passaggio. Per dismettere questa misura basta
rimuovere l'innesto con una PR verificata. Nessun aggiornamento SQL,
oggetto privato aggiuntivo o variazione degli artefatti distribuiti.
