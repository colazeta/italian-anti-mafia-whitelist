# Rinnovo delle coppie PDF già censite

Quando entrambi gli originali risultano identificati e almeno uno è cambiato,
il robot può avere una ricevuta di scoperta priva della nuova ricevuta di serie.
Il censimento verifica la pagina e le copie in archivio. Per un'autorità con due
PDF, una sola pagina e una sola etichetta per ruolo, produce `pin_review_sha256`.
L’impronta lega la revisione dei robot, le associazioni precedenti e quelle
proposte. Resta l'azione `review_changed_inputs`. Si escludono documenti misti
già identificati, reindirizzamenti, ruoli invertiti e collegamenti ambigui.

La coda usa `changed_pins.reproduce` con il riferimento al job di verifica e
ricalcola `binding_sha256`. La proposta è temporanea. Prima di aprire la PR,
verificare di nuovo l’associazione con i due ruoli, compreso quello eventualmente
invariato, e confrontare entrambe le impronte sullo stesso stato congelato.
Non riutilizzare i riferimenti di una precedente revisione.

La PR dei soli collegamenti verificati attiva l’acquisizione mirata esistente.
Servono ancora la rilettura delle ricevute per serie, il confronto nazionale,
le decisioni per ogni prodotto e la verifica online. Non attribuire pubblicazioni
alla creazione di una proposta.

## Sette coppie da acquisire per serie · 28 dicembre 2026

Per la coda `review_binding_packet` si usa `edition_pipeline.binding_packet`.
Il [censimento verificato](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52385516415/job/162039992886)
e la [coda](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52388499458/job/162046751344)
usano lo stato robot `49baf598c1d10170594a22b1ae75ba4ef6533f33` e la selezione
`public-data-51875676598-1`. I sette pacchetti riprodotti coincidono con le
impronte riportate nella coda. Per entrambe le popolazioni di ciascun ambito
ordinario sono stati confrontati pagina di scoperta, inventario, ruolo,
dimensione, impronta e predecessore. La tabella conta le ricevute di scoperta
con ID distinti e medesima impronta per ciascun allegato nello stato congelato.

| Autorità | Prima osservazione dei due file | Iscritte | Domande | Formati iscritte / domande |
|---|---|---:|---:|---|
| Messina | 18 dicembre | 26 | 26 | PDF / PDF |
| [Prato](prato-roles.md) | 22 dicembre | 17 | 17 | XLSX / DOC |
| Foggia | 22 dicembre | 17 | 17 | PDF / PDF |
| [Cuneo](cuneo-roles.md) | 23 dicembre | 14 | 14 | PDF / PDF |
| Genova | 24 dicembre | 14 | 14 | PDF / PDF |
| Siracusa | 24 dicembre | 13 | 13 | PDF / PDF |
| Catanzaro | 28 dicembre | 1 | 1 | PDF / PDF |

Catanzaro ha una sola ricevuta per ruolo. La ripetibilità resta da verificare.
Solo per le domande di Foggia il censimento rileva un segnale di data nel margine
del PDF (22 dicembre). Non estenderlo alle iscritte. Le date di osservazione
in tabella non provano la data di edizione.

Controllare nel successivo giro mirato che ciascun ruolo abbia una nuova
`reviewed_capture_history` con chiave di serie, data del controllo e impronta
attese. Fermare la singola coppia se cambia un allegato o manca la prova.
Mantenere gli originali precedenti e le loro ricevute. La verifica del lettore,
il confronto nazionale e le approvazioni dei prodotti rimangono separati.
