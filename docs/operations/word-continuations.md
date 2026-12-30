# Chieti, verifica privata delle righe Word sospese

La [prova v3 del 29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52432598389/job/162195617861)
su `75f448cfe2a3390b48d74c3ffc333aab6878d416` ha conservato 485 coppie
di celle su 691 righe con intestazione DocBook locale. Entrambi i lettori
hanno contato 1.387 righe fisiche. Nessuna delle dieci intestazioni ha
superato il confronto nativo di v3. La [prova precedente](word-candidate-review.md)
rimane immutata, inclusa la quarantena del trasformatore.

| Righe del documento | Numero | Trattamento |
|---|---:|---|
| Intestazioni e riga vuota | 10 + 1 | Delimitano i blocchi e non generano coppie |
| Coppie già conservate | 485 | Solo verifica della prova e dei riferimenti originali |
| Campo fiscale sospeso con intestazione locale | 195 | Riesame del singolo letterale con i due lettori |
| Denominazione o struttura sospesa | 2 + 9 | Conservare la sospensione iniziale |
| Senza intestazione locale DocBook | 685 | Richiedere continuità documentata nella tabella Word |

Il denominatore è di 1.376 ricorrenze settoriali, comprese le 880 da
riesaminare. Le ricorrenze possono ripetersi per attività. Questi conteggi
non stimano le imprese uniche, le iscrizioni o le schede pubblicabili.

## Condizioni di prova

Il [lettore incrementale](../../scripts/review_word_continuations.py) ripete
la selezione congelata e legge solo la ricevuta delle iscritte di Chieti
e il suo originale di 2.600.448 byte. Verifica le seguenti impronte SHA-256.

* Originale `80a0f2bbfeab09a6ce7c42082fab47dc67302d9b850302b512732a70425ba86b`.
* Prova v3 `f2a4abd977cb96837cc48fc46ba3b42a53ea037ea89cf0db59aedf6a7c2f464a`.

Richiedere medesimi rifiuto, acquisizione e manifesto, 22 tabelle e profilo
DocBook identico. Rileggere l'oggetto privato, verificare le 485 coppie
già conservate sulle celle letterali, tutte le posizioni sospese e il
confronto nativo originario. Ogni discordanza nella popolazione interrompe
la nuova verifica.

Il lettore DOC generico separa la prima cella all'ultimo ritorno di
paragrafo. La nuova verifica usa le proprietà binarie del paragrafo
(`PAPX`) per conservare i frammenti interni della medesima cella
d'intestazione. Serve la marcatura diretta `sprmPFInTable` affermativa.
In assenza di prova il paragrafo delimita il blocco. Restano obbligatori
i sei delimitatori di cella e il terminatore di riga Word verificato.

Solo per le etichette delle intestazioni il confronto ammette la resa
tipografica delle maiuscole, degli a capo, del trattino discrezionale e
del trattino unificatore. Si confrontano tutte le sei celle e le due
letture devono riconoscere autonomamente il medesimo tracciato. Le prove
sintetiche riproducono questi fenomeni. Solo la rilettura protetta può
misurarne la presenza nell'originale.

Tra intestazione e riga occorre una sequenza continua. Un paragrafo
esterno, un vuoto, una nuova etichetta incerta o un disaccordo fra i
lettori interrompono l'associazione sino alla prossima intestazione
verificata. Il solo ordine dei record non autorizza alcun collegamento.
Per ciascuna coppia restano obbligatorie sede presente e date leggibili
ordinate. Il campo fiscale ammette una sola sequenza contigua, con
controllo formale positivo, anche dopo un'etichetta congiunta completa.
Le etichette congiunte non qualificano il dato come codice fiscale o
partita IVA. Non scegliere fra più numeri, unire frammenti, aggiungere
zeri o recuperare valori da altre celle.

## Verifica e ripresa

Eseguire localmente le [prove sintetiche](../../tests/test_word_continuations.py)
con `python -m pytest -q tests/test_word_continuations.py tests/test_word_candidates.py`.
Il job protetto `replay-916` richiede la cronologia necessaria alle selezioni,
antiword e l'ambiente di archivio già esistente. Per `replay-916` usare il
solo marcatore `[word-continuations]` sul push approvato di `main`, con SHA
uguale alla revisione dell'evento. Comando del job
`PYTHONPATH=src:scripts python scripts/review_word_continuations.py`.
Non richiede Writer, nuove acquisizioni, accesso SQL o modifiche ai lettori
di produzione.

Nello stesso push, `[campobasso-applicant-history]` richiede a `review-914`
le sole domande DOCX e `[residue-map] [word-cells]` richiede a
`protected-pairs` i campi delle sei serie selezionate. I tre job hanno
originali, ricevute e saldi distinti. Eseguire ogni richiesta una sola volta.
Per la ripresa escludere quelle già riuscite e preservare le prove pregresse.

