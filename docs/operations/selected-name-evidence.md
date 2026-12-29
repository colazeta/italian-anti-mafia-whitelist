# Denominazioni ancora assenti fuori Savona

Il confronto riguarda la selezione su main `4661f03` e l'indice societario
con SHA-256 `b885620100dceee86e2813552c2cdc8ed85363eeca79f1e06d432a265babfd87`.
Su 79.728 schede, 71 erano prive di denominazione. Il
[riscontro separato di Savona](savona-name-proof.md) riguarda 51 schede.
Per le altre 20 si distinguono otto autorità e nove serie. I denominatori
sono le schede delle serie indicate, senza attribuzione di identità.

| Edizione e serie | Omissioni / schede | Evidenza da controllare |
|---|---:|---|
| Macerata, iscritte 21 agosto | 8 / 1.274 | Cella vuota nella proiezione storica, verificare confini e ripetizioni |
| Avellino, iscritte 1 settembre | 2 / 383 | Allineamento delle colonne, riscontro di codice e scadenza |
| Avellino, domande 1 settembre | 2 / 244 | Tenere distinta la geometria del secondo documento |
| Reggio Emilia, osservazione 21 dicembre | 3 / 1.000 | Tre celle sospese dopo la seconda lettura |
| Bari, domande 31 agosto | 1 / 605 | Cella storica vuota |
| Chieti, iscritte 18 settembre | 1 / 759 | Cella storica vuota |
| Cagliari, iscritte 13 dicembre | 1 / 806 | Discordanza fra edizioni, verificare soltanto la riga selezionata |
| Catania, iscritte 6 novembre | 1 / 1.864 | Campo conservato nel registro storico e sospeso nell'indice |
| Rimini, osservazione 21 dicembre | 1 / 426 | Una cella sospesa dopo la seconda lettura |

## Verifica riproducibile di nove schede

Per le [due edizioni scelte](../publication/societa/README.md) l'audit
privato riproduce la scheda con il nome vuoto e controlla la sua impronta
integrale, inclusi serie, data, ordinale e attributi. Il riscontro usa
soltanto le copie verificate in archivio. Un'impronta di contenuto da sola
non ripara una ricevuta di acquisizione mancante.

- **Cagliari**. La coppia verificata dal job fiscale contiene 806 righe
  delle iscritte e 31 domande. Il controllo si limita alle iscritte.
  Riesamina le 1.913 occorrenze fisiche sul PDF del 13 dicembre 2026.
  Richiede concordanza di codice, grafia, sedi, date, nota e sequenza
  delle sezioni per la sola scheda priva di denominazione. Non consulta
  la grafia dell'edizione precedente e non postula cambi di nome.
- **Macerata**. Il [documento del 21 agosto](../sources/macerata-operational-check-2026-09-19.md)
  contiene 2.150 occorrenze nelle 50 pagine. Il confronto verifica i conteggi
  per pagina e raggruppa le otto celle complete nello stesso ordine della
  lettura storica. Controlla 1.274 gruppi e la molteplicità dei localizzatori
  per le otto omissioni. Nessun riempimento da righe contigue.

La griglia è quella di pdfplumber. MuPDF rilegge il testo negli stessi
rettangoli, con controllo delle dimensioni delle pagine e allineamento
verticale delle celle del nome, del codice e delle date entro mezzo punto.
I motori di testo sono distinti, la griglia è condivisa. Una cella vuota
per entrambi può ancora contenere un'immagine o richiedere un controllo
visivo. Le letture discordanti, i campi misti, le aree unite o prive di
confine restano sospesi. Un accordo sulla lettura non autorizza la
pubblicazione. Nessuna modifica alle date, ai dati fiscali o ai selettori.

## Esecuzione e ripresa

La verifica opzionale richiede il marcatore `[name-residue]` nel messaggio
del commit su main che attiva *National fiscal audit*. Il solo job
`protected-pairs` usa le autorizzazioni esistenti di `evidence-archive`.
Dopo il normale bilancio cercare `Selected name evidence`. Registrare
revisione, run, tentativo e soli conteggi in #808. Ogni territorio produce
un saldo autonomo di schede e occorrenze oppure `unverified`. Un risultato
assente rimane non verificato, anche se il job ordinario passa. Prima di
ripetere il controllo individuare l'eventuale scostamento di selezione,
disponibilità dell'originale, griglia o molteplicità. Nessuna nuova
automazione. Ripristino tramite revert revisionato senza interventi sui dati.

Eseguire `pytest -q tests/test_fiscal_name_evidence.py tests/test_cagliari_fiscal.py tests/test_fiscal_audit.py`.
Le prove locali sono sintetiche. Solo la rilettura protetta consente di
documentare il risultato per le fonti effettive.
