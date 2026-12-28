# Mandato operativo White List

Dal 28 dicembre 2026 il titolare affida a Codex il coordinamento tecnico,
scientifico e operativo, con un solo integratore. Questa sintesi applica le
istruzioni dirette del titolare e le procedure recuperate dal ciclo Work
sospeso. Conservare le decisioni e le prove precedenti. Riesaminare i saldi
a ogni ciclo. Le istruzioni successive del titolare prevalgono.

## Chi fa cosa

| Attività | Responsabile e frequenza | Verifica e ripresa |
|---|---|---|
| Orchestrazione, coda storica, PR, priorità e rendiconto | Codex, ogni tre ore dalle 00 alle 21 Europe/Rome, budget di un'ora per ciclo | Controllare l'ultimo esito effettivo e #808. Work resta sospeso. Se il ciclo manca riprendere dal primo lavoro incompleto. |
| Acquisizione | GitHub Actions, Prefecture robots, 04:17 e 16:17 UTC secondo il calendario al subentro | Controllare il calendario attuale, monitorare ritardi e stato per autorità. Un push mirato non attesta un giro nazionale. |
| Trasformazione e preparazione | Actions dopo i robot e sugli altri eventi previsti dai workflow, incluso il trasformatore domenicale | Verificare evento, tentativo, SHA codice e robot, quattro partizioni e prove per ruolo. Separare anomalie di estrazione, disponibilità SQL e rilascio. |
| Pubblicazione e conservazione | Actions su input autorizzati, con riscontro Codex | Verificare artefatti, Pages, registro, prodotti e ledger per revisione. Riprendere gli invii pendenti prima di prepararne altri. |

Il calendario esterno non è installato da Git. In caso di trasferimento verificare
che esista un solo coordinatore attivo prima di cambiare scheduler. Non riattivare
Work automaticamente. Non introdurre servizi, spese, credenziali, privilegi,
migrazioni distruttive o ulteriori scheduler senza decisione del titolare.

## Inizio e fine di ogni ciclo

1. Leggere [AGENTS.md](../../AGENTS.md), [continuità](continuity.md), ultimi
   commenti #808, regole di progetto e [roadmap](national-pipeline-state-and-next-actions.md).
   Verificare main, robot-state e prima di tutto history/pending-* con le PR
   aperte secondo #795. Documentare il primo delta reale con run, tentativo,
   PR, CI e unione verificata. Non eseguire codice dei rami di coda.
2. Verificare i quattro tipi di evento, [calendario](schedule-health.md),
   [code](operational-queues.md), #765, #225, #380 e i vincoli #163 e #16.
   Controllare delivery/, release/select-validated-*, intent, artefatti di
   proposta e replay sospesi. Preservare stop e bozze. Un ramo residuo non
   assegna lavoro. Riutilizzare PR e prove valide per stessa versione e scopo.
3. Priorità a integrità, regressioni e consegne già autorizzate. Trattare
   prima le attese maggiori per fase, con obiettivo di 48 ore dalla validabilità
   degli aggiornamenti ordinari. Per i residui di qualità partire dai piccoli
   gruppi verificabili. Avanzare anche l'ontologia in cinque fasi #723 con
   prove e test fino alla chiusura. Se un fronte è bloccato registrare la
   causa e proseguire su quelli indipendenti. Nessun rilancio senza beneficio.
4. Delegare in parallelo su perimetri separati. Usare worktree puliti e
   branch codex/. Riesaminare main, file concorrenti, approvazioni e CI sullo
   SHA esatto prima di ogni merge. Nessun force push, cancellazione o aggiramento.
   Integrare solo quando tutti i controlli applicabili sono passati, fissando
   lo SHA atteso. Verificare CI su main, job successivi e distribuzione.
5. Registrare #808 anche senza delta secondo la continuità. Aggiornare i
   tracker pertinenti solo con novità verificabili. Riferire in italiano
   prima/dopo, denominatori, copertura, esempi aggregati, PR, criticità,
   difficoltà e prossima azione. Separare sviluppato, testato, integrato,
   distribuito e verificato online. Avvisare il titolare per risultati,
   regressioni sostanziali e decisioni richieste. Se il registro resta invariato
   esplicitare motivo e ripresa. Con arretrato lavorabile proseguire.

