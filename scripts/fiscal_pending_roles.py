"""Recheck archived HTML links for four unresolved applicant sources. Never follow them."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from html.parser import HTMLParser
import json
import logging
import os
import re
from urllib.parse import urldefrag, urljoin, urlsplit

from white_list_archive.acquisition import prefecture_robots as robots
from white_list_archive.acquisition.capture_bindings import _role
from white_list_archive.acquisition.dec03_landing_review import (
    HOST, MAX_ANCHORS, MAX_HTML, MAX_LABEL, _read,
)


# Two independent successful observations per route. Never reuse the unsuccessful
# Nuoro observation in the 29 December index as a receipt for the 28th.
_BASE = "9135ea0765bf417b1adc0c81efc554b59d288c33"
_HISTORY = "a0fbefb8276fd1eb502f3fe4c0656c6615c9e3e9"
_CHECK = "506e681e4b7ac85ac57ede4c2845612c982216d1"
_INDICES = {
    _BASE: "ccc80a99fc7abd4a14bbc5884ce508794b52f420ba471f048c1ede85a8e0b9fd",
    _HISTORY: "daebc9d16cb9aab0a3f6a2c07233de0fde58d8373486067af9d30e81cdfe27f4",
    _CHECK: "5c624fdb96f811e5b7fd040bca948367d99b54069cea0dbc1f38a22256b66d43",
}
_PAGES = {
    "isernia": (
        ("evidenza/white-list", 107283,
         "0e45a1f3c8aaf37de0b6a91d8ff2a9eb041bdf182052e51c28cbbfa20516bf45",
         "21fd71a23d794109a2dcbbced36112f1bc8edb71110516bd70ee90136da2422e"),
        ("elenco-imprese-iscritte", 77091,
         "f197febd7837d41f0a71cd2149e7f7c727059fe6490e42714e7ede3edec5f8fc",
         "1b754a99a0d0baeecf8a967a37a3799059f22b2099d76ce7f7c99ebc380fd0af"),
        ("white-list-procedura-e-modelli", 91986,
         "da22ec36d6e56056c5d3789fd896c0b6e1f3251d141353028f784b5851131281",
         "c298af37df4d265afe5056b5c6e2cf38e3fc60a4aa7fe4b152ba05b58651fbfb"),
    ),
    "nuoro": (
        ("evidenza/white-list", 102476,
         "fa6b2937162cbd7e2f91df32c4cd6814b2001e66ff3140bb3eeb1c728d0058ef",
         "b0c1fc9c4e30ab5b778d922e19bb187147e1620814d781f03bf66dc391cb1cfa"),
        ("white-list-elenco-imprese-iscritte", 75364,
         "e86295316f922173152a4903df67507826130f4b5eefb2cbee8244401ec8cd0b",
         "01af40a423d07ee8477f11271032be214b1a715486ab47140f56d4b0bac59c9f"),
    ),
    "rimini": (
        ("evidenza/white-list", 142189,
         "15ba6e9be111afdeeb0491e3868895a8a0b66edd9ba1dca5d83090b56caf67a5",
         "bc69cf87416434729c8a19afef800f25fe4ea71e67aa978970657c9ce0fdece3"),
    ),
    # Only the confirmed destination of the stable alias, once per observation.
    "vercelli": (
        ("evidenza/aggiornamento-wl-21-dicembre-2026", 152786,
         "14e77a756cf66e70948a3ac67a21ca921aeb4bd9334be14db2e261980f911626",
         "7d4035af7e7a8301633802915cc70f9c13b222d448550d4bd2652eb22e6dd57e"),
    ),
}
_DIRECTORIES = {"isernia": "11", "nuoro": "68", "rimini": "73", "vercelli": "15"}
_REFUSED = HOST + "/it/prefetture/isernia/elenco-imprese-richiedenti-iscrizione"
_LEGACY = {
    "https://www1.prefettura.it/isernia/contenuti/White_list_elenco_imprese_richiedenti_iscrizione-155611.htm",
    "https://www1.prefettura.it/nuoro/contenuti/Elenco_imprese_richiedenti_iscrizione_white_list-167126.htm",
}
# The reviewed PDFs stay metadata-only. Their byte receipts are not HTML reads.
_DOCUMENTS = {
    "isernia": ("2026-11/elenco_ditte_iscritte_alla_w-25.11.2026.pdf",
                "5f4272d304079c9cb81dce645aa8e0ff95e564f08c31a11fe476ccb8612dd57b"),
    "nuoro": ("2026-12/07.12.2026-white-list-elenco-iscritti-da-pubblicare-copia.pdf",
              "754182a24938755c9f552d95e4abce6d5d983b485e0d9c8c2bef659368daa17c"),
    "rimini": ("2026-05/white-list-elenco-aprile-2026_0.pdf",
               "f87ace18361a4e2b00565eb6fb0c36c4928c5f6fa115ea5706c09f0db33bf2b8"),
    "vercelli": ("2026-12/aggiornamento-w.l-al-21-dicembre-2026.pdf",
                 "33862dbee87e6855998f05520cfe268b46661dc1144e6971ae11872a23898e43"),
}


def _base(key):
    return HOST + "/it/prefetture/" + key + "/"


def _directory(key):
    return HOST + "/sites/default/files/" + _DIRECTORIES[key] + "/"


def verify_index(revision, raw):
    """Offline preflight on an exact public state.json. Never called by the store reader."""
    from white_list_archive.acquisition import rotating_coverage as rotation
    if sha256(raw).hexdigest() != _INDICES.get(revision):
        raise ValueError("Unexpected capture index")
    state = json.loads(raw)["robots"]
    result = {}
    for key, pages in _PAGES.items():
        if revision == _HISTORY and key != "nuoro":
            continue
        report = state[key]
        start = rotation.transform._capture_timestamp_utc(report["checked_at"])
        if revision == _CHECK and key == "nuoro":
            if (report["status"] != "partial" or len(report["errors"]) != 2
                    or {e["url"] for e in report["errors"] if e["http_status"] == 403}
                    != {_base(key) + page[0] for page in pages}):
                raise ValueError("Unexpected incomplete control")
            result[key] = {"receipts": 0, "forbidden": 2, "pdf_receipts": 0}
            continue
        if (report["authority_key"] != key or report["status"] != "changed" or not start
                or report["checked_at"] != report["last_successful_check_at"]
                or report["pending_urls"] or report["errors"]):
            raise ValueError("Incomplete control")
        for path, size, before, after in pages:
            url = _base(key) + path
            item = rotation._entry(report, url, "landing", start)
            digest = before if revision == _BASE else after
            if not item or (item["state"]["sha256"], item["state"]["byte_size"]) != (digest, size):
                raise ValueError("Page receipt mismatch")
            if key == "vercelli":
                alias = _base(key) + "evidenza/white-list"
                resource = report["resources"][alias]
                if (not robots.vercelli_landing(key, alias, url)
                        or resource["resolved_url"] != url or resource["sha256"] != digest
                        or resource["last_checked_at"] != report["checked_at"]):
                    raise ValueError("Unverified alias")
        relative, digest = _DOCUMENTS[key]
        url = _directory(key) + relative
        item = rotation._entry(report, url, "candidate", start)
        if not item or item["state"]["sha256"] != digest or url not in report["discovered_documents"]:
            raise ValueError("Reviewed PDF receipt mismatch")
        result[key] = {"receipts": len(pages), "forbidden": 0, "pdf_receipts": 1}
    return result


class _Links(HTMLParser):
    """Collect labels independently of the robot's discovery vocabulary."""
    def __init__(self):
        super().__init__()
        self.links = []
        self.href = None
        self.blocked = []

    def handle_starttag(self, tag, attrs):
        if tag in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
                   "meta", "param", "source", "track", "wbr"}:
            if tag == "base" and "href" in dict(attrs):
                raise ValueError("Unsupported base")
            return
        if (self.blocked or tag in {"script", "style", "template", "noscript", "textarea"}
                or "hidden" in dict(attrs) or dict(attrs).get("aria-hidden") == "true"):
            self.blocked.append(tag)
            return
        if tag == "a":
            if (self.href is not None or len(self.links) >= MAX_ANCHORS
                    or sum(k == "href" for k, _ in attrs) > 1):
                raise ValueError("Ambiguous anchors")
            self.href = dict(attrs).get("href") or ""
            self.label = ""

    def handle_data(self, data):
        if self.href is not None and not self.blocked:
            self.label += data
            if len(self.label) > MAX_LABEL:
                raise ValueError("Oversize anchor label")

    def handle_endtag(self, tag):
        if self.blocked:
            if tag == self.blocked[-1]:
                self.blocked.pop()
        elif tag == "a" and self.href is not None:
            self.links.append((self.href.strip(), " ".join(self.label.casefold().split())))
            self.href = None


