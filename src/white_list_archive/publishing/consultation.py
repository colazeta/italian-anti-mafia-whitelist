"""One reviewed, all-or-nothing documentary view outside the national name index."""
from collections import defaultdict
from datetime import date
from hashlib import sha256
from html import escape, unescape
import json
from pathlib import Path
import re

from . import presences

# The signed-off scope is a canonical *whole* projection. No per-name fingerprints.
FIRST = Path("docs/publication/consultazione/2026-12-29.md")
FIRST_SHA = "e0f0b0634579a770e7a28b0e472431e41a2aa75fdda104dab55e94ce0f7cd752"
SECOND = Path("docs/publication/consultazione/2026-12-30.md")
SECOND_SHA = "a72ddeb24cdccd2ccbf90472d00f95c3448807860f3f7cec0feccc065dd0a233"
THIRD = Path("docs/publication/consultazione/2026-12-30-serie.md")
THIRD_SHA = "ecd5f0f40b49417d30e08ac245b2cc7f61d3290ae33479a0242aca74de472a26"
FOURTH = Path("docs/publication/consultazione/2026-12-30-dossier.md")
FOURTH_SHA = "b5303556381881b77621cf44641419f7336d3018cd2dfd20103a1c90ac9f437f"
FIFTH = Path("docs/publication/consultazione/2026-12-30-originali.md")
FIFTH_SHA = "509869ba326ee461843df9c835227e6f1c1b476cc64f085a8a874ad2913d3212"
SIXTH = Path("docs/publication/consultazione/2026-12-30-celle.md")
SIXTH_SHA = "0b191ca97839bfaf4a24b659f88360008158189e231487df44ee60531f3d5665"
SEVENTH = Path("docs/publication/consultazione/2026-12-30-vibo.md")
SEVENTH_SHA = "003d692cfce10b24941ae66d99806492beb2266003b69a8173dbf683eff3a3b3"
EIGHTH = Path("docs/publication/consultazione/2026-12-31-monza-ragusa.md")
EIGHTH_SHA = "8e099e394dc94fec02788dac6f86b61542bef5bb2b99a0b6d61fabd13566fa7c"
REVIEW = Path("docs/publication/consultazione/2027-01-02-la-spezia.md")
REVIEW_SHA = "bde8f51eb27088f3068e95314d49c4fe3a8644b4d9a2e85d4d61efbadd5d431a"
RECEIPT = "fc29ec0c82612e1aab720c2422b9ec750dcf35e56b21b7bd249946fd8ce82357"
SIZE = 97723
COUNT = 424
NATIONAL = "3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09"
INDEX = "9979542168bc86255434b5813adc9afc1db81d6de8840666e505d1a68847f8fc"
BASE = "5e9b130d4217fb3b1bb024380bf5588ecec9128428ad8062babaf876c4da6c6a"
ACTIVE = True
FOLDER = "consultazione"
LIMIT = 150_000
ROLES = {"listed": "documented_listing", "applicant": "documented_request"}


def _require(condition):
    if not condition:
        raise ValueError("Unverified documentary consultation")


def authorised():
    """Suspension requires a reviewed change. A missing decision is never an approval."""
    if ACTIVE:
        _require(FIRST.is_file() and not FIRST.is_symlink() and sha256(FIRST.read_bytes()).hexdigest() == FIRST_SHA)
        _require(SECOND.is_file() and not SECOND.is_symlink() and sha256(SECOND.read_bytes()).hexdigest() == SECOND_SHA)
        _require(THIRD.is_file() and not THIRD.is_symlink() and sha256(THIRD.read_bytes()).hexdigest() == THIRD_SHA)
        _require(FOURTH.is_file() and not FOURTH.is_symlink() and sha256(FOURTH.read_bytes()).hexdigest() == FOURTH_SHA)
        _require(FIFTH.is_file() and not FIFTH.is_symlink() and sha256(FIFTH.read_bytes()).hexdigest() == FIFTH_SHA)
        _require(SIXTH.is_file() and not SIXTH.is_symlink() and sha256(SIXTH.read_bytes()).hexdigest() == SIXTH_SHA)
        _require(SEVENTH.is_file() and not SEVENTH.is_symlink() and sha256(SEVENTH.read_bytes()).hexdigest() == SEVENTH_SHA)
        _require(EIGHTH.is_file() and not EIGHTH.is_symlink() and sha256(EIGHTH.read_bytes()).hexdigest() == EIGHTH_SHA)
        _require(REVIEW.is_file() and not REVIEW.is_symlink())
        decision = REVIEW.read_bytes()
        _require(sha256(decision).hexdigest() == REVIEW_SHA and 0 < SIZE <= LIMIT
                 and all(re.fullmatch("[a-f0-9]{64}", digest) and decision.count(digest.encode()) == 1
                         for digest in (RECEIPT, NATIONAL, INDEX, BASE)))
    return ACTIVE


