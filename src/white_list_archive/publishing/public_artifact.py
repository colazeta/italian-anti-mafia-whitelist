"""Validate the complete allow-listed Pages artifact before upload."""
from __future__ import annotations

import argparse
import base64
from collections import Counter
import hashlib
import json
import math
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from white_list_archive.publishing.public_history import STATUSES, validate_history_registry
from white_list_archive.publishing.public_robots import validate_public_robots
from white_list_archive.publishing.public_contract import validate_registry

PUBLIC_FILES = {"manifest.webmanifest", "archivio-192.png", "archivio-512.png", "index.html", "styles.css", "app.js", "summary.js", "history.js", "electoral.js", "robots.js", "companies.js", "data/robots.json", "data/electoral.json", "data/history.json", "data/site.json", "data/registry.json", "data/registry.csv", "data/prefectures.json", "data/prefectures.csv"}


def validate_electoral(data: dict) -> None:
    if set(data) != {"schema_version", "method", "events", "overall"} or data["schema_version"] != 2:
        raise ValueError("Unapproved electoral payload")
    expected = {"eu-2024", "politiche-2022", "referendum-2022", "referendum-2020", "referendum-2026"}
    if {e.get("id") for e in data["events"]} != expected or len(data["events"]) != len(expected):
        raise ValueError("Electoral event coverage mismatch")
    for event in data["events"]:
        if set(event) != {"id", "label", "kind", "poll_close_local", "provenance", "note", "provinces"}:
            raise ValueError("Unapproved electoral event fields")
        if set(event["provenance"]) != {"repository", "sha256"} or not event["provenance"]["repository"].startswith("https://github.com/ondata/"):
            raise ValueError("Unapproved electoral provenance")
        if not event["provenance"]["sha256"] or any(not re.fullmatch(r"[a-f0-9]{64}", digest) for digest in event["provenance"]["sha256"].values()):
            raise ValueError("Invalid electoral source hash")
        rows = event["provinces"]
        if not rows or len({r["province_code"] for r in rows}) != len(rows):
            raise ValueError("Electoral province duplication or missing rows")
        base = {"province_code", "province", "rows", "municipalities", "sections_expected", "sections_reported", "status"}
        metrics = {"last_update_local", "last_hours", "weighted_mean_hours", "weighted_p90_hours"}
        for row in rows:
            if any(type(row[key]) is not int or row[key] <= 0 for key in ("rows", "municipalities", "sections_expected")) or row["municipalities"] > row["rows"]:
                raise ValueError("Invalid electoral population counts")
            reported = row["sections_reported"]
            if reported is not None and (type(reported) is not int or not 0 <= reported <= row["sections_expected"]):
                raise ValueError("Invalid electoral section count")
            if row["status"] == "complete_in_extract":
                if set(row) != base | metrics or row["sections_reported"] != row["sections_expected"]:
                    raise ValueError("Invalid complete electoral row")
                if not all(type(row[k]) in (int, float) and math.isfinite(row[k]) for k in metrics - {"last_update_local"}):
                    raise ValueError("Non-finite electoral time")
                if not (0 <= row["weighted_mean_hours"] <= row["last_hours"] and
                        0 <= row["weighted_p90_hours"] <= row["last_hours"]):
                    raise ValueError("Invalid electoral time ordering")
                elapsed = (datetime.fromisoformat(row["last_update_local"]) - datetime.fromisoformat(event["poll_close_local"])).total_seconds() / 3600
                if abs(elapsed - row["last_hours"]) > .000501:
                    raise ValueError("Electoral timestamp and hours disagree")
            elif row["status"] == "incomplete_or_invalid":
                if set(row) != base:
                    raise ValueError("Unapproved incomplete electoral row")
            else:
                raise ValueError("Unknown electoral row status")
    overall = data["overall"]
    if set(overall) != {"method", "elections_required", "provinces"} or overall["elections_required"] != len(expected):
        raise ValueError("Unapproved overall ranking")
    names = {row["province"] for row in overall["provinces"]}
    if len(names) != len(overall["provinces"]) or len(names) != 111:
        raise ValueError("Overall province coverage mismatch")
    metrics = {"weighted_mean_hours", "weighted_p90_hours", "last_hours"}
    for row in overall["provinces"]:
        if row["status"] == "complete_in_all":
            if set(row) != {"province", "events_complete", "status", "scores", "event_hours"} or row["events_complete"] != len(expected):
                raise ValueError("Invalid overall ranked row")
            if set(row["scores"]) != metrics or set(row["event_hours"]) != expected:
                raise ValueError("Invalid overall score dimensions")
            if any(not (0 <= score <= 100) for score in row["scores"].values()) or any(set(hours) != metrics for hours in row["event_hours"].values()):
                raise ValueError("Invalid overall scores")
        elif row["status"] == "incomplete_coverage":
            if set(row) != {"province", "events_complete", "status"} or not (0 <= row["events_complete"] < len(expected)):
                raise ValueError("Invalid overall incomplete row")
        else:
            raise ValueError("Unknown overall row status")
    # Reconcile every score and exclusion with the election rows. Do not trust
    # the precomputed overall table merely because its values fall in [0, 100].
    def key(name):
        return re.sub('[^A-Z]', '', unicodedata.normalize('NFKD', name.upper()))
    by_event = {e['id']: {key(r['province']): r for r in e['provinces']} for e in data['events']}
    if any(len(by_event[e['id']]) != len(e['provinces']) for e in data['events']):
        raise ValueError("Ambiguous electoral province name")
    expected_names = set().union(*(set(rows) for rows in by_event.values()))
    if {key(r['province']) for r in overall['provinces']} != expected_names:
        raise ValueError("Overall provinces do not match elections")
    for row in overall['provinces']:
        name = key(row['province'])
        available = [rows[name] for rows in by_event.values() if name in rows and rows[name]['status'] == 'complete_in_extract']
        if row['events_complete'] != len(available):
            raise ValueError("Overall completion count mismatch")
        if len(available) != len(expected):
            continue
        for metric in metrics:
            percentiles = []
            for event_id, rows in by_event.items():
                value = rows[name][metric]
                if row['event_hours'][event_id][metric] != value:
                    raise ValueError("Overall event hours mismatch")
                values = [r[metric] for r in rows.values() if r['status'] == 'complete_in_extract']
                if len(values) < 2:
                    raise ValueError("Insufficient provinces for electoral ranking")
                percentile = 100 * (sum(v < value for v in values) + (sum(v == value for v in values) - 1) / 2) / (len(values) - 1)
                percentiles.append(round(percentile, 6))
            score = round(sum(percentiles) / len(percentiles), 3)
            if row['scores'][metric] != score:
                raise ValueError("Overall score mismatch")