_SIGNAL = re.compile(r"\b(?:richiedent[ie]|domand[ae]|istanz[ae]|richiest[ae]|in attesa|hanno richiesto)\b")
_FORM = re.compile(r"\b(?:modul\w*|modell[io]|procedur\w*|presentare|inviare|portale|istruzion\w*|fac.?simile)\b")
_HOLD = re.compile(r"\b(?:iscritt[ei]|aggiornament\w*|rinnov\w*|settore|nessun\w*|non|assen[zt]\w*)\b")
_LIST = re.compile(r"\b(?:elenco|elenchi|lista|registro)\b")
_SCOPE = re.compile(r"\b(?:iscrizion[ei]|white[ -]?list)\b")
_WAITING = re.compile(r"\b(?:in attesa di (?:prima )?iscrizione|(?:domande|istanze) di prima iscrizione)\b")


def _label(key, label):
    if not label:
        return "unlabelled"
    if _FORM.search(label):
        return "procedure"
    if _SIGNAL.search(label):
        if (_LIST.search(label) and _SCOPE.search(label) and not _HOLD.search(label)
                and not re.search(r"\.(?:pdf|xlsx?|docx?|ods|csv|zip)\b", label)
                and (_role(label, key) == "applicant" or _WAITING.search(label))):
            return "applicant_hint"
        return "ambiguous"
    if re.search(r"\bsez(?:ion[ei])?\b", label):
        return "section"
    return "listing_hint" if _role(label, key) == "listed" else "other"


