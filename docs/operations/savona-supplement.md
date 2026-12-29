# Savona · consegna condizionata delle denominazioni del 23 dicembre

La [prova riservata](savona-name-proof.md) misura il risultato tecnico.
La [decisione attiva](../publication/societa/editions/savona-2026-12-23.md)
e la [PR #887](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/887)
limitano la copia originaria a 19.759 byte, 134 schede e 83 denominazioni.
La [regola editoriale del 27 dicembre](../publication/societa/README.md)
ammette denominazioni integrali in edizioni verificate, ma il supplemento
di [#789](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/789)
riguarda una diversa edizione. Il solo codice di consegna non autorizza il
nuovo derivato e non apporta modifiche alla selezione storica.

La [decisione del titolare](../publication/societa/supplements/savona-2026-12-23.md)
copre esclusivamente la nuova proiezione della stessa coppia e lo specifico
indice nazionale. La decisione va verificata separatamente dalla prova.
Il controllo del portale riproduce la ricevuta originale anche in una PR
che modifica solo il supplemento. Richiede la storia Git completa,
la medesima versione del confronto nazionale e l'impronta dell'intero
vincolo di distribuzione. La ricevuta aggregata mantiene i valori
`approvals=0` e `publications=0` del job tecnico.

## Prima della consegna

1. Verificare su main l'esito protetto del job, tentativo, commit e provenienza
   della coppia. Registrare su #808 le sole impronte e i saldi aggregati.
   Il confronto nazionale deve coprire tutte le serie senza alterare la
   ripartizione delle presenze. Richiedere esattamente 51 corrispondenze,
   nessun codice condiviso e nessun nuovo campo estraneo alla denominazione.
2. Verificare che il titolare abbia autorizzato questa precisa estensione alle
   134 schede, inclusi ricerca, CSV, JSON, artefatto intermedio pubblico e
   copia GitHub. Considerare i nomi personali potenzialmente presenti nelle
   ragioni sociali, il rischio di collegamento con codici e altre fonti, la
   finalità, le alternative, le limitazioni di riuso, la durata, il riesame e
   le rettifiche. In assenza di una decisione applicabile fermarsi alla prova.
3. Soltanto con decisione distinta predisporre in PR i due file
   `docs/publication/societa/supplements/savona-2026-12-23.{md,json}`.
   Conservare la scheda, la ricevuta, le impronte del derivato originario
   e il supplemento dell'edizione precedente. Il documento Markdown deve
   motivare il perimetro e citare il job di verifica nazionale, la revisione
   completa e le due nuove impronte. Aggiornare l'indice documentale societario.
   Il JSON vincola la decisione secondo la tabella.

| Campo | Valore da verificare |
|---|---|
| `decision` | `company_index_and_github_copy_only`, esclusivamente sui canali indicati |
| `review_sha256` | SHA-256 dei byte della decisione Markdown |
| `proof_url`, `proof_revision`, `proof_attempt` | URL del job protetto, SHA di main e tentativo verificati |
| `trial_sha256`, `original_sha256` | Prova della coppia ed esatta proiezione originaria |
| `savona_national_review` | Risultato integrale del confronto protetto, con le quattro impronte di ingresso, i saldi e i due riepiloghi `savona_candidate` e `national_candidate` |

## Riproduzione e verifica

Il solo workflow *Public retro portal* esegue il percorso già in uso per
i derivati societari. Un push su main che modifica la decisione attiva il
workflow. Le esecuzioni per PR non accedono all'archivio e possono mostrare
la versione precedente in caso di HTTP 404. La simulazione non certifica
la distribuzione. L'assenza di entrambi i file disattiva il supplemento.
Un file incompleto o una selezione diversa bloccano la consegna.

- `probe` verifica la copia esistente per impronta. Solo un 404 permette
  di passare alla rilettura. Il job protetto `prepare-companies` usa le
  credenziali esistenti di `evidence-archive`, controlla la ricevuta e
  riesegue il confronto della coppia con la selezione nazionale.
- Il solo file da trasferire per il supplemento è la **coppia societaria
  completa** già autorizzata, ordinata e verificata. Ha 134 schede della
  prima serie e zero della seconda. La lista separata delle 51 proposte
  rimane in memoria. Il job `retain-companies` controlla il file prima
  della conservazione e dopo averlo riletto. Rigenera inoltre le presenze
  dal checkout e ne verifica l'impronta prima di contattare la release.
  Riusa la copia identica,
  senza sostituire tag o asset. Non riceve credenziali dell'archivio.
- La composizione finale riparte dagli stessi byte nazionali di base.
  Ripete il controllo delle esclusioni e sostituisce solo i campi della
  denominazione sulle schede autorizzate. Verificare in Pages la revisione,
  il manifest, i cinque prodotti, entrambe le rappresentazioni delle
  presenze, l'indice societario, le minime, la ricerca e il CSV filtrato.
  Confrontare i risultati HTTP con le impronte e le misure autorizzate.
  Controllare anche le domande senza schede e la consultazione mobile.

Eseguire `pytest -q tests/test_savona_supplement.py tests/test_company_index.py`.
I test usano casi sintetici. Nessuna autorizzazione è ricavata dagli esiti.
Se cambia la selezione nazionale, prima del nuovo rilascio riesaminare
il supplemento o ritirarlo con una PR che archivi la decisione fuori dal
percorso attivo. Ripristinare la proiezione precedente tramite il portale
e verificare il saldo. Un revert non elimina artefatti, release o copie
già scaricate. Valutarli separatamente con il titolare, impedendo il
ripristino non autorizzato da copie pregresse.
