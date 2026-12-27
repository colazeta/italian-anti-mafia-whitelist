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
            s["timing"] = timing(hits)
            totals[s["original"]] += 1
            hours = s["timing"]["hours"]
            if hours is not None:
                totals["links_timed"] += 1
                totals["within_24h"] += int(hours <= 24)
            totals["dated"] += int(s["edition"] is not None)
        checks = assessment(selected, by_regime[key], robot, now)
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
    if render(folder, registry, companies) != minimal:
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
    save(output, report)


def markdown(report):
    t = Counter(report["totals"])
    role = Counter(report["roles"])
    cov = Counter(report["coverage"])
    n = t["authorities"]
    run = report["run"].split("-")[0]
    def number(x):
        return f"{x:,}".replace(",", ".")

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
        f'| Edizioni e controlli dello storico selezionato | {t["histories"]} e {t["historical_checks"]} |',
        "",
        "Il confronto verifica le cinque risorse storiche, i due formati del registro e il saldo per serie "
        "tra schede e posizioni minimizzate. Serve una verifica distinta per la corrispondenza riga per riga "
        "con gli originali, le ultime edizioni e gli eventuali supplementi. "
        "Il primo riscontro di un link può precedere una sostituzione. Gli intervalli dubbi restano esclusi. "
        "Il controllo online non data né la trasformazione né la prima pubblicazione. "
        "L'obiettivo di 48 ore resta da verificare con ricevute di versione.",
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

    def priority(r):
        return ("controllo" not in r["issues"], bool(r["scopes"]), not r["minimal"],
                r["minimal"], r["authority"])

    for r in sorted(report["authorities"], key=priority):
        key = r["authority"]
        page = r["source_pages"][0]
        if not re.fullmatch(r"https://[A-Za-z0-9./_-]+", page):
            raise ValueError("Unexpected source page")
        hit = sum(s["original"] == "capture" for s in r["series"])
        lines.append(f'| [{key}]({page}) | {r["status"]} | {r["coverage"]} | {hit}/{len(r["series"])} | '
                     f'{r["presences"]} | {r["cards"]} | {r["missing_names"]} | {r["minimal"]} | '
                     f'{", ".join(r["issues"]) or "completezza documentale"} |')
    lines.extend(["", "## Edizioni e tempi per serie", "",
        "Orari UTC. Il trattino indica un dato non provato. Le serie miste restano distinte.",
        "", "| Serie | Ruolo | Riferimento fonte | Osservazione senza data ufficiale | Prima cattura nota | Ultima cattura nota |",
        "|---|---|---|---|---|---|"])
    for r in report["authorities"]:
        for s in r["series"]:
            lines.append("| " + " | ".join(x or "—" for x in (
                s["source"], s["role"], s["edition"], s["observation"],
                s["timing"]["first_capture"], s["timing"]["last_capture"])) + " |")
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
