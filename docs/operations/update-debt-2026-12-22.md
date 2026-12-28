# Debiti di aggiornamento al 22 dicembre 2026

Fotografia ricostruita dal [censimento protetto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51052804942/job/157629208261), dalla [coda operativa](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51054596837/job/157635056836) e dallo stato dei robot `81508d37038e71d3f59f234dac6aeb0361303246`, con selettore `public-data-50489731937-1`. Il prossimo censimento prevale. Un allegato non più collegato segnala una probabile sostituzione. Non prova la data o il contenuto della nuova edizione.

| Misura | Valore |
|---|---:|
| Autorità con presenze nel registro nazionale | 91 su 106 |
| Presenze documentali | 79720 |
| Registri selezionati | 77 |
| Registri con edizione di dicembre | 8 |
| Registri fermi a settembre o prima | 66 |
| Età mediana dell’edizione pubblicata | 102 giorni |
| Registri il cui allegato selezionato non è più collegato alla pagina ufficiale | 64 |
| Versioni sostitutive tracciate, di cui in linea | 28, di cui 4 |

L’età usa la data più vecchia fra le popolazioni del registro. Le versioni tracciate riguardano indice societario e totali per stato. L’archivio nominativo completo resta alla selezione precedente per tutte.

## Correzione della coda

Fino al 22 dicembre 13 registri risultavano `watch_selected`, cioè senza lavoro da fare. Il controllo delle sostituzioni copre una sola coppia ordinaria per autorità. Le fonti uniche e le autorità con due regimi restavano fuori, perché il vecchio indirizzo continua a rispondere con gli stessi byte. In tutti e 13 i casi l’allegato selezionato non è più collegato alla pagina ufficiale. Ora ricevono `review_unlinked_selection`.

## Dipendenze esterne

- Il database analitico resta indisponibile fino al rinnovo della quota gratuita, [1 gennaio 2027](transform-database-availability.md). Le prove documentali non ne dipendono.
- Il trasformatore termina con errore anche per scelta progettuale quando un allegato entra in quarantena. Il 22 dicembre sono 15 nei quattro gruppi. Il ritorno del database non basta quindi a renderlo verde.
- Il [controllo Cosenza](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51052804946/job/157629087275) riporta 7 richieste non verificate su 7. Il registro pubblico non ne espone la causa.
- Brindisi ha sostituito l’elenco delle richiedenti il 21 dicembre. La data dichiarata resta il 18 dicembre. Nel testo estratto dai due PDF cambia soltanto un apostrofo. La nuova impronta richiede comunque la qualificazione del lettore prima dell’aggancio in `reviewed_capture_bindings.json`.

## Registri pubblicati

La colonna *Indizio successivo* riporta la data più recente leggibile nei nomi degli allegati collegati oggi alla pagina dell’autorità. Per le autorità con due regimi vale per entrambi. Le fonti online sono aggiornate nella stessa posizione. Il trattino indica l’assenza di una data successiva nel nome, non l’assenza di aggiornamenti.

