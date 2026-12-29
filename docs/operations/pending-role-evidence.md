# Prime domande nelle quattro verifiche aperte

Per [#380](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/380)
e [#225](https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225)
la [coda del 26 dicembre](../sources/pending-source-reviews-2026-12-26.md)
documenta quattro PDF di iscritte già esaminati. Il controllo aggiuntivo
verifica se fra due acquisizioni sia cambiato un collegamento a un elenco
di prime domande, anche se il filtro del robot non lo seleziona.

## Evidenze dell'indice pubblico

Il primo confronto usa [il 26 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51867518801)
per tutti. Il [29 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52418359276)
il controllo [#704](https://github.com/colazeta/italian-anti-mafia-whitelist/pull/704)
segnala tre pagine mutate, tre PDF invariati e nessun altro allegato nuovo
o mutato per queste tre autorità. Due 403 a Nuoro escludono un confronto
corrente. Le sue due pagine del [28 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52302504466)
valgono soltanto come storia.

| Autorità | Pagine dirette con ricevuta il 26 | Pagine dirette con ricevuta il 29 | Secondo termine utilizzato | Limite |
|---|---:|---:|---|---|
| Isernia | 3/3 | 3/3 | 29 dicembre | Il diniego documentato sul percorso delle richiedenti resta distinto dai tre controlli riusciti. |
| Nuoro | 2/2 | 0/2 | 28 dicembre, 2/2 storiche | Il controllo del 29 va recuperato nel ciclo ordinario. |
| Rimini | 1/1 | 1/1 | 29 dicembre | Le dieci sezioni e gli aggiornamenti non identificano le prime domande. |
| Vercelli | 1/1 | 1/1 | 29 dicembre | La destinazione del rinvio istituzionale conta una volta. La richiesta di settore non basta. |

Il denominatore è il gruppo fisso delle sette pagine, senza l'alias di
Vercelli. Le 14 ricevute nei due termini scelti attestano 14 impronte HTML
distinte, per 1.498.350 byte. A parità di percorso le sette dimensioni
coincidono, le sette impronte cambiano. Le otto ricevute dei quattro PDF
nei medesimi confronti coincidono con le impronte del riesame del 26. Questo
è un bilancio dei metadati. I cambiamenti dei collegamenti richiedono ancora
il riscontro del contenuto in archivio.

In un clone con le tre revisioni di `robot-state` già disponibili, dalla
radice del repository, il seguente controllo usa soltanto oggetti Git locali.
Confronta l'impronta dell'intero indice, il successo della verifica, la
ricevuta di acquisizione, l'alias e i due dinieghi su percorsi distinti.

```sh
PYTHONPATH=src:scripts GIT_NO_LAZY_FETCH=1 python - <<'PY'
import subprocess
import fiscal_pending_roles as review
for revision in review._INDICES:
    raw = subprocess.check_output(["git", "show", revision + ":state.json"])
    print(revision, review.verify_index(revision, raw))
PY
```

## Rilettura protetta e decisione

Nell'ambiente protetto esistente usare
[`fiscal_pending_roles.run(store)`](../../scripts/fiscal_pending_roles.py)
una sola volta per la coorte. Il lettore richiede i 14 HTML per impronta
e dimensione, senza leggere i PDF, seguire collegamenti, scrivere in
archivio o interrogare SQL. Conservare nel tracker solo esiti aggregati,
run, tentativo e revisione. Per nuove catture riesaminare i pin.

- `verified` conta i corpi verificati, `parsed` quelli analizzati.
  Se una pagina manca o il lettore si arresta, `targets` e `changes` restano
  nulli per il confronto incompleto. Verificare la ricevuta prima di riprovare.
- `targets` conta destinazioni distinte entro il territorio o la cartella
  degli allegati assegnata. Si confrontano URL senza frammento ed etichette
  testuali normalizzate. Il confronto non rende CSS o JavaScript e non
  misura i cambiamenti del testo esterno ai collegamenti.
- `applicant_hint` richiede un'etichetta esplicita e univoca dell'elenco.
  `outside_discovery` ne conta i percorsi esclusi dalla scoperta ordinaria.
  `outside_scope_labels` conta separatamente destinazioni fuori perimetro.
  Verificare in privato l'effettiva destinazione, il ruolo, l'edizione e le
  celle prima di proporre modifiche. Nessun recupero automatico dai dinieghi.
- `ambiguous`, `procedure`, `section`, `unlabelled` e gli indizi di solo
  percorso restano distinti. `reviewed_pdf_linked`, `denied_route_linked`
  e `legacy_links` riguardano il collegamento rilevato nell'HTML. Non
  attestano la raggiungibilità della destinazione.
- Con `historical_only` la misura riguarda esclusivamente la copia storica.
  Una variazione nulla, un collegamento mancante o un 403 lasciano
  indeterminata la popolazione. Restano aperte le quattro verifiche,
  senza nuove autorizzazioni, mappature o pubblicazioni.

Verifica locale con `python -m pytest -q tests/test_fiscal_pending_roles.py tests/test_source_review_alerts.py tests/test_public_robot_source_map.py tests/test_rotating_coverage.py`.

## Esecuzione nel repository

Nel job protetto `review-914` usare il marcatore `[population-links]`
su un push di integrazione in main. I tre indici della prova preliminare
sono stati verificati con il comando precedente. La lettura non segue
collegamenti. La tabella `pending_role_evidence` deve coprire tutte le
14 pagine con le revisioni distinte documentate sopra. La tabella
`parma_population` misura separatamente le due pagine e i quattro PDF del
[confronto di Parma](parma-population.md), con PyMuPDF 1.26.6 quale
secondo lettore. Verificare che gli esiti di accordo o disaccordo siano
espressi per i due confronti. In assenza di prova tecnica il job fallisce.
Una misura riuscita non rimuove un disaccordo documentale.

Il marcatore è indipendente dalla [conservazione delle coppie di celle
sospese](current-hold-recovery.md). Se entrambi sono richiesti, il primo
esito non impedisce l'altro controllo e un errore in uno dei due non può
essere assorbito dal successo dell'altro. Le letture diagnostiche sono
controllate da entrambi i trigger dell’audit fiscale ed escluse dalla
generazione di successori. I cambiamenti agli ingressi condivisi continuano
ad attivarla.
