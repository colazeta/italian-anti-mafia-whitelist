# Verona · campo fiscale nelle domande del 26 dicembre 2026

Per [#759](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/759)
e [#764](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/764).
L’[audit di riferimento](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52395802387/job/162071534411)
ha riportato per Verona 212 campi irrisolti su 214 domande con dettaglio.
La [verifica delle 17 pagine](verona-first-observation-2026-12-26.md)
ha delimitato questa coorte fra 269 progressivi. Le altre 55 righe e le
iscrizioni restano escluse.

## Causa e correzione

Il [lettore del PDF](../../scripts/check_verona_observation.py) ammette
undici cifre o lo stesso formato preceduto da `IT`. Richiede la concordanza
letterale di pdfplumber e PyMuPDF sulla cella intera, la cifra di controllo,
la geometria, la data e i vincoli di unicità. Il
[controllo nazionale](../../src/white_list_archive/semantic/fiscal_audit.py)
riconosce una sequenza numerica nel testo solo se delimitata. Il prefisso
senza separatore impedisce di riconoscerla.

Il [passaggio privato](../../scripts/fiscal_final.py) richiede ruolo, registro,
chiave, data di osservazione, URL e numero di presenze della stessa selezione.
Verifica la misura di 334.446 byte e l’impronta dell’originale
`774a31905ccbd3b009020e7652e372be46af216f7dc77d6400d6a053d7db935c`.
Solo per il formato integrale `IT` più undici cifre ASCII aggiunge il
numero come testo strutturato, dopo il controllo formale nazionale.
Mantiene gli zeri iniziali e la cella originale completa.
Le stringhe già leggibili senza prefisso restano immutate.
Nessuna estensione ad altre edizioni o autorità.

L’intestazione riunisce codice fiscale e partita IVA. Il prefisso non assegna
una tipologia, una titolarità o un’identità. Il valore strutturato senza
corrispondenza delimitata nel testo non incrementa `confirmed_single`.
Le presenze rimangono minimizzate. Nessuna modifica ai prodotti pubblici.

## Verifica e ripresa

La prova locale usa due griglie sintetiche con il medesimo numero di
pagine, progressivi e celle mancanti. Con 212 prefissi validi sui 214
valori di prova, gli irrisolti passano da 212 a zero. Il saldo effettivo
richiede il successo di `protected-pairs` sul commit integrato.
Confrontare la riga aggregata `fiscal_area verona` sulla medesima coorte,
controllando `rows`, `unresolved`, `valid_rows`, `mixed_number_valid`,
`confirmed_single`, `cf` e `vat`. La variazione nazionale può includere
altre modifiche, fra cui il ripristino delle ricevute di altre autorità.

Un problema di selezione o di doppia lettura sospende il gruppo. Controllare
gli esiti del lettore nell’ambiente protetto prima di ripetere la verifica.
Una sequenza che non supera il controllo nazionale non riceve il nuovo
valore strutturato. Per ritirare la modifica ripristinare il solo passaggio
privato tramite PR. La selezione e gli originali restano immutati.

```bash
python -m pytest -q tests/test_verona_fiscal.py tests/test_verona_observation.py tests/test_fiscal_audit.py
```
