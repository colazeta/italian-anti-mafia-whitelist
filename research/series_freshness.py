"""Offline dates for a verified national readback. Never export events or individual rows."""
from collections import Counter, defaultdict
from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path
import re

import edition_pipeline as editions
import national_quality as quality
from white_list_archive.acquisition import archive_selection, capture_bindings, prefecture_robots, rotating_coverage
from white_list_archive.publishing import presences, public_history, public_snapshot, structural_rows


ROOT = Path(__file__).resolve().parents[1]
TRIAL = "Build reviewed national candidate from verified private manifest"
LIVE = "Confirm documentary comparison and public privacy note independently"
# Only these exact assertions qualify an attachment, its label, or a page.
# Unrecognised wording, filenames and generic reference dates remain separate.
BASIS = {
    "documento": {
        "Explicit date in the margin of the reviewed attachment.",
        "Both exact original PDF headings state 28 October 2026; official landing-page labels and timestamp "
        "independently identify the same date. October source profile reviewed against complete originals.",
        "edition date printed on every current official PDF page and stated by the official landing-page "
        "attachment labels; independently verified 18 September 2026; used only as a source-edition/reference boundary",
        "Dated footer on every page of the linked PDF.",
        "Date printed with the role title on every PDF page. No event date inferred.",
        "explicit Aggiornato al 11/08/2026 marker in the current official comprehensive PDF",
        "explicit Aggiornato al 11/08/2026 marker in the current official applicant PDF",
        "official page 'Ultimo aggiornamento' and repeated in-document marker Agg. al 07/09/2026",
        "document heading and current official landing-page attachment",
        "dated official attachment label, document heading and official page update",
        "date printed in the official PDF footer on every page; used as the document reference boundary and not as an inferred legal publication timestamp for the webpage",
        "explicit embedded document date; two independent cache-bypassed captures reverified byte-identical on 19 September 2026",
    },
    "etichetta": {
        "Explicit date on the reviewed official attachment label.",
        "Explicit date on the attachment link and the matching role notice.",
        "explicit current official attachment label",
        "dated official attachment label and resource filename",
        "explicit current-edition attachment labels and page update timestamp on the official Prefecture page",
    },
    "solo_nome_file": {
        "date embedded in the current official workbook filename; used only as the source-edition boundary "
        "and not as an inferred company decision, registration, application or legal-effect date",
        "date embedded in the two current official resource filenames; used only as the source-edition "
        "boundary and not as an inferred company decision, registration or legal-effect date",
        "date explicitly carried in the official attachment filenames; used as the source edition/reference "
        "boundary only and not promoted to a company decision or legal-effect date",
    },
    "pagina": {
        "official page 'Ultimo aggiornamento'",
        "Explicit official page update verified in the exact archived HTML; not an administrative event.",
        "Explicit official page update verified against the archived HTML, independent of administrative events.",
        "Explicit official page update checked in the exact archived HTML. Not an administrative event.",
    },
}
# Separate page and PDF dates, or an exact notice superseding a draft
# description in the pilot. The linked source reviews bind only these bytes.
DATE_REVIEWS = {
    ("messina-listed", "2026-09-11", "cf1219ccdfb4f6abafd1bb23edf325fdb8dc16d5611a7498378aeed51754644e"):
        ("etichetta", "2026-09-10", "2026-09-11"),
    ("catanzaro-listed", "2026-09-10", "8578a1b2d3ef0e2d71f1133381082d63d131182fd1b74c456cffe708ed94df7f"):
        ("documento", "2026-09-10", "2026-09-11"),
    ("catanzaro-applicants", "2026-09-10", "8c5b0ea684b20f0893016e4a528bac57fb2b05c40aa9669340bdf7bd7dab115c"):
        ("etichetta", None, "2026-09-11"),
    ("catania-listed", "2026-11-06", "ccd1a9abbf8144ae4edb43c7df07c1648c0273196a7aff278c03c62b39b733ff"):
        ("avviso", None, None),
    ("catania-applicants", "2026-11-06", "adb590642773f68047e207beeb6aace3555ece674b6b64872c1347c0c7d4ffbb"):
        ("avviso", None, None),
}
OBSERVED = {
    editions.OBSERVATION_BASIS,
    "Observed official mutable-source boundary on 25 December 2026 after matching two independently archived responses. No edition timestamp or legal effect inferred.",
}


