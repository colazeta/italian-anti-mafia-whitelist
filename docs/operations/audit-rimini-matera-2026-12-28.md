# Audit delle 85.088 presenze e confronto fra edizioni

Il 28 dicembre 2026 il [registro](https://colazeta.github.io/italian-anti-mafia-whitelist/) includeva 188 serie di 106 autorità. Le 65 presenze aggiuntive rispetto al [controllo precedente](qualita-2026-12-28.md) appartengono alla nuova serie delle iscritte della Spezia. Il confronto fiscale qui sotto usa la stessa selezione di 85.088 presenze per entrambi i controlli.

[Prima](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52347301998/job/161905596159) · [Dopo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52351390274/job/161919677423) · [Impronte del registro e stato dei controlli](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/82bd96a6e05a731057e0704d8095c5672abf5c04/qualita.md)

## Audit fiscale

La copertura dell’audit passa dal **92,932% al 94,427%**. I controlli riguardano anche le righe con esito negativo. La soglia stretta del 95% richiede 80.834 presenze verificate. Ne mancano 488. Il numero di imprese uniche e la quota effettivamente collegabile a banche dati esterne restano da accertare.

| Misura | Prima | Dopo |
|---|---:|---:|
| Posizioni controllate | 79.074 | 80.346 |
| Con dettaglio | 78.808 | 80.080 |
| Solo ricevuta | 266 | 266 |
| Esito numerico positivo su sola ricevuta | 265 | 265 |
| Residuo | 6.014 | 4.742 |
| Con un valore riconoscibile nel dettaglio | 76.971 | 78.101 |
| Almeno un valore formalmente valido | 76.604 | 77.731 |
| Conferma singola stretta | 72.226 | 73.241 |
| Identificativi formalmente validi distinti | 70.418 | 71.631 |
| CF riconoscibile | 6.693 | 6.906 |
| CF formalmente valido | 6.591 | 6.803 |
| Partita IVA riconoscibile | 1.807 | 1.947 |
| Partita IVA formalmente valida | 1.791 | 1.931 |
| Entrambi riconoscibili | 192 | 265 |
| Entrambi formalmente validi | 187 | 259 |
| Almeno un numero di tipo incerto | 71.218 | 72.101 |
| Numero di tipo incerto formalmente valido | 70.900 | 71.780 |
| Più valori riconoscibili | 3.152 | 3.259 |
| Disaccordo tra valori strutturati e campo originale | 634 | 634 |
| Campo presente senza valore riconoscibile | 1.764 | 1.900 |
| Senza campo utilizzabile nel dettaglio | 73 | 79 |

I tipi di identificativi possono sovrapporsi. Un numero sotto intestazione mista resta di tipo incerto senza evidenza specifica. Le 266 posizioni documentate solo tramite ricevuta sono escluse dai conteggi di dettaglio. Un campo inutilizzabile nell’estrazione non basta per dichiarare che l’originale ne sia privo.

## Sei griglie PDF

A parità di selezione la verifica ha coperto 1.272 posizioni in sei autorità, il 21,15% delle 6.014 residue. Le 1.905 righe fisiche comprendono 633 ripetizioni già ricondotte alle posizioni selezionate. Per le altre 100 autorità i conteggi sono invariati. Le intestazioni e le celle dei PDF sono verificate con due lettori e con le impronte delle griglie e dei riferimenti fisici.

| Autorità | Controllate | Riconoscibile | Almeno uno valido | CF valido | IVA valida | Entrambi validi | Numero valido di tipo incerto |
|---|---:|---:|---:|---:|---:|---:|---:|
| Rimini | 426 | 426 | 425 | 0 | 0 | 0 | 425 |
| Nuoro | 285 | 276 | 274 | 75 | 140 | 72 | 132 |
| Pavia | 219 | 214 | 214 | 35 | 0 | 0 | 211 |
| Livorno | 155 | 29 | 29 | 29 | 0 | 0 | 0 |
| Massa-Carrara | 130 | 130 | 130 | 18 | 0 | 0 | 112 |
| Treviso | 57 | 55 | 55 | 55 | 0 | 0 | 0 |
| Totale | 1.272 | 1.130 | 1.127 | 212 | 140 | 72 | 880 |

A **Rimini** le 47 righe di aggiornamento prive delle date restano separate. La cella fiscale è vuota in una, le altre 46 hanno un numero formalmente valido. L’elenco generale e le dieci sezioni non vanno sommati. Nessuna delle 47 righe trova riscontro esatto per denominazione normalizzata o numero valido nelle 426. Un numero formalmente valido ricorre su due righe selezionate con denominazioni non coincidenti. L’attribuzione richiede un controllo separato. La [ricerca delle prime domande](../sources/pending-source-reviews-2026-12-26.md) resta aperta.

A **Livorno** 98 campi contengono dieci cifre, 26 ne contengono nove e due ne contengono otto. Nessuno è stato completato. A Pavia rimane un disaccordo fra lettori. A Nuoro cinque posizioni hanno celle discordanti fra ripetizioni. I controlli sono riproducibili tramite [documentary_fiscal.py](../../scripts/documentary_fiscal.py).

## Matera

La coppia da 327 righe del primo confronto univa il primo file corrente da 287 righe e un file storico da 40. Delle 77 candidate, 76 provenivano dal primo file e una dal secondo. Per 65 la stessa denominazione e lo stesso codice risultano già nell’altra serie di luglio. Altre otto righe trovano riscontro in almeno uno dei due file intermedi delle iscritte. Il residuo di quattro righe corrisponde a tre coppie codice e denominazione.

La coppia riletta nella [pagina istituzionale](https://prefettura.interno.gov.it/it/prefetture/matera/evidenza/white-list) archiviata il 28 dicembre è diversa.

| File | Iscritte | Richieste | Aggiornamenti | Totale |
|---|---:|---:|---:|---:|
| Primo | 254 | 33 | 0 | 287 |
| Secondo | 0 | 33 | 67 | 100 |

Le 387 righe hanno 333 codici fiscali distinti, tutti formalmente validi. Dei 54 condivisi fra i due file, 33 sono associati a una richiesta in entrambi, 21 a iscrizione e aggiornamento. La coincidenza non accerta l’unicità di una pratica. La selezione di luglio resta di 338 presenze, 329 codici distinti. I codici in comune sono 318, undici sono visibili solo a luglio e quindici soltanto nella coppia corrente rispetto a luglio.

Delle 129 righe senza corrispondenza nella stessa serie, 111 trovano riscontro nell’altra serie e 18 restano da esaminare. Per queste ultime il confronto con le altre autorità non trova corrispondenze nei 79.742 dettagli di 82 autorità. Per altre 5.008 presenze manca il dettaglio confrontabile. I tre file intermedi locali danno riscontro a 13 delle 18 righe. Le cinque rimanenti corrispondono a tre coppie codice e denominazione. Il confronto è circoscritto alle righe leggibili e non dimostra l’inizio o la fine di un’attività.

La [verifica delle sovrapposizioni](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52352997560/job/161925223419) conferma che soltanto due delle tre coppie residue sono comuni ai due confronti. Una è esclusiva di ciascun confronto. Le 16 righe correnti che richiedevano una revisione per ripetizioni nei file intermedi hanno la stessa denominazione e lo stesso codice associati a stati diversi. Le osservazioni rimangono separate.

Nel primo foglio intermedio le 55 righe trattenute riguardano aggiornamenti. Usando le colonne dell’intestazione, nessuna delle 55 restituisce un codice formalmente valido o un nome coincidente con il file intermedio successivo. Il [controllo per cella](../../scripts/matera_timeline.py) esamina un possibile spostamento delle colonne. Ogni ipotesi richiede riscontri nella stessa riga fisica. Per accettare un intero blocco come ipotesi di ricerca servono una disposizione uniforme e una corrispondenza uno a uno con le righe dello stesso stato dell’altro file. Anche in caso di esito positivo si conservano separatamente i campi sotto le intestazioni originali. Il controllo non assegna date né promuove le ipotesi nel registro.

La [coda delle edizioni](../../scripts/edition_pipeline.py) trattiene la coppia per la verifica dei ruoli. L’intestazione del primo file non consente di trattare tutte le righe come iscrizioni. I due allegati risultano entrambi acquisiti dal 16 ottobre. Il giorno di pubblicazione ufficiale non è documentato. Le date nei nomi dei fogli restano indizi.

## Controlli operativi

[Monitoraggio](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52349370052) · [Censimento](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52349888888/job/161916165772) · [Code](operational-queues.md)

La selezione ha 79.728 schede, 79.657 denominazioni e 5.360 presenze minimizzate. La copertura documentale del prodotto è parziale in 32 autorità. Il distinto controllo di completezza di tutti i ruoli e allegati dà 100 autorità parziali e sei non verificabili, nessuna integralmente certificata.

Sulle 106 autorità monitorate restano incompleti i controlli di Aosta e Pistoia. Delle 188 serie, 128 hanno una data della fonte e 60 solo una data di osservazione. Il tempo dal primo collegamento attribuibile alla cattura è misurabile per 40 serie, con mediana di 9,352 secondi e media di 12,946. In quattro casi è documentata una lettura positiva online entro 48 ore dal primo collegamento. Negli altri 36 il limite superiore non basta a concludere che vi sia stato un ritardo. Il tempo fra pubblicazione ufficiale e prima messa online non è misurabile su scala nazionale.

Fra 21 coppie di allegati da esaminare, una coincide con il registro delle presenze (Lucca). Due presentano indizi di date successive su entrambi i ruoli (Brescia e Brindisi) e tre su un solo ruolo (Asti, Viterbo e Foggia). Le altre 15 richiedono un riesame. La verifica riguarda soltanto le coppie per le quali sono disponibili entrambe le impronte. Gli aggregati di Brindisi e il registro individuale seguono approvazioni distinte.

## Verifiche mirate e trasformazioni private

L’[ultima raccolta nazionale pianificata esaminata](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52302504466) ha impiegato 3.928 secondi sommando la durata di 14 job. La [rilettura mirata](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52349370052) ne ha impiegati 95 su tre job. Il secondo intervento ha riguardato solo Milano. Le due misure descrivono carichi diversi, escludono le esecuzioni successive e non rappresentano minuti fatturati. Il calcolo usa la differenza tra fine e avvio di ogni job effettivamente eseguito.

Per Milano il corpo è passato da 992.023 a 12.128 byte e poi a 992.522 nella rilettura mirata. Sono conservate anche le risposte intermedie. La riduzione di dimensione ha attivato il controllo e non è stata interpretata come variazione del numero di imprese.

Confronto fra la [trasformazione precedente](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52349695581) e la [verifica successiva](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52350983873).

| Controllo sul lotto | Prima | Dopo |
|---|---:|---:|
| Serie associate rilette dal deposito privato | 9/12 | 12/12 |
| Quarantene delle serie associate | 3 | 0 |
| Confronti candidati con ricevuta riletta | 24/24 | 24/24 |
| Documenti candidati estratti | 20 | 22 |
| Allegati separati per revisione | 1 | 2 |
| Nuove quarantene dei documenti candidati | 3 | 0 |
| Righe candidate estratte | 10.311 | 10.451 |
| Righe fisiche trattenute nel campione candidato | 1.376 | 1.394 |

A [Lodi](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52350983873/job/161921463928) la lettura delle 269 righe settoriali restituisce 169 osservazioni e il secondo file otto posizioni. Su 177, 176 hanno almeno un identificativo formalmente valido. A [Milano](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52350983873/job/161921464090) sono state recuperate 2.665 osservazioni, 2.653 con almeno un identificativo formalmente valido. Una delle 4.292 righe fisiche è stata isolata per un problema di codifica. Le 2.842 osservazioni di Lodi e Milano sono revisioni private e non si sommano alle 85.088 presenze.

Nel [campione delle fonti candidate](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52350983873/job/161921464030) Imperia aggiunge 121 righe e Prato 19. Il maggior numero di righe trattenute corrisponde a 13 e cinque righe dei due documenti divenuti leggibili. L’allegato di Parma resta separato. I risultati riguardano il lotto, senza estensione alle altre edizioni o alla coda nazionale.

La [sonda SQL](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52350983873/job/161921249988) ha segnalato indisponibilità e zero scritture. Le quattro partizioni hanno completato le operazioni sul deposito privato. La verifica storica separata di alcuni fogli di Brescia, Vicenza e Novara conserva un esito negativo per fogli vuoti o dimensioni dichiarate fuori limite. Il suo risultato è visibile nel primo job di trasformazione. Il completamento del processo avviato da un push non dimostra l’esito della prossima esecuzione settimanale.

## Residuo per autorità

La [graduatoria automatica](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52352335998/job/161922917840) si aggiorna nel riepilogo del processo protetto. Restano posizioni da verificare in 18 autorità. Ogni riga simula l’esame di tutte le posizioni residue di quell’autorità e di quelle precedenti, a denominatore invariato. L’ordine considera il volume e non stima il costo né il numero di identificativi recuperabili.

| Autorità | Residuo | Totale ipotetico | Copertura ipotetica |
|---|---:|---:|---:|
| Como | 413 | 80.759 | 94,912% |
| Terni | 383 | 81.142 | 95,362% |
| Vicenza | 360 | 81.502 | 95,786% |
| Vibo Valentia | 334 | 81.836 | 96,178% |
| Rovigo | 327 | 82.163 | 96,562% |
| Oristano | 302 | 82.465 | 96,917% |
| Teramo | 282 | 82.747 | 97,249% |
| Rieti | 277 | 83.024 | 97,574% |
| Mantova | 266 | 83.290 | 97,887% |
| Novara | 254 | 83.544 | 98,185% |
| Ragusa | 251 | 83.795 | 98,480% |
| Biella | 248 | 84.043 | 98,772% |
| Latina | 243 | 84.286 | 99,057% |
| Verona | 214 | 84.500 | 99,309% |
| Varese | 199 | 84.699 | 99,543% |
| Monza e della Brianza | 165 | 84.864 | 99,737% |
| Sondrio | 159 | 85.023 | 99,924% |
| La Spezia | 65 | 85.088 | 100,000% |

## Riproduzione

Usare le righe aggregate `fiscal_area` dei due job protetti collegati in apertura. Verificare che per ciascuna delle 106 autorità il numero di presenze coincida nelle due esecuzioni e nella somma delle serie di `presenze.json`. Ricostruire il totale come dettaglio, sole ricevute e residuo. Sommare le misure di posizione per autorità. I conteggi di valori distinti vanno letti dalla riga nazionale, perché lo stesso identificativo può comparire in più territori.

La [ricostruzione delle osservazioni](../../scripts/matera_timeline.py) conserva le righe e i riferimenti fisici nell’archivio privato. Per le verifiche di pubblicazione confrontare i nove file con il manifesto del monitoraggio. Nessun dettaglio personale è necessario per ricalcolare i saldi aggregati.
