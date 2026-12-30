"""Reconcile the robot report and an optional later Pages check, without row exports."""
import argparse
from collections import Counter
import csv
from datetime import datetime
import json
import math
from pathlib import Path
import re
from statistics import median
import sys
import tempfile
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "research"))
import national_quality as quality
import verify_quality_snapshot as integrity
from white_list_archive.publishing import presences
from national_evidence import attach


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate JSON key")
    return result


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=_unique)


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def csv_value(value):
    if isinstance(value, bool):
        return "sì" if value else "no"
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_csv(path, records):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        for row in records:
            writer.writerow({k: csv_value(v) for k, v in row.items()})


def checked_url(value):
    parsed = urlparse(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.port not in (443, None) or value != value.strip()
            or any(ord(c) < 32 or ord(c) == 127 for c in value)
            or any(c.isspace() for c in parsed.netloc) or "\\" in value):
        raise ValueError("Unexpected source link")
    return value


def by_authority(records):
    index = {x["authority_key"]: x for x in records}
    if len(index) != len(records):
        raise ValueError("Duplicate authority")
    return index


def describe(hours, population):
    if type(population) is not int or len(hours) > population or any(type(x) not in (int, float)
                                      or not math.isfinite(x) or x < 0 for x in hours):
        raise ValueError("Invalid duration sample")
    return dict(measured=len(hours), excluded=population - len(hours), total=population,
                median_hours=median(hours) if hours else None,
                p95_hours=sorted(hours)[math.ceil(.95 * len(hours))-1] if hours else None)


def difference(before, current):
    """Expose volume separately. No quality delta between incompatible cohorts."""
    same = all(before["files"][name] == current["files"][name]
               for name in ("presenze.json", "minime.json"))
    changes = {}
    for key in ("with_presences", "with_cards", "presences", "cards", "names", "missing_names", "minimal"):
        old, new = before["totals"][key], current["totals"][key]
        changes[key] = dict(before=old, after=new, volume_delta=new-old,
                            same_selection_delta=(new-old if same else None))
    return dict(same_selection=same, changes=changes)


def series_row(item, cfg, robot, evidence, stamp):
    """No parser transfer on the basis of names, dates or source keys alone."""
    raw = item["basis"] == "raw"
    match = evidence.get(item["sha256"]) if raw else None
    state = "capture" if match else ("unmatched" if raw else "other_basis")
    route = quality.route_state(robot, item["sha256"], stamp) if raw else "other_basis"
    if (state, route, quality.timing(match)) != (item["original"], item["route"], item["timing"]):
        raise ValueError("Unverified capture evidence")
    exact = (cfg is not None and raw and item["edition"] is not None and all(
        item[k] == cfg[v] for k, v in (("source", "source_key"), ("register", "register_key"),
                                     ("role", "population_scope"), ("sha256", "sha256"),
                                     ("edition", "reference_date"))))
    document = checked_url(cfg["resource_url"]) if exact else None
    ext = Path(urlparse(document).path).suffix.lower() if document else None
    return dict(serie=item["source"], registro=item["register"], ruolo=item["role"],
                data_fonte=item["edition"], data_osservazione=item["observation"],
                fonte=checked_url(item["url"]), risorsa_configurata=document,
                estensione_url=ext or None, lettore_configurato=cfg["parser"] if exact else None,
                impronta=item["sha256"], base_impronta=item["basis"], riscontro=state,
                percorso=route, prima_rilevazione=item["timing"]["first_link"],
                prima_acquisizione=item["timing"]["first_capture"],
                ultima_acquisizione=item["timing"]["last_capture"],
                primo_riscontro_serie=item["readback"]["first_seen"],
                ultimo_riscontro_serie=item["readback"]["last_seen"],
                presenze=item["presences"], schede=item["cards"], minimizzate=item["minimal"],
                senza_denominazione=item["missing_names"])


