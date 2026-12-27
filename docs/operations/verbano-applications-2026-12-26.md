# Verbano Cusio Ossola · 73 domande osservate il 26 dicembre 2026

La [Prefettura](https://prefettura.interno.gov.it/it/prefetture/verbano-cusio-ossola/evidenza/white-list)
pubblica [tre allegati distinti](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/1b6985648a8e56cbe7a7276d70c76b37b4bd4249/state.json#L124115-L124117).
I file recuperati coincidono per dimensione e impronta con le acquisizioni delle 00.44 UTC.

| Documento | Byte | SHA-256 | Uso |
| --- | ---: | --- | --- |
| [Domande](https://prefettura.interno.gov.it/sites/default/files/102/2025-08/elencorichiedentiscrizionewhitelist-12ago25.pdf) | [427.560](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/1b6985648a8e56cbe7a7276d70c76b37b4bd4249/state.json#L128570-L128575) | `b4b778d73dc4c9fe785af68b48317b3a18397302b02020f0d52abe642a1890e5` | Conteggio parziale |
| [Iscritte](https://prefettura.interno.gov.it/sites/default/files/102/2026-02/white-list-9-feb-2026.pdf) | [812.767](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/1b6985648a8e56cbe7a7276d70c76b37b4bd4249/state.json#L129687-L129692) | `195f31e308c09320a480a3dfd73f6c599df98edf87ebeac86a8838594ca530e3` | Da verificare separatamente |
| [Relazione annuale](https://prefettura.interno.gov.it/sites/default/files/102/2026-12/report-white-list-anno-2026.pdf) | [246.185](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/1b6985648a8e56cbe7a7276d70c76b37b4bd4249/state.json#L130034-L130039) | `90b22bc82c545858279568f3dc86e0c90cfe697386b3483ecaffef139ba8e979` | Esclusa |

Il titolo del primo PDF identifica le imprese richiedenti. La dicitura del collegamento
riporta il 12 agosto 2025. La usiamo come limite superiore per le date delle domande.
Il registro riporta la data di osservazione. L’elenco non consente di stabilire se
le istanze siano ancora pendenti.

## Verifica

Conservare il primo originale in area riservata come `verbano-applicants.pdf`.
Eseguire `python scripts/check_first_observations.py CARTELLA --authority verbano-cusio-ossola`.
Il confronto è stato eseguito con pdfplumber 0.11.9 e PyMuPDF 1.26.6.

| Requisiti progressivi | Righe rimaste |
| --- | ---: |
| Griglia regolare di sette colonne con testo e riquadri concordanti | 187 |
| Denominazione, sede legale e attività presenti, sede secondaria e ultima colonna vuote | 155 |
| Data di presentazione valida tra il 1° gennaio 2012 e il 12 agosto 2025 | 151 |
| Sequenza letterale di undici cifre nella quarta colonna | 110 |
| Cifra di controllo coerente e assenza di segni nelle due celle vuote | 109 |
| Chiave univoca su tutto il documento | 83 |
| Anche denominazione univoca | 82 |
| La riga successiva inizia un’altra posizione riconoscibile | 73 |

Le pagine 17, 18, 19, 21 e 34 presentano griglie irregolari. La pagina 36 ha
una griglia vuota riconosciuta da un solo lettore. Nessuna di queste pagine
fornisce righe al conteggio. Le due letture dei caratteri delle colonne di
denominazione e chiave devono coincidere in tutte le 36 pagine, comprese le
sei escluse. La verifica di univocità ignora punteggiatura, spazi e maiuscole
nella denominazione e gli zeri iniziali della chiave. Una sequenza ripetuta
anche solo come parte di un’altra esclude la candidatura.

Il controllo visivo automatico a 144 dpi richiede due celle interamente bianche
oltre il bordo di 0,75 punti. Per escludere continuazioni dubbie si richiedono
denominazione e chiave anche nella riga seguente, pure se cambia la pagina.
Si pubblica un solo aggregato, da sostituire quando entrerà una serie completa.
