# Denominazioni ancora assenti fuori Savona

Il confronto iniziale riguarda la selezione su main `4661f03` e l'indice societario
con SHA-256 `b885620100dceee86e2813552c2cdc8ed85363eeca79f1e06d432a265babfd87`.
Su 79.728 schede, 71 erano prive di denominazione. Il [supplemento di
Savona](../publication/societa/supplements/savona-2026-12-23.md) ne completa
51 a selezione invariata. Nell'indice `99795421…f8fc` restano quindi 20
schede senza denominazione su 79.728, in otto autorità e nove serie. I denominatori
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

Il [primo controllo protetto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52417008283/job/162143068381)
su `e35f7d2` ha registrato `missing_boundary` per 8 schede di Macerata
(13 occorrenze) e `field_hold` per 1 di Cagliari (1 occorrenza). Nessuna
approvazione o pubblicazione. Questi esiti da soli non identificano la
causa del confine mancante o il motivo della sospensione del testo.

Per le [due edizioni scelte](../publication/societa/README.md) l'audit
privato riproduce la scheda con il nome vuoto e controlla la sua impronta
integrale, inclusi serie, data, ordinale e attributi. Il riscontro usa
soltanto le copie verificate in archivio. Un'impronta di contenuto da sola
non ripara una ricevuta di acquisizione mancante.

- **Cagliari**. La coppia verificata dal job fiscale contiene 806 righe
  delle iscritte e 31 domande. Il controllo si limita alle iscritte.
  Riesamina le 1.913 occorrenze fisiche sul PDF del 13 dicembre 2026
  e verifica la numerazione interna a ciascuna delle dieci sezioni.
  Richiede concordanza di codice, grafia, sedi, date originali e normalizzate, nota e sequenza
  delle sezioni per la sola scheda priva di denominazione. Non consulta
  la grafia dell'edizione precedente e non postula cambi di nome.
- **Macerata**. Il [documento del 21 agosto](../sources/macerata-operational-check-2026-09-19.md)
  contiene 2.150 occorrenze nelle 50 pagine. Il confronto verifica i conteggi
  per pagina, le dieci intestazioni e i raggruppamenti sulle otto colonne
  nello stesso ordine della lettura storica. Confronta la sequenza letterale
  di pagina e sezione con i localizzatori di tutti i 1.274 gruppi. Per le
  otto omissioni controlla anche codice, sedi, date grezze e normalizzate e
  stato di aggiornamento. Nessun riempimento da righe contigue.

La griglia è quella di pdfplumber. MuPDF rilegge il testo negli stessi
rettangoli, con controllo delle dimensioni delle pagine e allineamento
verticale delle celle del nome, del codice e delle date entro mezzo punto.
I motori di testo sono distinti, la griglia è condivisa. Una cella vuota
per entrambi può ancora contenere un'immagine o richiedere un controllo
visivo. Le letture discordanti, i campi misti, le aree unite o prive di
confine restano sospesi. Un accordo sulla lettura non autorizza la
pubblicazione. Nessuna modifica alle date, ai dati fiscali o ai selettori.

### Come interpretare i contatori

`outcomes` conta una sola volta ciascuna scheda. `repeat_disagreement`
segnala che le sue ripetizioni hanno esiti diversi. I due nuovi conteggi
sono indipendenti e ciascuno deve sommare al numero di **occorrenze**.

- `occurrence_checks` distingue le ancore assenti, non allineate o discordanti,
  il rettangolo mancante (`no_enclosure`), la sovrapposizione di più rettangoli,
  la cella estesa su più colonne (`column_span`) o su più fasce della colonna
  di scadenza (`multiple_bands`). Una semplice differenza di altezza non basta
  a dimostrare la condivisione. In queste condizioni la seconda lettura
  non preleva testo dalla zona del nome.
- `vector_perimeters` confronta la fascia delle ancore con i segmenti
  vettoriali di MuPDF. `four_rules` indica quattro bordi compatibili entro
  mezzo punto. I lati non confermati possono dipendere dalla tecnica di
  disegno. Il riscontro geometrico da solo non crea una cella né prova la
  visibilità dei bordi.

Su una cella individuale delimitata dai due riscontri e senza testo per
entrambi i lettori, il controllo cerca segni scuri nel ritaglio interno
di due punti, a 144 dpi in scala di grigio. Anche un solo pixel sotto 160
richiede esame visivo. `blank_no_dark_marks` lascia aperti i bordi e i
segni chiari. Il ritaglio rimane in memoria. Sulle celle testuali sospese
si distinguono prefissi pericolosi per i fogli di calcolo, sequenze
protette, indizi di indirizzo, campi misti e sintassi. `whole_form_review`
segnala che la regola di edizione riconosce una possibile forma societaria
nel testo integrale. L'esito resta `field_hold` e il testo resta intatto.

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

Lo stesso marcatore include anche la
[verifica delle undici omissioni residue](residual-name-review.md), nel
riepilogo `Residual name evidence`. Le schede e le occorrenze fisiche
hanno denominatori distinti. Una classificazione del rischio non attesta
che esista una denominazione recuperabile, né modifica i filtri.
Per la [verifica delle minimizzate](fiscal-minimal-review.md) aggiungere
`[minimal-review]` solo sul merge pertinente, dopo la disponibilità delle
sei serie in precedenza coperte da sole ricevute. Controllare la presenza
dei 188 gruppi nel riepilogo `Minimal review` e la distinzione tra dato letto,
riscontro formale e autorizzazione. Non divulgare i complementi oscurati.