def inventory(report, robots, national, directory):
    roster = by_authority(rows(directory / "territorial_authorities.csv"))
    catalog = by_authority(read(directory / "prefecture_robots.json")["robots"])
    pending = by_authority(rows(directory / "pending_source_reviews.csv"))
    if (len(roster) != 106 or roster.keys() != catalog.keys() or not pending.keys() <= roster.keys()
            or not robots.keys() <= roster.keys()):
        raise ValueError("Review national perimeter")
    integrity.check_series(report, national, roster)
    integrity.check_certification(report)
    stamp = datetime.fromisoformat(report["checked_at"])
    settings = read(directory.parent / "publication/multi_prefecture_pilot.json")["sources"]
    config = {(c["authority_key"], c["source_key"]): c for c in settings}
    if len(config) != len(settings):
        raise ValueError("Ambiguous parser")
    labels = {s["source_key"]: s["authority_name"] for s in national["series"]}
    owners, series = [], []
    for row in report["authorities"]:
        area = row["authority"]
        inst = roster[area]
        robot = robots.get(area, {})
        cert = row["certification"]
        if row["source_pages"] != catalog[area]["landing_pages"]:
            raise ValueError("Different source directory")
        links = [checked_url(url) for url in row["source_pages"]]
        names = sorted({labels[z["source"]] for z in row["series"]})
        evidence, _ = quality.evidence(robot, stamp,
                                     {s["sha256"] for s in row["series"] if s["basis"] == "raw"})
        for item in row["series"]:
            detail = series_row(item, config.get((area, item["source"])), robot, evidence, stamp)
            series.append(dict(id=area, **detail))
        owners.append(dict(
            id=area, territorio=inst["jurisdiction_name"], regione=inst["region"],
            ufficio=inst["office_type"], denominazione=" | ".join(names),
            pagine=" | ".join(links), regimi=" | ".join(sorted(s["regime"] for s in row["scopes"])),
            revisione_fonti=pending.get(area, {}).get("review"), ambiti=cert["inventory"],
            serie=cert["selected_series"], riscontri_esatti=cert["exact_captures"],
            altra_impronta=cert["other_basis"], senza_riscontro=cert["unmatched"],
            controllo_completo_24h=cert["check_complete_24h"], stato_robot=row["status"],
            controllo=row["checked_at"], ultimo_successo=row["last_complete_check"],
            errori=row["errors"], url_in_attesa=row["pending"],
            ultima_acquisizione_selezionata=cert["latest_selected_capture"],
            riferimento_piu_recente=cert["newest_reference"], riscontro_online=report["checked_at"],
            presenze=row["presences"], schede=row["cards"], minimizzate=row["minimal"],
            denominazioni=cert["published_card_names"], senza_denominazione=row["missing_names"],
            edizioni_storiche=row["history_editions"], versioni_archiviate=row["archived_versions"],
            accesso=cert["access"], estrazione_completa=cert["extraction_complete"],
            ultima_edizione_confermata=cert["latest_official_edition_confirmed"],
            aggiornamento_verificato=cert["automatic_update_verified"],
            pubblicazione_integrale=cert["full_publication_verified"],
            prossima_verifica=" · ".join(cert["next_checks"])))
    return owners, series


def indicators(report, owners, series):
    total = report["totals"]
    n, m = len(owners), len(series)
    values = {}

    def add(key, description, numerator, denominator):
        if (type(denominator) is not int or denominator < 0 or numerator is not None
                and (type(numerator) is not int or not 0 <= numerator <= denominator)):
            raise ValueError("Invalid metric")
        values[key] = dict(definizione=description, numeratore=numerator if denominator else None,
                           denominatore=denominator or None)

    add("perimetro", "Autorità territoriali presenti nel catalogo dei robot", n, 106)
    add("fonti", "Autorità con almeno una pagina istituzionale configurata", sum(bool(a["pagine"]) for a in owners), n)
    add("ambiti", "Autorità con almeno un ambito censito per ruolo", total["with_scope"], n)
    add("controllo", "Autorità con ultimo controllo completo entro 24 ore", total["complete_checks"], n)
    add("tutti_originali", "Autorità con riscontro dei byte di ogni serie presso il robot",
        sum(a["serie"] > 0 and a["riscontri_esatti"] == a["serie"] for a in owners), n)
    add("estrazione", "Autorità con estrazione integrale provata", None, n)
    add("pubblicazione", "Autorità con presenze pubblicate", total["with_presences"], n)
    add("accesso", "Autorità con almeno una scheda", total["with_cards"], n)
    add("schede", "Presenze consultabili individualmente", total["cards"], total["presences"])
    add("denominazioni", "Schede con denominazione", total["names"], total["cards"])
    add("minimizzazione", "Presenze minimizzate", total["minimal"], total["presences"])
    add("originali", "Serie con riscontro di acquisizione per impronta dei byte", total["capture"], m)
    add("altra_impronta", "Serie con altra base di calcolo dell'impronta", total["other_basis"], m)
    add("senza_riscontro", "Serie con impronta grezza senza riscontro nel robot", total["unmatched"], m)
    add("datate", "Serie con data di riferimento della fonte", total["dated"], m)
    add("lettori", "Serie con lettore associato dal catalogo pilota su identica edizione grezza",
        sum(s["lettore_configurato"] is not None for s in series), m)
    add("storico", "Autorità con edizioni nello storico selezionato", sum(r["edizioni_storiche"] > 0 for r in owners), n)
    add("entro_24h", "Prima acquisizione entro 24 ore dal link attribuibile", total.get("within_24h", 0), total.get("links_timed", 0))
    times = [s for a in report["authorities"] for s in a["series"]]
    delays = [s["timing"]["hours"] for s in times if s["timing"]["hours"] is not None]
    bounds = [s["readback"]["upper_seconds_from_link"]/3600 for s in times
              if s["readback"]["upper_seconds_from_link"] is not None]
    counts = Counter(s["riscontro"] for s in series)
    if (any(counts[k] != total.get(k, 0) for k in ("capture", "other_basis", "unmatched"))
            or sum(a["controllo_completo_24h"] for a in owners) != total["complete_checks"]
            or len(delays) != total.get("links_timed", 0) or sum(t <= 24 for t in delays) != total.get("within_24h", 0)
            or len(bounds) != report["readback"]["bounded"] or sum(t <= 48 for t in bounds) != report["readback"]["seen_by_48h"]):
        raise ValueError("Indicator denominator drift")
    return dict(indicatori=values, tempi=dict(
        link_acquisizione=describe(delays, m), link_riscontro_limite_superiore=describe(bounds, m),
        validabilita_pubblicazione=describe([], m)))


