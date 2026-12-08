"""Bounded context diagnostics for the exact 8 December Novara landing.

This is source-only evidence, not a population-binding or edition gate.
Neither filenames nor surrounding HTML alone approve a source or a release.
No source text, individual rows, arbitrary URLs or external requests.
"""

from dataclasses import dataclass, field
from html.parser import HTMLParser
import re
from urllib.parse import urljoin

from .dec03_landing_review import (
    HOST, MAX_ANCHORS, MAX_ATTACHMENT, MAX_HTML, MAX_LABEL, _population_label, _read,
)

ROBOT_REVISION = "add8a0b22dfb4092b8e685a51fded6a68ee01f30"
LANDING = (
    HOST + "/it/prefetture/novara/evidenza/white-list",
    "a52af084d8c5a7984e7e0a4813772bacc48e7d3833d7df07779c69b2cf09c2f0", 105669,
)
_ROOT = HOST + "/sites/default/files/8/2026-12/"
ATTACHMENTS = (
    ("listed", _ROOT + "imprese-iscritte-white-list-332.xlsx",
     "15a8f758981156b42202eb5824fffdfb6e52d2948b642a95942eac68326bc358", 37028, None),
    ("listed", _ROOT + "imprese-iscritte-white-list-332.pdf",
     "ebf27fcc5022d7f4128a3240d8248f1605beb5e0a17a583260981a114b760a01", 1074967, None),
    ("applicant", _ROOT + "white-list-richieste-da-evadere-456.xlsx",
     "252381e2561634ff37d47953b5ffc6c88faff777761bffa8a53bbe3a7b624904", 32499, None),
    ("applicant", _ROOT + "white-list-richieste-da-evadere-456.pdf",
     "2e851d79af7606dbd15e517425772e8b2be033b660d3137820972d22ad7259dd", 882819, None),
)
_VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
_LOCAL = frozenset("div li p dd dt td th section article".split())
_HIDDEN = frozenset("script style template noscript head".split())
_FILENAME = re.compile(r"\.(?:pdf|xlsx?|docx?)\s*$", re.I)
_APPLICANT_WORDING = re.compile(r"\brichieste\s+da\s+evadere\b", re.I)
_MAX_DEPTH = 128
_MAX_CONTEXTS = 3


def _normalise(parts):
    return " ".join(" ".join(parts).casefold().split())


def _context_role(label):
    """Diagnostic vocabulary only; never modify the shared strict role gate."""
    if _FILENAME.search(label):
        return None
    strict = _population_label(label)
    if _APPLICANT_WORDING.search(label):
        return "ambiguous_combined" if strict in {"listed", "ambiguous_combined"} else "applicant"
    return strict


@dataclass
class _Context:
    parts: list = field(default_factory=list)
    length: int = 0
    links: int = 0
    unrelated_links: int = 0
    roles: set = field(default_factory=set)
    overflow: bool = False

    def add(self, data):
        if self.overflow:
            return
        self.length += len(data)
        if self.length > MAX_LABEL:
            self.overflow = True
            self.parts.clear()
        else:
            self.parts.append(data)


@dataclass
class _Link:
    target: str
    contexts: tuple
    parts: list = field(default_factory=list)
    length: int = 0
    closed: bool = False


@dataclass
class _Frame:
    tag: str
    hidden: bool
    context: _Context | None = None
    anchor: bool = False
    link: _Link | None = None


class _Probe(HTMLParser):
    def __init__(self, base, targets):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.targets = targets
        self.frames = []
        self.links = {target: [] for target in targets}
        self.anchor_count = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        hidden = (
            (self.frames and self.frames[-1].hidden)
            or tag in _HIDDEN or "hidden" in attrs
            or (attrs.get("aria-hidden") or "").casefold() == "true"
            or bool(re.search(r"(?:display\s*:\s*none|visibility\s*:\s*hidden)",
                              attrs.get("style") or "", re.I))
        )
        if tag in _VOID:
            return
        if len(self.frames) >= _MAX_DEPTH:
            raise ValueError("HTML depth bound")
        frame = _Frame(tag, bool(hidden))
        if not hidden:
            if tag in _LOCAL:
                frame.context = _Context()
            if tag == "a":
                if any(f.anchor for f in self.frames):
                    raise ValueError("Nested visible anchor")
                self.anchor_count += 1
                if self.anchor_count > MAX_ANCHORS:
                    raise ValueError("HTML anchor bound")
                frame.anchor = True
                href = attrs.get("href")
                target = urljoin(self.base, href) if href else None
                contexts = tuple(f.context for f in self.frames if f.context is not None)
                for context in contexts:
                    context.links += 1
                    if target in self.targets:
                        context.roles.add(self.targets[target])
                    else:
                        context.unrelated_links += 1
                if target in self.targets:
                    frame.link = _Link(target, tuple(reversed(contexts))[:_MAX_CONTEXTS])
                    self.links[target].append(frame.link)
        self.frames.append(frame)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.frames) - 1, -1, -1):
            if self.frames[i].tag == tag:
                frame = self.frames[i]
                if any(f.anchor for f in self.frames[i + 1:]):
                    raise ValueError("Implicit anchor close")
                if frame.link is not None:
                    frame.link.closed = True
                del self.frames[i:]
                return

    def handle_data(self, data):
        if not self.frames or self.frames[-1].hidden:
            return
        anchor = next((f for f in reversed(self.frames) if f.anchor), None)
        if anchor is not None:
            if anchor.link is not None:
                anchor.link.length += len(data)
                if anchor.link.length > MAX_LABEL:
                    raise ValueError("HTML label bound")
                anchor.link.parts.append(data)
            return  # exclude ALL link text from the independent local context
        for frame in self.frames:
            if frame.context is not None:
                frame.context.add(data)


