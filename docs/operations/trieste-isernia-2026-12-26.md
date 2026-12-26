# Trieste e Isernia · confronto delle singole fonti del 26 dicembre 2026

Il [censimento del 26 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51872649357/job/160373262821)
sulla [revisione baab1ea5](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/baab1ea5b6373919326ecb2a1b2a49f72af80d97)
ha verificato una sola fonte con ruolo attribuibile per ciascuna prefettura.
Il controllo delle presenze resta separato dalla ricerca della serie mancante.

| Pagina istituzionale | Ruolo | Byte del PDF | Primo riscontro del collegamento |
| --- | --- | ---: | --- |
| [Trieste](https://prefettura.interno.gov.it/it/prefetture/trieste/elenco-imprese-richiedenti-iscrizione-white-list-29-dl-240614-n) | Richiedenti | 160737 | 23 dicembre 2026 |
| [Isernia](https://prefettura.interno.gov.it/it/prefetture/isernia/elenco-imprese-iscritte) | Iscritte | 2428389 | 26 novembre 2026 |

Cercare `single_pdf` nel risultato territoriale del censimento successivo.
La verifica usa i soli originali [identificati per impronta e dimensione](../../src/white_list_archive/acquisition/single_pdf_intake.py)
e richiede la ricevuta dell'archivio, la pagina attesa e un solo collegamento
con ruolo esplicito nello stesso controllo. Una fonte mutata richiede riesame.

PDFPlumber e PDFium confrontano le celle alle stesse coordinate. Occorre
un'unica intestazione concorde nella tabella. Non si eredita l'intestazione
da altre pagine. Il confronto richiede la denominazione, la colonna del
codice o, in mancanza di questa, la sede e la data pertinente al ruolo.
Vale solo una data numerica valida dal 1° gennaio 2012 al primo riscontro.
Si escludono le chiavi ripetute nelle tabelle verificate anche quando
l'altro lettore diverge su una cella accessoria.

`physical_rows` conta tutte le righe delle griglie esaminate, `bound_rows`
quelle sotto un'intestazione verificata, `aligned_rows` quelle concordi
su tutte le celle. Solo con geometria verificabile per ogni pagina e almeno
dieci chiavi si restituiscono `candidate_keys` e `held_bound_rows`. La loro
somma deve coincidere con `bound_rows`. Non si espongono valori individuali.

Questi risultati non attestano un'edizione completa o lo stato corrente.
Nessuna variazione del registro deriva dal confronto. Restano da verificare
le sezioni delle iscritte a Trieste e la fonte delle domande a Isernia.
