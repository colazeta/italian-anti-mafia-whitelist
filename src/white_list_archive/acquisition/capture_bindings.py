"""Finite source-series enrolment before a parser or release exists.

The signed-off population labels are independent of any edition, interpretation
or decision to publish. Never convert or amend an existing discovery capture.
"""
from __future__ import annotations

import csv
import json
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.parse import urlsplit
from uuid import UUID

from .dec03_landing_review import MAX_ATTACHMENT, MAX_HTML, _Anchors, _population_label

BINDINGS = Path("data/source_registry/reviewed_capture_bindings.json")
_HOST = "prefettura.interno.gov.it"
_REVIEW = re.compile(r"https://github\.com/colazeta/italian-anti-mafia-whitelist/actions/runs/[1-9][0-9]*/job/[1-9][0-9]*")
_FIELDS = {"authority_key", "source_key", "population_scope", "landing_url", "url",
           "sha256", "byte_size", "review_url"}
_FILE = re.compile(r"/sites/default/files/[0-9]+/20[0-9]{2}-(?:0[1-9]|1[0-2])/"
                   r"(?:[a-zA-Z0-9_.-]|%20)+\.(?:pdf|xlsx?|docx?|ods)", re.I)
_HTML = {"text/html", "application/xhtml+xml"}


# Reuse the exact size exception already reviewed for discovery. Never increase
# the global limit or apply it to a new version, URL, role or MIME type.
TERAMO_LISTED_URL = "https://prefettura.interno.gov.it/sites/default/files/83/2026-12/elenco-dei-fornitori_0.pdf"
TERAMO_LISTED_SHA256 = "de0cc88bb21704dca4ba0fde3f0012483271377a3c23a02920f683f1cf4799b5"
TERAMO_LISTED_BYTES = 2_607_559

def _within_bound(row):
    return row['byte_size'] <= MAX_ATTACHMENT or (
        row['authority_key'] == 'teramo' and row['source_key'] == 'teramo-listed'
        and row['population_scope'] == 'listed' and row['url'] == TERAMO_LISTED_URL
        and row['sha256'] == TERAMO_LISTED_SHA256 and row['byte_size'] == TERAMO_LISTED_BYTES)


def _official(url):
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and parsed.netloc == _HOST and
            url == "https://" + _HOST + parsed.path and ".." not in parsed.path
            and not re.search(r"[\\\s\x00-\x1f\x7f]", url))


# These two complete PDFs expressly combine L190 and DL74. Their file names
# and population labels cannot establish an ordinary-only register.
MIXED_REGGIO = frozenset({
    '38ed86dec9852fb1d70fd59a57a36da140515af894b4433f1ecb0cd075bb58a2',
    'e2779f5876c3523e32be3b456a8e34391190aac5bfc296ac55d2ebafc1699eba',
})


def _validate_pair(robot, pair):
    if (_HOST not in robot["allowed_hosts"] or len(pair) != 2
            or {r["population_scope"] for r in pair} != {"listed", "applicant"}):
        raise ValueError("Expected a complete standalone acquisition pair")
    for row in pair:
        if row.get('sha256') in MIXED_REGGIO:
            raise ValueError('Mixed ordinary and reconstruction regimes require separate review')
        page, url = row["landing_url"], row["url"]
        if (row["authority_key"] != robot["authority_key"] or page not in robot["landing_pages"]
                or not _official(page) or not _official(url)):
            raise ValueError("Unreviewed acquisition origin")
        prefix = re.match(r"^/it/prefetture/[a-z0-9-]+/", urlsplit(page).path)
        path = urlsplit(url).path
        if not prefix:
            raise ValueError("Missing territorial context")
        if url in robot["landing_pages"]:
            if not path.startswith(prefix[0]) or row["byte_size"] > MAX_HTML:
                raise ValueError("Unexpected HTML source page")
        elif (not _FILE.fullmatch(path) or (path.lower().endswith(".ods") and
              (robot["authority_key"] != "oristano" or not path.startswith("/sites/default/files/69/")))):
            raise ValueError("Unexpected attachment route")


def _retired(robot, pair, pilot):
    """The ordinary publisher takes over the complete pair, including later URLs."""
    owner = robot["authority_key"]
    expected = {(pin["source_key"], pin["population_scope"]) for pin in pair}
    keys = {key for key, _ in expected}
    active = {(r["source_key"], r["population_scope"]) for r in robot["sources"]
              if r["source_key"] in keys}
    matches = [r for r in pilot if r["source_key"] in keys]
    if not matches and not robot["sources"] and robot["population_mapping_reviewed"] is False:
        return False
    registers = {r["register_key"] for r in matches}
    if (robot["population_mapping_reviewed"] is not True or active != expected
            or len(matches) != 2 or {r["authority_key"] for r in matches} != {owner}
            or {(r["source_key"],r["population_scope"]) for r in matches} != expected
            or len(registers) != 1
            or not registers <= {owner+"-ordinary", owner+"-provincial", owner+"-white-list"}):
        raise ValueError("Incompatible acquisition and publication scopes")
    return True


