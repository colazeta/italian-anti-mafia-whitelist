"""One read-only Ragusa anchor verification. Never print labels or record values."""
from datetime import date
import json
import re

from white_list_archive.acquisition.dec03_landing_review import (
    HOST, MAX_ATTACHMENT, MAX_HTML, MAX_LABEL, _Anchors, _population_label, _read,
)

STATE_REVISION = "0c06cd670ae7748062eb3937b9fec6113bf3143e"
SCOPE = "ragusa_exact_two_landings_eleven_attachments"
_BASE = HOST + "/it/prefetture/ragusa/"
_FILES = HOST + "/sites/default/files/59/"
LANDINGS = {
    "listed": (_BASE + "white-list-elenco-imprese-iscritte",
        "8ab26e8031c8121e1964d365bad494b383ea3e15b6a90ca139ab3de363793760", 87922),
    "applicant": (_BASE + "elenco-imprese-hanno-chiesto-liscrizione-white-list",
        "6031fa6215aa0c244241301fabe4ab6111ea7f441ecc9229cb2d26d1203f08bf", 78675),
}
PINS = (
    ( "i", "2026-12/sezione-i_0.pdf", "f26fb36ddc5c936450e2035a01443e9df0e3b9bbfa570d3737299536ac76f76a", 265703),
    ( "ii", "2026-11/sezione-ii_2.pdf", "084702ee21db617d2f4f411b68e5c79e646f71a7613c5f220cf0e7ec1adecaf4", 263799),
    ( "iii", "2026-12/sezione-iii_0.pdf", "f63a8ce36532ffdf3bf75561e219a4dd148848a1a4d5e60ed0f042688f58a443", 385788),
    ( "iv", "2026-11/sezione-iv_4.pdf", "898684edf3cc2671d503f2a4af9448612c1fab9070e855eeb7568b25955802a8", 287655),
    ( "v", "2026-12/sezione-v_0.pdf", "90dd54417f747af4006ede0c63cd16bdfe8c0201b321f8e95f4080dccc38584e", 543959),
    ( "vi", "2026-12/sezione-vi_0.pdf", "503e7070cd73fab96db4c40eb7479a9aec28617a506f038d52c8e2133baf35a4", 318124),
    ( "vii", "2026-09/sezione-vii.pdf", "727b7b8480b023f7776b985bb2a29ce9ba84a591bb685609e44ce674dced05e9", 247317),
    ( "viii", "2026-12/sezione-viii.pdf", "cff4f842c23d013be2eaa9386b2d3f01b5c07bc48014fa2c69a75bd565707075", 250634),
    ( "ix", "2026-12/sezione-ix.pdf", "81a096f67fc4513d2ac14240f505770d2f8ad906fffe632ca614f0f0357a9b18", 249977),
    ( "x", "2026-12/sezione-x_0.pdf", "8cb7d4175ab845be859a3964f4a8e19e82e5cccac38439cf80c9665d2d095262", 303399),
    ( "applicant", "2026-12/elenco-imprese-richiedenti_0.pdf", "f51cb53be28188402e66bb7c8e6a4a71679af32e2e4e70f83e1ef65057cfe8e5", 478133),
)
_MONTHS = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
           "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre")
_DATES = re.compile(
    r"(?<!\d)(\d{1,2})(?:\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*|\s+("
    + "|".join(_MONTHS) + r")\s+)(20\d\d)(?!\d)"
)
_EDITION_PREFIX = re.compile(r"\b(?:aggiornat[oaie]\s+al|aggiornamento\s*(?:al|del|:)|"
                             r"edizione\s*(?:del|:))\s*$")
_SECTIONS = re.compile(r"\bsezion[ei]\s+([ivx]+)\b")


class _Page(_Anchors):
    def __init__(self, base, targets):
        super().__init__(base, targets)
        self.titles = []
        self.heading = None

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag == "h1" and not self.hidden:
            self.heading = ""

    def handle_endtag(self, tag):
        if tag == "h1" and self.heading is not None and not self.hidden:
            self.titles.append(" ".join(self.heading.casefold().split()))
            self.heading = None
        super().handle_endtag(tag)

    def handle_data(self, data):
        super().handle_data(data)
        if self.heading is not None and not self.hidden:
            self.heading += data
            if len(self.heading) > MAX_LABEL:
                raise ValueError("Heading bound")


