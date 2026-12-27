"""Finite read-only review of exact current Chieti DOCs and Oristano HTML.

No publication, date approval, source writes or new acquisition. All outputs
are aggregate diagnostics; source values and provider errors stay private.
"""
from hashlib import sha256
from html.parser import HTMLParser
import json
import re

from white_list_archive.acquisition.chieti_archive_preflight import MAX_BYTES, profile_doc
from white_list_archive.acquisition.dec03_landing_review import (
    MAX_HTML, _Anchors, _population_label, review_html,
)
from white_list_archive.acquisition.la_spezia_archive_preflight import profile_html
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

ROBOT_REVISION = "45f954a104059e12906f28b78a747597db38d6d3"
ROBOT_STATE_BLOB = "57d8080e5114bf65f164def47fa53525a447db55"
HOST = "https://prefettura.interno.gov.it"
CHIETI = (
    (("listed", HOST + "/sites/default/files/82/2026-12/elenco-iscritti-white-list-2-dicembre-2026.doc",
      "9f4df28d03bfdde9d2b54fa1c3ef90493d068e3dfc31ca8cc016d8ff8c1027c0", 2616320, "2026-12-02"),
     (HOST + "/it/prefetture/chieti/white-list-albo-iscritti",
      "9fb1f5def254225c85c762816b7f6ec1a823f78a748208b80a7da35350765d80", 77334)),
    (("applicant", HOST + "/sites/default/files/82/2026-11/elenco-richiedenti-iscrizione-in-white-list-30-novembre-2026.doc",
      "bce6aa2b71df55c5ef86284315cc51ce709cc55cb990895e5e56788e65c81ac7", 532480, "2026-11-30"),
     (HOST + "/it/prefetture/chieti/elenco-imprese-richiedenti-liscrizione-nelle-white-list",
      "bf5e8fdd95d9cc7b6d5c6bfc068fececb09c6fc3743d1ab4299eaabcce9cc2b7", 78227)),
)
ORISTANO = (
    ("listed", "d09025993b0a72bcdbc06cdbf46037f7dfe73125b1bb84d8d8a1c1b135713fdb", 77880),
    ("applicant", "75c858d47b70ac24104dd28bbdc9ab807a045bfdce6a31cabb16aa2aafeddd7b", 78085),
)

ORISTANO_ATTACHMENT_ROUTES = {
    "listed": HOST + "/sites/default/files/69/2026-11/iscritti_white_list_al-24.11.2026_0.ods",
    "applicant": HOST + "/sites/default/files/69/2026-12/richiedenti_iscrizione_alle_white-list_al-30.11.2026.ods",
}
ORISTANO_CANDIDATE_DATE = {"listed": "2026-11-24", "applicant": "2026-11-30"}