* Con `run(store)` nessun deposito. Con revisione fidata, conservare solo
  il nuovo insieme distinto nella stessa area privata delle osservazioni.
  Richiedere identità del contenuto e rilettura dopo il deposito condizionale.
  Restano distinti celle e riferimenti DocBook, celle native e coordinate
  delle righe Word. L'indice DocBook non è un numero di pagina.
* Nel riepilogo `candidate_word_continuations` esigere una ricevuta, 485
  coppie precedenti confermate, zero promozioni e dieci intestazioni
  suddivise tra confermate e sospese. `alignment` conta separatamente
  le cause strutturali. Un'interruzione può sospendere più righe.
  `previous_fiscal` ripartisce le 195 celle già attribuite alla colonna
  fiscale, anche se la seconda lettura blocca l'associazione.
* Le categorie in `groups` devono sommare a 685 e 195. La somma di
  `eligible_pairs` e `held_targets` deve essere 880. Per attribuire un
  incremento esigere `retained_pairs` positivo e uguale a `eligible_pairs`.
  Le undici sospensioni non riesaminate restano nel saldo. In caso di
  errore registrare lo stadio e conservare la prova v3. Non attribuire
  incrementi in assenza del riscontro del deposito.

Registrare in #808 solo risultati aggregati e collegamento al job.
Conservare il rifiuto originario. Un revert revisionato del percorso
lascia disponibili entrambe le prove. Nessuna nuova associazione di
fonte, data di edizione, identità o decisione di pubblicazione.

## Storia delle due serie DOC