def history(folder):
    result = rows(folder / "indicatori.csv")
    seen = set()
    previous = None
    for item in result:
        if (set(item) != {"run", "checked_at", "revision", "robot_sha256", *quality.FIELDS}
                or not all(isinstance(v, str) for v in item.values())
                or not re.fullmatch(r"[1-9][0-9]*-[1-9][0-9]*", item["run"]) or item["run"] in seen
                or not re.fullmatch("[a-f0-9]{40}", item["revision"])
                or not quality.HASH.fullmatch(item["robot_sha256"])
                or not all(re.fullmatch("[0-9]+", item[k]) for k in quality.FIELDS)):
            raise ValueError("Invalid or duplicate historical indicator")
        stamp = datetime.fromisoformat(item["checked_at"])
        n = {k: int(item[k]) for k in quality.FIELDS}
        if (not stamp.tzinfo or previous and stamp < previous
                or n["with_cards"] > n["with_presences"] or n["with_presences"] > n["authorities"]
                or max(n["complete_checks"], n["with_scope"]) > n["authorities"]
                or n["names"] + n["missing_names"] != n["cards"]
                or n["minimal"] + n["cards"] != n["presences"]
                or n["national_minimal"] + n["documentary_minimal"] != n["minimal"]
                or n["capture"] + n["unmatched"] + n["other_basis"] != n["series"]
                or n["dated"] > n["series"] or not n["within_24h"] <= n["links_timed"] <= n["series"]):
            raise ValueError("Unbalanced historical indicator")
        previous = stamp
        seen.add(item["run"])
    if not result:
        raise ValueError("Missing historical indicators")
    return result


def compare(folder, delivery=None):
    """Keep the original robot checkpoint untouched, even during a new delivery."""
    integrity.verify(folder)
    baseline = read(folder / "qualita.json")
    current = baseline
    if delivery:
        run, revision = delivery
        if not re.fullmatch("[1-9][0-9]*-[1-9][0-9]*", run) or not re.fullmatch("[0-9a-f]{40}", revision):
            raise ValueError("Invalid deployment reference")
        with tempfile.TemporaryDirectory() as work:
            fresh = Path(work) / "readback"
            quality.checked_payload(folder / "state.json", fresh, revision, run)
            current = read(fresh / "qualita.json")
        if (current["robot_sha256"] != baseline["robot_sha256"]
                or current["selector"] != baseline["selector"]
                or current["revision"] != revision or current["run"] != run
                or set(current["files"]) != set(baseline["files"])):
            raise ValueError("Different capture cycle or selector")
        quality.attach_readback(current, baseline)
    return baseline, current


def job_receipts(path):
    """Review structured job metadata only. Never copy logs to the public bundle."""
    if path is None:
        return ()
    return [json.loads(row, object_pairs_hook=_unique)
            for row in path.read_text(encoding="utf-8").splitlines() if row.strip()]