def _require(ok):
    if not ok:
        raise ValueError("Inconsistent aggregate timing evidence")


def _stamp(value, now):
    stamp = quality.time_of(value, now)
    _require(stamp is not None)
    return stamp


def _day(value):
    _require(date.fromisoformat(value).isoformat() == value)
    return value


def _basis(cfg):
    evidence = cfg.get("last_source_update_basis")
    if evidence in OBSERVED:
        return "osservazione"
    if cfg.get("last_source_update") == cfg["reference_date"]:
        for label, accepted in BASIS.items():
            if evidence in accepted:
                return label
    return "riferimento"


def _local(metrics, rows, root):
    """Match the current selection and exact historical ledger, not the working tree date."""
    folder = root / "data/publication"
    body = presences.exports(folder)["presenze.json"]
    _require(sha256(body).hexdigest() == metrics["files"]["presenze.json"])
    sources = json.loads(body)["series"]
    index = {s["source_key"]: s for s in sources}
    _require(len(index) == len(sources) == len(rows) and {r["serie"] for r in rows} == index.keys())
    for r in rows:
        s = index[r["serie"]]
        _require(all(r[k] == s[v] for k, v in (
            ("id", "authority_key"), ("registro", "register_key"), ("ruolo", "population_scope"),
            ("impronta", "sha256"), ("base_impronta", "digest_basis"), ("fonte", "source_url"),
            ("presenze", "presences"))))
        day = "data_fonte" if s["date_basis"] == "source_reference" else "data_osservazione"
        _require(r[day] == s["reference_date"] and bool(r["data_fonte"]) != bool(r["data_osservazione"]))
    config = json.loads((folder / "multi_prefecture_pilot.json").read_bytes())["sources"]
    selected = {c["source_key"]: c for c in config}
    for stem in (*presences.SELECTION, *presences.PARTIAL):
        trial = json.loads((folder / "archive_trials" / (stem+".json")).read_bytes())
        selected.update({c["source_key"]: c for c in trial["config"]["sources"]})
    # Both receipts were validated by presences.exports. Their clues qualify
    # only these observations and never replace the edition dates.
    spezia = json.loads((folder / "documentary/la-spezia-2026-12-26.json").read_bytes())
    vibo = json.loads((folder / "documentary/vibo-listed-2026-12-28.json").read_bytes())
    basis = {}
    for key, s in index.items():
        label = "osservazione" if s["date_basis"] == "observation" else "riferimento"
        cfg = selected.get(key)
        updated = page = clue = None
        if cfg:
            _require(_scope(cfg) == _scope(s) and cfg["reference_date"] == s["reference_date"]
                     and all(s[k] == v for k, v in presences._provenance(cfg).items()))
            if cfg.get("last_source_update"):
                updated = _day(cfg["last_source_update"])
            if label != "osservazione":
                label = _basis(cfg)
                _require(label != "osservazione")
        elif label == "osservazione" and s["digest_basis"] == "raw":
            for proof in (spezia, vibo):
                detail = proof.get("roles", {}).get(s["population_scope"], proof)
                if (proof["authority"] == s["authority_key"] and proof["observed_on"] == s["reference_date"]
                        and detail.get("source_sha256") == s["sha256"] and detail["observations"] == s["presences"]):
                    if proof is spezia:
                        page = _day(proof["page_update_marker"])
                    elif s["population_scope"] == proof["population_scope"]:
                        clue = _day(proof["document_date_clue"])
        document = s["reference_date"] if label == "documento" else None
        identity = key, s["reference_date"], s["sha256"]
        if label != "osservazione" and s["digest_basis"] == "raw" and identity in DATE_REVIEWS:
            label, document, page = DATE_REVIEWS[identity]
        basis[key] = dict(ciclo_tipo_data=label, ciclo_aggiornamento_catalogo=updated,
                          ciclo_indizio_pagina=page, ciclo_indizio_documento=clue,
                          ciclo_data_documento=document)
    body = (root / "data/history/public_history.json").read_bytes()
    # The on-branch history may have advanced since the selected Pages release.
    history = json.loads(body) if sha256(body).hexdigest() == metrics["files"]["history.json"] else None
    if history is not None:
        public_history.validate_history(history)
    return index, basis, history