Il job 162377900721 di [#1026](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/1026)
su `b7087c76` ha aggiunto 33 coppie alle 485 conservate nelle iscritte.
Le 685 righe senza intestazione ricadono tutte dopo una separazione di
paragrafo Word. Tutti e 12 gli inizi di tabella privi di testata hanno
questo limite. La disposizione delle colonne da sola non prova la
continuità. Restano 847 posizioni sospese fra le 880 riesaminate e 11
fuori da quel riesame, su 1.376 ricorrenze. L'originale non viene
riaperto dal [recupero storico](../../scripts/recover_chieti_history.py).
Si controllano la ricevuta e le copie private v3 e incrementale, compresa
l'impronta `a7b45b86fa3ed5c1cc5b27e59a4d058d3af7c0c6eeddd9849222b0aadd76203c`.
Le 518 coppie già conservate restano fuori dai nuovi conteggi.

| Ruolo candidato | DOC distinti del 28 dicembre | Già esaminati | Altri DOC | Byte da rileggere |
|---|---:|---:|---:|---:|
| Iscritte | 23 | 1 | 22 | 56.700.928 |
| Domande | 17 | 0 | 17 | 9.086.464 |

Le impronte delle due selezioni ordinate comprendono le acquisizioni,
le ipotesi e le configurazioni del [gruppo Word](word-candidate-review.md).
La cronologia degli allegati ammessi dal filtro coincide con questi 40
originali. Nello stato robot `506e681e` le medesime ipotesi coprono ancora
23 e 17 impronte, senza altre versioni. Tre DOC senza ruolo, su collegamenti
fuori dal filtro, restano esclusi. Le edizioni selezionate di settembre
hanno impronte diverse. I numeri in tabella misurano il perimetro di
lettura, senza attestare versioni amministrative distinte.

Controllare catalogo, manifesto, istante e byte di ciascuna acquisizione.
Per le iscritte servono le sei colonne e le due date leggibili ordinate.
Per le domande servono il paragrafo DocBook con l'esatta intestazione
storica, sette celle e il separatore di fine riga per ogni blocco BEL.
La quarta cella contiene il campo fiscale, la sesta la data della domanda.
Le coordinate private indicano tabella e riga oppure paragrafo e prima
cella BEL, partendo da uno e includendo la testata. In entrambi i ruoli
la storia principale del DOC deve confermare la larghezza, i terminatori,
l'intestazione e la riga. Si mantengono le interruzioni già descritte.
Una testata successiva verificata può aprire un nuovo blocco. Le date
delle righe non indicano la data dell'edizione, che resta sconosciuta.

Usare il solo marcatore `[chieti-word-history]` per `replay-916` sul push
autorizzato di `main`. Il job usa antiword e l'ambiente esistente
`evidence-archive`. Lavora in sequenza senza nuove acquisizioni o SQL.
Verificare il riepilogo `chieti_word_history` separatamente per serie.

* Esigere 22 e 17 acquisizioni verificate, 518 coppie pregresse sulle
  sole iscritte, nessun errore e due indici privati riletti. In ciascuna
  serie, nuove copie e riusi, documenti senza coppie e sospensioni di
  struttura devono quadrare con le acquisizioni.
* Solo `new_versions` e `new_pairs` misurano il nuovo deposito privato.
  `cf`, `vat` e `untyped` riguardano le coppie rilette nelle versioni
  del gruppo, inclusi i riusi. Un'etichetta congiunta non qualifica un
  numero. I saldi piccoli e complementari sono oscurati.
* `boundary_holds` e `field_holds` distinguono interruzioni della griglia
  da problemi nelle celle. Un errore tecnico impedisce di attestare
  l'indice della serie interessata. Le altre prove restano recuperabili.
  Le copie sono immutabili anche dopo un revert. Una ripresa riusa i
  risultati identici e richiede il riscontro dei byte completi.
* Nessun aggiornamento di associazioni, quarantene, schede pubbliche o
  date di fonte. `audit` è in sola lettura salvo richiesta esplicita di
  conservazione. Test locale con `pytest -q tests/test_recover_chieti_history.py`.

## Ripresa sulle posizioni sospese di Chieti

Il [job 162395585966](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52492995583/job/162395585966)
ha verificato i 39 DOC. Sulle iscritte ha riletto l'indice privato
`f9a07141a401706be51ab94e5e08cfc78a6e8028f6bda49dcb6d8874d4338035`.
Il job è rimasto in errore per l'assenza dell'indice delle domande.

| Serie candidata | DOC verificati | Nuove coppie private | CF | IVA | Tipo incerto | Sospensioni di struttura | Sospensioni di campo |
|---|---:|---:|---:|---:|---:|---:|---:|
| Iscritte | 22 | 8.596 | 22 | 7.636 | 938 | 15.223 | 6.248 |
| Domande | 17 | 0 | 0 | 0 | 0 | 3.147 | 0 |

Sommandovi le 518 precedenti, le iscritte hanno 9.114 coppie conservate
in privato. Nessuna nuova edizione pubblicata o quarantena chiusa.

Nelle domande ogni DOC ha una sola testata confermata. La prova in
sequenza sospende tutte le righe successive a una discordanza fino alla
prossima testata. Il saldo aggregato non individua la prima causa.
Per la ripresa usare `[chieti-bel]` come unico marcatore di `replay-916`
su `main`. Il job esegue
`PYTHONPATH=src:scripts python scripts/recover_chieti_history.py --bel`.

* Riprodurre prima sulle stesse letture le sospensioni delle 17 domande.
  Le posizioni devono chiudere a 3.147. Per le iscritte verificare invece
  l'indice per impronta, selezione, acquisizioni e saldi. Riaprire soltanto
  i DOC con `reader_disagreement`. Verificare la copia privata collegata,
  il censimento delle righe, le coordinate e i letterali di tutte le
  coppie pregresse. Limitare le nuove coppie alle posizioni così sospese.
  Se mancano tali posizioni, riusare l'indice senza rileggere i DOC.
* Per ciascuna posizione occorre una prova diretta nella stessa tabella
  DocBook o nello stesso paragrafo BEL della testata. Verificare in
  entrambi i lettori l'intera riga, compresi attività ed esito, e
  l'univocità di denominazione, sede, campo fiscale e data o date nel
  blocco. Restano obbligatori i controlli sui valori letterali già descritti.
* Al terminatore di riga della storia principale Word, controllare
  `sprmTDefTable`, tutte le celle e l'assenza di unioni e divisioni,
  come per il [confronto fiscale](fiscal-word-cells.md). Per ogni colonna
  il centro dell'intervallo in testata deve ricadere strettamente
  nell'intervallo della riga e viceversa. Conservare entrambi i profili
  nella prova privata. Una riga discordante o con nome su più paragrafi
  resta sospesa. Per quella successiva serve una prova propria. Una
  separazione esterna, una riga vuota o un'etichetta incerta interrompono
  l'intero blocco anche quando riguardano posizioni fuori dal riesame.
* Nel riepilogo `chieti_bel`, verificare `requested` uguale a `verified`,
  17 originali delle domande e 22 riferimenti indicizzati delle iscritte.
  Richiedere indici riletti e zero errori. Un riesame senza coppie
  conservate non supera il controllo. Le copie già presenti non si
  sommano al nuovo deposito. `boundaries` e `fields` ripartiscono le righe
  sospese. `differences` e `difference_types` contano le celle discordi,
  anche più di una per riga. I confronti su codifica e a capo servono
  solo a distinguere le cause. Nessuna sostituzione di caratteri.
  `pooled` raggruppa le classi piccole e i loro complementi.
