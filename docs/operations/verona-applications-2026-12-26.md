# Verona · verifica delle pagine prive di intestazione

Il [censimento del 26 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51873902124/job/160377262319)
sulla [revisione 1b698564](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/1b6985648a8e56cbe7a7276d70c76b37b4bd4249)
ha verificato i collegamenti e i due PDF. Per le domande i lettori contano
17 pagine, 18 tabelle e un'unica intestazione verificata. Il confronto
limitato alle tabelle con intestazione non raggiunge la soglia di dieci.

Per distinguere la prosecuzione della stessa tabella dalle griglie autonome,
consultare separatamente `continuation_review` nella lettura indipendente
delle domande. Il controllo precedente resta in `application_review`.

1. Richiedere una sola tabella con almeno tre colonne per pagina e un'unica
   intestazione esplicita concordante nella prima pagina.
2. Verificare che altezza e larghezza del foglio e i due margini di ogni
   colonna coincidano esattamente su tutte le pagine consecutive. Bloccare la
   prosecuzione all'apparire di una nuova intestazione o di un ruolo opposto.
3. Richiedere su ogni pagina almeno una riga di riscontro con tutte le celle
   identiche e la stessa disposizione. Applicare gli stessi vincoli su nome,
   secondo campo e data del [controllo diretto](siena-2026-12-26.md).
   Escludere le chiavi ripetute nell'insieme delle pagine.

`complete` indica la continuità verificata della griglia. Non attesta
la completezza delle domande o la data di edizione. Il confronto resta
privato e diagnostico. Solo da dieci chiavi in su si possono confrontare
`candidate_keys` e `held_bound_rows` con il numero delle righe esaminate.
Nessuna variazione al registro deriva da questi risultati.
