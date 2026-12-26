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