def _scope(s):
    return tuple(s[k] for k in ("authority_key", "register_key", "population_scope", "source_key"))


def _document_checks(index, history, now):
    """Document verification may use a restored capture clock, even after a later replay."""
    candidates, checks = defaultdict(list), defaultdict(list)
    if history is not None:
        for record in history["editions"]:
            s = index.get(record["source_key"])
            if (s and s["digest_basis"] in {"raw", "bundle"} and _scope(record) == _scope(s)
                    and record["source_page_url"] == s["source_url"]
                    and record["reference_date"] == s["reference_date"]
                    and record["document_sha256"] == s["sha256"]
                    and record["total"] == s["presences"] + structural_rows.correction(s)
                    and "approved-public-registry" in record["evidence"] and record["data_fingerprint"]):
                candidates[s["source_key"]].append(record["id"])
        for event in history["checks"]:
            if event["kind"] == "approved_document_verification":
                checks[event["edition_id"]].append(_stamp(event["checked_at"], now))
    result = {}
    for key in index:
        ids = candidates[key]
        dates = checks[ids[0]] if len(ids) == 1 else []
        result[key] = dict(ciclo_verifiche_documento=len(dates) if dates else None,
                           ciclo_prima_verifica_documento=quality.iso(min(dates, default=None)),
                           ciclo_ultima_verifica_documento=quality.iso(max(dates, default=None)))
    return result


def _captures(robot, now):
    """Retain events in memory. A successful poll need not download a new body."""
    resources = defaultdict(list)
    documents, pages = [], []
    for url, resource in robot.get("resources", {}).items():
        local = defaultdict(list)
        for event in resource.get("capture_history", ()):
            when = quality.time_of(event.get("captured_at"), now)
            if (when and event.get("capture_id") and event.get("http_status") == 200
                    and type(event.get("byte_size")) is int and event["byte_size"] > 0
                    and quality.HASH.fullmatch(event.get("sha256") or "")):
                local[event["sha256"]].append((when, event))
                if resource.get("role") in {"source", "candidate"}:
                    documents.append(when)
                elif resource.get("role") == "landing":
                    pages.append(when)
        for digest in local:
            resources[digest].append((url, resource, local))
    return max(documents, default=None), max(pages, default=None), resources


def _route(robot, resources, digest, now, *, discovery=False):
    """Separate the last archived body at the address from the selected version."""
    if not digest:
        return None, None, False
    matches = resources.get(digest, ())
    if len(matches) != 1:
        return None, None, False
    url, doc, events = matches[0]
    checked = quality.time_of(doc.get("last_checked_at"), now)
    body = doc.get("sha256")
    if (not checked or doc.get("resolved_url") != url or body != doc.get("archived_sha256")
            or type(doc.get("byte_size")) is not int or doc["byte_size"] <= 0):
        return None, None, False
    hits = [when for when, e in events.get(body, ())
            if e["byte_size"] == doc["byte_size"] and e["capture_id"] in doc.get("capture_ids", ())
            and (not discovery or e.get("source_key") == robot["authority_key"] + "-robot-discovery")]
    current = (bool(hits) and (now-checked).total_seconds() <= 86400
               and checked == quality.time_of(robot.get("checked_at"), now)
               and url in robot.get("captured_urls", ()))
    if discovery:
        current = current and digest == body and url in robot.get("discovered_documents", ())
    return checked, max(hits, default=None), current


