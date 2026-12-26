# Vibo Valentia · domande osservate il 26 dicembre 2026

Il [censimento del 26 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51872649357/job/160373262821)
sulla [revisione baab1ea5](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/baab1ea5b6373919326ecb2a1b2a49f72af80d97)
ha verificato i tre PDF e le rispettive pagine. La
[pagina delle domande](https://prefettura.interno.gov.it/it/prefetture/vibo-valentia/elenco-aziende-richiedenti-liscrizione-white-list)
ha un titolo univoco e un solo collegamento visibile all'originale verificato.
Nessun'altra fonte concorre a questo conteggio. Le iscritte sono ancora in
riesame e la stampa generica potrebbe sovrapporsi a entrambe le popolazioni.

## Verifica delle 218 osservazioni documentali

Il PDF delle domande pesa 107.617 byte e ha impronta SHA-256
`b394df6b6bb28e6268cfa5678741605e3189b9b04010b1a9884fc2debfdb8361`.
PDFPlumber e PDFium concordano sulla Prefettura, il ruolo e l'indicazione di
aggiornamento del 14 dicembre 2026 su tutte le 27 pagine. Il 26 dicembre
è il giorno del riscontro sulle copie archiviate. Il registro conserva
questa data come osservazione. Non attribuisce una data di edizione.

| Controllo | Righe |
| --- | ---: |
| Righe fisiche | 404 |
| Intestazioni confermate | 27 |
| Righe complete concordanti nelle nove celle | 373 |
| Righe con lettura dubbia o incompleta | 4 |
| Tra le 373, osservazioni datate e deduplicate | 218 |
| Tra le 373, altre esclusioni cautelative | 155 |

La selezione richiede coincidenza di tutte le celle dopo la normalizzazione
degli spazi e delle maiuscole, codice nella colonna dedicata presente una
sola volta per lettore, denominazione e stato non vuoti e data di richiesta
valida fra il 1° gennaio 2012 e il 14 dicembre 2026. Si escludono in tutto 159
righe. Il conteggio non indica quante imprese distinte o pratiche ancora
pendenti vi siano. Le domande non attestano un'iscrizione.

## Perimetro e controllo della diffusione

Per la misura della copertura documentale il registro distribuisce un solo
gruppo di 218 osservazioni privo di nomi, date individuali, codici, indirizzi,
stati di dettaglio, sezioni, ordine e collegamenti alle singole righe. Sia il
gruppo sia il complemento superano dieci. Non esiste un'altra serie nazionale
per questa autorità da cui ricostruire sottoinsiemi per differenza. Nessuna
riga è aggiunta all'indice societario o all'archivio nominativo. Il documento
ufficiale mantiene le proprie condizioni. Una successiva pubblicazione dovrà
sostituire il gruppo senza sommare le due versioni.

In ambiente riservato il [verificatore](../../scripts/check_vibo_observation.py)
controlla la pagina archiviata e il PDF esatti. Il controllo nazionale usa i
nomi `vibo-valentia-applicants.html` e `vibo-valentia-applicants.pdf`.
Prima di accreditare l'incremento controllare entrambi i file nazionali,
il gruppo minimizzato, la ricerca e i cinque file dell'archivio online.