def _role(text):
    if re.search(r"\bimprese\s+(?:che\s+)?hanno\s+chiesto\s+l['’]\s*iscrizione\b", text):
        return "applicant"
    return _population_label(text)


def _explicit_dates(label):
    if re.search(r"\.(?:pdf|xlsx?|docx?)\s*$", label):
        return set()
    result = set()
    for match in _DATES.finditer(label):
        if not _EDITION_PREFIX.search(label[:match.start()]):
            continue
        d, m, month, y = match.groups()
        try:
            candidate = date(int(y), int(m) if m else _MONTHS.index(month) + 1, int(d)).isoformat()
        except ValueError:
            continue
        result.add(candidate)
    return result


def inspect_landing(raw, url, targets, expected_role):
    if len(raw) > MAX_HTML:
        raise ValueError("Landing bound")
    p = _Page(url, targets)
    p.feed(raw.decode("utf-8", errors="strict"))
    p.close()
    if p.current is not None or p.heading is not None:
        raise ValueError("Unclosed source context")
    roles = {_role(t) for t in p.titles} - {None}
    return p.labels, roles == {expected_role}


def audit(store, landings=LANDINGS, pins=PINS):
    targets = [_FILES + a[1] for a in pins]
    page_evidence, landing_status = {}, {}
    for expected_role, (url, digest, size) in landings.items():
        try:
            raw = _read(store, digest, size, MAX_HTML)
            labels, heading = inspect_landing(raw, url, targets, expected_role)
            page_evidence[expected_role] = labels
            landing_status[expected_role] = {"readback_verified": True, "role_heading_verified": heading}
        except Exception:
            landing_status[expected_role] = {"readback_verified": False, "role_heading_verified": False}

    findings = []
    for (section, _, digest, size), target in zip(pins, targets, strict=True):
        expected = "applicant" if section == "applicant" else "listed"
        other = "listed" if expected == "applicant" else "applicant"
        labels = page_evidence.get(expected, {}).get(target, [])
        other_count = len(page_evidence.get(other, {}).get(target, []))
        sections = {s for label in labels if not label.endswith(".pdf") for s in _SECTIONS.findall(label)}
        contradictory = any(_role(label) not in {expected, None} for label in labels)
        verified_labels = [
            label for label in labels if (
                _role(label) == "applicant" if expected == "applicant"
                else not label.endswith(".pdf") and set(_SECTIONS.findall(label)) == {section}
            )
        ]
        role_label = bool(verified_labels) and not contradictory and (
            expected == "applicant" or sections == {section}
        )
        dates = sorted(set().union(*(_explicit_dates(label) for label in verified_labels)))
        try:
            raw = _read(store, digest, size, MAX_ATTACHMENT)
            pdf = raw.startswith(b"%PDF-")
        except Exception:
            pdf = False
        linked = bool(
            landing_status[expected]["role_heading_verified"]
            and landing_status[other]["readback_verified"]
            and pdf and role_label and not other_count
        )
        findings.append({
            "section": section, "expected_population": expected, "attachment_sha256": digest,
            "original_pdf_verified": pdf, "exact_anchor_count": len(labels),
            "opposite_landing_anchor_count": other_count, "exact_role_and_section_verified": linked,
            "unambiguous_explicit_anchor_edition_date": dates[0] if linked and len(dates) == 1 else None,
            "conflicting_explicit_anchor_dates": len(dates) > 1,
        })
    return {
        "scope": SCOPE, "robot_state_pin_origin": STATE_REVISION, "review_only": True,
        "landings": landing_status, "results": findings, "originals_verified": sum(r["original_pdf_verified"] for r in findings),
        "partition_links_verified": sum(r["exact_role_and_section_verified"] for r in findings),
        "explicit_dates_observed": sum(r["unambiguous_explicit_anchor_edition_date"] is not None for r in findings),
        "completeness_approved": False, "source_edition_approved": False,
        "privacy_approved": False, "public_release_eligible": False, "public_promotions": 0,
    }


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    cfg = StoreConfig.from_env()
    print(json.dumps(audit(EvidenceStore(client_for(cfg), cfg)), sort_keys=True))


if __name__ == "__main__":
    main()
