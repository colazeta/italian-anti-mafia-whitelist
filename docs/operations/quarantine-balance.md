# Riscontro fisico delle sospensioni di Roma e Perugia · #765

Il [lettore riservato](../../scripts/fiscal_quarantine_balance.py) esamina
due delle [14 quarantene del 28 dicembre 2026](automatic-candidate-extraction.md).
Misura quante coppie già conservate trovano riscontro in una seconda lettura
e quali campi sospesi sono leggibili sugli stessi byte. La posizione fisica
nel PDF è l’unità di misura. Le denominazioni delle serie restano ipotesi.

| Documento candidato | Byte | Coppie v1 | Sospensioni v1 | Posizioni |
|---|---:|---:|---:|---:|
| Roma, iscritte | 505.167 | 1.844 | 363 | 2.207 |
| Perugia, domande | 1.878.756 | 1.035 | 236 | 1.271 |
| **Totale** | **2.383.923** | **2.879** | **599** | **3.478** |

La tabella descrive [la prima conservazione](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52411527115/job/162124489362)
su `39daee3ecd640c0b4fe31a53e10f4b855bac4a84`, confermata dalla
[rilettura di #1001](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52423436679/job/162164909847).
Le 2.879 coppie sono già comprese nelle 4.096 v1 e nelle 4.864 complessive di
quel passaggio. Le 599 sospensioni comprendono anche possibili frammenti.
Il confronto di [#1017](paired-edition-alignment.md) copre gli stessi
1.878.756 byte di Perugia su 183 pagine. Qui serve attribuire i caratteri
della singola cella. Il confronto dei totali di pagina rimane separato.

Le impronte ricostruite dagli indici delle 14, delle sette
([cinque](../../scripts/review_five_candidates.py) e
[due Word](../../scripts/review_word_candidates.py)) e delle [13 quarantene
successive](current-hold-recovery.md) individuano 34 documenti distinti.
Il PDF da 187 pagine di Perugia del tentativo `52421045221-1` è diverso.
La prova sui 34 riferimenti riguarda gli indici Git. Solo i due originali
in tabella sono oggetto di questa nuova verifica nel deposito. Le letture
di Foggia e Gorizia, le immagini di Parma e Pordenone e le altre otto
copie già conservate restano fuori dal confronto.

## Prove e arresti

1. [Ricostruire](../../scripts/review_candidate_receipts.py) le 48 chiavi
   del tentativo `52385071265-1` con codice `69d99b93ad7499525ad8d17519c96ac8c60b3f63`
   e indice robot `49baf598c1d10170594a22b1ae75ba4ef6533f33`. Controllare
   l’impronta delle 14 identità ordinate e le due ipotesi della partizione 1.
   Verificare su ciascuna ricevuta il rifiuto `header_pdf`, l’assenza di
   righe e la finestra del [job 162035580594](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52385071265/job/162035580594)
   dalle 21:05:28 alle 21:05:48 UTC. Verificare catalogo, manifesti,
   acquisizioni, byte e SHA-256. Le impronte dei due originali e delle copie
   v1 sono in `PINS`.
2. Rileggere l’intera copia immutabile v1 per ciascun documento. Richiedere
   corrispondenza esatta dei metadati con la ricevuta e le tre approvazioni
   assenti. Riprodurre il lettore v1 sui byte originali e confrontare il
   digest canonico di contatori fisici, celle ordinate con il testo originale
   e sospensioni ordinate con il motivo. Una posizione compare una sola
   volta. Il vecchio lettore di recupero può evolvere separatamente.
3. Per Roma riprodurre le [fasce](../../src/white_list_archive/parsers/roma_positioned.py)
   di denominazione, sede, campo fiscale e data. Individuare gli inizi di riga
   separatamente nelle parole di pdfplumber e PyMuPDF. Richiedere un riscontro
   univoco in entrambe le direzioni e scarti entro tre punti su entrambi i
   limiti superiore e inferiore. Prima di ammettere un nuovo riscontro chiedere anche
   la dicitura mista `C.F./P.I.` concorde nella prima pagina.
4. Per Perugia riprodurre sul primo reticolo la coppia di intestazioni nelle
   colonne 1 e 4 di sette. Verificare con entrambi i lettori anche le diciture
   di sede e data della domanda. La geometria proviene da pdfplumber. Le
   posizioni dei caratteri provengono dai due motori. La prosecuzione richiede
   gli stessi confini di colonna entro 1,5 punti. Una pagina senza tabella,
   una geometria incongrua o un’altra intestazione interrompe la prova.
5. Confrontare i [glifi](pdf-literals.md) nelle quattro celle. Occorrono
   ordine, punteggiatura, maiuscole e confini di parola concordi per le
   ancore, salvo spazi esterni e ripetuti. Per il campo fiscale richiedere
   una sola linea, margini integri, assenza di caratteri generati o invisibili
   secondo gli attributi del secondo motore, scarti dei centri entro 1,5 punti
   in orizzontale e tre in verticale e intervalli al massimo di 2,5 punti.
   L’accordo riguarda il livello testuale. Il disegno visibile al lettore
   umano e il significato amministrativo richiedono altre prove.
6. Prima di ammettere un riscontro aggiuntivo richiedere una denominazione
   letterale e respingere eventuali diciture amministrative, contatti e
   ulteriori identificativi nel nome. Il filtro conserva le sospensioni
   nei casi ambigui e lascia invariata la prova v1.

## Interpretazione del rapporto

Per ciascun documento `retained` ripartisce le coppie v1 in `corroborated`
e `review`. La seconda voce mantiene visibile l’incertezza del nuovo confronto
e lascia intatta la conservazione precedente. Ogni sospensione v1 ricade in
una sola voce di `held`.

| Esito | Significato e passo successivo |
|---|---|
| `additional_literal` | Solo tra le sospensioni fiscali, un valore singolo supera il controllo formale e tutte le ancore concordano. Il valore esiste come parola integra nel secondo lettore. Si ammettono la dicitura esatta `C.F.` o `P.IVA` con valore separato, oppure spazi introdotti dalla prima estrazione in assenza di glifi di spazio. Qualsiasi conservazione richiede un passaggio distinto. |
| `pair_only_anchor_review` | Campo formalmente valido, nome e sede concordi. Il calendario è assente o inammissibile. La posizione resta sospesa. |
| `short_digits`, `failed_check`, `other_literal` | Testo concorde ma insufficiente. Distinguere valori brevi, formato o controllo fallito e altre parole. Conservare il testo originale senza aggiungere cifre. |
| `multiple_or_split`, `missing_field` | Esaminare in privato le separazioni e gli eventuali frammenti. Nessun accostamento tra linee, celle o pagine. |
| `anchor_review`, `name_review`, `layout_review` | Riesaminare rispettivamente sede o data, denominazione e struttura della posizione. |
| `boundary_review`, `reader_review` | Rivedere i bordi o le discrepanze tra letture senza modificare le soglie. |

Il processo isolato verifica i saldi e oscura i risultati prima della
restituzione. Il processo principale ricontrolla nomi degli indicatori,
interi, margini e soppressioni. `null` indica un valore
trattenuto. Si proteggono i gruppi sotto dieci, le somme parziali, i
complementi, le piccole differenze e il caso di un solo risultato
ricostruibile per sottrazione. Non sommare le conferme alle copie v1 e
non trasferire i riscontri al censimento. Nessun indirizzo di deposito,
valore di cella, posizione, errore individuale o impronta di riga nei log.

## Esecuzione e ripresa

Per la prova riservata nel job `review-914` servono il repository ufficiale,
push su `main` con il marcatore isolato `[quarantine-balance]` una sola volta,
cronologia completa e coincidenza fra SHA del push, commit dell’evento,
`GITHUB_SHA`, `HEAD` e `origin/main`. Usare l’ambiente `evidence-archive`
in sola lettura, Python 3.13, le dipendenze di pubblicazione e deposito e
[PyMuPDF 1.26.6](../../tests/requirements-pdf.txt).

```sh
PYTHONPATH=src:scripts python scripts/fiscal_quarantine_balance.py
```

Il processo isolato per ciascun PDF riceve su ingresso standard i soli
byte e il digest del confronto. Limiti di 150 secondi CPU, 180 secondi
complessivi e 1.536 MiB di memoria virtuale. L’intervallo di 151–400 pagine
vale solo per questa rilettura. Il limite del lettore ordinario rimane invariato.
Deriva delle copie, riparazioni di PyMuPDF, geometria di pagina incoerente
o saldi errati producono `quarantine_balance_52385071265 unavailable`
e uscita non nulla senza credito parziale. In caso di successo registrare
il rapporto aggregato e la revisione del job. Restano obbligatori zero
scritture, approvazioni, associazioni, pubblicazioni e promozioni.

Le prove [sintetiche](../../tests/test_fiscal_quarantine_balance.py) si
eseguono con `PYTHONPATH=src python -m pytest -q tests/test_fiscal_quarantine_balance.py`.
Un esito locale positivo lascia da dimostrare l’esito sui due originali
protetti. Il confronto si può ripetere sugli stessi ingressi senza produrre
copie. Per il ripristino basta un revert revisionato del lettore.