class _OristanoParagraphDates(HTMLParser):
    """Count bounded main-content paragraphs, excluding link text."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.main = 0
        self.hidden = 0
        self.anchor = 0
        self.parts = None
        self.paragraphs = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "template", "noscript"}:
            self.hidden += 1
        if self.hidden:
            return
        if tag == "main":
            self.main += 1
        if tag == "a":
            self.anchor += 1
        if tag == "p" and self.main:
            self.parts = []

    def handle_data(self, data):
        if self.parts is not None and not self.hidden and not self.anchor:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in {"script", "style", "template", "noscript"}:
            self.hidden = max(0, self.hidden - 1)
        if self.hidden:
            return
        if tag == "a":
            self.anchor = max(0, self.anchor - 1)
        if tag == "p" and self.parts is not None and self.main:
            self.paragraphs.append(" ".join("".join(self.parts).casefold().split()))
            self.parts = None
        if tag == "main":
            self.main = max(0, self.main - 1)


def profile_oristano_notice_date(raw, population):
    if population not in ORISTANO_ATTACHMENT_ROUTES or len(raw) > MAX_HTML:
        raise ValueError("Invalid Oristano date review input")
    suffix = "white-list-elenco-imprese-" + ("iscritte" if population == "listed" else "richiedenti-iscrizione")
    page = HOST + "/it/prefetture/oristano/" + suffix
    url = ORISTANO_ATTACHMENT_ROUTES[population]
    year, month, day = map(int, ORISTANO_CANDIDATE_DATE[population].split("-"))
    html = raw.decode("utf-8", errors="strict")
    anchors = _Anchors(page, [url])
    anchors.feed(html)
    anchors.close()
    if anchors.current is not None:
        raise ValueError("Unclosed source anchor")
    body = _OristanoParagraphDates()
    body.feed(html)
    body.close()
    labels = [label for label in anchors.labels[url] if not re.search(r"\.ods\s*$", label)]
    # The source often spells “aggiornato alla data del ...”; require both
    # a population-specific phrase and an explicit as-of/update date.
    def says_date(label):
        label = re.sub(r"\baggiornat([oaie])\s+alla data del\b", r"aggiornat\1 al", label)
        cues = list(re.finditer(
            r"\b(?:aggiornat[oaie]|aggiornamento|iscritt[ei]|richiedent[ie](?:\s+(?:l['’]\s*)?iscrizion[ei])?"
            r"|(?:alle|nelle|in) white[- ]list)\s+al\s+", label,
        ))
        # Never borrow a later date from a different event in the same text.
        expected = rf"(?:0?{day}\s*[/.-]\s*0?{month}\s*[/.-]\s*{year}|{day}\s+novembre\s+{year})\b"
        return bool(cues and all(re.match(expected, label[cue.end():]) for cue in cues))

    matching = [label for label in labels if _population_label(label) == population]
    conflicts = sum(_population_label(label) not in {None, population} for label in labels)
    label_dates = sum(says_date(label) for label in matching)
    body_dates = sum(_population_label(p) == population and says_date(p) for p in body.paragraphs)
    return {
        "exact_attachment_anchors": len(anchors.labels[url]),
        "population_label_matches": len(matching),
        "conflicting_population_labels": conflicts,
        "explicit_date_exact_anchor_matches": label_dates,
        "explicit_date_main_paragraph_matches": body_dates,
        "same_population_anchor_date_evidence": len(matching) == 1 and not conflicts and label_dates == 1,
        "date_approved": False,
    }


def _read(store, digest, size, limit):
    if not 0 < size <= limit:
        raise ValueError("Pinned size outside bound")
    raw = store.read_digest_verified(digest)
    if not isinstance(raw, bytes) or len(raw) != size or sha256(raw).hexdigest() != digest:
        raise ValueError("Pinned original identity mismatch")
    return raw


def _receipt(scope, rows):
    return {"scope": scope, "robot_revision": ROBOT_REVISION, "review_only": True,
            "originals_expected": 2, "originals_sha_verified": sum(r["source_bytes_verified"] for r in rows),
            "physical_profiles_completed": sum("physical_profile" in r for r in rows),
            "official_edition_date_approved": False, "source_edition_approved": False,
            "privacy_approved": False, "public_release_eligible": False,
            "postgresql_writes": 0, "public_promotions": 0, "results": rows}


def audit_chieti(store, *, pins=CHIETI, scanner=profile_doc):
    if len(pins) != 2 or {a[0] for a, _ in pins} != {"listed", "applicant"}:
        raise ValueError("Complete population pair required")
    rows = []
    for attachment, landing in pins:
        pop, _, digest, size, clue = attachment
        url, page_digest, page_size = landing
        item = {"population": pop, "original_sha256": digest, "expected_bytes": size,
                "filename_date_clue": clue, "source_bytes_verified": False,
                "landing_sha256": page_digest, "landing_readback_verified": False}
        try:
            page = _read(store, page_digest, page_size, MAX_HTML)
            item["landing_readback_verified"] = True
            item["anchor_review"] = review_html(page, url, (attachment,))[0]
        except Exception as exc:
            item["landing_error_type"] = type(exc).__name__
        # Independently review bytes even when landing/date attribution fails.
        try:
            raw = _read(store, digest, size, MAX_BYTES)
            item["source_bytes_verified"] = True
            item["physical_profile"] = scanner(raw, pop)
        except Exception as exc:
            item["review_code"] = "source_review_incomplete"
            item["error_type"] = type(exc).__name__
        rows.append(item)
    return _receipt("dec04_chieti_current_doc_pair_source_only", rows)



def profile_oristano_attachment_anchors(raw, population):
    """Discover only public, population-labelled file routes on the exact landing.

    Do not fetch anything or publish labels, HTML, query-bearing URLs or
    arbitrary links. The robot's own discovery decision is measured separately.
    """
    from urllib.parse import urljoin, urlsplit, unquote
    import re
    from white_list_archive.acquisition.prefecture_robots import Links, DOCUMENT, EXCLUDE, RELEVANT
    from white_list_archive.acquisition.dec03_landing_review import MAX_ANCHORS, _population_label

    if population not in {"listed", "applicant"} or len(raw) > MAX_HTML:
        raise ValueError("Invalid Oristano anchor review input")
    parser = Links()
    parser.feed(raw.decode("utf-8", errors="strict"))
    parser.close()
    if len(parser.links) > MAX_ANCHORS:
        raise ValueError("HTML anchor bound")
    page = HOST + "/it/prefetture/oristano/" + (
        "white-list-elenco-imprese-iscritte" if population == "listed"
        else "white-list-elenco-imprese-richiedenti-iscrizione"
    )
    candidates = {}
    rejected = 0
    for href, label in parser.links:
        label = " ".join(label.casefold().split())
        if _population_label(label) != population or not RELEVANT.search(label):
            continue
        try:
            url = urljoin(page, href)
            p = urlsplit(url)
            path = unquote(p.path)
        except ValueError:
            rejected += 1
            continue
        # Public Ministry file paths only. No credentials, ports, query,
        # fragments, encoded traversal or arbitrary/non-document links.
        if (p.scheme != "https" or p.netloc != "prefettura.interno.gov.it"
                or p.query or p.fragment or not path.startswith("/sites/default/files/")
                or any(part in {"", ".", ".."} for part in path.split("/")[1:])
                or not re.fullmatch(r"/[A-Za-z0-9_./() -]+", path)
                or EXCLUDE.search(label + " " + path)):
            rejected += 1
            continue
        extension = path.rsplit(".", 1)[-1].casefold()
        if extension not in {"pdf", "xls", "xlsx", "doc", "docx", "csv", "zip", "ods", "odt", "p7m"}:
            rejected += 1
            continue
        candidates[url] = {"url": url, "extension": extension,
                           "matches_robot_document_pattern": bool(DOCUMENT.search(url))}
    return {"candidate_public_attachment_routes": sorted(candidates.values(), key=lambda x: x["url"]),
            "population_labelled_candidates": len(candidates),
            "rejected_population_labelled_anchors": rejected,
            "attachment_bytes_verified": False, "date_authenticated": False,
            "logical_record_census": False}


def audit_oristano(store, *, pins=ORISTANO):
    if len(pins) != 2 or {p for p, _, _ in pins} != {"listed", "applicant"}:
        raise ValueError("Complete population pair required")
    rows = []
    for pop, digest, size in pins:
        item = {"population": pop, "original_sha256": digest, "expected_bytes": size,
                "source_bytes_verified": False}
        try:
            raw = _read(store, digest, size, MAX_HTML)
            item["source_bytes_verified"] = True
            item["attachment_anchor_review"] = profile_oristano_attachment_anchors(raw, pop)
            item["attachment_date_notice_review"] = profile_oristano_notice_date(raw, pop)
            item["physical_profile"] = profile_html(raw, pop)
        except Exception as exc:
            item["review_code"] = (
                "no_physical_table_rows_requires_review"
                if item["source_bytes_verified"] and isinstance(exc, ValueError)
                and str(exc) == "No physical HTML table rows"
                else "source_review_incomplete")
            item["error_type"] = type(exc).__name__
        rows.append(item)
    return _receipt("dec04_oristano_official_html_date_notice_source_only", rows)


def main():
    try:
        cfg = StoreConfig.from_env()
        store = EvidenceStore(client_for(cfg), cfg)
    except Exception:
        print(json.dumps({"scope": "dec04_chieti_oristano_review", "review_code": "protected_source_read_unavailable",
                          "source_edition_approved": False, "privacy_approved": False,
                          "public_release_eligible": False}, sort_keys=True))
        return 1
    for audit in (audit_chieti, audit_oristano):
        try:
            print(json.dumps(audit(store), sort_keys=True))
        except Exception as exc:
            print(json.dumps({"scope": audit.__name__, "review_code": "source_review_incomplete",
                              "error_type": type(exc).__name__, "public_release_eligible": False}, sort_keys=True))
    return 0  # Diagnostics, not source or publication acceptance.


if __name__ == "__main__":
    raise SystemExit(main())
