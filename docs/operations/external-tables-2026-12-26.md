# Sondrio, Varese e Salerno · verifica del 26 dicembre 2026

Il registro dei robot conserva i rinvii delle pagine istituzionali. I controlli
sulle destinazioni esterne descritti qui sono campionari. Non è stato verificato
un archivio protetto completo per nessuna delle tre autorità. Nessuna presenza
viene aggiunta al registro.

## Sondrio

I [due collegamenti della Prefettura](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/1b6985648a8e56cbe7a7276d70c76b37b4bd4249/state.json#L121962-L121979)
portano a fogli distinti. Le viste HTML pubbliche identificano le richiedenti
e le iscritte. Le intestazioni distinguono la data di presentazione dell’istanza
dalla richiesta di iscrizione o rinnovo e dalla scadenza. Le griglie osservate
hanno 30 e 40 colonne e rispettivamente 34 e 394 righe dopo l’intestazione.
Nella seconda vista si trovano valori anche fuori dalle colonne descritte.
I due lettori HTML concordano sulle celle della risposta acquisita.
La vista non sostituisce la verifica del foglio originale e dei suoi filtri.
L’esportazione del file originale non è stata verificata.

## Varese

L’[indirizzo di consultazione](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/1b6985648a8e56cbe7a7276d70c76b37b4bd4249/state.json#L536401-L536404)
apre una vista con dieci collegamenti a PDF di sezione. La vista delle
richiedenti contiene anche riferimenti ad aggiornamenti. In entrambe compare
l’avviso di servizio momentaneamente sospeso.

Due scaricamenti del [PDF della sezione I](https://prefetturavareseit.serversicuro.it/whitelist/wl_sezioniPdf.php?sez=1)
riportano orari di elaborazione distanti 22 secondi. Entrambi misurano 16.735
byte. Le impronte SHA-256 sono `376fd8ebf16bbb3963179948c73c078f936993d25b249f5ab0d2cad0ddebdcb1`
e `0ac43c1a41fd0eae3ccf8ca4934c895cc8a30fb8de484f1256e3ea94dc8137ef`.
Ciascun lettore ritrova le stesse quattro tabelle nelle due copie. Su 116 righe
di corpo, tre presentano differenze fra lettori. Un’impronta diversa richiede
quindi la conservazione di entrambe le copie e il confronto delle celle.
La riconciliazione fra sezioni e la verifica delle date restano aperte.

## Salerno

I [due rinvii](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/1b6985648a8e56cbe7a7276d70c76b37b4bd4249/state.json#L323848-L323851)
distinguono le domande dall’indice di dieci settori. La prima pagina contiene
40 righe e ne dichiara 2.119 su 53 pagine, contro le 2.115 del
[controllo precedente](../sources/salerno-linked-web-lists-2026-12-08.md).
Il settore 3 dichiara 490 righe e ne espone altrettante. Si tratta di
occorrenze. Sommare i settori conterebbe più volte le imprese presenti in più elenchi.

## Acquisizione e verifica offline

Usare un ambiente riservato con Python 3.12, lxml, pdfplumber e PyMuPDF.
Lo [script](../../scripts/check_external_tables.py) richiede una scelta esplicita.
I seguenti comandi illustrano la raccolta di Sondrio e la successiva rilettura.
Per le altre fonti sostituire la chiave e scegliere una cartella nuova per ciascuna.

```sh
python scripts/check_external_tables.py sondrio CARTELLA --acquire
python scripts/check_external_tables.py sondrio CARTELLA --replay IMPRONTA
```

Conservare separatamente il valore `receipt` restituito dal primo comando.
La rilettura controlla il manifest tramite questa impronta e verifica in ordine
l’indirizzo atteso, i byte, il formato previsto e il digest di ogni risposta.
La cartella privata contiene gli originali, comprese eventuali copie parziali
se la raccolta viene interrotta. Una raccolta incompleta non produce il manifest.
La procedura non modifica robot, calendario o criteri di pubblicazione.

| Chiave | Massimo di richieste | Controllo |
| --- | ---: | --- |
| `sondrio` | 6 | Due letture delle viste HTML pubbliche dopo il riscontro dei due rinvii conosciuti sulla pagina ufficiale |
| `varese` | 24 | Due letture della pagina ufficiale, dell’indice e di tutte le sezioni, con confronto separato per ciascun lettore |
| `salerno` | 75 | Fino a 60 pagine, dieci settori, nuova verifica di indice, prima e ultima pagina |

Solo HTTPS su destinazioni prestabilite, senza autenticazione o reindirizzamenti.
La raccolta prevede un secondo di pausa fra richieste, 8 MiB per risposta e
128 MiB complessivi. Si interrompe prima di avviare altre richieste dopo 15 minuti.
La modalità offline non effettua richieste. Ogni esito positivo resta
`diagnostic_only`. Un cambiamento delle griglie, una divergenza fra acquisizioni
o una verifica fallita richiedono un riesame. L’eventuale avviso di sospensione,
i valori fuori intestazione e le divergenze tra lettori PDF sono segnalati
separatamente e impediscono di usare il risultato per un conteggio pubblico.

## Controllo su GitHub Actions

[External source review](../../.github/workflows/external-source-review.yml) si
esegue quando il controllo entra in main o cambia il lettore. Si può anche
selezionare una singola autorità. Non aggiunge un calendario. Il processo
usa una cartella temporanea privata e ripete la lettura locale prima di
eliminare le copie. Nei log rimangono soltanto i risultati di struttura.

| Esito | Significato |
| --- | --- |
| `diagnostic_only` | La struttura prevista è stata verificata e la rilettura ha riprodotto i risultati. Restano da esaminare le anomalie indicate. |
| `unverified` | La fonte o la sua struttura non supera il controllo. `files_checked` indica quante risposte sono state salvate prima dell’interruzione. |
| `reader_error` | Il processo è fallito o la rilettura non concorda. Il job segnala un errore anche se le altre autorità sono state esaminate. |

L’esito del job descrive l’esecuzione del controllo. La disponibilità dei dati
va verificata per ciascuna fonte. Nessun risultato modifica l’archivio privato,
il registro, i conteggi delle presenze o la mappatura dei ruoli.
