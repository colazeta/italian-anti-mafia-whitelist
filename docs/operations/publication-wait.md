# Misurare il tempo di pubblicazione

La coda operativa riporta `acquisition_wait` per le coppie sostitutive correnti
ancora da esaminare. Una versione con un prodotto approvato in attesa di verifica
online ha precedenza. Seguono le prove in corso, le coppie con controlli
documentali completi e i blocchi di interpretazione. A parità di fase si parte
dalle copie acquisite da più tempo. Ogni aggiornamento conserva il proprio
percorso e le proprie verifiche.

Per ogni impronta di ruolo si prende il primo istante UTC conservato di
acquisizione con risposta 200, dimensione positiva e chiave di scoperta
dell'autorità. La coppia è disponibile dal maggiore di questi due istanti.
Nuovi controlli sugli stessi byte non spostano l'origine. Se manca una delle
prove, `acquired_pair_at` e `waiting_hours` sono nulli. Il conteggio
`at_least_48h_from_discovery` segnala verifiche da accelerare. Il termine
operativo di 48 ore dalla validabilità richiede una prova separata di quando
l’aggiornamento è divenuto validabile. La data ufficiale dell'elenco, la
scoperta e la validazione restano distinte.

## Prime quattro coppie pubblicate il 21 dicembre 2026

Il termine finale è la conferma online di entrambi i prodotti ammessi
(aggregati e società). Le quattro versioni coprono tre rilasci. Il campione
non comprende i casi ancora bloccati né una pubblicazione del registro
integrale. I tempi sono arrotondati per riga.

| Versione | Dalla scoperta alla verifica online | Dalle ricevute di serie alla verifica online | Dalla prova nazionale alla verifica online |
|---|---:|---:|---:|
| brescia-2026-12-15 | [139 h 13 min](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50801400216/job/156778872634) | 0 h 48 min | [9 min 0 s](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50800509268/job/156773142108) |
| brindisi-2026-12-18 | [56 h 25 min](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50870944384/job/157019839635) | 5 h 57 min | [7 min 36 s](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50869912362/job/157013758227) |
| cagliari-2026-12-13 | [145 h 38 min](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50875586598/job/157036353141) | 6 h 23 min | [8 min 39 s](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50874622713/job/157030133744) |
| lucca-2026-12-15 | [145 h 45 min](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50875586598/job/157036353141) | 6 h 23 min | [7 min 51 s](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50874622713/job/157030133744) |
| Mediana | 142 h 25 min | 6 h 10 min | 8 min 15 s |

Riferimenti per ripetere il confronto

- [Cronologia dei robot](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/2a1bf6010473af81007a9855faf2341198d5cb23/state.json) con le impronte delle due fonti dei rispettivi file in `data/publication/archive_trials`.
- Per la seconda colonna temporale usare le ricevute `reviewed_capture_history` con ruolo, chiave di serie e impronta esatti.
- Per la terza usare l'orario di `private_trial_verified` con l'impronta della prova indicata in [edition-progress](edition-progress/). Verificare anche la proiezione societaria e le due conferme online. I soli cinque file dell’archivio non bastano.
- Confrontare con la coorte successiva a parità di prodotti e riportare separatamente il numero di versioni ancora in attesa.

## Quattro aggiornamenti dei conteggi per stato del 26 dicembre 2026

[Confronto nazionale](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51965307510/job/160667589610) e [verifica online](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51966146253/job/160671304950) alle 15:13:58 UTC.
I conteggi di Biella, Como, Potenza e Taranto passano complessivamente da
2.352 a 2.363 osservazioni. A Biella cambia la distribuzione per stato
a parità di totale. Per Potenza il 25 dicembre è una data di rilevazione.
Il registro nazionale conserva 83.152 presenze. L’indice delle società e
l’archivio nominativo restano sulle rispettive selezioni.

I tempi iniziali sono ricavati dallo [stato congelato](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/2032dfb77c5920c48e92d72b4e90afe28a3c79ac/state.json).
Per ciascuna serie si considera la prima risposta HTTP 200 conservata
con chiave e SHA-256 esatti. Per due ruoli si prende il più recente dei
due primi istanti. Le quattro prove restano indipendenti. La conferma finale
è quella delle impronte dei conteggi sul sito e dei due file nazionali,
successiva al controllo dei cinque file di archivio.

| Autorità | Acquisizione per ruolo (MM-GG UTC) | Validazione del 26 (UTC) | Dall’acquisizione alla verifica online | Dalla validazione alla verifica online |
|---|---|---|---:|---:|
| Como | 12-26 11:04:36 | 15:05:26 | 4 h 9 min | 8 min 32 s |
| Biella | 12-25 23:58:47 | 15:04:49 | 15 h 15 min | 9 min 9 s |
| Taranto | 12-26 11:12:57 | 15:06:36 | 4 h 1 min | 7 min 22 s |
| Potenza | 12-24 11:42:14 | 15:06:01 | 51 h 32 min | 7 min 57 s |
| Mediana | — | — | 9 h 42 min | 8 min 14 s |

Tre aggiornamenti su quattro hanno impiegato meno di 48 ore dalla prima
acquisizione per ruolo. Per Potenza la disponibilità dei byte precede
la seconda osservazione indipendente. La validabilità non si deduce dal
primo download. Il confronto del 21 dicembre comprendeva un altro gruppo
di autorità e anche il rilascio societario. Questi due campioni non bastano
a stimare il miglioramento generale.

La [coda del giro nazionale](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51964695079/job/160665658201) ha inoltre identificato
21 coppie sostitutive con almeno 48 ore dalla scoperta. Nessuna risultava
già approvata e in attesa di pubblicazione. Si tratta di una coda separata
dai quattro aggiornamenti delle tabelle. Per le [tre coppie PDF recuperate](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51965267693/job/160667637152)
la rilettura delle sei ricevute è riuscita. Il controllo fisico delle righe
è il passaggio successivo per Reggio Calabria, Savona e Treviso.