def build(folder, delivery=None, proofs=(), *, clocks=False, jobs=None, deployment=None,
          readers=False, queue=None):
    if deployment is not None and not delivery:
        raise ValueError("A deploy receipt requires the matching Pages readback")
    old, current = compare(folder, delivery)
    robots = read(folder / "state.json")["robots"]
    national = json.loads(presences.exports(Path("data/publication"))["presenze.json"])
    owners, series = inventory(current, robots, national, Path("data/source_registry"))
    metrics = indicators(current, owners, series)
    metrics.update(schema_version=1, **{k: current[k] for k in
                   ("run", "revision", "selector", "checked_at", "robot_sha256", "files", "totals")},
                   ciclo_robot={k: old[k] for k in ("run", "checked_at", "revision", "files")},
                   origine="riscontro Pages" if delivery else "ciclo robot",
                   confronto=difference(old, current) if delivery else None,
                   metodo="research/national_readback.py", limiti=[
                       "Una presenza non equivale a un’impresa distinta.",
                       "Controllo e riscontro di acquisizione non certificano la completezza dell’estrazione.",
                       "La data della fonte può precedere o seguire la prima osservazione del link.",
                       "Un limite superiore da link a riscontro non misura il tempo dalla validabilità.",
                       "Il calendario storico riporta volumi di selezioni che possono differire.",
                       "Mediana convenzionale e p95 per rango intero superiore. Valore non misurato indicato con n.d.",
                   ])
    if proofs:
        reviews = {}
        for path in proofs:
            proof = read(path)
            if proof["kind"] in reviews:
                raise ValueError("Duplicate evidence type")
            reviews[proof["kind"]] = proof
        attach(metrics, owners, read(Path("data/publication/multi_prefecture_pilot.json"))["sources"], reviews, series)
    receipts = job_receipts(jobs)
    if clocks or jobs is not None or deployment is not None:
        from series_freshness import attach as attach_freshness

        attach_freshness(metrics, owners, series, robots, jobs=receipts,
                         deployment=read(deployment) if deployment is not None else None)
    if readers:
        from series_readers import attach as attach_readers

        attach_readers(metrics, owners, series)
    if queue is not None:
        from queue_readback import attach as attach_queue

        packet = read(queue)
        attach_queue(metrics, owners, robots, packet, (folder / "ref").read_text(encoding="utf-8").strip())
        if jobs is not None:
            import product_timings

            metrics["tempi_prodotti"] = product_timings.build(packet, robots, receipts)
    return metrics, owners, series, history(folder)


def number(n):
    return "n.d." if n is None else f"{n:,}".replace(",", ".")