def _bound_event(robot, pin, now):
    """A second, role-specific receipt is distinct from the original discovery."""
    url = pin["url"]
    resource = robot.get("resources", {}).get(url, {})
    role = resource.get("role")
    start = quality.time_of(robot.get("checked_at"), now)
    if (not start or robot.get("mode") != "capture" or robot.get("population_mapping_reviewed") is not True
            or robot.get("authority_key") != pin["authority_key"]
            or "controllo" in quality.assessment([], [], robot, now)["issues"] or robot.get("pending_queue")
            or role not in {"candidate", "landing"} or url not in robot.get("captured_urls", ())
            or (role == "candidate" and url not in robot.get("discovered_documents", ()))):
        return None
    try:
        discovery = rotating_coverage._entry(robot, url, role, start)
        # The lower bound is the start of this check, never an edition date.
        event = archive_selection._indexed_capture(robot, pin["source_key"], dict(pin, resource_url=url),
                                                  start.date().isoformat())
        when = _stamp(event["captured_at"], now)
        if (discovery and discovery["state"]["content_type"] == event["content_type"]
                and _stamp(discovery["state"]["captured_at"], now) <= when):
            return discovery["state"]["capture_id"], event["capture_id"], when
    except (ValueError, KeyError, TypeError, AttributeError):
        pass  # An incomplete check cannot supply the second clock.
    return None


def _bindings(index, catalog, robots, now):
    """Count all enrolled roles. Attach dates only to exact pairs in the same scope."""
    pins = {item["authority_key"]: item["capture_bindings"] for item in catalog["robots"]
            if item.get("capture_bindings")}
    events = {p["source_key"]: _bound_event(robots.get(area, {}), p, now)
              for area, pair in pins.items() for p in pair}
    ids = Counter(uid for hit in events.values() if hit for uid in hit[:2])
    linked, totals = {}, {}
    for area, pair in pins.items():
        times, labels = {}, {}
        for pin in pair:
            key = pin["source_key"]
            hit = events[key]
            if hit and ids[hit[0]] == ids[hit[1]] == 1:
                times[key] = hit[2]
            s = index.get(key)
            if (not s or s["digest_basis"] != "raw" or s["source_url"] != pin["landing_url"]
                    or _scope(s) != (area, area+"-ordinary", pin["population_scope"], key)):
                continue
            if s["sha256"] == pin["sha256"]:
                labels[key] = "selezione"
            elif s["sha256"] == pin.get("replaces_sha256"):
                labels[key] = "candidata"
        totals[area] = dict(ciclo_ruoli_configurati=len(pair), ciclo_ruoli_riscontrati=len(times),
                           ciclo_ultima_acquisizione_vincolata=quality.iso(max(times.values(), default=None)))
        if len(labels) == len(pair) and len(set(labels.values())) == 1:
            for key, label in labels.items():
                linked[key] = dict(ciclo_vincolo_ruolo=label, ciclo_acquisizione_vincolata=quality.iso(times.get(key)))
    return linked, totals


