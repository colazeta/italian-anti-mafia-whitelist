"""Join a reviewed successful #225 reconciliation, never a deployment-only or waiting run."""
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import re

import edition_pipeline as editions
import operational_queues as operations
from product_timings import check_tracked_review

ACTIONS = {
    "ambiguous_links": "Distinguere i collegamenti ambigui",
    "check_table_headers_and_roles": "Confermare le intestazioni e i ruoli",
    "reconcile_word_cells_and_document_dates": "Confrontare le celle Word e le date dei documenti",
    "recover_check": "Riprendere il controllo della pagina",
    "recover_original_check": "Riprendere il controllo dell’originale",
    "repair_source_reader": "Riesaminare il lettore di questa versione",
    "resolve_population_links": "Collegare i documenti alle popolazioni",
    "resume_product_review": "Riesaminare i singoli prodotti",
    "review_changed_inputs": "Controllare i nuovi documenti",
    "review_changed_page_and_rebind": "Confrontare la pagina cambiata e i collegamenti",
    "review_changed_population": "Controllare la popolazione cambiata",
    "review_combined": "Riesaminare l’elenco con iscrizioni e domande",
    "review_dates_or_contents": "Confrontare le date e i contenuti",
    "review_documentary_roles": "Verificare il ruolo dei documenti",
    "review_grid_and_prove_each_population_date": "Verificare la tabella e la data di ciascuna popolazione",
    "review_link_labels": "Verificare le diciture dei collegamenti",
    "review_population_scope": "Verificare la popolazione inclusa",
    "review_scope_and_bind_both_sources": "Verificare la copertura e collegare entrambi i documenti",
    "review_selective_trial": "Controllare la prova di estrazione parziale",
    "review_unlinked_selection": "Verificare il documento senza collegamento sulla pagina",
    "verify_workbook_fields_and_edition": "Verificare i campi del foglio e l’edizione",
    "watch_selected": "Monitorare la selezione",
    "resume_tracked_review": "Riprendere la verifica dell’edizione",
    "review_reader_contract": "Controllare il lettore della proposta",
    "review_national_trial": "Controllare la prova nazionale",
    "review_capture_contract": "Controllare il contratto di acquisizione",
    "review_draft_mismatch": "Ricostruire la proposta non coincidente",
    "recheck_current_links": "Ricontrollare i collegamenti correnti",
    "review_physical_profile": "Verificare la struttura fisica del documento",
    "review_binding_packet": "Verificare la proposta di collegamento",
    "recover_series_receipt": "Recuperare la ricevuta della serie",
    "verify_bundle_members": "Verificare i componenti dell’insieme",
    "resume_register_review": "Riprendere la verifica del registro",
}
FOLLOW_UP = {"review_reader_contract", "review_national_trial", "review_draft_mismatch",
             "repair_source_reader"}
PAIR_ACTIONS = FOLLOW_UP | {"resume_tracked_review", "resume_product_review", "review_physical_profile",
                            "review_binding_packet", "review_capture_contract", "recover_series_receipt",
                            "review_dates_or_contents"}
PRODUCTS = {"register": "registro", "companies": "schede", "aggregates": "aggregati"}
JOB = dict(flow="White List operational queues", step="Reconcile selected data and prepare private reviews",
           branch="main", mode="review_only", conclusion="success", distribution=False)


def require(ok):
    if not ok:
        raise ValueError("Unverified queue receipt")


def identical(actual, expected):
    def canonical(x):
        return json.dumps(x, sort_keys=True, allow_nan=False, separators=(",", ":"))
    require(canonical(actual) == canonical(expected))


def stamp(value):
    dt = datetime.fromisoformat(value)
    require(dt.utcoffset() is not None)
    return dt


def _context(packet, metrics, robot_ref):
    require(set(packet) == {"meta", "work", "summary", "comparison"})
    meta = packet["meta"]
    references = {"run", "source", "source_attempt", "attempt", "job"}
    require(meta.keys() == JOB.keys() | references | {"started", "finished", "code", "robot", "state", "selector"})
    identical({k: meta[k] for k in JOB}, JOB)
    require(all(type(meta[k]) is int and meta[k] > 0 for k in references))
    require(re.fullmatch(r"[a-f0-9]{40}", meta["code"]) and re.fullmatch(r"[a-f0-9]{40}", robot_ref)
            and meta["robot"] == robot_ref and meta["state"] == metrics["robot_sha256"]
            and meta["selector"] == metrics["selector"])
    now = stamp(packet["summary"]["acquisition_wait"]["as_of"])
    require(stamp(meta["started"]) <= now <= stamp(meta["finished"]))
    require(stamp(metrics["ciclo_robot"]["checked_at"]) <= now)
    return now


