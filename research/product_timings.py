"""Offline intervals for complete versions, individual roles and distinct product receipts.

Inputs are reviewed metadata. No document, record, URL or untrusted message is exported.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "research"))

import edition_pipeline as editions
import national_quality as quality
from series_freshness import LIVE, TRIAL
from white_list_archive.acquisition import population_scope

DEPLOY = ("Run actions/deploy-pages@v4", "Run actions/deploy-pages@v5")
CHECK = "Verify all five deployed public files and confirm the selector change"
CORPORATE = "Match live corporate bytes, interface and counts"
PRODUCTS = {"aggregates": LIVE, "companies": CORPORATE, "register": CHECK}
ROLES = ("listed", "applicant", "listed_and_applicant")
TWO_DAYS = 48 * 3600


def _check(ok):
    if not ok:
        raise ValueError("Inconsistent product timing evidence")


def _unique(items):
    result = dict(items)
    _check(len(items) == len(result))
    return result


def _read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=_unique)


def _time(value):
    dt = datetime.fromisoformat(value)
    _check(dt.utcoffset() is not None)
    return dt.astimezone(timezone.utc)


def _elapsed(a, b):
    if a is None or b is None:
        return None
    _check(a <= b)
    return (b - a).total_seconds()


def _stats(values):
    sample = list(values)
    known = sorted(v for v in sample if v is not None)
    n = len(known)
    return dict(n=n, denominator=len(sample), excluded=len(sample)-n,
                median_seconds=round(median(known), 6) if n else None,
                p95_seconds=known[(95*n-1)//100] if n else None)


@dataclass(frozen=True)
class Receipt:
    acquired: datetime | None
    seen: datetime | None
    exclusion: str | None


def _receipt(robot, digest, key, now, address=None, *, ids=None):
    """Match the first timed successful capture. Current capture_ids only cover a later cycle."""
    candidates = []
    sizes = set()
    for url, resource in robot.get("resources", {}).items():
        if address is not None and address != url:
            continue
        for event in resource.get("capture_history", ()):
            if (event.get("sha256") != digest or event.get("source_key") != key
                    or event.get("http_status") != 200 or type(event.get("byte_size")) is not int
                    or event["byte_size"] <= 0 or not isinstance(event.get("capture_id"), str)
                    or not re.fullmatch(r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", event["capture_id"])):
                continue
            captured = quality.time_of(event.get("captured_at"), now)
            if captured is not None:
                if ids is not None:
                    evidence = (robot["authority_key"], key, url, digest, captured, event["byte_size"])
                    _check(ids.setdefault(event["capture_id"], evidence) == evidence)
                sizes.add(event["byte_size"])
                candidates.append((captured, url))
    if not candidates:
        return Receipt(None, None, "no_capture")
    _check(len(sizes) == 1)
    first, url = min(candidates)
    if len({u for _, u in candidates}) != 1:
        return Receipt(first, None, "ambiguous_address")
    resource = robot["resources"][url]
    versions = {e.get("sha256") for e in resource["capture_history"] if e.get("http_status") == 200}
    if (versions != {digest} or resource.get("resolved_url") != url or resource.get("sha256") != digest
            or resource.get("archived_sha256") != digest or resource.get("byte_size") not in sizes):
        return Receipt(first, None, "changed_or_unconfirmed_address")
    seen = quality.time_of(robot.get("document_observations", {}).get(url, {}).get("first_seen_at"), now)
    if seen is None or seen > first:
        return Receipt(first, None, "no_prior_observation")
    return Receipt(first, seen, None)


@dataclass(frozen=True)
class Version:
    scope: tuple[str, str]
    originals: dict[str, str]
    roles: dict[str, Receipt]
    acquired: datetime | None


def _version(robot, register, originals, now, *, configured=False, sources=None, ids=None):
    owner = robot["authority_key"]
    if not configured:
        _check(set(originals) == {"listed", "applicant"} and len(set(originals.values())) == 2)
    if sources:
        _check(len({c["source_key"] for c in sources.values()}) == len(sources))
    roles = {}
    for role, digest in originals.items():
        key = sources[role]["source_key"] if configured else owner + "-robot-discovery"
        address = sources[role]["resource_url"] if sources else None
        roles[role] = _receipt(robot, digest, key, now, address, ids=ids)
    times = [r.acquired for r in roles.values()]
    complete = max(times) if all(times) else None
    if not configured:
        _check(complete == editions.acquisition_time(robot, originals, now))
    return Version((owner, register), originals, roles, complete)


def _capture_summary(versions):
    by_role = {}
    for role in ROLES:
        # A document can recur in two distinct pairs. Count its link only once,
        # but measure its wait for the other role separately in each version.
        unique = {}
        members = [v for v in versions if role in v.roles]
        for v in members:
            identity = (v.scope, v.originals[role])
            _check(unique.setdefault(identity, v.roles[role]) == v.roles[role])
        by_role[role] = dict(
            members=len(members), reused=len(members)-len(unique),
            link_to_capture=_stats(_elapsed(r.seen, r.acquired) for r in unique.values()),
            link_exclusions=dict(Counter(r.exclusion for r in unique.values() if r.exclusion)),
            capture_to_complete=_stats(_elapsed(v.roles[role].acquired, v.acquired) for v in members))
    return dict(versions=len(versions), timed=sum(v.acquired is not None for v in versions),
                distinct_bodies=len({(v.scope[0], h) for v in versions for h in v.originals.values()}),
                population_review=sum(population_scope.needs_review(v.originals) for v in versions),
                role_spread=_stats(_elapsed(min(r.acquired for r in v.roles.values()), v.acquired)
                                   if v.acquired and len(v.roles) == 2 else None for v in versions),
                roles=by_role)


@dataclass(frozen=True)
class Window:
    start: datetime | None = None
    end: datetime | None = None


def _jobs(documents, jobs, now):
    """Match job IDs to tracker links, then validate each supplied step in its own job."""
    trials = {doc["trial_job"] for doc in documents}
    wanted = set(trials)
    wanted.update(item["live_job"] for doc in documents for item in doc["products"].values()
                  if "live_job" in item)
    by_id = {int(link.rsplit("/", 1)[1]): link for link in wanted}
    _check(len(by_id) == len(wanted))
    result = {}
    for job in jobs:
        link = by_id.get(job["id"])
        if not link:
            continue
        _check(link == f'{quality.REPO}/actions/runs/{job["run_id"]}/job/{job["id"]}'
               and link not in result and job["conclusion"] == "success"
               and all(type(job[k]) is int and job[k] > 0 for k in ("id", "run_id", "run_attempt"))
               and re.fullmatch("[0-9a-f]{40}", job["head_sha"]))
        start, end = _time(job["started_at"]), _time(job["completed_at"])
        _check(start <= end <= now)
        steps = {"job": Window(start, end)}
        previous = start
        for name in (TRIAL, "deploy", CHECK, LIVE, CORPORATE):
            names = DEPLOY if name == "deploy" else (name,)
            matches = [step for step in job["steps"] if step["name"] in names]
            if not matches:
                continue
            _check(len(matches) == 1 and matches[0]["conclusion"] == "success")
            begin, done = _time(matches[0]["started_at"]), _time(matches[0]["completed_at"])
            _check(previous <= begin <= done <= end)
            steps[name] = Window(begin, done)
            previous = done
        _check(set(steps) <= {"job", TRIAL} if link in trials else TRIAL not in steps)
        result[link] = steps
    return result


def _trial_summary(docs, versions, jobs):
    trials = {d["trial_job"]: jobs.get(d["trial_job"], {}).get(TRIAL, Window()) for d in docs}
    cases = [(versions[d["version"]], trials[d["trial_job"]]) for d in docs]
    return dict(
        versions=len(docs),
        receipt_to_start=_stats(_elapsed(v.acquired, trial.start) for v, trial in cases),
        receipt_to_end=_stats(_elapsed(v.acquired, trial.end) for v, trial in cases),
        step_per_job=_stats(_elapsed(w.start, w.end) for w in trials.values()),
        role_to_start={role: _stats(_elapsed(v.roles[role].acquired, step.start)
                                   for v, step in cases if role in v.roles) for role in ROLES})


def _product_summary(product, docs, versions, jobs, now):
    samples = []
    distinct, paths = {}, {}
    for doc in docs:
        trial = jobs.get(doc["trial_job"], {}).get(TRIAL, Window())
        live = doc["products"].get(product, {}).get("live_job")
        steps = jobs.get(live, {})
        end = steps.get("job", Window()).end
        verification = steps.get(PRODUCTS[product], Window())
        # A deploy or a neighbouring check cannot substitute for this product's verification.
        deployment = (steps.get("deploy", Window())
                      if CHECK in steps and verification.end else Window())
        if live:
            distinct[live] = (deployment, verification)
            paths[doc["trial_job"], live] = _elapsed(trial.end, verification.end)
        samples.append(dict(
            receipt_to_check=_elapsed(versions[doc["version"]].acquired, verification.end),
            trial_to_deploy=_elapsed(trial.end, deployment.start),
            deploy_to_check=_elapsed(deployment.end, verification.end),
            trial_to_check=_elapsed(trial.end, verification.end),
            trial_to_job_end_upper_bound=_elapsed(trial.end, end),
            without_tracked_check=_elapsed(trial.end, now) if not live else None,
            eligibility_to_first_delivery=None))
    fields = ("receipt_to_check", "trial_to_deploy", "deploy_to_check", "trial_to_check", "trial_to_job_end_upper_bound",
              "without_tracked_check", "eligibility_to_first_delivery")
    return dict(versions=len(docs), credited=sum("live_job" in d["products"].get(product, {}) for d in docs),
                distinct_jobs=len(distinct),
                trial_to_check_per_job_pair=_stats(paths.values()),
                deploy_step_per_job=_stats(_elapsed(w.start, w.end) for w, _ in distinct.values()),
                verification_step_per_job=_stats(_elapsed(w.start, w.end) for _, w in distinct.values()),
                **{name: _stats(s[name] for s in samples) for name in fields})


def _waiting(group, docs, now):
    ages = {version: _elapsed(v.acquired, now) for version, v in group.items()}
    active = {v: duration for v, duration in ages.items() if duration is not None and duration >= TWO_DAYS}
    _check(all(len(v.roles) == 2 for v in group.values()))
    return dict(
        age=_stats(ages.values()), at_least_48h=len(active),
        validated_in_queue=len(group.keys() & docs.keys()),
        validated_at_least_48h=len(active.keys() & docs.keys()),
        age_without_tracked_trial=_stats(seconds for v, seconds in ages.items() if v not in docs),
        by_role={role: _stats(_elapsed(v.roles[role].acquired, now) for v in group.values())
                 for role in ("listed", "applicant")},
        age_at_least_48h=_stats(active.values()),
        receipt_at_least_48h=_capture_summary([group[v] for v in active]))


def check_tracked_review(row, root):
    """A named pair may resume review without an edition-progress receipt."""
    stem = row.get("trial")
    _check(isinstance(stem, str) and re.fullmatch("[a-z0-9][a-z0-9_-]{0,100}", stem)
           and "products" not in row)
    path = root/"data/publication/archive_trials"/(stem+".json")
    _check(not path.is_symlink() and path.is_file())
    sources = _read(path)["config"]["sources"]
    _check(all(not s["parser"].startswith("selective_") and not s.get("resources") for s in sources))
    pair = [s for s in sources
            if (s["authority_key"], s["register_key"]) == (row["authority"], row["register"])]
    _check(len(pair) == 2 and len({s["source_key"] for s in pair}) == 2
           and {s["population_scope"]: s["sha256"] for s in pair} == row["originals"])
    population_scope.require_compatible(pair)


def _reconcile(queue, robots, root):
    meta, work, summary = queue["meta"], queue["work"], queue["summary"]
    now = _time(summary["acquisition_wait"]["as_of"])
    _check(meta["branch"] == "main" and meta["flow"] == "White List operational queues"
           and meta["step"] == "Reconcile selected data and prepare private reviews"
           and meta["conclusion"] == "success" and meta["mode"] == "review_only" and meta["distribution"] is False
           and all(type(meta[k]) is int and meta[k] > 0 for k in ("run", "job", "attempt", "source", "source_attempt"))
           and _time(meta["started"]) <= now <= _time(meta["finished"])
           and all(re.fullmatch("[a-f0-9]{40}", meta[k]) for k in ("robot", "code"))
           and re.fullmatch("public-data-[0-9]+-[0-9]+", meta["selector"])
           and meta["selector"] == _read(root/"data/publication/public_snapshot.json")["release_tag"])
    # The writer emits UTF-8 schema 1 with a trailing line break. Preserve object order.
    state = json.dumps(dict(schema_version=1, robots=robots), indent=2, ensure_ascii=False) + "\n"
    _check(sha256(state.encode()).hexdigest() == meta["state"]
           and len(robots) == summary["authorities"] and robots.keys() == {r["authority"] for r in work}
           and all(k == r.get("authority_key") for k, r in robots.items())
           and summary["actions"] == dict(Counter(r["action"] for r in work)))
    current, waiting = {}, {}
    for row in work:
        if "version" not in row:
            _check(row["action"] not in {"resume_tracked_review", "resume_product_review"})
            continue
        version = editions.edition_key(row["authority"], row["register"], row["originals"])
        _check(version == row["version"] and version not in current and type(row["verified"]) is bool)
        current[version] = row
        if row["action"] != "watch_selected":
            waiting[version] = row
    copy = [dict(r) for r in work]
    # The report can be grouped by action. Compare the recomputed clocks by full version.
    _check(editions.prioritise_waiting(copy, robots, now) == summary["acquisition_wait"]
           and current == {r["version"]: r for r in copy if "version" in r}
           and len(waiting) == summary["acquisition_wait"]["pending_pairs"])
    cohorts = editions.load_cohorts(root)
    documents = editions.load_progress(root)
    # Keep every attestation for the union of stages, but count versions once.
    _check(len({r["version"] for r in cohorts}) == summary["cohort_versions"]
           and editions.progress(cohorts + work, documents, root) == summary["conversion"])
    docs = {d["version"]: d for d in documents}
    _check(len(docs) == len(documents))
    for version, row in current.items():
        doc = docs.get(version)
        if doc is None:
            if row["action"] == "resume_tracked_review":
                check_tracked_review(row, root)
            else:
                _check(row["action"] != "resume_product_review" and "trial" not in row and "products" not in row)
            continue
        products = {p: "live" if "live_job" in doc["products"].get(p, {}) else
                    "approved" if doc["products"].get(p) else "validated" for p in PRODUCTS}
        action = "watch_selected" if products["register"] == "live" else "resume_product_review"
        _check(row["verified"] and row.get("trial") == doc["trial"]
               and row.get("products") == products and row["action"] == action)
    return now, waiting, docs, {r["version"]: r for r in cohorts+work if "version" in r}


def build(queue, robots, jobs=(), *, root=ROOT):
    """Consume the verified queue and unmodified robot map. Return only aggregated clocks."""
    root = Path(root)
    now, waiting, docs, replacements = _reconcile(queue, robots, root)
    clocks = _jobs(docs.values(), jobs, now)
    versions, receipt_ids = {}, {}
    for version in replacements.keys() | docs.keys():
        sources = None
        if version in docs:
            trial = _read(root/"data/publication/archive_trials"/(docs[version]["trial"]+".json"))
            sources = {c["population_scope"]: c for c in trial["config"]["sources"]}
            first = next(iter(sources.values()))
            owner, register = first["authority_key"], first["register_key"]
            originals = {k: c["sha256"] for k, c in sources.items()}
        else:
            owner = replacements[version]["authority"]
            register = replacements[version]["register"]
            originals = replacements[version]["originals"]
        versions[version] = _version(robots[owner], register, originals, now, sources=sources, ids=receipt_ids,
                                     configured=version not in replacements)
    groups = {"replacement": replacements.keys(), "configured_trial": docs.keys()-replacements.keys(),
              "validated": docs.keys(), "waiting": waiting.keys()}
    pending = _waiting({k: versions[k] for k in waiting}, docs, now)
    _check(pending["at_least_48h"] == queue["summary"]["acquisition_wait"]["at_least_48h_from_discovery"])
    meta = queue["meta"]
    report = dict(schema_version=1, unit="seconds", as_of=now.isoformat(),
                  evidence={k: meta[k] for k in ("run", "attempt", "job", "code", "robot", "state", "selector")},
                  capture={k: _capture_summary([versions[v] for v in ids]) for k, ids in groups.items()},
                  waiting=pending, jobs=len(clocks),
                  unknown={name: _stats([None]*len(versions)) for name in
                           ("official_to_capture", "extraction", "validation", "decision", "first_delivery")},
                  trials={k: _trial_summary([docs[v] for v in ids if v in docs], versions, clocks)
                          for k, ids in groups.items()},
                  products={p: _product_summary(p, docs.values(), versions, clocks, now) for p in PRODUCTS})
    return report


def markdown(report):
    """Render fixed labels and aggregate measurements for the national readback."""
    pending = report["waiting"]
    aged, active = pending["at_least_48h"], pending["age"]["denominator"]
    trials = report["trials"]["validated"]
    lines = [
        "## Tempi per versione e prodotto",
        "",
        f"Al {_time(report['as_of']):%d/%m/%Y alle %H:%M:%S} UTC ci sono {active} coppie in attesa. "
        f"Per {aged} sono trascorse almeno 48 ore dalla prima acquisizione completa documentata. "
        f"Le prove di versione convalidate riguardano {pending['validated_at_least_48h']} su {aged} "
        f"in questo gruppo e {pending['validated_in_queue']} su {active} nell’intera coda.",
        "",
        "Il termine ordinario decorre dalla validabilità, che resta senza orario. "
        "Le misure sui passaggi tecnici non datano l’estrazione, la validazione, la decisione o la prima "
        "pubblicazione. I ruoli indicano le etichette dei file in coda, anche nei casi in riesame.",
        "",
        "| Intervallo | n / totale | Esclusi | Mediana | p95 |",
        "|---|---:|---:|---:|---:|",
    ]

    def line(label, measurement, scale=1):
        def show(value):
            if value is None:
                return "n.d."
            return f"{value/scale:.3f}".rstrip("0").rstrip(".").replace(".", ",") + (" h" if scale == 3600 else " s")
        m = measurement
        size = f"{m['n']} / {m['denominator']}" if m['denominator'] else "n.d."
        lines.append(f"| {label} | {size} | {m['excluded']} | "
                     f"{show(m['median_seconds'])} | {show(m['p95_seconds'])} |")

    line("Età delle coppie in attesa", pending["age"], 3600)
    line("Età delle coppie da almeno 48 ore", pending["age_at_least_48h"], 3600)
    line("Età delle coppie senza prova convalidata", pending["age_without_tracked_trial"], 3600)
    waiting = report["capture"]["waiting"]
    for role, name in (("listed", "iscrizioni"), ("applicant", "domande")):
        line("Link → acquisizione in coda, " + name, waiting["roles"][role]["link_to_capture"])
    line("Scarto di acquisizione fra ruoli in coda", waiting["role_spread"])
    line("Acquisizione completa → avvio prova", trials["receipt_to_start"], 3600)
    line("Acquisizione completa → fine prova", trials["receipt_to_end"], 3600)
    line("Durata del passaggio di prova per job", trials["step_per_job"])
    for key, name in (("aggregates", "Aggregati"), ("companies", "Schede"), ("register", "Registro integrale")):
        product = report["products"][key]
        line(name+" · acquisizione completa → fine riscontro", product["receipt_to_check"], 3600)
        line(name+" · fine prova → avvio distribuzione", product["trial_to_deploy"])
        line(name+" · durata della distribuzione per job", product["deploy_step_per_job"])
        line(name+" · fine distribuzione → fine riscontro", product["deploy_to_check"])
        line(name+" · fine prova → fine riscontro", product["trial_to_check"])
        line(name+" · stesso intervallo per coppia di job", product["trial_to_check_per_job_pair"])
        line(name+" · limite superiore fino a fine job", product["trial_to_job_end_upper_bound"])
        line(name+" · tempo dalla prova senza riscontro tracciato", product["without_tracked_check"], 3600)
        line(name+" · validabilità → prima consegna", product["eligibility_to_first_delivery"], 3600)
    lines += ["", "Ogni versione conta una volta per prodotto. Le durate per job contano una volta "
              "anche i passaggi condivisi. Le versioni in coda e quelle con prova possono coincidere. "
              "L’assenza di un riscontro nel tracciamento lascia aperta la verifica del prodotto."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("queue", type=Path)
    parser.add_argument("folder", type=Path, help="Local verified robot cycle including ref and state.json")
    parser.add_argument("--jobs", type=Path, help="Reviewed job metadata, one JSON object per line")
    parser.add_argument("--markdown", action="store_true")
    args = parser.parse_args(argv)
    try:
        queue = _read(args.queue)
        raw = (args.folder/"state.json").read_bytes()
        _check(sha256(raw).hexdigest() == queue["meta"]["state"]
               and (args.folder/"ref").read_text().strip() == queue["meta"]["robot"])
        robots = json.loads(raw, object_pairs_hook=_unique)["robots"]
        jobs = [] if args.jobs is None else [
            json.loads(row, object_pairs_hook=_unique) for row in args.jobs.read_bytes().splitlines() if row.strip()]
        report = build(queue, robots, jobs)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        parser.error("Product timing evidence is missing or inconsistent")
    print(markdown(report) if args.markdown else json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
