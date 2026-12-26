# Verificare le osservazioni documentali

Lavorare nella cartella del progetto, in un ambiente riservato. Usare le
copie archiviate già verificate. Il comando non contatta le Prefetture e
non scrive dati. Non inserire originali o percorsi riservati nel repository.

Per conoscere le chiavi e i nomi dei file attesi, senza aprire documenti,
usare il primo comando. Il secondo ripete la verifica delle sole due
prefetture indicate. Il terzo verifica le osservazioni iniziali. Per i gruppi sostitutivi del
26 dicembre sono necessari anche i [confronti su più documenti](documentary-depth-2026-12-26.md).
Il solo riscontro della prima sezione non basta a riprodurre le dieci sezioni.

```sh
PYTHONPATH=src python scripts/check_first_observations.py --list
PYTHONPATH=src python scripts/check_first_observations.py "$ORIGINALI" --authority isernia --authority rovigo
PYTHONPATH=src python scripts/check_first_observations.py "$ORIGINALI"
```

La variabile `ORIGINALI` indica la cartella privata che contiene i file.
Installare le dipendenze del gruppo `publication`. I confronti sui DOC
richiedono anche `antiword`. Per i PDF di Trieste, di Verona, del Verbano Cusio Ossola e per
alcuni PDF storici serve anche PyMuPDF. Per Varese usare PyMuPDF 1.26.6 e pdfplumber 0.11.9. Le verifiche HTML richiedono lxml. Per Siena bastano PDFPlumber e
PDFium con Pillow, inclusi nelle dipendenze di PDFPlumber.

## Controlli del 26 dicembre 2026

| Chiave | Originale | Risultato atteso |
| --- | --- | --- |
| [salerno](external-observations-2026-12-26.md) | `salerno-section-i.html` e `salerno-section-i-second.html` | 215 iscrizioni nella sezione I |
| [sondrio](external-observations-2026-12-26.md) | `sondrio-applicants.html` e `sondrio-applicants-second.html` | 27 domande |
| [varese](external-observations-2026-12-26.md) | `varese-section-i.pdf` e `varese-section-i-second.pdf` | 79 iscrizioni nella sezione I |
| [siena](siena-listings-2026-12-26.md) | `siena-listed.pdf` | 14 iscrizioni documentate |
| [trieste](trieste-section-i-2026-12-26.md) | `trieste-section-i.pdf` | 39 iscrizioni nella sezione I |
| [verona](verona-first-observation-2026-12-26.md) | `verona-applicants.pdf` | 214 domande |
| [verbano-cusio-ossola](verbano-applications-2026-12-26.md) | `verbano-applicants.pdf` | 73 domande |

Per ripetere insieme i sette controlli usare

```sh
PYTHONPATH=src python scripts/check_first_observations.py "$ORIGINALI" \
  --authority salerno --authority sondrio --authority varese \
  --authority siena --authority trieste --authority verona --authority verbano-cusio-ossola
```

Solo a verifica conclusa per tutte le prefetture richieste si ottengono
le chiavi e i conteggi. Un errore indica la prima chiave da riesaminare,
senza stampare valori individuali o percorsi. La verifica di un sottoinsieme
vale solo per le chiavi scelte. Questo controllo non autorizza il rilascio
e non sostituisce le verifiche di pubblicazione.