| Registro | Edizione | Giorni | Ancora collegato | Indizio successivo | Prossima verifica |
|---|---|---:|---|---|---|
| fermo-ordinary | 2026-05-22 | 214 | no | 2026-10-09 | Attribuire il ruolo ai nuovi collegamenti |
| matera-ordinary | 2026-07-31 | 144 | no | — | Provare la data dei nuovi originali |
| asti-ordinary | 2026-08-03 | 141 | no | — | Provare la data dei nuovi originali |
| cosenza-ordinary | 2026-08-03 | 141 | sì | — | Ripristinare il controllo dell’originale |
| ascoli-piceno-ordinary | 2026-08-11 | 133 | no | — | Attribuire il ruolo ai nuovi collegamenti |
| campobasso-ordinary | 2026-08-11 | 133 | sì | 2026-12-17 | Distinguere più collegamenti per lo stesso ruolo |
| bologna-post-sisma | 2026-08-14 | 130 | no | 2026-12-11 | Individuare il sostituto sulla pagina |
| bologna-provincial | 2026-08-14 | 130 | no | 2026-12-11 | Individuare il sostituto sulla pagina |
| padova-ordinary | 2026-08-14 | 130 | no | — | Provare la data dei nuovi originali |
| macerata-ordinary | 2026-08-21 | 123 | no | — | Attribuire il ruolo ai nuovi collegamenti |
| pistoia-ordinary | 2026-08-21 | 123 | no | — | Ripristinare il controllo dell’originale |
| bergamo-ordinary | 2026-08-27 | 117 | no | — | Provare la data dei nuovi originali |
| bari-ordinary | 2026-08-31 | 113 | no | 2026-11-30 | Attribuire il ruolo ai nuovi collegamenti |
| benevento-ordinary | 2026-08-31 | 113 | no | 2026-12-17 | Provare la data dei nuovi originali |
| caserta-ordinary | 2026-08-31 | 113 | no | 2026-12-15 | Attribuire il ruolo ai nuovi collegamenti |
| pesaro-urbino-ordinary | 2026-08-31 | 113 | no | 2026-12-14 | Individuare il sostituto sulla pagina |
| sassari-ordinary | 2026-08-31 | 113 | no | 2026-12-16 | Individuare il sostituto sulla pagina |
| avellino-ordinary | 2026-09-01 | 112 | no | 2026-11-30 | Attribuire il ruolo ai nuovi collegamenti |
| pordenone-ordinary | 2026-09-01 | 112 | no | — | Verificare i componenti |
| belluno-ordinary | 2026-09-02 | 111 | no | 2026-12-17 | Individuare il sostituto sulla pagina |
| frosinone-ordinary | 2026-09-02 | 111 | sì | — | Distinguere più collegamenti per lo stesso ruolo |
| viterbo-ordinary | 2026-09-02 | 111 | no | — | Provare la data dei nuovi originali |
| siracusa-ordinary | 2026-09-03 | 110 | no | — | Provare la data dei nuovi originali |
| agrigento-ordinary | 2026-09-04 | 109 | no | 2026-12-11 | Attribuire il ruolo ai nuovi collegamenti |
| pescara-ordinary | 2026-09-04 | 109 | no | 2026-12-17 | Attribuire il ruolo ai nuovi collegamenti |
| parma-ordinary | 2026-09-05 | 108 | no | 2026-11-13 | Definire le popolazioni comprese |
| ancona-ordinary | 2026-09-07 | 106 | no | 2026-12-18 | Individuare il sostituto sulla pagina |
| foggia-ordinary | 2026-09-08 | 105 | no | 2026-12-22 | Provare la data dei nuovi originali |
| pisa-white-list | 2026-09-08 | 105 | no | — | Definire le popolazioni comprese |
| caltanissetta-ordinary | 2026-09-09 | 104 | no | 2026-12-04 | Attribuire il ruolo ai nuovi collegamenti |
| firenze-ordinary | 2026-09-09 | 104 | no | 2026-12-17 | Attribuire il ruolo ai nuovi collegamenti |
| lecce-ordinary | 2026-09-09 | 104 | no | 2026-12-17 | Attribuire il ruolo ai nuovi collegamenti |
| udine-ordinary | 2026-09-09 | 104 | no | — | Distinguere più collegamenti per lo stesso ruolo |
| arezzo-ordinary | 2026-09-10 | 103 | no | — | Provare la data dei nuovi originali |
| catanzaro-ordinary | 2026-09-10 | 103 | no | — | Provare la data dei nuovi originali |
| genova-ordinary | 2026-09-10 | 103 | no | 2026-12-18 | Provare la data dei nuovi originali |
| trento-ordinary | 2026-09-10 | 103 | no | 2026-12-18 | Rileggere l’allegato |
| barletta-andria-trani-ordinary | 2026-09-11 | 102 | no | — | Provare la data dei nuovi originali |
| bolzano-bozen-ordinary | 2026-09-11 | 102 | no | 2026-12-18 | Attribuire il ruolo ai nuovi collegamenti |
| crotone-ordinary | 2026-09-11 | 102 | no | — | Attribuire il ruolo ai nuovi collegamenti |
| forli-cesena-ordinary | 2026-09-11 | 102 | no | 2026-12-03 | Individuare il sostituto sulla pagina |
| laquila-ordinary | 2026-09-11 | 102 | no | — | Provare la data dei nuovi originali |
| messina-ordinary | 2026-09-11 | 102 | no | 2026-12-18 | Provare la data dei nuovi originali |
| torino-ordinary | 2026-09-11 | 102 | no | 2026-12-18 | Attribuire il ruolo ai nuovi collegamenti |
| trapani-ordinary | 2026-09-11 | 102 | no | 2026-12-03 | Distinguere più collegamenti per lo stesso ruolo |
| gorizia-ordinary | 2026-09-13 | 100 | no | — | Attribuire il ruolo ai nuovi collegamenti |
| napoli-ordinary | 2026-09-13 | 100 | no | 2026-12-21 | Rileggere l’allegato |
| lecco-ordinary | 2026-09-14 | 99 | no | — | Attribuire il ruolo ai nuovi collegamenti |
| roma-ordinary | 2026-09-14 | 99 | no | — | Provare la data dei nuovi originali |
| cuneo-ordinary | 2026-09-15 | 98 | no | — | Provare la data dei nuovi originali |
| modena-post-sisma | 2026-09-16 | 97 | no | — | Individuare il sostituto sulla pagina |
| modena-provincial | 2026-09-16 | 97 | no | — | Individuare il sostituto sulla pagina |
| aosta-ordinary | 2026-09-17 | 96 | sì | — | Confrontare la pagina aggiornata |
| palermo-ordinary | 2026-09-17 | 96 | no | — | Attribuire il ruolo ai nuovi collegamenti |
| ravenna-ordinary | 2026-09-17 | 96 | no | 2026-12-14 | Individuare il sostituto sulla pagina |
| chieti-ordinary | 2026-09-18 | 95 | no | 2026-12-15 | Attribuire il ruolo ai nuovi collegamenti |
| cremona-ordinary | 2026-09-18 | 95 | no | — | Individuare il sostituto sulla pagina |
| enna-ordinary | 2026-09-18 | 95 | no | — | Individuare il sostituto sulla pagina |
| imperia-ordinary | 2026-09-18 | 95 | no | — | Attribuire il ruolo ai nuovi collegamenti |
| grosseto-ordinary | 2026-09-19 | 94 | no | — | Provare la data dei nuovi originali |
| ferrara-ordinary | 2026-09-20 | 93 | no | — | Individuare il sostituto sulla pagina |
| ferrara-reconstruction | 2026-09-20 | 93 | no | — | Definire le popolazioni comprese |
| lodi-ordinary | 2026-09-21 | 92 | fonte online | — | Ripristinare il controllo dell’originale |
| milano-ordinary | 2026-09-21 | 92 | fonte online | — | Confrontare la fonte unica aggiornata |
| piacenza-ordinary | 2026-09-21 | 92 | no | — | Attribuire il ruolo ai nuovi collegamenti |
| prato-ordinary | 2026-09-21 | 92 | no | 2026-12-22 | Provare la data dei nuovi originali |
| alessandria-ordinary | 2026-10-28 | 55 | no | 2026-12-15 | Attribuire il ruolo ai nuovi collegamenti |
| perugia-ordinary | 2026-11-05 | 47 | no | — | Provare la data dei nuovi originali |
| catania-ordinary | 2026-11-06 | 46 | no | 2026-12-18 | Attribuire il ruolo ai nuovi collegamenti |
| cagliari-ordinary | 2026-12-13 | 9 | no | 2026-12-20 | Attribuire il ruolo ai nuovi collegamenti |
| biella-ordinary | 2026-12-14 | 8 | fonte online | — | Confrontare la pagina aggiornata |
| brescia-ordinary | 2026-12-15 | 7 | sì | — | Edizione in linea. Resta l’archivio nominativo |
| como-ordinary | 2026-12-15 | 7 | fonte online | — | Confrontare la pagina aggiornata |
| lucca-ordinary | 2026-12-15 | 7 | sì | — | Edizione in linea. Resta l’archivio nominativo |
| taranto-ordinary | 2026-12-16 | 6 | fonte online | — | Confrontare la pagina aggiornata |
| brindisi-ordinary | 2026-12-18 | 4 | in parte | — | Acquisire la nuova impronta e qualificarne il lettore |
| potenza-ordinary | 2026-12-20 | 2 | fonte online | — | Confrontare la fonte unica aggiornata |

