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