def _sources(national):
    _require(authorised() and presences.fingerprint(national) == NATIONAL)
    return {s["source_key"]: s for s in national["series"]
            if s.get("coverage") == "documentary_only" and s["date_basis"] == "observation"
            and s["population_scope"] in ROLES and re.fullmatch("[a-z0-9-]+", s["source_key"])
            and s["source_url"].startswith("https://prefettura.interno.gov.it/")}


def _origin(source):
    return dict(authority=source["authority_name"], role=source["population_scope"],
                observed_on=source["reference_date"], source_url=source["source_url"])


def _bounds(source, count):
    _require(type(count) is int and 10 <= count <= COUNT)
    residual = source["presences"] - count
    _require(residual == 0 or residual >= 10)
    return {ROLES[source["population_scope"]]: residual} if residual else {}


def _page(source, names):
    key = source["authority_key"]
    title = escape(source["authority_name"])
    day = date.fromisoformat(source["reference_date"]).strftime("%d/%m/%Y")
    url = escape(source["source_url"])
    listed = source["population_scope"] == "listed"
    role = "Elenco delle iscritte" if listed else "Elenco delle richiedenti"
    warning = ("La presenza nell’elenco non attesta un’iscrizione attuale." if listed
               else "Una domanda non attesta un’iscrizione. L’esito non è verificato.")
    link = f'<a href="{url}" rel="noreferrer nofollow">Fonte ufficiale</a>'
    rows = "".join(f'<li><h2>{escape(name)}</h2><p>{title} · {role} · Osservazione del {day}</p>'
                   f'<p>{link}</p></li>\n' for name in names)
    return f"""<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow,noarchive,nosnippet">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; base-uri 'none'; form-action 'none'">
<title>{title} · {role} · Schede documentali</title>
<link rel="stylesheet" href="../../styles.css">
</head>
<body class="document-sheets">
<header><a href="../../#registry/{key}">← Registro della Prefettura</a>
<a href="../../#privacy">Privacy e rettifiche</a></header>
<main>
<p>{title} · White List</p>
<h1>{role}</h1>
<p><strong>{len(names)} schede documentali · Osservazione del {day}</strong></p>
<p>{warning} La data indica quando abbiamo consultato la fonte.
Il collegamento può aprire una versione successiva dell’intero documento.</p>
<p>La selezione è parziale. Le presenze possono riferirsi alla stessa impresa.
Un’assenza non dimostra l’esclusione dall’elenco.</p>
<ol aria-label="Denominazioni nella fonte">
{rows}</ol>
<p><a href="../../#registry/{key}">Torna alle presenze della Prefettura</a> ·
<a href="../../#privacy">Segnala un errore o esercita i tuoi diritti</a></p>
</main></body></html>
""".encode()


def project(raw, national, corporate_name):
    """Apply the exact receipt before parsing. No administrative status may leave this view."""
    _require(type(raw) is bytes and len(raw) == SIZE and sha256(raw).hexdigest() == RECEIPT)
    sources = _sources(national)
    origins = defaultdict(list)
    for key, source in sources.items():
        origins[presences.encode(_origin(source))].append(key)
    obj = json.loads(raw)
    rows = obj["observations"]
    _require(len(rows) == COUNT and raw == presences.encode(dict(
        schema_version=1, observations=sorted(rows, key=presences.encode))))
    groups = defaultdict(list)
    for row in rows:
        name = row["name"]
        form = corporate_name(name)
        _require(form and form[1] == name)
        origin = {k: v for k, v in row.items() if k != "name"}
        key, = origins[presences.encode(origin)]
        groups[key].append(name)
    pages = {}
    for key, names in groups.items():
        _bounds(sources[key], len(names))
        pages[key] = _page(sources[key], names)
        _require(0 < len(pages[key]) <= LIMIT)
    return pages