_DATES = {"pending": "application_date", "renewal_update_in_progress": "observed_expiry_date"}
_EDITION = ("authority_key", "authority_name", "register_name", "source_key", "reference_date",
            "capture_sha256", "population_scope", "resource_url")
_SUMMARY_MARKER = b"const STATISTICS_INTEGRITY='';"
_SUMMARY_SHA256 = "b3f0d5b2192dd4cd68e459bda750433ded338512543508a4ae6ebc8b7ca7bbbf"


def _calendar(value):
    """Same calendar as summary.js. None is missing, '' is uninterpretable."""
    if value is None or value == "":
        return None
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return date.fromisoformat(value).isoformat()
        if re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}", value):
            d, m, y = map(int, value.split("/"))
            return date(y, m, d).isoformat()
    except ValueError:
        pass
    return ""


def _statistics(records):
    """Only existing chart marginals by authority. No row, day or edition cross-tabs."""
    def series(row):
        return row["authority_key"], row["register_key"], row["source_key"]

    latest = {}
    for row in records:
        day = row["reference_date"]
        if not day or day != _calendar(day):
            raise ValueError("Invalid statistics reference date")
        key = series(row)
        latest[key] = max(day, latest.get(key, ""))
    counts, authorities, editions = Counter(), {}, {}
    for row in records:
        key = series(row)
        if row["reference_date"] != latest[key]:
            continue
        authority = key[0]
        status = row["source_status"]
        if key not in editions:
            edition = {k: row[k] for k in _EDITION}
            url = urlsplit(edition["resource_url"])
            if (url.scheme != "https" or not url.hostname or url.username is not None
                    or re.search(r"[\\\s]", edition["resource_url"])
                    or not re.fullmatch(r"(?:bundle:)?[a-f0-9]{64}", edition["capture_sha256"])):
                raise ValueError("Invalid statistics source")
            editions[key] = edition
        elif any(editions[key][k] != row[k] for k in _EDITION):
            raise ValueError("Conflicting statistics edition")
        if status not in STATUSES:
            raise ValueError("Invalid statistics status")
        if authority not in authorities:
            authorities[authority] = dict(key=authority, name=row["authority_name"], counts=Counter(), dates={})
        group = authorities[authority]
        if group["name"] != row["authority_name"]:
            raise ValueError("Conflicting statistics authority")
        counts[status] += 1
        group["counts"][status] += 1
        if status not in _DATES:
            continue
        if status not in group["dates"]:
            group["dates"][status] = dict(months=Counter(), missing=0, uninterpretable=0,
                                          min=None, max=None, afterReference=0)
        distribution = group["dates"][status]
        day = _calendar(row.get(_DATES[status]))
        if not day:
            distribution["missing" if day is None else "uninterpretable"] += 1
            continue
        distribution["months"][day[:7]] += 1
        distribution["min"] = min(day, distribution["min"] or day)
        distribution["max"] = max(day, distribution["max"] or day)
        if status == "pending" and day > row["reference_date"]:
            distribution["afterReference"] += 1
    for group in authorities.values():
        for status, d in group["dates"].items():
            if sum(d["months"].values()) + d["missing"] + d["uninterpretable"] != group["counts"][status]:
                raise ValueError("Statistics distribution imbalance")
        group["counts"] = list(group["counts"].items())
    return dict(counts=list(counts.items()), authorities=list(authorities.values()), editions=list(editions.values()))


