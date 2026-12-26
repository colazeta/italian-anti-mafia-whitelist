# La Spezia · domande osservate il 26 dicembre 2026

Il [primo controllo](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51869948818/job/160365379263)
e la [rilettura protetta](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51872649357/job/160373262821)
hanno verificato il contenuto della
[pagina delle domande](https://prefettura.interno.gov.it/it/prefetture/spezia/elenco-ditte-hanno-richiesto-iscrizione-alla-white-list).
Le revisioni dei robot [9135ea07](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/9135ea0765bf417b1adc0c81efc554b59d288c33)
e [baab1ea5](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/baab1ea5b6373919326ecb2a1b2a49f72af80d97)
rimandano alla **stessa acquisizione** del 26 dicembre alle 00:08:43 UTC.
L'originale HTML contiene 81.614 byte, con impronta SHA-256
`c1b8b81d88f283e74ddde34735a4753938aff464d9de40afb98472f1baa07bb7`.
Il 21 dicembre è l'ultimo aggiornamento dichiarato della pagina.
La sola data di osservazione è il 26 dicembre. La data di edizione resta ignota.

## Che cosa misura il gruppo

Il censimento verifica tutte e tre le pagine istituzionali. Nella pagina delle
domande il titolo identifica le richiedenti e l’unica tabella contiene
un'intestazione di sette celle e **13 righe datate**. Il
[controllo a due lettori](../../src/white_list_archive/acquisition/la_spezia_applicant.py)
confronta HTMLParser e lxml su tutte le celle in posizione, poi controlla la
data di presentazione dal 1° gennaio 2012 al 26 dicembre 2026 inclusi.
La chiave documentale usa denominazione e sede legale in maiuscolo senza
spazi e giorno di presentazione. Le 13 chiavi sono diverse, senza esclusioni,
righe vuote o esiti compilati. Il totale misura osservazioni di domande.
Restano ignoti il numero di imprese distinte e lo stato attuale delle pratiche.

L’unico gruppo supera la soglia di dieci e non lascia un complemento.
La verifica riguarda esclusivamente il totale. Evitare suddivisioni, ordine,
dati individuali e collegamenti alle righe. Non associare al gruppo le iscritte,
le loro sezioni o il precedente conteggio delle domande. Il registro deve
sostituire il gruppo quando selezionerà una versione successiva per l’autorità.
Nessuna variazione riguarda l’archivio nominativo o l’indice societario.

## Limiti e riproduzione

Il confronto con la [coppia precedente](first-edition-review.md)
rileva differenze nelle tabelle e nel testo di entrambe le pagine.
Tra le iscritte 32 righe richiedono ancora un riesame. La nuova acquisizione
ha la ricevuta di scoperta e manca quella indipendente di serie.
Il confronto per l’edizione rimane pertanto aperto, con
`review_changed_page_and_rebind`. Non rietichettare le acquisizioni,
non sostituire le impronte di serie e non riusare l’esito su un altro HTML.

Per il controllo riservato usare il [verificatore](../../scripts/check_la_spezia_observation.py)
sull’originale archiviato `la-spezia-applicants.html` con totale atteso 13.
Una sola differenza di byte, intestazione o chiave sospende l’intero conteggio.
Il recupero corrente su rete pubblica ha restituito HTTP 403. La prova
sull’originale proviene dai due controlli protetti. Prima di accreditare
un incremento verificare CSV e JSON nazionali, schede minimizzate, ricerca
e i cinque file dell’archivio sul sito pubblicato.
