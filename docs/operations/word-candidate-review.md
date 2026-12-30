# Ricevute Word non associate del 28 dicembre 2026

Il [trasformatore 52393971951, tentativo 1](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393971951)
ha prodotto 17 estrazioni private e 7 quarantene su 24 nuovi tentativi. I
14 rifiuti riusati sono già oggetto della [verifica precedente](automatic-candidate-extraction.md#verifica-delle-14-quarantene-del-28-dicembre-2026).
Le due prove Word qui esaminate appartengono alle sette nuove quarantene.

## Popolazioni distinte

Lo stato robot `2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a` e il codice
`493953deba81b05bedb43168b60266f1772e3974` individuano 1.434 ipotesi
di lettura. Per 88 di queste il solo lettore disponibile per il formato
rifiuta la data vuota prima di leggere le celle. Tale data è obbligatoria
per un candidato privo di associazione. Campobasso richiede la data della
precedente edizione DOCX e Chieti quella delle precedenti edizioni DOC.
Il file di Campobasso per le iscritte è un foglio di calcolo e segue un
percorso separato. Non riutilizzare date, valori o totali di altre edizioni.

| Ipotesi | Controllo corrente | Storico | Totale | Rifiuti nuovi oggetto della verifica |
|---|---:|---:|---:|---:|
| Campobasso, domande DOCX | 48 | 0 | 48 | 1 |
| Chieti, iscritte DOC | 1 | 22 | 23 | 1 |
| Chieti, domande DOC | 1 | 16 | 17 | 0 |
| Totale | 50 | 38 | 88 | 2 |

Le 88 ipotesi sono un profilo dei metadati. I documenti effettivamente
trattabili dipendono dalle ricevute. Non estendere i risultati delle due
riletture agli altri 86. Per riprodurre le sole selezioni con gli oggetti
Git delle revisioni indicate, dalla radice del repository eseguire

```sh
PYTHONPATH=src:scripts python -c 'from review_word_candidates import cohort; p, c = cohort(); print(p, len(c))'
```

## Verifica delle due ricevute

[Il lettore](../../scripts/review_word_candidates.py) ricostruisce le 72
chiavi ordinate delle quattro partizioni e verifica separatamente l’impronta
dei riferimenti Word. Nel [job 162065824907](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52393971951/job/162065824907)
della partizione zero si esaminano solo la seconda e la quinta delle sei
nuove prove, dopo dodici riusi. Ogni lettura richiede che la ricevuta
appartenga alla finestra UTC del passo 62, dalle 22:07:08 alle 22:07:29
estremi inclusi, sulla revisione esatta. La ricevuta non registra l’ID del
job. Occorrono inoltre il rifiuto `registered_reader` con `RuntimeError`
e zero righe, la verifica del manifesto, dell’acquisizione e delle impronte
dei byte. Ogni discordanza ferma quel documento.

* Campobasso riusa il [censimento DOCX](../../src/white_list_archive/acquisition/dec10_followup_review.py).
  Il lettore riscontra una tabella, le intestazioni iniziali e ripetute,
  la denominazione in colonna 1, il campo fiscale in colonna 4 e una data
  di domanda leggibile in colonna 6. Le celle unite o modificate e i campi
  dinamici richiedono un esame separato.
* Chieti riusa il [censimento DOC](../../src/white_list_archive/acquisition/chieti_archive_preflight.py)
  e il [controllo DocBook](../../src/white_list_archive/acquisition/rovigo_intake.py)
  della conversione locale con antiword. Sono necessarie sei colonne e
  intestazioni esplicite per ogni tabella. La denominazione e il campo
  fiscale si trovano nelle colonne 1 e 3. Le date devono essere leggibili
  e ordinate. Le ricorrenze settoriali rimangono distinte.

Si conserva solo una coppia nella stessa riga, con sede presente e singolo
identificativo letterale formalmente valido. Il nome e la cella fiscale
originale sono distinti dal codice letto. I riferimenti di tabella, riga
e colonna partono da uno e si riferiscono rispettivamente alla griglia
DOCX o alla conversione DocBook. Le coppie non attestano un'identità
riconciliata, un titolo amministrativo o la completezza dell’edizione.

## Accettazione e ripresa

La funzione `run(store)` verifica senza scrivere. Nel job protetto già
esistente, con cronologia completa, antiword e archivio delle prove,
`run(store, revision)` usa la revisione del job per la conservazione
privata a indirizzo di contenuto. Ogni deposito è condizionale e richiede
rilettura integrale. La stessa revisione con lo stesso risultato riusa
l’oggetto. Nessuna modifica alle ricevute, alla chiave di riuso del
trasformatore o agli eventi di attivazione.

Richiedere due ricevute verificate, due letture, nessun errore e zero
promozioni. Per documento confrontare le zero righe del rifiuto con le
coppie ammissibili alla sola verifica privata. Le righe fisiche devono
quadrare con intestazioni, righe vuote, coppie ed eccezioni trattenute.
Solo `retained_pairs` misura coppie conservate e rilette. Un errore mantiene
la quarantena e va segnalato anche se l’altro documento è stato riletto.
Non pubblicare celle, URL, chiavi o messaggi di errore. Registrare soltanto
i saldi aggregati del job protetto nel tracker #808.

Verifica locale con `pytest -q tests/test_word_candidates.py`. Le fixture
sono sintetiche. Un revert revisionato rimuove il percorso e preserva le
prove private già conservate. Nessun aggiornamento SQL o pubblico.

Il marcatore letterale `[word-52393971951]` nel messaggio del merge autorizzato
attiva soltanto per quella revisione il ramo dedicato di `replay-916` su
`main`. Il job usa lo stesso ambiente di archivio, senza accesso SQL. Esigere
il riepilogo `candidate_word_evidence` con due risultati, due ricevute e un
saldo positivo per ciascun documento. Se il lettore si arresta, conservare
la causa e gli esiti già verificati. Non usare il marcatore in un commit
che richieda anche la prova sulle immagini o il recupero dei fogli.

### Rilettura per settori di Chieti

Il [primo riscontro](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52429719113/job/162185863610)
su `55369265981b874faf080d2dd2cc0f81174daf95` ha verificato entrambe le
ricevute. Per Campobasso ha conservato 36 coppie su 36 righe e riscontrato
4 intestazioni su 40 righe fisiche. Per Chieti il primo blocco di dati
senza intestazione locale è stato sufficiente a interrompere l'intera
lettura. Il job è fallito. Non risulta accertato che quel blocco sia la
continuazione di una tabella precedente.

Per isolare il problema esigere **entrambi** i marcatori
`[word-52393971951] [word-sectors]` sullo stesso push autorizzato.
In questo percorso il controllo riproduce l'oggetto di Campobasso con la
revisione originale, ne legge i byte dal deposito e ne esige la medesima
impronta senza richiedere una seconda scrittura. Su Chieti si applica
esclusivamente all'impronta `80a0f2bbfeab09a6ce7c42082fab47dc67302d9b850302b512732a70425ba86b`.
Ogni tabella DocBook riparte senza associazioni. Le righe precedenti
all'intestazione verificata restano sospese. Anche un'etichetta non
risolta interrompe l'associazione sino alla prossima intestazione
verificata. Nessun recupero per semplice posizione o somiglianza tra righe.

La quadratura conserva anche i segmenti trattenuti. `physical_rows`
è la somma di intestazioni accertate, vuoti e `data_rows`. Quest'ultimo
conteggio include le righe non risolte, anche eventuali etichette.
Contare le coppie riusate a parte. Esigere esito positivo per entrambe
le letture, conservazione privata v2 delle sole coppie verificate di
Chieti, nessuna promozione, restituzione delle cause di ogni sospensione.
Il percorso originale resta riproducibile con il solo primo marcatore.

### Verifica delle celle DOC

La [rilettura per settori](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52431194181/job/162190828881)
ha confermato il riuso delle 36 coppie di Campobasso. Su Chieti ha
riscontrato 22 tabelle DocBook e 1.387 righe fisiche, di cui 10
intestazioni, una vuota e 1.376 da verificare. Delle 691 sotto una
intestazione, 682 sono state fermate dal controllo del nome e 9 da quello
di struttura. Altre 685 non avevano intestazione locale. Nessuna coppia di
Chieti è stata conservata. Il job è fallito come previsto per il saldo zero.

La conversione antiword 0.37 in DocBook aggiunge un ritorno a capo e
indentazione ai margini di ogni elemento `entry`. La prova riproducibile
`test_docbook_margin_is_not_part_of_name_control_check` verifica il caso
reale del formato mediante una cella sintetica. Il percorso v3 conserva
il testo letterale e ne distingue il contenuto privo dei soli margini
ASCII di impaginazione. Tabulazioni e interruzioni interne, caratteri
illeggibili e più identificativi restano esclusi.

Usare insieme `[word-52393971951] [word-sectors] [word-cells]` nel
messaggio di integrazione. Servono lo stesso profilo completo di Chieti
e l'impronta esatta dell'oggetto già riletto per Campobasso. Il secondo
lettore usa i delimitatori nativi e i terminatori di riga DOC con il
medesimo limite di caratteri di Rovigo. La sola eccezione di dimensione è
circoscritta all'originale verificato di 2.600.448 byte. Il lettore richiede
anche la medesima larghezza di sei celle e la medesima popolazione fisica.

Un segmento senza intestazione DocBook può ricevere una coppia solo quando
il documento binario mostra un'intestazione esplicita nella stessa sequenza
contigua di righe Word e concordano tutte e sei le celle. Un paragrafo
intermedio, una riga vuota o discorde interrompono la sequenza. Nella
prova privata rimangono i due riferimenti, compresa la riga nativa
dell'intestazione. Il riscontro nativo non è disponibile se il lettore si
ferma. In tal caso si misurano solo le righe con intestazione DocBook
locale verificata. Distinguere le coppie per tipo di intestazione,
quelle corroborate da entrambi i lettori e le cause dei residui.

### Versioni DOCX delle domande di Campobasso

Il [recupero storico](../../scripts/recover_campobasso_applicants.py) usa
le stesse revisioni di stato e configurazione del 28 dicembre. Le 48
impronte distinte coprono l'intera cronologia DOCX candidata di Campobasso
in quello stato. L'originale già selezionato dell'11 agosto è escluso.
Prima di scrivere si riproduce la ricevuta nota e si rilegge l'oggetto
delle 36 coppie originarie. Le altre 47 versioni (1.385.147 byte) sono
candidate. La selezione da sola non dimostra l'esistenza di altre
quarantene né il numero di edizioni amministrative.

Per attivare il recupero usare una volta il marcatore isolato
`[campobasso-applicant-history]` nel messaggio del merge autorizzato su
`main`, separatamente da `[word-52393971951]`. Il job `review-914` usa
l'ambiente `evidence-archive` e la cronologia completa. Per ogni versione
si verificano catalogo, manifesto, istante di acquisizione e byte
originali. Il lettore XML applica i controlli DOCX sopra descritti.
`python-docx` deve confermare intestazioni nelle stesse posizioni e
coppie letterali sulle medesime righe. Le date delle domande servono
solo a verificare la struttura. La data di edizione resta sconosciuta.
Una discordanza di ruolo sospende la coppia. Un numero senza etichetta
in una colonna mista conserva il tipo indeterminato.

Nel riepilogo `campobasso_applicant_history` richiedere `prior_pairs=36`,
`verified=47`, assenza di errori e conferma della rilettura dell'indice
privato. Le 47 versioni si ripartiscono fra `snapshots`, `layout_holds`
e `without_pairs`. Solo `new_versions` e `new_pairs` misurano il nuovo
deposito dopo rilettura integrale. I riusi sono separati, anche dopo
una scrittura concorrente. `cf`, `vat` e `untyped` suddividono le coppie
conservate sulle 47 versioni, inclusi i riusi. I piccoli saldi e i loro
complementi sono oscurati. Le ripetizioni fra versioni restano distinte.
Nessun incremento di imprese, presenze pubbliche o edizioni approvate
può essere dedotto da queste misure.

Un errore di provenienza o conservazione lascia intatte le altre prove
e impedisce di attestare un indice completo. Riprendere con lo stesso
marcatore dopo la risoluzione. L'indice e le prove a indirizzo di
contenuto restano privati anche dopo un revert. Il percorso `audit`
è in sola lettura per impostazione predefinita. Il test locale è
`pytest -q tests/test_recover_campobasso_applicants.py`.

### Residui delle domande di Campobasso

La [rilettura delle 47 copie](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52487745759/job/162377900610)
ha conservato 1.177 coppie oltre alle 36 precedenti. L'indice privato
fissa 46 copie con coppie, 17 righe sospese e una ulteriore copia con
intestazione incerta. In `review-914` usare `[campobasso-headers]` sul
push integrato di `main`, separatamente dalla raccolta precedente.

Il [lettore](../../scripts/recover_campobasso_headers.py) verifica l'intero
indice e le prove delle 1.213 coppie. Riapre soltanto il DOCX sospeso e
quelli con posizioni respinte per il campo fiscale. Accetta solo blocchi
delimitati nello stesso modo da due letture, con intestazione locale,
riga e celle concordi anche con il testo XML visibile. Un solo valore
letterale valido deve trovarsi per intero nel campo, senza ricostruzioni.
I casi incompatibili rimangono esclusi. La tipizzazione richiede conferma
dalla fonte e il deposito non stabilisce un legame con la selezione.

Verificare `campobasso_headers`, `prior_pairs=1213` e l'impronta di
`delta` dopo la rilettura. Solo `new_pairs` conta come incremento.
Un valore oscurato non equivale a zero. In assenza di deposito confermato
non dichiarare un recupero. Omettere il marcatore per fermare l'operazione.
Il ripristino del codice conserva le evidenze private.