def _needs_capture(robot, pair, pilot):
    """Only explicit two-sided successors can coexist with an approved pair."""
    retired = _retired(robot, pair, pilot)
    if not any("replaces_sha256" in row for row in pair):
        return not retired
    if not retired or len(robot["sources"]) != 2:
        raise ValueError("A successor requires two selected single-file series")
    active = {s["source_key"]: s for s in robot["sources"]}
    baseline = {s["source_key"]: s for s in pilot if s["source_key"] in active}
    for row in pair:
        old = row.get("replaces_sha256")
        if (not isinstance(old, str) or not re.fullmatch("[0-9a-f]{64}", old)
                or row["sha256"] == old or row["url"] in robot["landing_pages"]):
            raise ValueError("Invalid replacement pin")
        key = row["source_key"]
        current = baseline[key]
        if (current.get("resources") or current.get("sha256") != active[key]["approved_sha256"]
                or current.get("resource_url") != active[key]["url"]
                or row["landing_url"] != current["source_page_url"]):
            raise ValueError("Successor baseline or page mismatch")
    # Retire together as soon as either predecessor changes. Never enrol
    # yesterday's attachment as a successor to a later selection.
    if not all(active[r["source_key"]]["approved_sha256"] == r["replaces_sha256"] for r in pair):
        return False
    if any(r["url"] == s["url"] or r["sha256"] == s["approved_sha256"]
           for r in pair for s in robot["sources"]):
        raise ValueError("Replacement must be distinct from both selected originals")
    return True


def _scope_matches(registered, row):
    if registered["sector_scope"] == "all":
        return True
    # The existing Cagliari applicant series describes the requested sectors.
    # It stays attached to that exact inventory entry and its selected predecessor.
    return (registered["sector_scope"] == "requested_sectors"
            and row["authority_key"] == "cagliari" and row["source_key"] == "cagliari-applicants"
            and row["population_scope"] == "applicant" and "replaces_sha256" in row
            and registered["series_url"] == row["landing_url"])


def enrol(catalog, root=Path(".")):
    """Attach reviewed acquisition pins in memory, leaving publication config untouched."""
    path = root / BINDINGS
    if path.is_symlink():
        raise ValueError("Invalid acquisition review path")
    if not path.exists():
        return catalog
    data = json.loads(path.read_bytes())
    if (not isinstance(data, dict) or set(data) != {"schema_version", "bindings"}
            or type(data["schema_version"]) is not int or data["schema_version"] != 1
            or type(data["bindings"]) is not list):
        raise ValueError("Invalid acquisition review")
    def rows(name):
        with (path.parent / name).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))
    verified = {(r["authority_key"],r["landing_url"]) for r in rows("verified_primary_pages.csv")
                if r["verification_status"] == "verified"}
    series = rows("source_series_inventory.csv")
    authorities = {key for key, _ in verified}
    inventory = {r["source_series_key"]: r for r in series}
    if len(inventory) != len(series):
        raise ValueError("Ambiguous acquisition inventory")
    by_authority = {r["authority_key"]: r for r in catalog["robots"]}
    pilot_path = root / "data/publication/multi_prefecture_pilot.json"
    pilot = json.loads(pilot_path.read_bytes())["sources"] if pilot_path.exists() else []
    existing = [(r["authority_key"],s) for r in by_authority.values() for s in r["sources"]]
    keys, urls = set(), set()
    hashes, groups = set(), {}
    for row in data["bindings"]:
        if (not isinstance(row, dict) or set(row) not in (_FIELDS, _FIELDS | {"replaces_sha256"})
                or any(not isinstance(row[k],str) for k in _FIELDS - {"byte_size"})
                or type(row["byte_size"]) is not int or row["byte_size"] <= 0 or not _within_bound(row)
                or not _REVIEW.fullmatch(row["review_url"]) or not re.fullmatch("[a-f0-9]{64}",row["sha256"])
                or not re.fullmatch("[a-z0-9][a-z0-9_-]{0,119}", row["source_key"])):
            raise ValueError("Invalid acquisition binding")
        key, authority = row["source_key"], row["authority_key"]
        registered = inventory.get(key)
        if (not registered or authority not in by_authority or registered["authority_key"] != authority
                or registered["population_scope"] != row["population_scope"]
                or not _scope_matches(registered, row) or registered["regime_code"] != "WL-REGIME-L190-2012"
                or authority not in authorities
                or ((authority,row["landing_url"]) not in verified
                    and row["landing_url"] != registered["series_url"])):
            raise ValueError("Unverified authority or population")
        if any((s["source_key"] == key or s["url"] == row["url"])
               and (owner != authority or s["source_key"] != key) for owner, s in existing):
            raise ValueError("Acquisition collision with another source")
        if key in keys or row["url"] in urls or row["sha256"] in hashes:
            raise ValueError("Duplicate or shared acquisition binding")
        keys.add(key)
        urls.add(row["url"])
        hashes.add(row["sha256"])
        groups.setdefault(authority,[]).append(row)
    intake = {}
    for authority, pair in groups.items():
        robot = by_authority[authority]
        _validate_pair(robot, pair)
        if _needs_capture(robot, pair, pilot):
            intake[authority] = pair
    return dict(catalog, robots=[dict(r, capture_bindings=intake[r["authority_key"]])
                if r["authority_key"] in intake else r for r in catalog["robots"]])