def _verified_work(packet, metrics, robots, robot_ref):
    now = _context(packet, metrics, robot_ref)
    pilot = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    groups = {(x["authority_key"], x["register_key"]) for x in pilot}
    missing = robots.keys() - {k for k, _ in groups}
    expected = groups | {(key, None) for key in missing}
    work = packet["work"]
    require(type(work) is list and len(work) == len(expected)
            and {(r["authority"], r["register"]) for r in work} == expected)
    cohorts = editions.load_cohorts()
    docs = editions.load_progress()
    known = {doc["version"]: doc for doc in docs}
    require(len(known) == len(docs))
    for row in work:
        fields = {"authority", "register", "action"}
        require(row["action"] in ACTIONS)
        if "version" in row:
            require(row["action"] in PAIR_ACTIONS | {"watch_selected", "review_population_scope"})
            require(set(row["originals"]) == {"listed", "applicant"})
            require(type(row["verified"]) is bool and row["register"] is not None)
            require(row["version"] == editions.edition_key(row["authority"], row["register"], row["originals"]))
            fields |= {"originals", "verified", "version"}
            if row["action"] != "watch_selected":
                fields |= {"acquired_pair_at", "waiting_hours"}
            if row["version"] in known:
                fields |= {"trial", "products"}
                doc = known[row["version"]]
                products = {p: ("live" if "live_job" in doc["products"].get(p, {}) else
                                "approved" if doc["products"].get(p) else "validated") for p in PRODUCTS}
                require(row["verified"] and row["trial"] == doc["trial"] and row["products"] == products)
                require(row["action"] == ("watch_selected" if products["register"] == "live"
                                           else "resume_product_review"))
            else:
                require(row["action"] not in {"watch_selected", "resume_product_review"})
                if row["action"] == "resume_tracked_review":
                    fields.add("trial")
                    check_tracked_review(row, Path("."))
        else:
            require(row["action"] not in PAIR_ACTIONS)
        require(set(row) == fields)
    # Rebuild both clocks from the same robot snapshot. Always keep an unknown
    # acquisition clock unknown, and retain exits in the comparison.
    replay = deepcopy(work)
    # The operational job orders the queue before follow_measurement assigns
    # a more specific action to physical reviews. Reconstruct that stage only
    # for the sort, preserving both the recorded order and final labels.
    follow = {}
    for item in replay:
        if item["action"] in FOLLOW_UP:
            follow[item["version"]] = item["action"]
            item["action"] = "review_physical_profile"
    wait = editions.prioritise_waiting(replay, robots, now)
    for item in replay:
        if item.get("version") in follow:
            item["action"] = follow[item["version"]]
    identical(work, replay)
    reference = json.loads(Path("docs/operations/edition-queue-reference.json").read_bytes())
    comparison = operations.compare_waiting(work, wait, reference, cohorts)
    identical(packet["comparison"], comparison)
    conversion = editions.progress(work + cohorts, docs)
    summary = dict(acquisition_wait=wait, actions=dict(Counter(r["action"] for r in work)),
                   authorities=len(robots), selected_registers=len(groups), missing=len(missing),
                   cohort="documented_replacement_pairs_and_tracked_progress",
                   conversion=conversion, cohort_versions=len({c["version"] for c in cohorts}))
    # JSON transports can serialise 1.0 as 1. Accept this equivalence only
    # for ratios. Keep counts, booleans and all remaining fields exact.
    claimed = deepcopy(packet["summary"])
    for product in PRODUCTS:
        for stage in ("validation", "publication"):
            cell = claimed["conversion"][product][stage]
            if type(cell["ratio"]) is int:
                require(cell["ratio"] in (0, 1))
                cell["ratio"] = float(cell["ratio"])
    identical(claimed, summary)
    return wait, conversion, comparison


def attach(metrics, owners, robots, packet, robot_ref):
    """Only allowlisted actions and reverified counters are projected to the dashboard."""
    wait, conversion, comparison = _verified_work(packet, metrics, robots, robot_ref)
    require(len(owners) == len(robots) and {a["id"] for a in owners} == robots.keys())
    labels = defaultdict(list)
    rows = []
    for item in packet["work"]:
        key, action = item["authority"], item["action"]
        label = ACTIONS[action]
        labels[key].append(label)
        rows.append(dict(id=key, registro=item["register"], azione=action, verifica=label,
                         versione=item.get("version"), acquisita_utc=item.get("acquired_pair_at"),
                         ore_dalla_scoperta=item.get("waiting_hours"), ricevuta_verificata=item.get("verified"),
                         **{"esito_" + name: item.get("products", {}).get(p) for p, name in PRODUCTS.items()}))
    info = packet["meta"]
    n = wait["pending_pairs"]
    def metric(name, value, total):
        return dict(definizione=name, numeratore=value if total else None, denominatore=total or None)
    facts = {
        "azioni": metric("Autorità con azione assegnata a tutti gli ambiti della coda", len(labels), len(robots)),
        "eta_nota": metric("Coppie con prima acquisizione determinabile", n - wait["age_unknown"], n),
        "eta_48h": metric("Coppie in attesa da almeno 48 ore dalla scoperta completa",
                          wait["at_least_48h_from_discovery"], n),
        "approvate_in_attesa": metric("Coppie con almeno un prodotto approvato in attesa", wait["approved_pending"], n),
    }
    for key, name in PRODUCTS.items():
        cell = conversion[key]
        facts["edizioni_" + name] = metric("Edizioni verificate online per prodotto · " + name,
                                            cell["live"], cell["validated"])
    require(not facts.keys() & metrics["indicatori"].keys() and "operativita" not in metrics)
    require(all("azioni_coda" not in x for x in owners))
    for owner in owners:
        owner["azioni_coda"] = " · ".join(sorted(labels[owner["id"]]))
    metrics["indicatori"].update(facts)
    metrics["operativita"] = dict(ambiti=rows, confronto=comparison, attesa=wait,
                                   job=info["job"], run=info["run"], tentativo=info["attempt"],
                                   revisione=info["code"], stato_robot=info["robot"],
                                   preparazione=info["source"], tentativo_preparazione=info["source_attempt"],
                                   prodotti=conversion)
    metrics["limiti"].append(
        "Gli ambiti della coda comprendono registri e autorità esterne al catalogo pilota. "
        "Le ore dalla scoperta della coppia non misurano il tempo dalla validabilità. "
        "L’azione è quella registrata dal job. Un controllo incompleto non vale come pubblicazione.")
