"""Aggregate readback for the 106 authorities. No grants, individual rows or SQL."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

KEY = re.compile(r"[a-z0-9][a-z0-9_-]*")
HASH = re.compile(r"[0-9a-f]{64}")
ROLES = {"listed", "applicant", "listed_and_applicant", "operational_mixed"}
REPO = "https://github.com/colazeta/italian-anti-mafia-whitelist"
STATUSES = ("unchanged", "changed", "baseline", "partial")


def time_of(value, now):
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None or dt > now:
        return None
    return dt.astimezone(timezone.utc)


def iso(value):
    return value.isoformat(timespec="seconds") if value else None


def evidence(report, now, selected=()):
    """Match archived bytes within ONE authority. A link can change contents."""
    by_hash = defaultdict(list)
    latest = set()
    for url, resource in report.get("resources", {}).items():
        landing = resource.get("role") == "landing"
        events = resource.get("capture_history", [])
        versions = {e.get("sha256") for e in events if e.get("http_status") == 200}
        for e in events:
            digest = e.get("sha256")
            if landing and digest not in selected:
                continue
            acquired = time_of(e.get("captured_at"), now)
            if (not acquired or not e.get("capture_id") or not HASH.fullmatch(digest or "")
                    or e.get("http_status") != 200):
                continue
            # A URL discovery can predate a replacement. Attribute it only
            # to the sole known body, never to the next version at this URL.
            seen = None
            if len(versions) == 1 and resource.get("sha256") == digest:
                observation = report.get("document_observations", {}).get(url, {})
                first = time_of(observation.get("first_seen_at"), now)
                if first and first <= acquired:
                    seen = first
            by_hash[digest].append((acquired, seen))
            if digest == resource.get("sha256") == resource.get("archived_sha256"):
                latest.add(digest)
    return by_hash, latest


def timing(events):
    if not events:
        return dict(first_link=None, first_capture=None, last_capture=None, hours=None)
    first, last = min(t for t, _ in events), max(t for t, _ in events)
    link = min((s for _, s in events if s and s <= first), default=None)
    # This measures detection of the link, never an official release interval.
    return dict(first_link=iso(link), first_capture=iso(first), last_capture=iso(last),
                hours=(first-link).total_seconds()/3600 if link else None)


def route_state(report, digest, now):
    """Classify evidence at the old location, never the truth of a newer edition."""
    matches = []
    for resource in report.get("resources", {}).values():
        events = resource.get("capture_history", [])
        def accepted(event):
            return (event.get("http_status") == 200 and event.get("capture_id")
                    and time_of(event.get("captured_at"), now) is not None)
        if any(e.get("sha256") == digest and accepted(e) for e in events):
            matches.append(resource)
    if len(matches) != 1:
        return "multiple_routes" if matches else "unmatched"
    resource = matches[0]
    checked = time_of(report.get("checked_at"), now)
    if not checked or time_of(resource.get("last_checked_at"), now) != checked:
        return "not_rechecked"
    current = resource.get("sha256")
    if (not HASH.fullmatch(current or "") or resource.get("archived_sha256") != current
            or not any(e.get("sha256") == current and accepted(e)
                       for e in resource["capture_history"])):
        return "unconfirmed"
    return "same_bytes" if digest == current else "changed_bytes"


def previous_report():
    """Only parse the prior aggregate from the ref already fetched by the state job."""
    import os
    import subprocess
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return None
    ref = "refs/remotes/origin/robot-state"
    def git(*args):
        return subprocess.check_output(["git", *args], timeout=15, stderr=subprocess.DEVNULL)
    if not git("for-each-ref", "--format=%(refname)", ref).strip():
        return None
    revision = git("rev-parse", "--verify", ref).decode().strip()
    if not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("Invalid state ref")
    if not git("ls-tree", "--name-only", revision, "--", "qualita.json").strip():
        return None
    pointer = revision + ":qualita.json"
    if int(git("cat-file", "-s", pointer)) > 4_000_000:
        raise ValueError("Oversized state")
    return json.loads(git("cat-file", "blob", pointer))


def attach_readback(report, previous):
    """Track a contiguous run of observations of the same selected source version."""
    now = datetime.fromisoformat(report["checked_at"])
    def identity(key, s):
        return (key, s["source"], s["register"], s["role"], s["url"], s["sha256"],
                s["basis"], s["edition"], s["observation"], s["coverage"], s["presences"])

    saved = {}
    if previous is not None:
        checked = time_of(previous["checked_at"], now)
        if (previous["schema_version"] != 1 or not checked
                or not re.fullmatch(r"[1-9][0-9]*-[1-9][0-9]*", previous["run"])
                or len(previous["authorities"]) != len(report["authorities"])):
            raise ValueError("Invalid previous report")
        for r in previous["authorities"]:
            for s in r["series"]:
                earlier = s.get("readback", {})
                start = time_of(earlier.get("first_seen", previous["checked_at"]), checked)
                run = earlier.get("first_run", previous["run"])
                k = identity(r["authority"], s)
                if (not start or k in saved or not re.fullmatch(r"[1-9][0-9]*-[1-9][0-9]*", run)):
                    raise ValueError("Invalid previous readback")
                saved[k] = (start, run)
    totals = Counter()
    for r in report["authorities"]:
        for s in r["series"]:
            k = identity(r["authority"], s)
            first, run = saved.get(k, (now, report["run"]))
            link = time_of(s["timing"]["first_link"], first)
            capture = time_of(s["timing"]["first_capture"], first)
            limit = None
            if (link and capture and link <= capture and s["original"] == "capture"
                    and s["route"] in ("same_bytes", "not_rechecked")):
                # The timestamps are rendered to whole seconds. Round the
                # observation up to avoid false credit at the 48-hour boundary.
                limit = int((first-link).total_seconds()) + 1
                totals["bounded"] += 1
                totals["seen_by_48h"] += int(limit <= 48*3600)
            totals["also_seen_previously"] += int(k in saved)
            s["readback"] = dict(first_seen=iso(first), first_run=run, last_seen=iso(now),
                                 upper_seconds_from_link=limit)
    report["readback"] = dict(bounded=totals["bounded"], seen_by_48h=totals["seen_by_48h"],
                              also_seen_previously=totals["also_seen_previously"],
                              previous_run=previous["run"] if previous is not None else None)


def assessment(sources, scopes, report, now):
    checked = time_of(report.get("checked_at"), now)
    passed = time_of(report.get("last_successful_check_at"), now)
    status = report.get("status")
    if status not in STATUSES or not checked:
        status = "unknown"
    elif (now-checked).total_seconds() > 86400:
        status = "stale"
    pending = len(report.get("pending_urls", []))
    errors = len(report.get("errors", []))
    issues = []
    if status in ("partial", "unknown", "stale") or pending or errors or passed != checked:
        issues.append("controllo")
    if not scopes:
        issues.append("ruoli")
    elif not all(s["approved_robot_pair_complete"] is True
                 and s["automation_next_gate"] == "MAINTAIN_APPROVED_SOURCES_AND_CHECK_FRESHNESS"
                 for s in scopes):
        issues.append("fonti")
    if not sources:
        issues.append("nessuna serie")
    if any(s["coverage"] != "national" for s in sources):
        issues.append("perimetro")
    if any(s["original"] != "capture" for s in sources):
        issues.append("originali")
    if any(s["minimal"] for s in sources):
        issues.append("schede")
    if any(s["missing_names"] for s in sources):
        issues.append("nomi")
    if any(s["timing"]["hours"] is not None and s["timing"]["hours"] > 24 for s in sources):
        issues.append("oltre 24 h")
    # No current certificate attests latest edition, extraction and source-row
    # reconciliation together. A perfect access balance cannot supply it.
    if not sources:
        coverage = "assente" if "controllo" not in issues else "non verificabile"
    elif "controllo" in issues or not scopes:
        coverage = "non verificabile"
    else:
        coverage = "parziale"
    return dict(coverage=coverage, issues=issues, status=status, checked_at=iso(checked),
                last_complete_check=iso(passed), errors=errors, pending=pending)


def build(national, companies, minimal, catalog, scopes, reports, history, now):
    from white_list_archive.publishing.access_audit import partition
    counts, rows = partition(national, companies, minimal)
    by_authority = defaultdict(list)
    by_regime = defaultdict(list)
    roster = {r["authority_key"]: r for r in catalog}
    if (len(roster) != len(catalog) or any(not KEY.fullmatch(k) for k in roster)
            or set(reports) - roster.keys() or any(r.get("authority_key") != k for k,r in reports.items())):
        raise ValueError("Invalid quality roster")
    for s in scopes:
        key = s["authority_key"]
        if (key not in roster or s["regime_code"] in {v["regime_code"] for v in by_regime[key]}
                or not re.fullmatch(r"WL-REGIME-[A-Z0-9-]+", s["regime_code"])):
            raise ValueError("Invalid register scope")
        by_regime[key].append(s)
    documents = {s["source_key"]: s for s in national["series"]}
    index = {s["key"]: s for s in companies["series"]}
    if index.keys() - documents.keys():
        raise ValueError("Unselected company series")
    groups = Counter()
    for owner, register, role, key, day, kind, total, cards, residual in rows:
        if owner not in roster or not KEY.fullmatch(key) or role not in ROLES:
            raise ValueError("Unknown group")
        d = documents[key]
        if d["date_basis"] not in ("source_reference", "observation"):
            raise ValueError("Unknown date basis")
        missing = sum(not bool(r["name"]) for r in index.get(key, {}).get("rows", []))
        by_authority[owner].append(dict(source=key, register=register, role=role, coverage=kind,
            presences=total, cards=cards, minimal=residual, missing_names=missing,
            edition=day if d["date_basis"] == "source_reference" else None,
            observation=day if d["date_basis"] == "observation" else None,
            sha256=d["sha256"], basis=d["digest_basis"], url=d["source_url"]))
        groups[role] += 1
    historical = Counter(x["authority_key"] for x in history["editions"])
    results = []
    totals = Counter(presences=counts["total"], cards=counts["corporate"], minimal=counts["minimal"],
                     series=len(rows), documentary_minimal=counts["documentary_only"],
                     national_minimal=counts["national"], histories=len(history["editions"]),
                     historical_checks=len(history["checks"]))
    for key in sorted(roster):
        robot = reports.get(key, {})
        selected = by_authority[key]
        raw_pins = {s["sha256"] for s in selected if s["basis"] == "raw"}
        captured, latest = evidence(robot, now, raw_pins)
        for s in selected:
            raw = s["basis"] == "raw"
            hits = captured.get(s["sha256"]) if raw else None
            s["original"] = "capture" if hits else "unmatched" if raw else "other_basis"
            s["route"] = route_state(robot, s["sha256"], now) if raw else "other_basis"
            s["timing"] = timing(hits)
            totals[s["original"]] += 1
            hours = s["timing"]["hours"]
            if hours is not None:
                totals["links_timed"] += 1
                totals["within_24h"] += int(hours <= 24)
            totals["dated"] += int(s["edition"] is not None)
        checks = assessment(selected, by_regime[key], robot, now)
        if any(s["route"] == "changed_bytes" for s in selected):
            checks["issues"].append("variante allo stesso URL")
        if any(s["route"] in ("not_rechecked", "unconfirmed", "multiple_routes") for s in selected):
            checks["issues"].append("percorso da verificare")
        amounts = {f: sum(s[f] for s in selected)
                   for f in ("presences", "cards", "minimal", "missing_names")}
        totals["missing_names"] += amounts["missing_names"]
        totals["with_cards"] += int(amounts["cards"] > 0)
        totals["with_presences"] += int(amounts["presences"] > 0)
        totals["with_scope"] += int(bool(by_regime[key]))
        totals["complete_checks"] += int("controllo" not in checks["issues"])
        totals["archive_versions"] += len(captured)
        totals["other_resource_versions"] += len(latest - raw_pins)
        roles = [dict(regime=s["regime_code"], gate=s["automation_next_gate"],
                      approved=s["approved_robot_pair_complete"]) for s in by_regime[key]]
        results.append(dict(authority=key, **checks, **amounts, scopes=roles, series=selected,
                            history_editions=historical[key], archived_versions=len(captured),
                            source_pages=roster[key]["landing_pages"]))
    totals["names"] = totals["cards"] - totals["missing_names"]
    totals["authorities"] = len(roster)
    if sum(r["cards"] for r in results) != counts["corporate"] or totals["names"] < 0:
        raise ValueError("Unbalanced directory")
    return dict(schema_version=1, checked_at=iso(now), totals=dict(totals), roles=dict(groups),
                coverage=dict(Counter(r["coverage"] for r in results)),
                robots=dict(Counter(r["status"] for r in results)), authorities=results)


def certification(row):
    """Report separate evidence dimensions. None means no affirmative receipt."""
    sources = row["series"]
    scopes = row["scopes"]
    checks = Counter(s["original"] for s in sources)
    routes = Counter(s["route"] for s in sources)
    dated = [s["edition"] for s in sources if s["edition"]]
    stamps = [s["timing"]["last_capture"] for s in sources if s["timing"]["last_capture"]]
    if not scopes:
        inventory = "unmapped"
    elif all(s["approved"] is True and s["gate"] == "MAINTAIN_APPROVED_SOURCES_AND_CHECK_FRESHNESS"
             for s in scopes):
        inventory = "all_mapped_scopes_approved"
    else:
        inventory = "review_required"
    if not sources:
        capture = "no_selection"
    elif checks["capture"] == len(sources):
        capture = "all_selected_matched"
    elif checks["capture"]:
        capture = "partial_match"
    else:
        capture = "no_raw_match"
    access = ("no_presences" if not row["presences"] else
              "minimal_only" if not row["cards"] else
              "mixed" if row["minimal"] else "cards_only")
    return dict(
        inventory=inventory, check_complete_24h="controllo" not in row["issues"],
        capture=capture, selected_series=len(sources), exact_captures=checks["capture"],
        unmatched=checks["unmatched"], other_basis=checks["other_basis"],
        latest_selected_capture=max(stamps, default=None), changed_routes=routes["changed_bytes"],
        dated_series=len(dated), oldest_reference=min(dated, default=None),
        newest_reference=max(dated, default=None), access=access,
        published_card_names=row["cards"] - row["missing_names"],
        extraction_complete=None, latest_official_edition_confirmed=None,
        automatic_update_verified=None, full_publication_verified=None,
        next_checks=row["issues"] or ["completezza documentale"])


def attach_certification(report):
    rows = report["authorities"]
    for row in rows:
        row["certification"] = certification(row)
    report["certification"] = {
        dimension: dict(Counter(r["certification"][dimension] for r in rows))
        for dimension in ("inventory", "capture", "access")
    }


def checked_payload(state, output, revision, run):
    """Read only the existing Pages surface. Recompute the aggregate projections."""
    from white_list_archive.publishing import presences, public_snapshot as snapshot
    from white_list_archive.publishing.public_artifact import validate_index
    from white_list_archive.publishing.minimal_positions import render
    folder = Path("data/publication")
    manifest = json.loads((folder/"public_snapshot.json").read_bytes())
    snapshot.validate_manifest(manifest)
    if not re.fullmatch("[a-f0-9]{40}", revision) or not re.fullmatch("[1-9][0-9]*-[1-9][0-9]*", run):
        raise ValueError("Invalid run identity")
    hashes = {}

    def live(name, limit):
        raw = snapshot.download(f"{snapshot.PAGES_URL}data/{name}?audit={run}", limit)
        hashes[name] = sha256(raw).hexdigest()
        return raw

    for name, metadata in manifest["files"].items():
        body = live(name, metadata["bytes"])
        snapshot.verify(body, metadata, name)
        if name == "registry.json":
            registry = body
        if name == "history.json":
            history = json.loads(body)
    expected = presences.exports(folder, registry)
    for name, body in expected.items():
        if live(name, len(body)) != body:
            raise ValueError("Public selection mismatch")
    national = json.loads(expected["presenze.json"])
    companies = json.loads(live("companies.json", 200_000_000))
    validate_index(companies)
    minimal = live("minime.json", 2_000_000)
    from white_list_archive.publishing.companies import corporate_name
    from white_list_archive.publishing import consultation
    published = json.loads(minimal)
    original = consultation.online(national, published, hashes["companies.json"], corporate_name,
        lambda route, limit: snapshot.download(f"{snapshot.PAGES_URL}{route}?audit={run}", limit))
    if (minimal != presences.encode(published) or render(folder, registry, companies) != original):
        raise ValueError("Minimal register mismatch")
    catalog = json.loads(Path("data/source_registry/prefecture_robots.json").read_bytes())["robots"]
    ledger = json.loads(Path("data/monitoring/source_population_evidence.json").read_bytes())
    if (len(catalog) != 106 or len(ledger["scopes"]) != ledger["register_scope_count"]
            or ledger["automation_routing_complete"] is not True):
        raise ValueError("Incomplete source directory")
    raw_state = state.read_bytes()
    reports = json.loads(raw_state)["robots"]
    report = build(national, companies, json.loads(minimal), catalog, ledger["scopes"], reports,
                   history, datetime.now(timezone.utc))
    report.update(revision=revision, run=run, selector=manifest["release_tag"],
                  files=hashes, robot_sha256=sha256(raw_state).hexdigest())
    attach_certification(report)
    attach_readback(report, previous_report())
    save(output, report)


def markdown(report):
    t = Counter(report["totals"])
    role = Counter(report["roles"])
    cov = Counter(report["coverage"])
    n = t["authorities"]
    run = report["run"].split("-")[0]
    def number(x):
        return f"{x:,}".replace(",", ".")

    route_names = {"same_bytes":"stessi byte", "changed_bytes":"byte diversi",
                   "not_rechecked":"non riletto", "unconfirmed":"acquisizione da verificare",
                   "multiple_routes":"più URL", "unmatched":"nessun riscontro", "other_basis":"altra impronta"}
    routes = Counter(s["route"] for r in report["authorities"] for s in r["series"])
    reading = Counter(report.get("readback", {}))
    lines = [
        "# White List antimafia · controllo nazionale",
        "",
        f'[{report["checked_at"]}]({REPO}/actions/runs/{run}) · '
        f'[{report["selector"]}]({REPO}/tree/{report["revision"]}) · '
        '[Dati e impronte](qualita.json) · [Serie storica](indicatori.csv)',
        "",
        f'**{number(t["presences"])} presenze** · {number(t["cards"])} schede · {number(t["names"])} denominazioni visibili · '
        f'{t["missing_names"]} schede senza nome · {number(t["minimal"])} minimizzate.',
        "",
        f'{t["documentary_minimal"]} minimizzate nelle serie documentali e '
        f'{t["national_minimal"]} nelle serie nazionali. Le presenze possono riferirsi alla stessa impresa.',
        "",
        "| Misura | Riscontro |",
        "|---|---:|",
        f'| Autorità con presenze / con schede | {t["with_presences"]} / {t["with_cards"]} su {n} |',
        f'| Controlli completi nelle ultime 24 ore | {t["complete_checks"]} su {n} |',
        f'| Autorità con regimi censiti | {t["with_scope"]} su {n} |',
        f'| Integrale certificata / parziale / assente / non verificabile | {cov["integrale"]} / '
        f'{cov["parziale"]} / {cov["assente"]} / {cov["non verificabile"]} |',
        f'| Serie di iscritte / domande / combinate / miste | {role["listed"]} / {role["applicant"]} / '
        f'{role["listed_and_applicant"]} / {role["operational_mixed"]} |',
        f'| Serie con riferimento della fonte | {t["dated"]} su {t["series"]} |',
        f'| Serie con cattura esatta / senza riscontro / altra impronta | {t["capture"]} / '
        f'{t["unmatched"]} / {t["other_basis"]} |',
        f'| Acquisizioni entro 24 ore dal primo link attribuibile | {t["within_24h"]} su {t["links_timed"]} misurabili |',
        f'| URL storico unico verificato con stessi byte / byte diversi | {routes["same_bytes"]} / {routes["changed_bytes"]} |',
        f'| URL non riletto / acquisizione da verificare / più URL | {routes["not_rechecked"]} / {routes["unconfirmed"]} / {routes["multiple_routes"]} |',
        f'| Serie già presenti nel confronto precedente | {reading["also_seen_previously"]} |',
        f'| Serie viste online entro 48 ore dal link / con limite superiore disponibile | {reading["seen_by_48h"]} / {reading["bounded"]} |',
        f'| Edizioni e controlli dello storico selezionato | {t["histories"]} e {t["historical_checks"]} |',
        "",
        "Il confronto verifica le cinque risorse storiche, i due formati del registro e il saldo per serie "
        "tra schede e posizioni minimizzate. Serve una verifica distinta per la corrispondenza riga per riga "
        "con gli originali, le ultime edizioni e gli eventuali supplementi. "
        "Il primo riscontro di un link può precedere una sostituzione. Gli intervalli dubbi restano esclusi. "
        "Il controllo online non data né la trasformazione né la prima pubblicazione. "
        "La prima rilettura positiva indica che l’elenco era già online a quell’ora. Una verifica oltre le 48 ore "
        "lascia il ritardo indeterminato. Una variante allo stesso URL richiede un confronto di contenuto. "
        "L’uguaglianza dei byte lascia aperta la ricerca di eventuali nuovi collegamenti.",
        "",
        "## Priorità per autorità",
        "",
        "Prima i controlli incompleti, poi le fonti da chiarire e i residui in ordine crescente. "
        "La colonna originali conta le serie con impronta esatta nello storico delle acquisizioni del robot. "
        "Un mancato riscontro non dimostra che l’originale sia perduto.",
        "",
        "| Fonte | Controllo | Copertura | Serie con originale | Presenze | Schede | Senza nome | Minime | Da verificare |",
        "|---|---|---|---:|---:|---:|---:|---:|---|",
    ]

    if "certification" in report:
        levels = report["certification"]
        index = lines.index("## Priorità per autorità")
        lines[index:index] = [
            "## Evidenze per autorità", "",
            f"Ambiti censiti tutti approvati per {levels['inventory'].get('all_mapped_scopes_approved', 0)} "
            f"autorità su {n}. Riscontro esatto di tutte le serie selezionate nello storico robot per "
            f"{levels['capture'].get('all_selected_matched', 0)} su {n}.",
            "", "Le due misure sono indipendenti. Consultabilità, date e acquisizioni sono distinte in "
            "qualita.json. I valori nulli indicano verifiche prive di prova conclusiva.", ""
        ]

    def priority(r):
        return ("controllo" not in r["issues"], bool(r["scopes"]), not r["minimal"],
                r["minimal"], r["authority"])

    def source_link(url, label):
        if not re.fullmatch(r"https://[A-Za-z0-9./_?&=%-]+", url):
            raise ValueError("Unexpected source page")
        return f"[{label}]({url})"

    for r in sorted(report["authorities"], key=priority):
        key = r["authority"]
        links = " · ".join(source_link(url, str(i) if i > 1 else key)
                            for i, url in enumerate(r["source_pages"], 1))
        if not links:
            raise ValueError("Missing source page")
        hit = sum(s["original"] == "capture" for s in r["series"])
        lines.append(f'| {links} | {r["status"]} | {r["coverage"]} | {hit}/{len(r["series"])} | '
                     f'{r["presences"]} | {r["cards"]} | {r["missing_names"]} | {r["minimal"]} | '
                     f'{", ".join(r["issues"]) or "completezza documentale"} |')
    lines.extend(["", "## Edizioni e tempi per serie", "",
        "Orari UTC. Il trattino indica un dato non provato. Le serie miste restano distinte. "
        "I link numerati rimandano alle pagine aggiuntive censite per la stessa autorità. "
        "Il confronto riguarda la versione dell’elenco, indipendentemente da modifiche ai campi delle schede.",
        "", "| Serie | Ruolo | Riferimento fonte | Osservazione senza data ufficiale | Prima cattura nota | Ultima cattura nota | URL storico | Prima rilettura positiva |",
        "|---|---|---|---|---|---|---|---|"])
    for r in report["authorities"]:
        for s in r["series"]:
            lines.append("| " + " | ".join(x or "—" for x in (
                source_link(s["url"], s["source"]), s["role"], s["edition"], s["observation"],
                s["timing"]["first_capture"], s["timing"]["last_capture"], route_names[s["route"]],
                s.get("readback", {}).get("first_seen"))) + " |")
    return "\n".join(lines)+"\n"


FIELDS = ("authorities", "complete_checks", "with_scope", "with_presences", "with_cards",
          "series", "dated", "capture", "unmatched", "other_basis", "links_timed", "within_24h",
          "presences", "cards", "names", "missing_names", "minimal", "national_minimal",
          "documentary_minimal", "histories", "historical_checks")


def save(folder, report):
    folder.mkdir(exist_ok=False)
    totals = Counter(report["totals"])
    (folder/"qualita.json").write_text(json.dumps(report, ensure_ascii=False, sort_keys=True)+"\n")
    (folder/"qualita.md").write_text(markdown(report))
    (folder/"header").write_text("run,checked_at,revision,robot_sha256,"+",".join(FIELDS)+"\n")
    (folder/"row").write_text(",".join([report[k] for k in ("run","checked_at","revision","robot_sha256")]
                                     + [str(totals[k]) for k in FIELDS])+"\n")


if __name__ == "__main__":
    try:
        checked_payload(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4])
    except Exception as exc:
        categories = {ValueError: "validation", KeyError: "schema", ImportError: "dependencies",
                      TimeoutError: "timeout", OSError: "readback"}
        print(next((s for t,s in categories.items() if isinstance(exc,t)), "unclassified"))
        raise SystemExit(1) from None