def reviewed_label(authority, normal):
    # Exact visible attachment labels on the reviewed White List landing pages.
    # These are documentary role clues only, not edition or population approval.
    if (authority, normal) == (
            'treviso', 'elenco delle imprese in attesa di iscrizione nella white list'):
        return 'applicant'
    if (authority, normal) == (
            'siena', 'elenco dei fornitori, prestatori di servizi ed esecutori di lavori '
                     'non soggetti a tentativo di infiltrazione mafiosa'):
        return 'listed'
    if (authority, normal) in {('latina', 'elenco generale dei fornitori'),
                                ('teramo', 'elenco dei fornitori')}:
        return 'listed'
    return None


def _role(text, authority=None):
    if authority == 'reggio-emilia' and 'ricostruzione' in text.casefold():
        return None
    if re.search(r"\.(?:pdf|docx?|xlsx?|ods|zip)\b|\b(?:modul[oi]|facsimile|come iscriversi|domanda di iscrizione)\b",text):
        return None
    return reviewed_label(authority, text) or _population_label(re.sub(r"\bhanno richiesto (?:la |l[’']?)?iscrizione\b", "richiedenti", text))


class _Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.titles = []
        self.table = False
        self.title = None

    def handle_starttag(self, tag, attrs):
        if tag == 'h1':
            self.title = []
        if tag == 'table':
            self.table = True

    def handle_endtag(self, tag):
        if tag == 'h1' and self.title is not None:
            self.titles.append(' '.join(' '.join(self.title).casefold().split()))
            self.title = None

    def handle_data(self, data):
        if self.title is not None:
            self.title.append(data)


def linked_documents(robot, body, page, docs):
    """Match only unambiguous human-labelled links on current official pages."""
    targets = {r["url"]:r["population_scope"] for r in robot.get("capture_bindings",[]) if r["url"] in docs}
    if not targets or page not in robot["landing_pages"] or len(body) > MAX_HTML:
        return set()
    for pin in robot.get("capture_bindings", []):
        if "replaces_sha256" in pin and pin["landing_url"] != page:
            targets.pop(pin["url"], None)
    parser = _Anchors(page, targets)
    try:
        parser.feed(body.decode("utf-8"))
        parser.close()
    except ValueError:
        return set()
    if parser.current is not None:
        return set()
    successors = {p["url"] for p in robot.get("capture_bindings", []) if "replaces_sha256" in p}
    return {url for url, labels in parser.labels.items()
            if (url not in successors or len(labels) == 1)
            and {_role(v, robot["authority_key"]) for v in labels} == {targets[url]}}


def eligible(row, previous, response, sha, linked, html):
    """Match both the old discovery and a fresh direct HTTP response to the pin."""
    if (not row or previous.get("authority_key") != row["authority_key"]
            or response["status"] != 200 or response["resolved_url"] != row["url"]
            or len(response["body"]) != row["byte_size"] or sha != row["sha256"]
            or (not html and row["url"] not in linked)):
        return False
    mime = response["content_type"].split(";")[0].strip().lower()
    if row["byte_size"] > MAX_ATTACHMENT and (not _within_bound(row) or mime != "application/pdf"):
        return False
    if not mime or (mime in _HTML) != html:
        return False
    if html:
        page = _Page()
        try:
            page.feed(response["body"].decode("utf-8"))
            page.close()
        except ValueError:
            return False
        if not page.table or len(page.titles) != 1 or _role(page.titles[0]) != row["population_scope"]:
            return False
    old = previous["resources"].get(row["url"],{})
    for capture in old.get("capture_history",[]):
        if (capture.get("source_key") == row["authority_key"]+"-robot-discovery"
                and capture.get("sha256") == sha and capture.get("http_status") == 200
                and capture.get("byte_size") == row["byte_size"] and capture.get("captured_at")
                and (capture.get("content_type") or "").split(";")[0].strip().lower() == mime):
            try:
                if str(UUID(capture["capture_id"])) == capture["capture_id"]:
                    return True
            except (ValueError,AttributeError,KeyError,TypeError):
                continue
    return False
