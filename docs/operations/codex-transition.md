# Passaggio operativo a Codex

Seguire [AGENTS.md](../../AGENTS.md), la [continuità](continuity.md) e il
[registro #808](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/808).
Le responsabilità sotto descrivono la presa in carico del 28 dicembre 2026.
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