def _statistics_body(registry, fingerprint):
    meta = {k: registry["meta"][k] for k in ("authority_count", "register_count")}
    document = dict(version=1, registry_sha256=fingerprint, meta=meta, **_statistics(registry["records"]))
    return json.dumps(document, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def _statistics_artifact(root, registry, fingerprint, *, build=False):
    """Bind the exact reviewed script and the exact aggregate. Only the build copy receives SRI."""
    data, script = root/"data/statistics.json", root/"summary.js"
    if root.is_symlink() or (root/"data").is_symlink() or data.is_symlink() or script.is_symlink():
        raise ValueError("Invalid statistics paths")
    body = _statistics_body(registry, fingerprint)
    integrity = b"sha256-" + base64.b64encode(hashlib.sha256(body).digest())
    marker = _SUMMARY_MARKER.replace(b"''", b"'" + integrity + b"'")
    program = script.read_bytes()
    template = program.replace(marker, _SUMMARY_MARKER)
    if template.count(_SUMMARY_MARKER) != 1 or hashlib.sha256(template).hexdigest() != _SUMMARY_SHA256:
        raise ValueError("Unreviewed statistics reader or stale integrity marker")
    expected = template.replace(_SUMMARY_MARKER, marker)
    if build and not data.exists():
        with data.open("xb") as target:
            target.write(body)
    if not data.is_file() or data.read_bytes() != body:
        raise ValueError("Statistics aggregate mismatch")
    if build and program == template:
        # Replace only the staged reader, even if the build was made by hard linking a clean checkout.
        with TemporaryDirectory(dir=root) as work:
            replacement = Path(work)/script.name
            replacement.write_bytes(expected)
            replacement.chmod(script.stat().st_mode & 0o777)
            replacement.replace(script)
    if script.read_bytes() != expected:
        raise ValueError("Invalid statistics integrity marker")


def validate_artifact(root: Path, *, companies: bool = False, national: bool = False) -> None:
    expected_files = PUBLIC_FILES | ({"data/companies.json"} if companies else set())
    if national:
        expected_files.add("data/statistics.json")
        for name, body in presence_files(root, companies).items():
            expected_files.add('data/'+name)
            if name == 'minime.json':
                from .consultation import paths
                expected_files.update(paths(json.loads(body)))
            if (root/'data'/name).read_bytes() != body:
                raise ValueError('National presence export mismatch')
    files = {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()}
    if files != expected_files or any(p.is_symlink() for p in root.rglob("*")):
        raise ValueError(f"Public artifact file allow-list mismatch: {files ^ expected_files}")
    site = json.loads((root / "data/site.json").read_text())
    if set(site) != {"meta", "publication", "history", "audit"}:
        raise ValueError("Unapproved site metadata")
    allowed_site = {
        "meta": {"title", "classification", "public_contract_version", "disclaimer"},
        "publication": {"principle", "registry_default_status", "geography_policy", "registry_fields", "interpretation"},
        "audit": {"repository_url", "explorer_source_url", "parser_url", "validation_url", "architecture_url", "issues_url"},
    }
    for key, allowed in allowed_site.items():
        if site[key].keys() - allowed:
            raise ValueError(f"Unapproved site {key}")
    for row in site["history"]:
        if set(row) != {"date", "page_url", "origin"}:
            raise ValueError("Unapproved history fields")
    raw = (root / "data/registry.json").read_bytes()
    registry = json.loads(raw)
    validate_registry(registry)
    if national:
        _statistics_artifact(root, registry, hashlib.sha256(raw).hexdigest())
    del raw
    history = json.loads((root / "data/history.json").read_text(encoding="utf-8"))
    validate_history_registry(history, registry)
    validate_electoral(json.loads((root / "data/electoral.json").read_text(encoding="utf-8")))
    validate_public_robots(json.loads((root / "data/robots.json").read_text(encoding="utf-8")))
    prefectures = json.loads((root / "data/prefectures.json").read_text())
    if set(prefectures) != {"meta", "prefectures"}:
        raise ValueError("Unapproved directory payload")
    allowed_directory = {"authority_key", "jurisdiction_name", "official_white_list_urls", "national_index_title", "mapping_status", "mapped", "published", "series_count", "publication_models", "published_registers", "last_project_check", "last_source_update", "last_source_update_basis", "verified_primary_page"}
    rows = prefectures["prefectures"]
    if any(set(row) != allowed_directory for row in rows):
        raise ValueError("Unapproved directory fields")
    if len(rows) != len({r["authority_key"] for r in rows}) or len(rows) != prefectures["meta"]["authority_count"]:
        raise ValueError("Prefecture denominator mismatch")
    if {r["authority_key"] for r in rows if r["published"]} != set(registry["meta"]["authority_counts"]):
        raise ValueError("Published coverage and registry disagree")
    with TemporaryDirectory() as temp:
        from white_list_archive.publishing.public_national_registry import write_registry_csv, write_prefecture_csv
        for name, writer, payload in (("registry", write_registry_csv, registry), ("prefectures", write_prefecture_csv, prefectures)):
            expected = Path(temp) / f"{name}.csv"
            writer(payload, expected)
            if expected.read_bytes() != (root / "data" / f"{name}.csv").read_bytes():
                raise ValueError(f"Public {name} CSV does not match the approved JSON fields")
    forbidden = ("legal_entity_id", "address_id", "review_notes", "reviewed_at", "source_occurrences", "table_catalog", "manual_validation", "curation_annotations")
    for path in root.rglob("*"):
        if path.is_file() and path.suffix in {".json", ".csv", ".html", ".webmanifest"}:
            content = path.read_text().casefold()
            if any(token in content for token in forbidden):
                raise ValueError(f"Internal material in {path.name}")


def presence_files(root, companies):
    from .presences import exports, preview
    registry = (root/'data/registry.json').read_bytes()
    if not companies:
        return preview(registry)
    from .edition_projections import read_exports
    from .minimal_positions import render_selected
    files = exports('data/publication', registry)
    from .consultation import local
    from .companies import corporate_name
    index = (root/'data/companies.json').read_bytes()
    national = read_exports(files)
    base = render_selected(Path('data/publication'), registry, json.loads(index), national)
    files['minime.json'] = local(root, national, base, hashlib.sha256(index).hexdigest(), corporate_name)
    return files


from . import companies


ACTIVITY_WORDS = frozenset("""
ACQUE AEREE AGRICOLA AGRICOLI AGRICOLTURA ALIMENTARE ALIMENTARI AMBIENTI ANTINCENDIO
ASFALTO AUTOCARRI AUTOSPURGO AUTOTRASPORTATORE AUTOVEICOLI BONIFICA BUS CALCESTRUZZO
CARBURANTI CATERING CAVI CIMITERIALI CLIMATIZZAZIONE COMMERCIALE COMMERCIALI
COMUNICAZIONE CONGLOMERATI CONSULENZA CONSTRUCTION CONTRACT COSTRUZIONI DEMOLIZIONE
DISINFESTAZIONE ECOLOGICO EDIFICI ELEVATORI ENERGETICA ENERGETICI FACCHINAGGIO
FERROVIARIA FORNITURE FUNEBRI FUNERARI FUNERARIE GESTIONE GESTIONI GIARDINAGGIO
GUARDIANIA IDRICHE IMPIANTISTICHE INGEGNERIA INFORMATICA INGEGNERISTICI INSTALLAZIONE
INSTALLAZIONI INTEGRATI INTEGRATE INTERNAZIONALE INTERNAZIONALI LAVORAZIONE MACCHINE
MACCHINARI MANUTENTIVI MARITTIMI MENSA MENSE METALLICI METALLICHE MOBILITA ONORANZE
PAVIMENTAZIONI PONTEGGI PORTUALI PREFABBRICAZIONE PROGETTAZIONE PROGETTI PRONTO
PULIZIE RACCOLTA RECUPERO RESTAURO RICICLAGGIO RINNOVABILI RISANAMENTO RISTRUTTURAZIONI
SANITARI SEGNALETICA SMALTIMENTO SOCCORSO SPURGHI STRUTTURE TECNICA TECNICI TECNOLOGIA
TELECOMUNICAZIONI TERMOIDRAULICA TRATTAMENTO URBANA URBANI VERIFICHE VETRO
""".split())


def qualified_stem(value):
    if not companies._ALLOWED_NAME.fullmatch(value):
        return None
    match = re.fullmatch(r"(.+?) +(?:UNIPERSONALE|A SOCIO UNICO)", value, re.I | re.ASCII)
    if not match:
        return None
    form = companies.corporate_name(match[1])
    if form and form[0] in {"SRL", "SRLS", "SPA"}:
        if form[1]:
            return match[1]
        folded = companies._fold(match[1])
        stem = folded[:companies._FORM.search(folded).start()]
        words = stem.split()
        unknown = [w for w in words if not w.isdigit() and w not in companies._BUSINESS | ACTIVITY_WORDS]
        if (not companies._LINK.search(stem) and len(unknown) <= 1
                and all(len(w) > 1 for w in unknown) and ACTIVITY_WORDS.intersection(words)):
            return match[1]
    return None


def benefit_stem(value, *, recognition_only=False):
    """Literal terminal qualifier, never an abbreviated or alternative name."""
    if not companies._ALLOWED_NAME.fullmatch(value):
        return None
    match = re.fullmatch(r"(.+?) +SOCIET[AÀAaà]['’]? +BENEFIT\.?", value, re.I)
    if not match:
        return None
    stem = match[1]
    form = companies.corporate_name(stem)
    text = companies._fold(stem)
    markers = re.findall(r"\b(?:" + "|".join(companies.FORMS.values()) + r")\b", text)
    if (form and (recognition_only or form[1]) and form[0] in {"SRL", "SRLS", "SPA"} and len(markers) == 1
            and not re.search(r"\b(?:IN BREVE|BENEFIT|LIQUIDAZIONE|CONCORDATO|PROCEDURA)\b", text)):
        return stem
    return None


def prefix_stem(value):
    """Recognition key only. Never display this reordered value."""
    if not companies._ALLOWED_NAME.fullmatch(value) or re.search(r"WWW\.|\.IT\b|\.COM\b", value, re.I):
        return None
    text = companies._fold(value)
    pattern = r"\b(?:" + "|".join(companies.FORMS.values()) + r")\b"
    hits = list(re.finditer(pattern, text))
    if len(hits) != 1 or hits[0].start() or re.search(r"\b(?:LIQUIDAZIONE|FALLIMENTO|CONCORDATO|PROCEDURA)\b", text):
        return None
    hit, = hits
    stem = text[hit.end():].strip() + " " + hit[0]
    form = companies.corporate_name(stem)
    return stem if form and form[1] else None


def validate_position(group, row, seen):
    from .source_positions import edition_form, literal, TOKEN, OUTCOME
    fields = set("position name form status status_text identifier source_codes listed expiry application sections".split())
    if set(row) != fields:
        raise ValueError("Unexpected source fields")
    key = row["position"]
    prefix = f'{group["key"]}/{group["date"]}/'
    from .documentary_depth import SALERNO_ROWS, PDF_SERIES
    limit = group["total"]
    if group["key"] in SALERNO_ROWS:
        # The ordinal refers to the 2,119-row first-application grid.
        limit = 2119
        expected = "documented_listing" if group["population"] == "listed" else "documented_request"
        if row["status"] != expected or row["status_text"] != expected:
            raise ValueError("Wrong Salerno population")
    elif group["key"] in PDF_SERIES:
        authority, role, limit, *_ = PDF_SERIES[group["key"]]
        listed = role == "listed"
        expected = "documented_listing" if listed else "documented_request"
        field = "expiry" if authority in ("livorno","pavia") else "listed" if listed else "application"
        latest = "2028-12-21" if field=="expiry" else group["date"]
        stamp = row[field]
        if (group["authority"] != authority or group["population"] != role or group["total"] != limit
                or group["date"] != "2026-12-21" or row["status"] != expected or row["status_text"] != expected
                or not isinstance(stamp, str) or not "2012-01-01" <= stamp <= latest
                or any(row[k] != "" for k in ("application","expiry","listed") if k!=field)
                or row["identifier"] != "" or row["source_codes"] != [] or row["sections"] != []):
            raise ValueError("Unexpected documentary fields")
    elif row["status"] in {"documented_request", "documented_listing"}:
        raise ValueError("Unexpected documentary status")
    if (not isinstance(key, str) or not key.startswith(prefix) or key in seen
            or not re.fullmatch("[1-9][0-9]{0,8}", key[len(prefix):])
            or int(key[len(prefix):]) > limit):
        raise ValueError("Invalid source position")
    seen.add(key)
    from .reviewed_initials import CELLS
    from .small_positions import APPROVED, matched_form, confirmed_cagliari
    identity = group["key"], group["date"], int(key[len(prefix):])
    reviewed = CELLS.get(identity)
    if reviewed and row["name"] == reviewed and row["identifier"] == "" and row["source_codes"] == []:
        from .field_boundaries import trade_form
        literal = trade_form
    matched = matched_form(group["key"], group["date"], row["name"])
    if confirmed_cagliari(group["key"], group["date"], row, companies):
        form = ""
    elif matched is not None and row["identifier"] == "" and row["source_codes"] == []:
        form = matched
    elif identity in APPROVED:
        form, proof = APPROVED[identity]
        if row["identifier"] or row["source_codes"] or companies.digest(companies.encode(row)) != proof:
            raise ValueError("Unexpected reviewed fields")
    elif group["key"] == "salerno-applicant-observed-20261226":
        form = edition_form(row["name"], companies) if row["name"] else None
    elif group["key"] in PDF_SERIES:
        form = edition_form(row["name"], companies) if row["name"] != "" else ""
    else:
        form = literal(row["name"], companies)
    if (form is None or form != row["form"] or not isinstance(row["status"], str)
            or row["status"] not in companies.STATUS | SOURCE_STATUSES
            or not isinstance(row["status_text"], str) or not row["status_text"].isprintable()
            or (row["status_text"] != row["status"] and not OUTCOME.fullmatch(row["status_text"]))
            or any(companies._date(row[k]) != row[k] for k in ("listed", "expiry", "application"))
            or type(row["sections"]) is not list or row["sections"] != companies._sections(row["sections"])):
        raise ValueError("Invalid source observation")
    ids = row["source_codes"]
    if not isinstance(ids, list):
        raise ValueError("Expected source codes")
    for code in ids:
        if (not isinstance(code, dict) or set(code) != {"value", "kind", "valid"}
                or not isinstance(code["value"], str) or not TOKEN.fullmatch(code["value"])
                or code["kind"] not in {"CF", "PIVA", "fonte"}
                or code["valid"] is not companies.valid_number(code["value"])):
            raise ValueError("Unexpected source code")
    if row["identifier"] != "" and (len(ids) != 1 or not ids[0]["valid"] or row["identifier"] != ids[0]["value"]):
        raise ValueError("Ambiguous identifier")


SOURCE_STATUSES = {"documented_request", "documented_listing", "cancellation_related", "expired_observed", "other_or_unknown", "rejected_or_denied"}


def _normalised(data):
    # Validate a copy against the original schema. The original source
    # value (including the qualifier) is always the value hashed and served.
    from .official_names import parse, FIELDS, structured, DETAILS
    series = []
    for group in data["series"]:
        if type(group["rows"]) is not list or len(group["rows"]) > group["total"]:
            raise ValueError("Invalid corporate row count")
        rows = []
        seen = set()
        for row in group["rows"]:
            if "position" in row:
                validate_position(group, row, seen)
                continue
            if "edition_literal" in row:
                from .source_positions import edition_form
                original = dict(row)
                if (original.pop("edition_literal") is not True or not row["name"]
                        or edition_form(row["name"], companies) is None):
                    raise ValueError("Invalid edition name")
                rows.append(dict(original, name=""))
                continue
            if "source_name" in row:
                rich = bool(DETAILS.intersection(row))
                derived = (structured if rich else parse)(row["source_name"], companies.FORMS)
                required = FIELDS | DETAILS if rich else FIELDS
                if (set(row) != required | set("name form status identifier listed expiry application sections".split())
                        or not derived or type(row["single_member"]) is not bool
                        or any(row[k] != v for k, v in derived.items())
                        or row["status"] not in companies.STATUS or not companies.valid_number(row["identifier"])
                        or any(companies._date(row[k]) != row[k] for k in ("listed", "expiry", "application"))
                        or type(row["sections"]) is not list or row["sections"] != companies._sections(row["sections"])):
                    raise ValueError("Invalid official name or observation")
                continue
            name = row["name"]
            stem = qualified_stem(name) if isinstance(name, str) else None
            if not stem and name and isinstance(name, str) and not companies._FORM.search(companies._fold(name)):
                stem = prefix_stem(name) or benefit_stem(name)
            if stem:
                form = companies.corporate_name(stem)
                if form[0] != row["form"]:
                    raise ValueError("Mismatched qualified form")
                rows.append(dict(row, name=form[1]))
            else:
                rows.append(row)
        series.append(dict(group, rows=rows))
    return dict(data, series=series)


def validate_index(data):
    companies.validate(_normalised(data))


def index_summary(data):
    validate_index(data)
    body = companies.encode(data)
    rows = [r for s in data["series"] for r in s["rows"]]
    return dict(schema_version=1, sha256=companies.digest(body), bytes=len(body), series=len(data["series"]),
                authorities=len({s["authority"] for s in data["series"] if s["rows"]}),
                observations=sum(s["total"] for s in data["series"]), corporate=len(rows),
                identifiers=len({r["identifier"] for r in rows if r["identifier"]}), names=sum(bool(r["name"]) for r in rows))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--companies", action="store_true")
    args = parser.parse_args()
    raw = (args.root/"data/registry.json").read_bytes()
    registry = json.loads(raw)
    validate_registry(registry)
    _statistics_artifact(args.root, registry, hashlib.sha256(raw).hexdigest(), build=True)
    del raw, registry
    for name, body in presence_files(args.root, args.companies).items():
        target = args.root/'data'/name
        if target.is_symlink() or (target.exists() and target.read_bytes() != body):
            raise ValueError('Conflicting presence export')
        if not target.exists():
            with target.open('xb') as f:
                f.write(body)
    validate_artifact(args.root, companies=args.companies, national=True)
    if args.companies:
        validate_index(json.loads((args.root / "data/companies.json").read_bytes()))
    print("Complete public artifact allow-list and aggregates verified.")


if __name__ == "__main__":
    main()