def _reference(index, root, metrics, now, robots, resources, cohorts):
    """Recheck the frozen queue's inputs. Do not copy its membership into today's backlog."""
    reference = json.loads((root / "docs/operations/edition-queue-reference.json").read_bytes())
    at = quality.time_of(reference["as_of"], now)
    if not at or reference["release_tag"] != metrics["selector"]:
        return {}, None
    _require(re.fullmatch(r"[a-f0-9]{40}", reference["revision"]) and
             re.fullmatch(re.escape(quality.REPO)+r"/actions/runs/[1-9][0-9]*/job/[1-9][0-9]*", reference["review_url"]))
    versions = {s["version"]: s for s in cohorts}
    scopes = defaultdict(list)
    for s in index.values():
        scopes[_scope(s)[:3]].append(s)
    result, seen = {}, set()
    for pair in reference["pairs"]:
        authority, register = pair["authority"], pair["register"]
        scope = authority, register
        item = versions[pair["version"]]
        _require(scope not in seen and scope == (item["authority"], item["register"])
                 and set(item["originals"]) == {"applicant", "listed"})
        seen.add(scope)
        robot = robots.get(authority)
        acquired = _stamp(pair["acquired_pair_at"], at)
        if not robot or editions.acquisition_time(robot, item["originals"], at) != acquired:
            continue
        complete = "controllo" not in quality.assessment([], [], robot, now)["issues"]
        for role, digest in item["originals"].items():
            matches = scopes[authority, register, role]
            if len(matches) != 1:
                continue
            s, = matches
            _, captured, active = _route(robot, resources[authority], digest, now, discovery=True)
            status = ("controllo_incompleto" if not complete else "riscontro_sospeso" if not active else
                      "non_confrontabile" if s["digest_basis"] != "raw" else
                      "stessi_byte" if digest == s["sha256"] else "byte_diversi")
            result[s["source_key"]] = dict(ciclo_confronto_coppia=status,
                ciclo_acquisizione_candidata=quality.iso(captured) if active and complete else None)
    return result, dict(verifica=reference["review_url"], revisione=reference["revision"],
                        al=reference["as_of"], coppie=len(seen))


def _job_clock(jobs, url, step, now):
    """The completion of a reviewed step is never a processing or publication timestamp."""
    if url not in jobs:
        return None
    job = jobs[url]
    _require(job["conclusion"] == "success"
             and all(type(job[k]) is int and job[k] > 0 for k in ("id", "run_id", "run_attempt"))
             and re.fullmatch("[a-f0-9]{40}", job["head_sha"]))
    event, = [s for s in job["steps"] if s["name"] == step]
    done = _stamp(event["completed_at"], now)
    _require(event["conclusion"] == "success"
             and _stamp(job["started_at"], now) <= _stamp(event["started_at"], now)
             <= done <= _stamp(job["completed_at"], now))
    return quality.iso(done)


def _trials(index, root, docs, jobs, now):
    """Associate all roles at once. A newer aggregate alone cannot update a series."""
    clocks = {}
    wanted = {d["trial_job"] for d in docs}
    wanted.update(d["products"].get("aggregates", {}).get("live_job") for d in docs)
    for job in jobs:
        url = f'{quality.REPO}/actions/runs/{job["run_id"]}/job/{job["id"]}'
        if url in wanted:
            _require(url not in clocks)
            clocks[url] = job
    selected, alternatives = {}, defaultdict(list)
    for doc in docs:
        trial = json.loads((root / "data/publication/archive_trials" / (doc["trial"]+".json")).read_bytes())
        sources = trial["config"]["sources"]
        if not all(c["source_key"] in index and _scope(index[c["source_key"]]) == _scope(c)
                   and c["source_page_url"] == index[c["source_key"]]["source_url"] for c in sources):
            continue
        link = doc["products"].get("aggregates", {}).get("live_job")
        trial_at = _job_clock(clocks, doc["trial_job"], TRIAL, now)
        live_at = _job_clock(clocks, link, LIVE, now)
        _require(not (trial_at and live_at) or trial_at <= live_at)
        states = []
        for c in sources:
            key = c["source_key"]
            s = index[key]
            change = trial["changes"][key]
            _require(change["count"] == c["expected_source_rows"] and change["sha256"] == c["sha256"]
                     and change["reference_date"] == c["reference_date"] and change["parser"] == c["parser"])
            pin = presences._provenance(c)
            same = (s["digest_basis"] == pin["digest_basis"] and s["sha256"] == pin["sha256"]
                    and c["reference_date"] == s["reference_date"]
                    and change["count"] == s["presences"] + structural_rows.correction(s))
            label = _basis(c)
            later = (label in {"documento", "etichetta", "pagina"} and s["date_basis"] == "source_reference"
                     or label == "osservazione" and s["date_basis"] == "observation")
            later = (later and s["digest_basis"] == pin["digest_basis"] and s["sha256"] != pin["sha256"]
                     and s["reference_date"] < c["reference_date"] <= now.date().isoformat())
            states.append((key, same, later, label, _day(c["reference_date"])))
        if all(r[1] for r in states) and presences.SELECTION.get(doc["trial"]) == doc["trial_sha256"]:
            for key, *_ in states:
                _require(key not in selected)
                selected[key] = dict(ciclo_prova_selezione=doc["trial_job"], ciclo_fine_prova=trial_at,
                                     ciclo_riscontro_aggregati=link, ciclo_fine_riscontro_aggregati=live_at)
        elif all(r[2] for r in states):
            for key, _, _, label, day in states:
                alternatives[key].append(dict(ciclo_tipo_alternativa=label, ciclo_prova_alternativa=doc["trial_job"],
                    ciclo_fine_prova_alternativa=trial_at, ciclo_riscontro_aggregati_alternativi=link,
                    ciclo_fine_riscontro_aggregati_alternativi=live_at,
                    ciclo_riferimento_alternativo=day if label != "osservazione" else None,
                    ciclo_osservazione_alternativa=day if label == "osservazione" else None))
    return selected, {k: v[0] for k, v in alternatives.items() if len(v) == 1}


