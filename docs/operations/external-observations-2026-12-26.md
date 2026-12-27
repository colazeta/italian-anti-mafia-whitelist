# Tre osservazioni del 26 dicembre 2026

Il [controllo protetto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51945522221/job/160606159446)
ha riprodotto i tre conteggi. Si seleziona un solo gruppo documentale
per autorità. Il registro indica la data di osservazione e rimanda alla
pagina della Prefettura da cui si accede alla tabella. Non viene attribuita
una data di edizione né certificato lo stato attuale delle imprese.

| Fonte | Ambito | Righe | Ammesse | Escluse |
| --- | --- | ---: | ---: | ---: |
| [Salerno](https://prefettura.interno.gov.it/it/prefetture/salerno/evidenza/white-list) | Sezione I, terra e materiali inerti | 490 | 215 | 275 |
| [Sondrio](https://prefettura.interno.gov.it/it/prefetture/sondrio/evidenza/white-list) | Domande di iscrizione | 34 | 27 | 7 |
| [Varese](https://prefettura.interno.gov.it/it/prefetture/varese/evidenza/white-list) | Sezione I, terra e materiali inerti | 116 | 79 | 37 |
| Totale | Tre tabelle | 640 | 321 | 319 |

Le esclusioni riguardano il perimetro del conteggio. Le righe di altri settori
e gli altri elenchi non fanno parte delle 640 righe. Le imprese possono apparire
in più fonti. Ogni gruppo va sostituito quando entra una versione successiva.

## Riscontro sulle fonti

- Salerno. Il parametro tecnico `settore=3` apre la sezione I.
  La [raccolta](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51941053949/job/160591476528)
  conserva due passaggi di 68 risposte ciascuno. La rilettura di entrambe le
  copie della sezione I confronta intestazione, sezione, numero di righe e
  celle. Si richiedono intervallo annuale comprendente il 26 dicembre e
  campo aggiornamento vuoto.
- Sondrio. Le viste HTML delle domande coincidono. In un controllo separato
  tutte le 34 righe di 30 colonne e le intestazioni corrispondono anche alle
  tre esportazioni Excel. Le dodici parti decompresse coincidono. Nessun
  filtro o riga nascosta. I valori esterni all'intestazione riscontrati
  nel foglio delle iscritte non riguardano questa tabella. Restano esclusi
  identificativi incerti, note e dati incompleti.
- Varese. La dicitura di sospensione appartiene a un avviso i cui comandi di
  apertura sono commentati. Il menu verificato offre i dieci PDF. A parità
  di contenuto, l'orario di elaborazione cambia. I due documenti della prima
  sezione hanno impronte diverse e rimangono separati. Su quattro pagine sono
  escluse 36 righe con testo oltre i margini, incluse le tre discordanze tra
  lettori, e un'altra riga che non soddisfa il controllo dell'identificativo.
  L'impronta di contenuto comune è
  `48de2eebe40eaf0611e12b24b549fbd49d1751e3c0e91ee07092273b9559bf6a`.
  Comprende intestazioni, celle di entrambi i lettori, testo prima del taglio e
  verifica dei margini anche per le righe escluse.

## Originali nel deposito riservato

| Copia | Ora UTC | Byte | Cattura | SHA-256 dei byte |
| --- | --- | ---: | --- | --- |
| Salerno 1 | 11:30:06 | 96812 | `3d1516da-9b4a-4f82-b793-7175e0598735` | `000b4155ad1c636c997e870a0e9c339f41964ffc1c47468467db16eabef695b1` |
| Salerno 2 | 11:33:47 | 96812 | `21b3c39a-67f1-4587-a61f-3d2548e61827` | `000b4155ad1c636c997e870a0e9c339f41964ffc1c47468467db16eabef695b1` |
| Sondrio 1 | 12:11:16 | 20510 | `3d4d18a2-cd66-4af2-a41f-a773c45bcfe4` | `ffe38a0973a4a2842a9cdd1d625d197cb76e65bbd74f7a23cb3afdb7784a9325` |
| Sondrio 2 | 12:11:20 | 20510 | `953d89f6-4a17-4956-8084-23caa1471077` | `ffe38a0973a4a2842a9cdd1d625d197cb76e65bbd74f7a23cb3afdb7784a9325` |
| Varese 1 | 12:11:41 | 16735 | `4c03b1b4-33ed-4619-a857-036c932a9d1b` | `7e54b56852d52086523a5b75a1b87b61a254669c3f36670b09e0f328bc94f746` |
| Varese 2 | 12:12:13 | 16734 | `ac9b3a49-afc3-4710-9ed9-1cf3a9f2a63f` | `b44d30737de34899946e8f02d01605ca3008f8b45c2669f50ae95307487bf361` |

Per [ripetere i controlli](verify-first-observations.md) recuperare le due
copie in ordine, con le chiavi `salerno-robot-discovery` e
`salerno-listed-by-sector` per Salerno, `sondrio-robot-discovery` per
Sondrio e `varese-robot-discovery` per Varese. Le [regole di acquisizione](external-tables-2026-12-26.md)
restano separate dalla selezione.

## Effetto sul registro

Da 80.998 a 81.319 presenze, da 174 a 177 serie e da 103 a 106 autorità.
Le 321 aggiunte sono minimizzate, senza identificativi o ordine di origine.
Le 47.585 presenze societarie, le 174 serie preesistenti e i cinque file
dell'archivio selezionato restano invariati. Sono parziali 32 autorità.
La ricerca delle prime domande resta aperta per Isernia, Nuoro, Rimini e Vercelli.

## Salerno · verifica puntuale della selezione successiva

La [selezione estesa](documentary-depth-2026-12-26.md) sostituisce il primo
campione di 215 iscrizioni. Le 696 iscrizioni e 352 prime istanze si contano
una sola volta. Il riscontro protetto produce una proiezione temporanea con
l’ordinale nella tabella delle istanze (pagina da 40 righe), la data di
osservazione, le sezioni, le date presenti, la denominazione leggibile e il
codice numerico di fonte. Una prima istanza con stato vuoto non attesta che
la procedura sia pendente. Nessuna sede o nota libera entra nella proiezione.

Il rapporto espone conteggi, dimensione e impronta. Separa i problemi di prima
istanza per primo controllo fallito e le divergenze di stato per tipo. Questi
numeri sono sottogruppi delle esclusioni, non presenze ulteriori. I periodi
storici restano separati. La verifica non modifica la selezione pubblica.

Il [riscontro del 27 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52112405015/job/161140424923)
conferma 696 iscrizioni e 348 prime domande consultabili. Per le altre
quattro domande il controllo segnala il primo ostacolo senza riportare
testi. Per le divergenze di stato rileva separatamente il primo indicatore
lessicale e la presenza di contenuto in «In Agg.». Non sommare le due
ripartizioni. Nessun indicatore dimostra da solo un aggiornamento o un esito.

Il [secondo riscontro](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52113752300/job/161142465185)
ha isolato tre casi di spaziatura e un marcatore di campo misto. Nella
prova successiva si normalizzano gli spazi nella sola resa delle denominazioni
con spazi non stampabili. La verifica di identità resta sui valori originali.
Le 340 divergenze di stato presentano tutte un richiamo ad aggiornamento e
una cella «In Agg.» valorizzata. Non si presume una proroga o un rinnovo.
