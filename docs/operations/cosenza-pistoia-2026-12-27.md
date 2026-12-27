# Cosenza e Pistoia

Il [riscontro del 27 dicembre](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52160407915/job/161291759971) mostra 47 URL pendenti e nessun errore per Cosenza. Il limite locale passa da 60 a 140 URL e da 150 a 600 secondi. Restano profondità, pausa e domini invariati. Il completamento richiede coda vuota e assenza di errori.

A Pistoia due tabelle HTML dell’inventario rispondono 403. Si mantiene il controllo parziale. Il rapporto distingue la pagina principale e i due PDF selezionati. Le impronte devono coincidere con le ricevute e con la selezione. Non si presume che questi PDF siano ancora le edizioni più recenti. Nessun tentativo di aggirare un diniego.

## Campobasso e Cosenza dopo il controllo delle 106 autorità

Il [ciclo nazionale](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52162120917)
ha prodotto [106 rapporti](https://github.com/colazeta/italian-anti-mafia-whitelist/commit/5f687296a994a6de68bc0903603beafa0487db4e).
Campobasso si è fermata al limite di 60 richieste con 42 documenti ancora in coda, 22 XLSX, 19 DOCX e un DOC.
Nessun errore di accesso per questa autorità. Cosenza ha terminato le ultime 50 richieste senza errori ma il
ciclo era cominciato il 26 dicembre alle 14.33 UTC. Le 254 risorse note comprendono anche documenti storici.
L'assenza di URL nella coda finale non dimostra che siano state rilette tutte in giornata.

Il catalogo generato riserva fino a 112 richieste e 420 secondi a Campobasso e fino a 264 richieste e
960 secondi a Cosenza, su due gruppi di esecuzione distinti. I massimi conservano un margine di dieci
indirizzi sulle consistenze osservate. Nessun nuovo dominio o percorso, invariati la pausa, le risposte
condizionali e i limiti di profondità. Le altre 104 autorità conservano i valori precedenti.
Un superamento mantiene il controllo parziale e il recupero al ciclo successivo. Verificare anche la durata
dall'inizio del ciclo e la coda alla prima scansione interamente nuova. Questi limiti non approvano
documenti né cambiano le regole del lettore di Campobasso in #495.

Pistoia ha riletto i due PDF selezionati. Le due pagine HTML hanno restituito 403 e il controllo resta parziale.