def _deploy(metrics, receipt, now):
    if receipt is None:
        return None
    # A cycle readback can attest bytes without identifying the deployment.
    _require(metrics["origine"] == "riscontro Pages" and receipt["name"] == "deploy"
             and receipt["repository"] == "colazeta/italian-anti-mafia-whitelist"
             and receipt["workflow_path"] == ".github/workflows/public-pages.yml"
             and receipt["head_branch"] == "main" and receipt["conclusion"] == "success"
             and receipt["head_sha"] == metrics["revision"]
             and f'{receipt["run_id"]}-{receipt["run_attempt"]}' == metrics["run"]
             and all(type(receipt[k]) is int and receipt[k] > 0 for k in ("id", "run_id", "run_attempt"))
             and receipt["files"] == metrics["files"]
             and set(receipt["files"]) == public_snapshot.FILES | set(presences.FILES) | {"companies.json", "minime.json"}
             and all(quality.HASH.fullmatch(pin) for pin in receipt["files"].values())
             and receipt["site"].rstrip("/") + "/" == public_snapshot.PAGES_URL)
    return quality.iso(_stamp(receipt["completed_at"], now))


def _intervals(selected, alternatives):
    from national_readback import describe
    result = {}
    for key, group, start, end in (
            ("selezionate", selected, "ciclo_fine_prova", "ciclo_fine_riscontro_aggregati"),
            ("alternative", alternatives, "ciclo_fine_prova_alternativa", "ciclo_fine_riscontro_aggregati_alternativi")):
        hours = [(datetime.fromisoformat(r[end]) - datetime.fromisoformat(r[start])).total_seconds()/3600
                 for r in group.values() if r[start] and r[end]]
        result[key] = describe(hours, len(group))
    return result


