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