def report_md(metrics):
    parts = ["# White List · Verifica nazionale", "",
             f'{metrics["origine"][:1].upper() + metrics["origine"][1:]} del {metrics["checked_at"]} · revisione `{metrics["revision"]}`',
             "", "Indicatore | Riscontro | Denominatore", "---|---:|---:"]
    for v in metrics["indicatori"].values():
        parts.append(f'{v["definizione"]} | {number(v["numeratore"])} | {number(v["denominatore"])}')
    parts += ["", "## Confronto con il ciclo dei robot", ""]
    if metrics["confronto"]:
        change = metrics["confronto"]
        parts += ["Misura | Ciclo precedente | Ora | Differenza di volume | Differenza a selezione invariata",
                  "---|---:|---:|---:|---:"]
        titles = dict(with_presences="Autorità con presenze", with_cards="Autorità con schede",
                      presences="Presenze", cards="Schede", names="Denominazioni",
                      missing_names="Senza denominazione", minimal="Presenze minimizzate")
        for name, row in change["changes"].items():
            parts.append(" | ".join([titles[name], *[number(x) for x in row.values()]]))
    else:
        parts.append("Solo il ciclo conservato. Nessuna verifica aggiuntiva di Pages.")
    parts += ["", "## Intervalli misurabili", "",
              "Tratto | Serie misurate | Mediana in ore | 95° percentile in ore", "---|---:|---:|---:"]
    intervals = dict(link_acquisizione="Link → acquisizione", link_riscontro_limite_superiore="Link → riscontro (limite superiore)",
                     validabilita_pubblicazione="Validabilità → pubblicazione")
    for key, sample in metrics["tempi"].items():
        values = [f"{sample[k]:.6f}".replace(".", ",") if sample[k] is not None else "n.d."
                  for k in ("median_hours", "p95_hours")]
        parts.append(f'{intervals[key]} | {sample["measured"]} / {sample["total"]} | ' + " | ".join(values))
    if metrics.get("lettori_per_metodo"):
        parts += ["", "## Metodo associato alla selezione", "",
                  "Funzione | Serie | Presenze", "---|---:|---:"]
        for kind in metrics["lettori_per_metodo"].values():
            parts.append(f'{kind["descrizione"]} | {number(kind["serie"])} | {number(kind["presenze"])}')
    if metrics.get("operativita"):
        run = metrics["operativita"]
        comp = run["confronto"]
        path = f'https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/{run["run"]}/job/{run["job"]}'
        parts += ["", "## Coda per registro e autorità", "",
                  f'[Riconciliazione]({path}) del {run["attesa"]["as_of"]} · revisione `{run["revisione"]}`.',
                  f'Dettaglio delle azioni in `azioni.csv` per {len(run["ambiti"])} ambiti.', "",
                  f'Le coppie in attesa passano da {comp["previous"]} a {comp["current"]}. '
                  f'Nuovi ingressi {comp["added"]}, uscite {len(comp["exited"])}. '
                  "La variazione della coda da sola non dimostra una pubblicazione.", "",
                  "Età dalla scoperta completa | Coppie | Mediana in ore | 95° percentile in ore",
                  "---|---:|---:|---:"]
        for label, key in [("Prima", "previous"), ("Al nuovo controllo", "current"),
                           ("Fuori dalla coda per controllo incompleto", "incomplete")]:
            sample = comp[key + "_age_seconds"]
            ages = [f"{sample[k]/3600:.2f}".replace(".", ",") if sample[k] is not None else "n.d."
                    for k in ("median", "p95")]
            parts.append(f'{label} | {sample["n"]} | ' + " | ".join(ages))
    if "tempi_prodotti" in metrics:
        import product_timings

        parts += ["", product_timings.markdown(metrics["tempi_prodotti"])]
    if metrics.get("prove"):
        parts += ["", "## Riscontri separati", ""]
        for item in metrics["prove"].values():
            path = f'https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/{item["run"]}/job/{item["job"]}'
            parts.append(f'- [{item["titolo"]}]({path}), {item["verifica"]} · `{item["revisione"]}`')
    parts += ["", "## Limiti", "", *["- " + item for item in metrics["limiti"]], ""]
    return "\n".join(parts)


def render(out, metrics, owners, series, cycles):
    page = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    bundle = json.dumps(dict(metrics=metrics, owners=owners, series=series, cycles=cycles),
                        ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    # application/json is still a script element. Never let a label end it.
    if page.count("<!--PAYLOAD-->") != 1:
        raise ValueError("Missing or repeated dashboard input")
    page = page.replace("<!--PAYLOAD-->", bundle.replace("<", r"\u003c"))
    out.mkdir(exist_ok=False, parents=True)
    for name, data in [("autorita", owners), ("serie", series), ("storico", cycles)]:
        write_csv(out / (name + ".csv"), data)
    if "operativita" in metrics:
        write_csv(out / "azioni.csv", metrics["operativita"]["ambiti"])
    (out / "indicatori.json").write_text(json.dumps(metrics, ensure_ascii=False, allow_nan=False, indent=2)+"\n")
    (out / "riepilogo.md").write_text(report_md(metrics))
    (out / "cruscotto.html").write_text(page)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Four files read together at the same robot-state revision")
    parser.add_argument("output", type=Path, help="New local directory")
    parser.add_argument("--delivery", nargs=2, metavar=("RUN-ATTEMPT", "SHA"),
                        help="After independently verifying a deployment, read the nine Pages files now")
    parser.add_argument("--proof", type=Path, action="append", default=[],
                        help="Separately reviewed aggregate job evidence. Repeat once per type.")
    parser.add_argument("--clocks", action="store_true",
                        help="Distinguish source dates, observed documents and timed processing evidence")
    parser.add_argument("--jobs", type=Path, help="Reviewed GitHub job metadata, one JSON object per line. Implies --clocks.")
    parser.add_argument("--deployment", type=Path,
                        help="Reviewed deploy job and exact product hashes. Requires --delivery, implies --clocks.")
    parser.add_argument("--readers", action="store_true", help="Resolve frozen readers and observation checks by source")
    parser.add_argument("--queue", type=Path, help="Reviewed, reduced #225 reconciliation for this robot revision")
    args = parser.parse_args()
    render(args.output, *build(args.snapshot, args.delivery, args.proof, clocks=args.clocks,
                               jobs=args.jobs, deployment=args.deployment, readers=args.readers, queue=args.queue))


if __name__ == "__main__":
    main()