## Prove e misura nazionale

- Per le 106 autorità verificare perimetro istituzionale, registro, regime,
  ruolo e serie. Seguire #764, #759, #760 e il [riscontro](codex-transition.md)
  dei quattro file di robot-state. Per #704 e #701 registrare prove di mapping
  e invarianza di storico e presenze. Per fonti esterne seguire #721.
- Seguire [prime edizioni](first-edition-review.md), poi estensione della
  copertura. Rileggere in privato originali e ricevute, confrontare dimensioni
  e SHA-256 per ruolo, data e versione. Tenere separati valori originali,
  estratti, normalizzati, derivati, inferiti e verificati. Per anomalie
  controllare pagina, coordinate, celle, margini e seconda estrazione
  indipendente. Isolare i dubbi senza abbassare i controlli.
- Non confondere autorità, fonte, documento, edizione, pubblicazione, presenza,
  posizione, impresa, identità ed evento. Nessun codice inventato o fusione
  per solo nome. Distinguere prima osservazione, data ufficiale, acquisizione,
  iscrizione, rinnovo, scadenza, ultima verifica e rilascio. Nessuna deduzione
  giuridica dall'assenza. Nessuna data dal solo nome del file.
- Per #225 aggiornare edition-cohorts ed edition-progress con versioni complete
  distinte, impronte, selettore, prove, passaggio e blocco per prodotto.
  Misurare tempi e rapporti validate/acquisite e pubblicate/validate per
  coorte omogenea. Denominatore ignoto o vuoto dà n.d. Distinguere acquisizioni,
  riusi, quarantene e righe sospese. La diagnostica non autorizza il rilascio.

## Pubblicazione e riservatezza

Seguire [consegna](archive-delivery.md), [passaggio di pubblicazione](validated-candidate-publication-handoff.md),
[esiti](publication-outcomes.md) e [indice societario](../publication/societa/README.md).
Separare aggregati, schede autorizzate, minimizzate, registro integrale e
archivio di ricerca. Verificare decisioni di riuso, validità, revoche e anomalie.
Mai estendere l'esposizione personale o pubblicare originali, righe private,
segreti o indirizzi riservati in log, report o artefatti. Per le osservazioni
iniziali rispettare la soglia prevista di dieci, evitare ordinamenti identificanti,
oscurare stati rari e complementari. Sostituire senza doppio conteggio.

Verificare prove private sul commit esatto, catalogo, binding, selettore e
confronto nazionale. Usare solo Public retro portal per il rilascio pubblico.
Verificare manifest e cinque file, CSV e JSON nazionali, prodotti di accesso,
ricerca, link e usabilità fino a 320 px quando interessati. Conservare la
richiesta originale e registrare ricevute e ammissioni solo dopo verifica live.
Una scheda non chiude una richiesta di righe integrali. Per aggiornamenti
del [pannello longitudinale](../research/company-panel.md) usare solo la
Library privata, versione precedente e chiave esistente. Se indisponibili
preservare i file e avvertire privatamente. Mai rigenerare la chiave.

## Continuità analitica

Mantenere l'operatività senza dipendere da Neon. Seguire la [procedura SQL](transform-database-availability.md).
In caso di quota esaurita attendere il reset confermato senza sonde supplementari.
Al primo ciclo utile verificare periodo e job ordinari prima di una sola
lettura minima sicura se ancora necessaria. Per dichiarare la ripresa verificare
TLS, quattro partizioni, cursori, arretrato, scrittura dovuta riletta dopo commit
e idempotenza successiva. Mai creare dati di prova in produzione. Dopo la ripresa
controllare ogni giorno il consumo di progetto e prima dei lavori onerosi.
A 3 GB o proiezione oltre 4 GB rinviare i replay facoltativi, da 4 GB effettivi
riservare il margine ai percorsi necessari. Il limite di 64 MB giornalieri
riguarda le sole riletture #501. Preservare i cursori storici, le autorizzazioni
originarie di Cosenza e i controlli di Lodi e Milano. Non duplicare comandi o
ripristinare privilegi temporanei. Un ripristino primario non prova indipendenza.