def _scan(key, page, raw):
    links = _Links()
    links.feed(raw.decode("utf-8-sig"))
    links.close()
    if links.href is not None or links.blocked or not links.links:
        raise ValueError("Incomplete anchors")
    documents, pages, _ = robots.discover_links(raw, page, [urlsplit(HOST).hostname], key)
    labels = []
    outside, legacy = set(), set()
    for href, label in links.links:
        if not href or href.startswith("#"):
            continue
        target = urldefrag(urljoin(page, href))[0]
        route = urlsplit(target)
        if route.scheme not in {"https", "http"}:
            continue
        if target in _LEGACY:
            legacy.add(target)
        if (not target.startswith((_base(key), _directory(key)))
                or route.query or re.search(r"[%\\\s]|(?:^|/)\.{1,2}(?:/|$)", route.path)):
            if _label(key, label) == "applicant_hint":
                outside.add(target)
            continue
        labels.append((target, label))
    return labels, set(documents) | set(pages), outside, legacy


def _sample(store, key, index):
    labels = defaultdict(set)
    found, outside, legacy = set(), set(), set()
    pages = _PAGES[key]
    revision = _BASE if index == 0 else (_HISTORY if key == "nuoro" else _CHECK)
    stats = dict(revision=revision, historical_only=revision != _CHECK, pages=len(pages),
                 verified=0, parsed=0, targets=None)
    for path, size, *digests in pages:
        try:
            raw = _read(store, digests[index], size, MAX_HTML)
            stats["verified"] += 1
            entries, discovered, external, older = _scan(key, _base(key) + path, raw)
            for url, text in entries:
                labels[url].add(text)
            found.update(discovered)
            outside.update(external)
            legacy.update(older)
            stats["parsed"] += 1
        except (Exception, SystemExit):
            # Do not expose malformed content, provider exceptions or addresses.
            continue
    if stats["parsed"] != len(pages):
        return stats, None
    kinds = {}
    for url, texts in labels.items():
        signals = {_label(key, text) for text in texts}
        distinct = len(signals) == 1 and not (
            "applicant_hint" in signals and (len(texts) != 1 or robots.EXCLUDE.search(url)))
        kinds[url] = next(iter(signals)) if distinct else "ambiguous"
    hints = {url for url, kind in kinds.items() if kind == "applicant_hint"}
    stats.update(targets=len(labels), categories=dict(Counter(kinds.values())),
                 outside_discovery=len(hints - found), outside_scope_labels=len(outside),
                 reviewed_pdf_linked=(_directory(key) + _DOCUMENTS[key][0]) in labels,
                 denied_route_linked=_REFUSED in labels, legacy_links=len(legacy),
                 path_clues_without_label=sum("richiedent" in url.casefold() and not any(texts)
                                               for url, texts in labels.items()))
    return stats, (labels, hints)


