# Livorno e Pavia · prime domande e iscrizioni nello stesso elenco

La verifica del 26 dicembre 2026 identifica due serie del regime ordinario, `livorno-combined` e `pavia-combined`. Entrambe le pagine di consultazione sono dedicate alle imprese iscritte. Nei rispettivi allegati le diciture delle righe distinguono anche le domande di prima iscrizione.

| Prefettura | Pagina di consultazione e allegato | Elemento decisivo |
| --- | --- | --- |
| [Livorno](https://prefettura.interno.gov.it/it/prefetture/livorno/white-list-0) | [Elenco](https://prefettura.interno.gov.it/it/prefetture/livorno/white-list-elenco-imprese-iscritte) · [PDF](https://prefettura.interno.gov.it/sites/default/files/50/2026-07/elenco_white_list_2026_07_28.pdf) | La colonna «Stato iscrizione» distingue «richiedente iscrizione», «iscritta» e «in aggiornamento». |
| [Pavia](https://prefettura.interno.gov.it/it/prefetture/pavia/evidenza/white-list) | [Elenco](https://prefettura.interno.gov.it/it/prefetture/pavia/white-list-elenco-imprese-iscritte) · [PDF](https://prefettura.interno.gov.it/sites/default/files/60/2026-04/white-list-02042026.pdf) | Nello «Stato della pratica» compaiono «richiesta iscrizione» e «in corso istruttoria per iscrizione», distinte da «iscritta», «richiesta rinnovo» e «in aggiornamento». |

Le domande di rinnovo e gli aggiornamenti non dimostrano la presenza di domande iniziali. Le etichette della prima iscrizione sono determinanti per censire entrambe le popolazioni. I nomi dei file e la data del controllo non attribuiscono una data di edizione.

## Provenienza e limiti

Il 25 dicembre i robot di [Livorno](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/b9742f566a48887614ce743835d58507c27126a6/state.json#L301747-L301809) e [Pavia](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/b9742f566a48887614ce743835d58507c27126a6/state.json#L826615-L826692) hanno osservato le pagine e registrato il collegamento di ciascun elenco al rispettivo PDF, alle 11:54 e alle 11:46 UTC. Lo stato tecnico conserva le seguenti impronte.

| Risorsa | Byte | SHA-256 registrato |
| --- | ---: | --- |
| Livorno, pagina principale | 108777 | `f0a8d9d0111a6295df0c9a5902063bc5c602015f9e0847d46973d31a645ffafe` |
| [Livorno, pagina di consultazione](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/b9742f566a48887614ce743835d58507c27126a6/state.json#L302777) | 85869 | `554fa3b868157b8d1f62b0f8527e69d6b9373a8124ee40ac8d3e570921be8865` |
| [Livorno, PDF](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/b9742f566a48887614ce743835d58507c27126a6/state.json#L303814) | 103326 | `45ed963dbbee7216b8e01d44febbab8b533ade17b503d8978ba7caffade063d6` |
| Pavia, pagina principale | 107333 | `ff62217f5ccb1017afdef8a53fbba505f3bb810a3906e5e11da75a39f86799cd` |
| [Pavia, pagina di consultazione](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/b9742f566a48887614ce743835d58507c27126a6/state.json#L829743) | 77822 | `f003d1d0e04ca814e98bc9f34dfe942a9bdbde8d21bd98a2addb85cc2d4daebb` |
| [Pavia, PDF](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/b9742f566a48887614ce743835d58507c27126a6/state.json#L830790) | 787637 | `2ebff98846759ab6e5f96c93812f704502c505ad0bab31f6b1edd9628feddb0d` |

La lettura delle diciture si basa sulle copie indicizzate degli allegati istituzionali. Le impronte dello stato tecnico non sono state ricalcolate localmente. Il [censimento protetto](https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51781119755/job/160080980882) ha letto testo su otto pagine su otto a Livorno e su 38 delle 39 pagine a Pavia. La pagina residua richiede un controllo prima di qualsiasi valutazione di completezza.

Le impronte dei due PDF coincidono con quelle delle [osservazioni parziali](../../src/white_list_archive/publishing/observations.py). Queste restano parziali. L'inventario non estende le osservazioni alle domande, non attribuisce stati alle imprese e non approva un nuovo lettore. Occorre riscontrare gli originali, verificare i confini delle righe e le ripetizioni, distinguere i rinnovi dalle prime domande e sottoporre i risultati alla revisione per la pubblicazione.

## Perimetro della proposta

Dopo [Massa-Carrara](massa-carrara-directory-2026-12-26.md), la [proposta di aggiornamento dell'indice](../../data/publication/directory_release_intent.json) riguarda solo Livorno e Pavia. Rispetto alla [selezione di riferimento](https://github.com/colazeta/italian-anti-mafia-whitelist/releases/tag/public-data-51867518780-1), le autorità con fonti mappate passano da 97 a 99 su 106. Restano invariate le altre 104 voci, il registro in entrambi i formati e lo storico. Le due nuove serie restano `INVENTORY_ONLY`.

Sette autorità richiedono ulteriori verifiche. Per Terni occorre leggere il foglio corrente senza trasferirvi le diciture di edizioni precedenti. Per Nuoro, Isernia, Rimini e Vercelli gli aggiornamenti da soli non documentano le prime domande. Per Monza e della Brianza va verificato lo stato effettivo delle domande oltre alla data di presentazione. Per Mantova serve riscontrare la destinazione della pagina di consultazione. Questi limiti descrivono le prove disponibili, senza implicare l'assenza di richiedenti.
