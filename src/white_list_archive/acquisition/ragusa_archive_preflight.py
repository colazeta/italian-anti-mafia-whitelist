"""One read-only Ragusa anchor verification. Never print labels or record values."""
from datetime import date
import json
import re

from white_list_archive.acquisition.dec03_landing_review import (
    HOST, MAX_ATTACHMENT, MAX_HTML, MAX_LABEL, _Anchors, _population_label, _read,
)

STATE_REVISION = "fe60f6317d10a29722459a1a541702230d7b421b"
SCOPE = "ragusa_exact_two_landings_eleven_attachments"
_BASE = HOST + "/it/prefetture/ragusa/"
_FILES = HOST + "/sites/default/files/59/"
LANDINGS = {
    "listed": (_BASE + "white-list-elenco-imprese-iscritte",
               "a8ef886e13b47355edcaa30f8168554f3b6a73afe9d0bfee41a8da626f75e325", 87902),
    "applicant": (_BASE + "elenco-imprese-hanno-chiesto-liscrizione-white-list",
                  "1be3b25b33dc052fe6253ad5677d9b2f9e9bdb3d8229953778ac755d1acfbf32", 78671),
}
PINS = (
    ("i", "2026-12/sezione-i.pdf", "2d513ce870d4411e2276479842258a6093c80960a756a73052f99ee2a9ae7edb", 265608),
    ("ii", "2026-11/sezione-ii_2.pdf", "084702ee21db617d2f4f411b68e5c79e646f71a7613c5f220cf0e7ec1adecaf4", 263799),
    ("iii", "2026-12/sezione-iii.pdf", "9f04bfc66b96d3713d44ff44df4071aeeddd2472e29ae53a94ed003bec5e5afb", 384989),
    ("iv", "2026-11/sezione-iv_4.pdf", "898684edf3cc2671d503f2a4af9448612c1fab9070e855eeb7568b25955802a8", 287655),
    ("v", "2026-12/sezione-v.pdf", "25552633d1090a460bf2cdf0204db6afc6e20feeb08dc4548ada8b7b2955a14d", 543598),
    ("vi", "2026-12/sezione-vi.pdf", "c46981ad0dff025f44257fd42aaf42b676c207090454d4267ca9070ffaa163fc", 318115),
    ("vii", "2026-09/sezione-vii.pdf", "727b7b8480b023f7776b985bb2a29ce9ba84a591bb685609e44ce674dced05e9", 247317),
    ("viii", "2026-09/sezione-viii.pdf", "35506d942ba34c77befa9d54acbcd67615bcdcd324ca3a4b385c1d61416b4a35", 246938),
    ("ix", "2026-10/sezione-ix.pdf", "948cd04f6e7df8071ce1181912b4e994b6b0b6d45fd9951baa9b6995fe85a138", 249643),
    ("x", "2026-12/sezione-x.pdf", "921362ceae4f19509e549b1cc1175b71206fc10c59cd94b0768a229d4b237b28", 303317),
    ("applicant", "2026-12/elenco-imprese-richiedenti.pdf",
     "5fc3f712b7760480310021610358f4352fb0967b13249075671f2ce9fe538b33", 478366),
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