## Autorità senza presenze

isernia, la-spezia, latina, mantova, monza-e-della-brianza, rovigo, salerno, siena, sondrio, trieste, varese, verbano-cusio-ossola, vercelli, verona, vibo-valentia.

Le azioni per ciascuna sono nella [coda della prima edizione](first-edition-review.md) e nelle voci `coverage_result` del censimento.


## Dati di edizione: approfondimento del 27 dicembre

Per le due coppie di Cagliari e Catanzaro fissate nel [controllo circoscritto](../../src/white_list_archive/acquisition/december_successor_pair_preflight.py), il confronto separa le occorrenze della data candidata e quelle delle altre date nei soli margini sopra le tabelle. Per ciascuna riporta soltanto conteggi di contesti locali: indicazione di edizione/aggiornamento, riferimento normativo o amministrativo, oppure attribuzione non risolta. Un’indicazione nella riga precedente è considerata solo se la data occupa da sola la riga successiva. Le co-occorrenze di segnali incompatibili restano non attribuite. Non sono emessi testo, date inattese o dati delle imprese. I conteggi non approvano un’edizione e non modificano i gate preesistenti di ruolo, data e distribuzione. L’esito deve essere riletto nel controllo protetto degli stessi originali; nessun nuovo download o selezione pubblica è richiesto.