def review_context(raw, base, pins):
    if len(raw) > MAX_HTML:
        raise ValueError("HTML size bound")
    targets = {pin[1]: pin[0] for pin in pins}
    if len(targets) != len(pins):
        raise ValueError("Duplicate target pin")
    probe = _Probe(base, targets)
    probe.feed(raw.decode("utf-8", errors="strict"))
    probe.close()
    results = []
    for population, url, digest, size, _ in pins:
        links = probe.links[url]
        if not all(link.closed for link in links):
            raise ValueError("Unclosed target anchor")
        labels = [_normalise(link.parts) for link in links]
        context_matches = context_conflicts = context_excluded = 0
        for link in links:
            eligible = [
                context for context in link.contexts
                if not context.overflow and not context.unrelated_links
                and context.links > 0 and context.roles == {population}
            ]
            roles = {_context_role(_normalise(context.parts)) for context in eligible}
            roles.discard(None)
            # A contradiction in an eligible local block prevents a positive clue.
            conflict = bool(roles - {population})
            context_conflicts += int(conflict)
            context_matches += int(not conflict and population in roles)
            context_excluded += int(not eligible)
        results.append({
            "population": population,
            "format": url.rsplit(".", 1)[-1],
            "attachment_sha256": digest, "attachment_bytes": size,
            "exact_visible_anchors": len(links),
            "filename_like_labels": sum(bool(_FILENAME.search(label)) for label in labels),
            "strict_role_labels": sum(_population_label(label) == population for label in labels),
            "strict_conflicting_labels": sum(
                _population_label(label) not in {None, population} for label in labels
            ),
            "human_applicant_wording_labels": sum(
                not _FILENAME.search(label) and bool(_APPLICANT_WORDING.search(label))
                for label in labels
            ),
            "independent_local_context_matches": context_matches,
            "independent_local_context_conflicts": context_conflicts,
            "anchors_without_eligible_local_context": context_excluded,
        })
    return results


def audit(store, *, landing=LANDING, pins=ATTACHMENTS):
    pairs = {(pin[0], pin[1].rsplit(".", 1)[-1]) for pin in pins}
    if (len(pins) != 4 or pairs != {
        (role, fmt) for role in ("listed", "applicant") for fmt in ("pdf", "xlsx")
    } or len({pin[2] for pin in pins}) != 4 or any(pin[4] is not None for pin in pins)):
        raise ValueError("Four distinct undated alternatives required")
    report = {
        "scope": "novara_dec08_exact_local_context_source_only",
        "robot_revision": ROBOT_REVISION,
        "landing_sha256": landing[1], "landing_bytes": landing[2],
        "landing_readback_verified": False, "context_diagnostic_completed": False,
        "population_binding_approved": False, "format_equivalence_approved": False,
        "logical_population_approved": False, "official_edition_date_approved": False,
        "privacy_approved": False, "public_release_eligible": False,
        "postgresql_writes": 0, "public_promotions": 0,
    }
    try:
        raw = _read(store, landing[1], landing[2], MAX_HTML)
        report["landing_readback_verified"] = True
        rows = review_context(raw, landing[0], pins)
        report["context_diagnostic_completed"] = True
    except Exception as exc:
        report["landing_error_type"] = type(exc).__name__
        rows = [{"population": pin[0], "format": pin[1].rsplit(".", 1)[-1],
                 "attachment_sha256": pin[2], "attachment_bytes": pin[3]} for pin in pins]
    for row, pin in zip(rows, pins, strict=True):
        try:
            _read(store, pin[2], pin[3], MAX_ATTACHMENT)
            row["attachment_readback_verified"] = True
        except Exception as exc:
            row["attachment_readback_verified"] = False
            row["attachment_error_type"] = type(exc).__name__
    report["attachment_readbacks_verified"] = sum(row["attachment_readback_verified"] for row in rows)
    report["results"] = rows
    return report


def main():
    import json
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    cfg = StoreConfig.from_env()
    report = audit(EvidenceStore(client_for(cfg), cfg))
    print(json.dumps(report, sort_keys=True))
    return int(not report["context_diagnostic_completed"]
               or report["attachment_readbacks_verified"] != 4)


if __name__ == "__main__":
    raise SystemExit(main())
