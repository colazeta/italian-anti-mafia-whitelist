"""Bounded read-only discovery of Sondrio's two institution-labelled links.

No external request, private target disclosure, edition approval or publication.
"""
from collections import defaultdict
from html.parser import HTMLParser
import json
import re
from urllib.parse import urljoin, urlsplit

from white_list_archive.acquisition.dec03_landing_review import (
    MAX_ANCHORS, MAX_HTML, MAX_LABEL, _read,
)
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

BASE = "https://prefettura.interno.gov.it/it/prefetture/sondrio/evidenza/white-list"
ROBOT_REVISION = "b78d66562504a2907a221a39eaf475c12e708799"
PIN = ("96deaf85d8fbaf0193b5f240d4d604f21e822fa03fd43be7d8421c50498be6a2", 120208)
LABELS = {
    "elenco ditte richiedenti iscrizioni": "applicant",
    "elenco ditte richiedenti iscrizione": "applicant",
    "elenco ditte iscritte alla white list della prefettura di sondrio": "listed",
}


_PUBLIC_SLUG_TOKENS = frozenset({
    "white", "list", "whitelist", "wl", "elenco", "elenchi", "ditte", "imprese",
    "iscritte", "iscritti", "richiedenti", "richiedente", "richieste", "richiesta",
    "iscrizione", "iscrizioni", "alla", "alla", "della", "delle", "dei", "di",
    "da", "in", "che", "hanno", "richiesto", "prefettura", "sondrio",
})


def _public_slug(value, *, legacy=False):
    tokens = re.split(r"[-_]", value.casefold())
    if legacy and tokens and re.fullmatch(r"[0-9]{1,10}", tokens[-1]):
        tokens.pop()  # Legacy public content ID, not an arbitrary path token.
    return bool(tokens and all(t in _PUBLIC_SLUG_TOKENS for t in tokens))


def _target(href):
    # Reject ambiguous, credentialed and query/fragment-bearing links from
    # public diagnostics. Even a public authority can link a private portal.
    if not href or any(c.isspace() or ord(c) < 32 for c in href) or "\\" in href:
        return "unresolved", None, None
    try:
        url = urljoin(BASE, href)
        p = urlsplit(url)
        if p.scheme not in {"https", "http"} or not p.hostname:
            return "non_web", None, None
        if p.username or p.password or p.query or p.fragment or p.port is not None:
            return "restricted_or_ambiguous", None, url
        if p.hostname == "prefettura.interno.gov.it" and re.fullmatch(
                r"/it/prefetture/sondrio/[a-z0-9-]+(?:/[a-z0-9-]+)*", p.path):
            if _public_slug(p.path.rsplit("/", 1)[-1]) and "/" not in p.path.removeprefix("/it/prefetture/sondrio/"):
                return "official_page_candidate", url, url
        if p.hostname in {"prefettura.it", "www.prefettura.it"} and re.fullmatch(
                r"/sondrio/contenuti/[A-Za-z0-9_-]+\.htm", p.path):
            if _public_slug(p.path.rsplit("/", 1)[-1][:-4], legacy=True):
                return "legacy_official_page_candidate", url, url
        if p.hostname in {"prefettura.interno.gov.it", "prefettura.it", "www.prefettura.it"}:
            return "other_official_target_review_required", None, url
        return "external_target_review_required", None, url
    except ValueError:
        return "unresolved", None, None


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active = False
        self.href = None
        self.parts = []
        self.length = 0
        self.hidden = 0
        self.count = 0
        self.matches = defaultdict(list)

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if self.hidden or tag != "a":
            return
        if self.active:
            raise ValueError("Nested anchor")
        self.count += 1
        if self.count > MAX_ANCHORS:
            raise ValueError("HTML anchor bound")
        self.active = True
        self.href = dict(attrs).get("href")
        self.parts = []
        self.length = 0

    def handle_data(self, data):
        if self.active and not self.hidden:
            self.length += len(data)
            if self.length > MAX_LABEL:
                raise ValueError("HTML label bound")
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        if tag != "a" or not self.active or self.hidden:
            return
        label = " ".join(" ".join(self.parts).casefold().split()).rstrip(".")
        role = LABELS.get(label)
        if role:
            self.matches[role].append(_target(self.href))
        self.active = False
        self.href = None
        self.parts = []


def profile(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_HTML:
        raise ValueError("Bounded HTML required")
    if not raw.lstrip().lower().startswith((b"<!doctype html", b"<html")):
        raise ValueError("Archived HTML expected")
    parser = _Links()
    parser.feed(raw.decode("utf-8", errors="strict"))
    parser.close()
    if parser.active or parser.hidden:
        raise ValueError("Unclosed HTML anchor or hidden block")
    roles = {}
    identities = {}
    for role in ("listed", "applicant"):
        rows = parser.matches[role]
        ids = {identity for _, _, identity in rows if identity is not None}
        identities[role] = ids
        safe = sorted({url for _, url, _ in rows if url is not None})
        # Only known, non-query, authority-specific public page URLs may leave
        # the protected reader. Unknown external targets and labels never do.
        roles[role] = {
            "exact_role_label_anchors": len(rows),
            "distinct_resolved_targets": len(ids),
            "target_classes": {kind: sum(row[0] == kind for row in rows)
                               for kind in sorted({row[0] for row in rows})},
            "official_page_candidates": safe,
            "population": "UNRESOLVED_REQUIRES_REVIEW",
        }
    return {
        "roles": roles,
        "shared_role_targets": len(identities["listed"] & identities["applicant"]),
        "population_complete": False,
        "official_edition_date_approved": False,
        "privacy_approved": False,
    }


def audit(store, pin=PIN):
    out = {
        "scope": "sondrio_exact_dec07_landing_link_discovery",
        "robot_revision": ROBOT_REVISION, "original_sha256": pin[0],
        "expected_bytes": pin[1], "original_verified": False,
        "review_only": True, "population_complete": False,
        "source_edition_approved": False, "public_release_eligible": False,
        "privacy_approved": False, "postgresql_writes": 0, "public_promotions": 0,
    }
    try:
        raw = _read(store, *pin, MAX_HTML)
        out["original_verified"] = True
        out.update(profile(raw))
    except Exception as exc:
        out["review_code"] = "source_review_incomplete"
        out["error_type"] = type(exc).__name__
    return out


def main():
    try:
        config = StoreConfig.from_env()
        report = audit(EvidenceStore(client_for(config), config))
    except Exception:
        # Configuration/provider errors must not emit locations or credentials.
        report = {
            "scope": "sondrio_exact_dec07_landing_link_discovery",
            "robot_revision": ROBOT_REVISION, "original_sha256": PIN[0],
            "expected_bytes": PIN[1], "original_verified": False,
            "review_only": True, "population_complete": False,
            "source_edition_approved": False, "privacy_approved": False,
            "public_release_eligible": False, "postgresql_writes": 0,
            "public_promotions": 0, "review_code": "protected_source_read_unavailable",
        }
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
