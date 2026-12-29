"""Recheck two archived HTML links from candidate holds 52385071265-1, without rereading PDFs."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import json
import logging
import os
import re
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urljoin

import image_candidate_evidence as images
import review_candidate_receipts as prior
from white_list_archive.acquisition import auto_transform, prefecture_robots, rotating_coverage
from white_list_archive.acquisition.capture_bindings import _Page, _role
from white_list_archive.acquisition.dec03_landing_review import HOST, MAX_HTML, MAX_LABEL, _Anchors


class Pin(NamedTuple):
    page: str
    size: int
    digest: str
    target_url_sha256: str


_STATE = "49baf598c1d10170594a22b1ae75ba4ef6533f33"
_PAGES = {
    "pordenone-provincial-applicants": Pin(
        HOST + "/it/prefetture/pordenone/white-list-circolari-e-decreti", 88129,
        "4948aa14553dfc40d5aa5ba66ef1ebd94c1c5f20f604c51706971aacac64bbae",
        "c39241e2019e9f86c48c5a71b0de0143570667d9d0d5d19bb769bcb21a5345e0"),
    "parma-operational": Pin(
        HOST + "/it/prefetture/parma/evidenza/white-list", 129702,
        "bbc446e993d6599aacb467bc410aa7e0d496db4e0d1b2c96179e52150caad4e5",
        "70981bef231a0bbd59aa5c7dd076c1cdb104f620f8bc4142f89e2eca6c6274e6"),
}


def _entries():
    """Reconstruct the original ordered cohort and require each exact same-check link."""
    if prior.STATE != _STATE:
        raise ValueError("Unexpected frozen input")
    cases = images._cases(prior.cohort())
    state = prior.read(_STATE, "state.json")
    if state["schema_version"] != 1 or cases.keys() != _PAGES.keys():
        raise ValueError("Image holds changed")
    entries = {}
    for key, pin in _PAGES.items():
        _, job, identity, _, _ = cases[key]
        area, url = job["authority_key"], job["url"]
        report = state["robots"][area]
        checked = report["checked_at"]
        start = auto_transform._capture_timestamp_utc(checked)
        # The robot keeps the *first* landing with setdefault. Last sighting
        # on its own cannot establish the anchor in this particular check.
        observation = report["document_observations"][url]
        if (report["authority_key"] != area or not start or start.date() != prior.DAY
                or report["last_successful_check_at"] != checked or report["status"] != "changed"
                or report["errors"] or report["pending_urls"] or job["queue"] != "current_check"
                or url != identity["document_url"] or sha256(url.encode()).hexdigest() != pin.target_url_sha256
                or report["resources"][url]["resolved_url"] != url
                or observation["landing_page"] != pin.page or observation["last_seen_at"] != checked
                or url not in report["discovered_documents"]
                or not {url, pin.page}.issubset(report["captured_urls"])):
            raise ValueError("Origin mismatch")
        page = rotating_coverage._entry(report, pin.page, "landing", start)
        pdf = rotating_coverage._entry(report, url, "candidate", start)
        if (not page or not pdf or pdf["state"] != job["capture"]
                or (pdf["state"]["sha256"], pdf["state"]["byte_size"]) !=
                (identity["document_sha256"], identity["document_bytes"])
                or (page["state"]["sha256"], page["state"]["byte_size"]) != (pin.digest, pin.size)
                or not 0 < pin.size <= MAX_HTML):
            raise ValueError("Receipt mismatch")
        entries[key] = (page, url)
    return entries


class _Target(_Anchors):
    """Separate the human-readable label from optional title and ARIA text."""
    def __init__(self, base, target):
        super().__init__(base, [target])
        self.attributes = []
        self.blocked = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "base" and "href" in values:
            raise ValueError("Unexpected base")
        if tag in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
                   "meta", "param", "source", "track", "wbr"}:
            return
        if (self.blocked or tag in {"script", "style", "template", "noscript", "textarea"}
                or "hidden" in values or (values.get("aria-hidden") or "").casefold() == "true"):
            self.blocked.append(tag)
            return
        if tag == "a":
            keys = [k for k, _ in attrs]
            if any(keys.count(k) > 1 for k in ("href", "title", "aria-label")):
                raise ValueError("Ambiguous attribute")
            href = values.get("href") or ""
            if urljoin(self.base, href) in self.targets:
                labels = tuple(" ".join((values.get(k) or "").casefold().split())
                               for k in ("title", "aria-label"))
                if max(map(len, labels)) > MAX_LABEL:
                    raise ValueError("Oversize attribute")
                self.attributes.append(labels)
        super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if self.blocked:
            if tag == self.blocked[-1]:
                self.blocked.pop()
            return
        super().handle_endtag(tag)

    def handle_data(self, data):
        if not self.blocked:
            super().handle_data(data)


def _clues(text):
    # A filename, even if displayed as link text, cannot classify a document.
    if re.search(r"\.(?:pdf|docx?|xlsx?|ods|csv|zip)\b|https?://", text):
        return False, False, False
    circular = bool(re.search(r"\bcircolar[ei]\b", text))
    notice = circular or bool(re.search(r"\b(?:istruzioni|direttiv[ae]|decret[oi]|nota|avvis[oi])\b", text))
    listing = bool(_role(text) or re.search(r"\b(?:elenco|elenchi|registro|lista|iscritt[ei]|richiedent[ei])\b", text))
    return circular, notice, listing


def _measure(raw, page, target, area):
    anchor, heading = _Target(page, target), _Page()
    text = raw.decode("utf-8-sig")
    for parser in (anchor, heading):
        parser.feed(text)
        parser.close()
    labels = anchor.labels[target]
    if anchor.current is not None or anchor.blocked or len(labels) != len(anchor.attributes):
        raise ValueError("Incomplete HTML")
    found, _, _ = prefecture_robots.discover_links(raw, page, ["prefettura.interno.gov.it"], area)
    visible = [_clues(value) for value in labels]
    properties = [_clues(value) for pair in anchor.attributes for value in pair if value]
    list_signal = any(item[2] for item in visible + properties)
    notice_signal = any(item[1] for item in visible + properties)
    if len(labels) != 1 or target not in found:
        signal = "unconfirmed_link"
    elif notice_signal and list_signal:
        signal = "conflicting_signals"
    elif list_signal:
        signal = "possible_register"
    elif visible[0][0]:
        signal = "circular_label"
    elif visible[0][1]:
        signal = "notice_label"
    else:
        signal = "insufficient_label"
    return dict(exact_anchors=len(labels), rediscovered=target in found,
                circular_labels=sum(c for c, _, _ in visible),
                notice_attributes=sum(n for _, n, _ in properties),
                list_signal=list_signal, signal=signal,
                notice_heading=len(heading.titles) == 1 and _clues(heading.titles[0])[1])


def run(store):
    """Use only the two already captured pages, with immutable catalogue readback."""
    previous = logging.root.manager.disable
    result = dict(scope="notice_links_52385071265_1", source_state=_STATE,
                  verified=0, measured=0, confirmed_links=0, outcomes={}, visual_review_required=True,
                  quarantine_changes=0, promotions=0, publication_approved=False)
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            try:
                entries = _entries()
            except (Exception, SystemExit):
                return dict(result, blocked="frozen_index")
            for key, (page, target) in entries.items():
                stage = "page_receipt"
                try:
                    manifest, _, raw = auto_transform._verified_capture(store, page)
                    pin = _PAGES[key]
                    if (manifest["resolved_url"] != pin.page or len(raw) != pin.size
                            or sha256(raw).hexdigest() != pin.digest
                            or any(manifest[k] != page["state"][k] for k in
                                   ("captured_at", "reference_date", "http_status", "content_type"))):
                        raise ValueError("Page integrity")
                    result["verified"] += 1
                    stage = "label_review"
                    item = _measure(raw, pin.page, target, key.split("-")[0])
                    result["measured"] += 1
                    result["confirmed_links"] += int(item["exact_anchors"] == 1 and item["rediscovered"])
                    result["outcomes"][key] = item
                except (Exception, SystemExit):
                    result["outcomes"][key] = {"blocked": stage}
    finally:
        logging.disable(previous)
    return result


def main():
    if (os.getenv("GITHUB_JOB") != "review-914" or os.getenv("GITHUB_REF") != "refs/heads/main"
            or os.getenv("GITHUB_EVENT_NAME") != "push"
            or not re.fullmatch("[0-9a-f]{40}", os.getenv("GITHUB_SHA", ""))):
        raise SystemExit("Protected worker only")
    previous = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        head = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())["head_commit"]
        if head["id"] != os.environ["GITHUB_SHA"] or "[notice-links-52385071265]" not in head["message"]:
            return 1
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            cfg = prior.StoreConfig.from_env()
            report = run(prior.EvidenceStore(prior.client_for(cfg), cfg))
            message = json.dumps(report, sort_keys=True)
            if len(message) > 3000:
                raise ValueError("Aggregate bound")
    except (Exception, SystemExit):
        print("candidate_notice_links unavailable")
        return 1
    finally:
        logging.disable(previous)
    print("candidate_notice_links", message)
    return int(report["confirmed_links"] != 2)


if __name__ == "__main__":
    raise SystemExit(main())
