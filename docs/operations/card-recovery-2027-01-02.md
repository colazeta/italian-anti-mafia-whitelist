# Recupero delle schede · 2 gennaio 2027

[Base del 1 gennaio](authority-gap-2027-01-01.md) · #759, #760, #808.
85.088 presenze, 80.141 schede. Priorità 0 alle autorità senza schede (1.160), poi 3.787 residue in territori parzialmente consultabili.
I ruoli descrivono il territorio intero. La lacuna di un ruolo non spiega il blocco individuale dell'altro.

| Priorità | Autorità | Presenze | Schede | Residue | Ruoli pubblicati |
|---|---|---:|---:|---:|---|
| 0 | terni | 383 | 0 | 383 | listed |
| 0 | rieti | 277 | 0 | 277 | applicant |
| 0 | novara | 254 | 0 | 254 | applicant, listed |
| 0 | la-spezia | 78 | 0 | 78 | applicant, listed |
| 0 | verbano-cusio-ossola | 73 | 0 | 73 | applicant |
| 0 | isernia | 42 | 0 | 42 | listed |
| 0 | trieste | 39 | 0 | 39 | listed |
| 0 | siena | 14 | 0 | 14 | listed |
| 1 | venezia | 1750 | 662 | 1088 | applicant, listed |
| 1 | savona | 466 | 134 | 332 | applicant, listed |
| 1 | vicenza | 360 | 38 | 322 | applicant, listed |
| 1 | rovigo | 327 | 31 | 296 | applicant, listed |
| 1 | vibo-valentia | 334 | 55 | 279 | applicant, listed |
| 1 | mantova | 266 | 24 | 242 | applicant, listed |
| 1 | ragusa | 251 | 50 | 201 | applicant, listed |
| 1 | latina | 243 | 49 | 194 | applicant, listed |
| 1 | oristano | 302 | 125 | 177 | applicant, listed |
| 1 | verona | 214 | 53 | 161 | applicant |
| 1 | varese | 199 | 43 | 156 | listed |
| 1 | monza-e-della-brianza | 165 | 30 | 135 | applicant, listed |
| 1 | sondrio | 159 | 28 | 131 | applicant, listed |
| 1 | vercelli | 85 | 12 | 73 | listed |

## Ordine di verifica per Codex

1. Terni. Filtrare la [ricevuta v2](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/808#issuecomment-8291230585) per le 383 iscritte. Verificare anzitutto quali ricadono nelle 61 da riscontrare fisicamente sulle cinque autorità. Verificare cella, ruolo, data e decisione per prodotto. Evitare di attribuire le 61 a Terni. Le 2.421 includono Terni, restano 2.038 nelle altre quattro e 1.749 altrove dopo la priorità 0.
2. Rieti e Novara. Riusare il [confronto dei fogli](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/808#issuecomment-8239115917) per 277 e 244 domande rispettivamente. Verificare separatamente le altre 10 presenze di Novara. Evitare di trasferire dati tra edizioni.
3. La Spezia e Siena. Partire dal [dettaglio verificato](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/808#issuecomment-8171187486). Controllare separatamente l'autorizzazione per scheda documentale e indice. A La Spezia distinguere i due ruoli.
4. Verbano-Cusio-Ossola, Isernia e Trieste. [154 presenze trattenute](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/808#issuecomment-8239990568). Riaprire con nuova prova o decisione motivata, evitando repliche sulla medesima impaginazione.

## Controllo di uscita

In ambiente privato eseguire `python scripts/card_recovery_priority.py presenze.json minime.json` sulla selezione corrispondente. Conservare localmente la coda per serie. Confrontare le occorrenze con le ricevute protette e registrare il primo impedimento per ciascun prodotto. La coda aggregata non autorizza alcuna pubblicazione.

Per ogni intervento riportare per autorità e ruolo le presenze esaminate, riconciliate, autorizzate e realmente consultabili prima e dopo su Pages. Separare cambi di edizione e revoche. Verificare le cinque proiezioni sulla stessa selezione. Con distribuzione non verificata lasciare aperto il recupero. Nessuna modifica alle decisioni di riuso in questa revisione.