def _review(store, key):
    before, first = _sample(store, key, 0)
    after, second = _sample(store, key, 1)
    changes = None
    if first is not None and second is not None:
        left, earlier = first
        right, later = second
        changes = dict(added_targets=len(right.keys() - left.keys()), removed_targets=len(left.keys() - right.keys()),
                       relabelled_targets=sum(left[k] != right[k] for k in left.keys() & right.keys()),
                       new_applicant_hints=len(later - earlier), missing_applicant_hints=len(earlier - later))
    return dict(baseline=before, comparison=after, changes=changes,
                check_29_december="two_http_403" if key == "nuoro" else "archived",
                applicant_population="unresolved")


def run(store):
    """Read fourteen fixed HTML objects once. No original, label or target leaves this call."""
    prior = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            return {"authorities": {key: _review(store, key) for key in _PAGES},
                    "check_revision": _CHECK, "approvals": 0, "publications": 0, "archive_writes": 0}
    finally:
        logging.disable(prior)


def _complete(report):
    """Cover both terms without silently counting an old capture as current."""
    if (report.get("check_revision") != _CHECK or report["authorities"].keys() != _PAGES.keys()
            or any(report[k] != 0 for k in ("approvals", "publications", "archive_writes"))):
        return False
    for area, pages in _PAGES.items():
        review = report["authorities"][area]
        if review["changes"] is None or review["applicant_population"] != "unresolved":
            return False
        for label, rev in (("baseline", _BASE), ("comparison", _HISTORY if area == "nuoro" else _CHECK)):
            stats = review[label]
            if not (stats["revision"] == rev and stats["historical_only"] is (rev != _CHECK)
                    and stats["verified"] == stats["parsed"] == stats["pages"] == len(pages)
                    and stats["targets"] is not None):
                return False
    return True


def _inspected(report):
    """Measure evidence, including negative findings. Do not equate agreement with approval."""
    if (report["population_complete"] is not False or report["source_edition_approved"] is not False
            or any(report[k] != 0 for k in ("publications", "postgresql_writes", "archive_writes"))):
        return False
    for k, field in (("selected", "selected_pair_crosschecked"), ("candidate", "separate_column_profiles")):
        pair = report[k]
        if (pair["landing_verified"] is not True or not pair["comparison"]
                or type(pair["comparison"][field]) is not bool
                or any(pair[r]["pdf_verified"] is not True or pair[r]["inspected"] is not True
                       for r in ("listed", "applicant"))):
            return False
    return True


def main():
    """Only explicit main pushes in the existing protected job may open the evidence store."""
    from pathlib import Path
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    import fiscal_parma_population
    import review_current_holds

    marker = "[population-links]"
    repo = "colazeta/italian-anti-mafia-whitelist"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        try:
            if os.environ.get("GITHUB_REPOSITORY") != repo or not review_current_holds._trusted(marker):
                return 1
            event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
            if (event["repository"]["full_name"] != repo or event["ref"] != "refs/heads/main"
                    or event["after"] != os.environ["GITHUB_SHA"]
                    or event["head_commit"]["message"].split().count(marker) != 1):
                return 1
            with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
                cfg = StoreConfig.from_env()
                store = EvidenceStore(client_for(cfg), cfg)
        except (Exception, SystemExit):
            print("population_links unavailable")
            return 1
        failed = False
        for label, method, check in (("pending_role_evidence", run, _complete),
                                     ("parma_population", fiscal_parma_population.run, _inspected)):
            try:
                with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
                    report = method(store)
                    message = json.dumps(report, sort_keys=True)
                    if len(message) > 12000:
                        raise ValueError
                    ok = check(report)
                print(label, message)
                failed |= not ok
            except (Exception, SystemExit):
                print(label, "unavailable")
                failed = True
        return int(failed)
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    import sys
    raise SystemExit(main() if not sys.argv[1:] else 1)
