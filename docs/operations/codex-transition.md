# Passaggio operativo a Codex

Seguire [AGENTS.md](../../AGENTS.md), la [continuità](continuity.md) e il
[registro #808](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/808).
La tabella documenta la fase precedente al [subentro esclusivo di Codex](codex-mandate.md). Le attività di Work sono ora a carico di Codex.
Ricontrollare prima di intervenire. Per i saldi usare la matrice del ciclo verificato.

| Responsabile osservato o riservato | Perimetro | Condizione per riprendere |
|---|---|---|
| Work e verifiche protette | #759, #760, audit fiscale, confronti di originali e continuità | Leggere gli esiti su main delle PR #965–969 e gli aggiornamenti di #808. Evitare nuove esecuzioni sugli stessi input. |
| Orchestrazione #795 | Rami history/pending-* e ledger | Verificare tentativo, upstream e SHA secondo AGENTS.md. Un ciclo senza delta lascia aperta la prova del primo delta reale. |
| Actions | Robot, estrazione, code operative e Pages | Confrontare evento, revisione e input. Per #225 verificare separatamente i quattro job attivati da workflow_run. |
| PR aperte | #162 Milano, #219 Reggio Calabria, #220 MCP, #495 Campobasso | Applicare i criteri di recupero della continuità prima di riutilizzare i rami. |
| Codex | #764, controllo indipendente in lettura | Verificare la stessa revisione di robot-state e la selezione locale. Registrare esito e limiti in #808. |

## Riscontro riproducibile

Il [produttore della matrice](operational-queues.md) conserva l'ultimo risultato
valido anche se il controllo successivo fallisce. La sola presenza di qualita.json
non identifica il ciclo. Inoltre il selettore storico può restare invariato
quando cambiano le serie documentali.

Dal checkout di main con l'ambiente di AGENTS.md, leggere quattro blob dalla
stessa revisione senza eseguire codice del ramo. Usare una directory temporanea
privata fuori dal repository. Per ripetere una verifica passata fissare anche
il checkout del codice e usare lo SHA registrato al posto di FETCH_HEAD.

```bash
set -eu
git fetch --no-tags --depth=1 origin refs/heads/robot-state
state=$(git rev-parse FETCH_HEAD)
folder=$(mktemp -d)
git rev-parse HEAD
echo "$state"
for file in state.json qualita-stato.txt qualita.json indicatori.csv; do
  git show "$state:$file" > "$folder/$file"
done
python scripts/verify_quality_snapshot.py "$folder"
python scripts/verify_quality_snapshot.py "$folder" --live
pytest -q tests/test_verify_quality_snapshot.py
```

Il controllo locale richiede esito positivo, impronta dello stato, ultima riga
univoca degli indicatori, autorità territoriali, identità delle serie, saldi
di accesso e sette impronte locali (cinque del manifest e due rigenerate).
Il campo pages_verified resta nullo fino al confronto esplicito con Pages.
Con --live si leggono anche le due proiezioni di accesso e si confrontano
tutti e nove i file con le impronte del ciclo. Nessuna riga viene esportata.
Le due impronte aggiuntive dipendono dalla verifica del produttore.

Annotare ora del ciclo, SHA, tentativo e ora del riscontro. Un esito positivo
può riguardare un ciclo vecchio. Non certifica tempestività, validità fiscale,
estrazione integrale o stato corrente della fonte. In caso di discordanza
verificare prima un eventuale rilascio intermedio e la revisione del produttore.
Ripetere su una coppia coerente senza sovrascrivere matrici o modificare pin.
Nessun nuovo scheduler, segreto, accesso SQL o rilascio. Per annullare la
modifica usare una PR di revert revisionata.

## Controlli ricorrenti per #764 e #761

A ogni rilettura riuscita, il produttore esistente scrive in qualita.json
la sezione certification per autorità. Il riepilogo nazionale ripartisce
separatamente i territori per ambiti approvati, riscontro di acquisizione
e accesso alle posizioni. Le categorie di ciascuna dimensione devono
sommare al numero di autorità. La verifica locale ricalcola queste sezioni
quando presenti e accetta ancora i cicli precedenti senza la nuova sezione.

- inventory riguarda i soli ambiti censiti. Un blocco di configurazione
  esclude l'approvazione completa. Un territorio senza ambiti resta unmapped.
- capture confronta le impronte raw con acquisizioni della stessa autorità.
  Una firma semantica o composta è contata in other_basis. no_raw_match
  non dimostra perdita di originali. latest_selected_capture è l'ultima
  cattura abbinata fra le serie selezionate.
- check_complete_24h riguarda il controllo alla data del rapporto. Le date
  estreme escludono le semplici osservazioni. I campi nulli sulla completezza,
  sulla fonte più recente e sull'automazione richiedono prove distinte.
- access distingue sole schede, sole minimizzate, compresenza e assenza.
  published_card_names esclude le schede senza nome.

White List operational queues confronta la coorte tracciata con entrambe le
esportazioni nazionali appena verificate. Cercare edition_readback e la tabella
“Edizioni tracciate per prodotto”. Si confrontano autorità, registro, ruolo e
impronta raw. Un ruolo con più corrispondenze resta ambiguo. Per ogni versione
si leggono separatamente le fasi documentate per storico, schede e aggregati.
Una fase live storica non certifica che il prodotto sia ancora selezionato.
Un doppio riscontro delle impronte non sostituisce approvazioni o ricevute.
Per una prova mancante completare il gate del prodotto prima del rilascio.

Nessun nuovo trigger o permesso. Testare con
`pytest -q tests/test_operational_queues.py tests/test_national_quality.py tests/test_verify_quality_snapshot.py`.
Dopo integrazione controllare la coda e il successivo ciclo normale dei robot.
Per il rollback preservare i rapporti precedenti e usare una PR revisionata.

## Costo delle verifiche di qualità

Il push della PR #977 ha avviato anche la preparazione protetta 52376768000.
I due script di qualità consumano i risultati e non partecipano alla misura
degli originali. Se cambia solo national_quality.py, la coda in sola lettura
riesamina i dati perché importa il modulo. Il produttore resta nel normale
ciclo dei robot. Il verificatore locale verify_quality_snapshot.py richiede
solo i test. Nessuno dei due, da solo, invalida la misura protetta precedente.
Restano obbligatori i controlli di ascendenza, revisione dello stato, selettore
e tentativo. Le modifiche miste agli input continuano ad attivare il replay.

Se uno dei due moduli diventa una dipendenza del produttore di evidenze
protette, rimuoverlo sia dalle esclusioni di reviewed-successors.yml sia da
diagnostics in operational_queues.py. Verificare con
`pytest -q tests/test_refresh_recovery.py tests/test_operational_queues.py`.
Le modifiche al workflow di preparazione stesso attivano una verifica protetta.

Per il confronto delle 51 denominazioni omesse a Savona e delle due
intestazioni storiche di Pordenone seguire la [verifica delle edizioni](savona-name-proof.md).

Per le condizioni di distribuzione della sola coppia societaria di Savona
seguire la [procedura di consegna del supplemento](savona-supplement.md).