def _readback(national, pages, corporate_name):
    """Recover the five permitted fields and prove every rendered byte, including links."""
    sources = _sources(national)
    _require(0 < len(pages) <= COUNT // 10 and pages.keys() <= sources.keys())
    rows, counts = [], {}
    for key, body in pages.items():
        _require(0 < len(body) <= LIMIT)
        names = [unescape(value) for value in re.findall(r"<li><h2>([^<]*)</h2>", body.decode())]
        counts[key] = len(names)
        rows.extend(dict(_origin(sources[key]), name=name) for name in names)
    raw = presences.encode(dict(schema_version=1, observations=sorted(rows, key=presences.encode)))
    _require(pages == project(raw, national, corporate_name))
    return counts


def _baseline(national, minimal, index_sha):
    """Derive the pre-release partition and require the complete approved preimage."""
    sources = _sources(national)
    marker = minimal["consultation"]
    _require(index_sha == INDEX and type(marker) is dict and marker.keys() == {"sha256", "counts"}
             and marker["sha256"] == RECEIPT)
    counts = marker["counts"]
    _require(type(counts) is dict and counts.keys() <= sources.keys()
             and all(type(n) is int for n in counts.values()) and sum(counts.values()) == COUNT)
    before = dict(minimal, series=minimal["series"].copy())
    del before["consultation"]
    before["corporate"] -= COUNT
    before["minimal"] += COUNT
    for key, count in counts.items():
        s = sources[key]
        item = minimal["series"][key]
        _require(presences.encode(item["cells"]) == presences.encode(_bounds(s, count)))
        before["series"][key] = dict(item, cells={ROLES[s["population_scope"]]: s["presences"]})
    _require(presences.fingerprint(before) == BASE)
    return before, counts


def validated_partition(national, index, minimal):
    if "consultation" not in minimal:
        return minimal, {}
    return _baseline(national, minimal, presences.fingerprint(index))


def local(root, national, base, index_sha, corporate_name, *, required=False):
    """Rebuild the public counts only from pages present in the validated site."""
    directory = Path(root) / "data" / FOLDER
    _require(not directory.is_symlink())
    if not directory.exists():
        _require(not required)
        return base
    _require(directory.is_dir() and sha256(base).hexdigest() == BASE)
    pages = {}
    for path in directory.iterdir():
        _require(path.is_file() and not path.is_symlink() and path.suffix == ".html"
                 and path.stat().st_size <= LIMIT)
        pages[path.stem] = path.read_bytes()
    counts = _readback(national, pages, corporate_name)
    result = json.loads(base)
    result.update(corporate=result["corporate"] + COUNT, minimal=result["minimal"] - COUNT,
                  consultation=dict(sha256=RECEIPT, counts=counts))
    sources = _sources(national)
    for key, count in counts.items():
        result["series"][key]["cells"] = _bounds(sources[key], count)
    restored, _ = _baseline(national, result, index_sha)
    _require(presences.encode(restored) == base)
    return presences.encode(result)


def paths(minimal):
    return [f"data/{FOLDER}/{key}.html" for key in sorted(minimal.get("consultation", {}).get("counts", {}))]


def online(national, minimal, index_sha, corporate_name, read):
    """Validate all linked publisher-hosted documents and return the original ledger."""
    if "consultation" not in minimal:
        return presences.encode(minimal)
    base, counts = _baseline(national, minimal, index_sha)
    pages = {Path(path).stem: read(path, LIMIT) for path in paths(minimal)}
    _require(_readback(national, pages, corporate_name) == counts)
    return presences.encode(base)
