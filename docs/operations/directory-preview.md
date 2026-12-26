# Anteprima della mappatura delle fonti

Usare una copia locale dei cinque file indicati da
`data/publication/public_snapshot.json`. Dalla radice del progetto, dopo aver
aggiornato l’inventario e scritto la verifica in `docs/sources/`, indicare tutte
le autorità interessate ripetendo `--authority`. Esempio per Terni prima
della selezione del nuovo indice, sulla revisione `fcc17f4`.

```sh
PYTHONPATH=src python scripts/preview_directory_intent.py \
  --selected-data public-site/data \
  --authority terni \
  --review-document docs/sources/terni-directory-2026-12-26.md
```

Il comando verifica dimensioni e SHA-256 dei cinque file, le 106 identità,
i collegamenti ufficiali e le popolazioni per regime. Richiede la corrispondenza
esatta tra modifiche e autorità dichiarate. Confrontare il JSON su stdout
con `data/publication/directory_release_intent.json`. Su stderr compaiono
dimensione e SHA-256 del CSV ricostruito. Nessuna modifica persistente, accesso
alla rete o approvazione automatica. Se cambia la selezione, ripartire dai
cinque file della nuova versione. Per il rilascio seguire la
[procedura di pubblicazione](publication-outcomes.md).