def attach(metrics, owners, series, robots, *, root=ROOT, jobs=(), deployment=None):
    """Enrich an in-memory national_readback result only after all evidence has balanced."""
    root = Path(root)
    now = datetime.fromisoformat(metrics["checked_at"])
    _require(now.utcoffset() is not None)
    cycle = _stamp(metrics["ciclo_robot"]["checked_at"], now)
    areas = {r["id"] for r in owners}
    _require(len(areas) == len(owners) == metrics["totals"]["authorities"]
             and len(series) == metrics["totals"]["series"] and robots.keys() <= areas
             and all(r["id"] in areas for r in series)
             and not any(k.startswith("ciclo_") for r in [*owners, *series, metrics["indicatori"]] for k in r))
    index, basis, history = _local(metrics, series, root)
    documents = _document_checks(index, history, now)
    deployed = _deploy(metrics, deployment, now)
    latest, pages, resources = {}, {}, {}
    for area in areas:
        robot = robots.get(area, {})
        _require(area not in robots or robot["authority_key"] == area)
        latest[area], pages[area], resources[area] = _captures(robot, cycle)

    cohorts, docs = editions.load_cohorts(root), editions.load_progress(root)
    editions.progress(cohorts, docs, root)
    catalog = json.loads((root / prefecture_robots.CATALOG).read_bytes())
    prefecture_robots.validate_catalog(catalog, areas)
    bound, enrolled = _bindings(index, capture_bindings.enrol(catalog, root), robots, cycle)
    reference, receipt = _reference(index, root, metrics, cycle, robots, resources, cohorts)
    selected, alternatives = _trials(index, root, docs, jobs, now)
    intervals = _intervals(selected, alternatives)
    groups = defaultdict(list)
    details = []
    for r in series:
        area, key = r["id"], r["serie"]
        digest = r["impronta"] if r["base_impronta"] == "raw" and r["percorso"] != "multiple_routes" else None
        check, captured, active = _route(robots.get(area, {}), resources[area], digest, cycle)
        values = dict(**basis[key], ciclo_controllo_indirizzo=quality.iso(check), ciclo_acquisizione_indirizzo=quality.iso(captured),
                      ciclo_riscontro_indirizzo=active, ciclo_confronto_coppia=None, ciclo_acquisizione_candidata=None,
                      ciclo_vincolo_ruolo=None, ciclo_acquisizione_vincolata=None,
                      ciclo_prova_selezione=None, ciclo_fine_prova=None, ciclo_riscontro_aggregati=None,
                      ciclo_fine_riscontro_aggregati=None, ciclo_tipo_alternativa=None, ciclo_prova_alternativa=None,
                      ciclo_fine_prova_alternativa=None, ciclo_riscontro_aggregati_alternativi=None,
                      ciclo_fine_riscontro_aggregati_alternativi=None, ciclo_riferimento_alternativo=None,
                      ciclo_osservazione_alternativa=None, ciclo_fine_deploy=deployed, ciclo_ultima_estrazione=None,
                      ciclo_ultima_validazione=None, ciclo_validabile_dal=None, ciclo_prima_pubblicazione=None)
        values.update(documents[key])
        values.update(bound.get(key, {}))
        values.update(reference.get(key, {}))
        values.update(selected.get(key, {}))
        values.update(alternatives.get(key, {}))
        groups[area].append(values)
        details.append(values)
    summaries = []
    for owner in owners:
        area = owner["id"]
        batch = groups[area]
        _require(len(batch) == owner["serie"])
        dates = [r["ciclo_ultima_verifica_documento"] for r in batch if r["ciclo_ultima_verifica_documento"]]
        last = max((t for t in (latest[area], pages[area]) if t), default=None)
        summaries.append(dict(ciclo_ultima_acquisizione_robot=quality.iso(last),
            **enrolled.get(area, dict(ciclo_ruoli_configurati=0, ciclo_ruoli_riscontrati=0,
                                     ciclo_ultima_acquisizione_vincolata=None)),
            ciclo_ultimo_allegato_archiviato=quality.iso(latest[area]),
            ciclo_ultima_pagina_archiviata=quality.iso(pages[area]),
            ciclo_serie_con_verifica_documentale=len(dates) if history is not None else None,
            ciclo_ultima_verifica_documento=max(dates, default=None), ciclo_fine_deploy=deployed,
            ciclo_riferimenti_alternativi=sum(bool(v["ciclo_riferimento_alternativo"]) for v in batch),
            ciclo_osservazioni_alternative=sum(bool(v["ciclo_osservazione_alternativa"]) for v in batch)))

    n = len(series)
    facts = {}
    def add(key, title, count, total=n):
        _require(count is None or 0 <= count <= total)
        facts["ciclo_"+key] = dict(definizione=title, numeratore=count if total else None, denominatore=total or None)

    add("acquisizione_robot", "Autorità con almeno una acquisizione archiviata, incluse pagine di ingresso",
        sum(bool(r["ciclo_ultima_acquisizione_robot"]) for r in summaries), len(owners))
    add("allegati", "Autorità con almeno un allegato acquisito, anche esterno alla selezione",
        sum(bool(t) for t in latest.values()), len(owners))
    add("ruoli", "Ricevute di acquisizione per ruolo nel controllo corrente sui vincoli configurati",
        sum(r["ciclo_ruoli_riscontrati"] for r in summaries), sum(r["ciclo_ruoli_configurati"] for r in summaries))
    add("coppie_vincolate", "Autorità con entrambi i ruoli riscontrati tra quelle con vincoli di acquisizione",
        sum(r["ciclo_ruoli_riscontrati"] == 2 for r in summaries), len(enrolled))
    for kind, title in (("selezione", "sulla stessa versione selezionata"),
                        ("candidata", "sulla versione candidata che sostituisce la selezione")):
        matches = [r for r in bound.values() if r["ciclo_vincolo_ruolo"] == kind]
        add("ruoli_"+kind, "Ricevute correnti per ruolo "+title,
            sum(bool(r["ciclo_acquisizione_vincolata"]) for r in matches), len(matches))
    add("data_documento", "Serie con data esplicita nel documento secondo le prove riconosciute",
        sum(bool(s["ciclo_data_documento"]) for s in basis.values()))
    dated = [k for k in index if basis[k]["ciclo_aggiornamento_catalogo"]]
    add("aggiornamento_distinto", "Serie con aggiornamento di catalogo diverso dalla data di riferimento o osservazione",
        sum(basis[k]["ciclo_aggiornamento_catalogo"] != index[k]["reference_date"] for k in dated), len(dated))
    add("verifica_documento", "Serie con verifica documentale attribuibile nello storico selezionato",
        sum(bool(r["ciclo_verifiche_documento"]) for r in details) if history is not None else None)
    add("indirizzo", "Serie con riscontro del corpo archiviato all’indirizzo controllato nel ciclo",
        sum(r["ciclo_riscontro_indirizzo"] for r in details))
    add("prova", "Serie coincidenti con una prova completa di edizione tracciata", len(selected))
    add("prova_datata", "Serie con orario della prova tracciata sulla selezione",
        sum(bool(r["ciclo_fine_prova"]) for r in selected.values()), len(selected))
    add("altra_data", "Serie con altra versione provata e riferimento di fonte successivo",
        sum(bool(r["ciclo_riferimento_alternativo"]) for r in details))
    add("altra_osservazione", "Serie con altra versione provata e sola osservazione successiva",
        sum(bool(r["ciclo_osservazione_alternativa"]) for r in details))
    if receipt:
        counts = Counter(r["ciclo_confronto_coppia"] for r in reference.values())
        counts["senza_prova"] = (2*receipt["coppie"] - len(reference) + counts["riscontro_sospeso"]
                                  + counts["non_confrontabile"])
        for status, label in (("stessi_byte", "stessi byte"), ("byte_diversi", "byte diversi"),
                              ("controllo_incompleto", "controllo incompleto"), ("senza_prova", "prova insufficiente")):
            add("coppie_"+status, "Ruoli della coda di riferimento con "+label, counts[status], 2*receipt["coppie"])

    for r, additions in zip([*owners, *series], [*summaries, *details], strict=True):
        r.update(additions)
    metrics["indicatori"].update(facts)
    metrics.update(ciclo_coda_riferimento=receipt, ciclo_intervalli_prova_riscontro_aggregati=intervals,
                   ciclo_documenti_storico_verificato=history is not None,
                   ciclo_basi_data=dict(Counter(r["ciclo_tipo_data"] for r in details)),
                   ciclo_job_deploy=deployment["id"] if deployment is not None else None)
    metrics["limiti"].extend([
        "La data esplicita del documento è distinta dall’aggiornamento della pagina, dall’etichetta e dall’osservazione.",
        "I controlli storici possono riportare l’ora di acquisizione. Le prove e i riscontri degli aggregati hanno orari separati.",
        "La coda di riferimento è una rilevazione passata. Byte diversi richiedono un confronto dei contenuti e delle date.",
        "Un altro riferimento o una prova riuscita non stabiliscono la validabilità o il primo rilascio del registro.",
    ])
