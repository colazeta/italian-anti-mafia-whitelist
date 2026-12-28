"""Read-only, finite preflight of two newly captured December pairs.

No earlier page-specific parser rules, dates or approvals carry forward.
Only aggregate flags leave the protected archive.
"""
from collections import Counter
from datetime import date
from io import BytesIO
import json
import re

import pdfplumber

from .caserta_current_preflight import _DATE_SHAPE, _collapse
from .dec03_landing_review import (
    HOST, MAX_HTML, MAX_ATTACHMENT, _date_label, _population_label, _read, review_html,
)

REVISION = "21ce57d"
STATE_BLOB = "e212fc2a1e82c452e074c0f5dfd6aca1bb2e415b"
PINS = {
    "cagliari": (
        (HOST + "/it/prefetture/cagliari/evidenza/white-list",
         "d90f5a3932212235416102db84f3b7b7ad8ccbb98c9806e0601060c4c81067ee", 116192),
        (
            ("listed", HOST + "/sites/default/files/1/2026-12/white-list-elenco-ditte-iscritte-al-20-dicembre-2026.pdf",
             "a3e78cf32fbb75b4bbd85edc64e6dc050124287e853dd92efecb920539bb0431", 1518136, "2026-12-20"),
            ("applicant", HOST + "/sites/default/files/1/2026-12/white-list-elenco-ditte-richiedenti-iscrizione-al-20-dicembre-2026.pdf",
             "dc80915b9a427725fd9d075a78691a4ce846d4571e79d9566ee3b355a15885d0", 112014, "2026-12-20"),
        ),
    ),
    "catanzaro": (
        (HOST + "/it/prefetture/catanzaro/provvedimenti-whitelist-elenchi",
         "a56a146fb4f3ccd0a4aeae1688c9c5227ba1dd0039ae3e37fae5bed246ec6acb", 84912),
        (
            ("listed", HOST + "/sites/default/files/0/2026-12/elencoditteiscritteinwhitelistal23122026.pdf",
             "509c6b7bafb71b55f932e69dfdc7e2e605e3e5f37b2228d633e319a68fcf69f7", 641031, "2026-12-23"),
            ("applicant", HOST + "/sites/default/files/0/2026-12/elencoditterichiedentiiscrizioneinwhitelistal23122026.pdf",
             "29ef75def2521cc4b885ae76781f21fbe845f3c677216b3c34807b93518081fb", 323224, "2026-12-23"),
        ),
    ),
}


def heading(text, authority, role, day):
    text = _collapse(text)
    if len(text) > 2500:
        raise ValueError("Heading outside bound")
    owner_role = (bool(re.search(r"\bprefettura\b.{0,100}\b" + re.escape(authority) + r"\b", text))
                  and _population_label(text) == role)
    dates = _DATE_SHAPE.findall(text)
    explicit = len(dates) == 1 and _date_label(text, day)
    return dict(authority_population=owner_role, explicit_candidate_date=owner_role and explicit,
                other_or_conflicting_date=bool(dates) and not explicit)


# This follow-up separates the actual date marker from its attribution.
# The earlier aggregate could not distinguish a wrong date from a correct
# date lacking edition wording. No raw text or unexpected date is emitted.
def date_context(text, authority, role, day):
    text = _collapse(text)
    if len(text) > 2500:
        raise ValueError("Heading outside bound")
    expected = date.fromisoformat(day)
    if expected.year != 2026 or expected.month != 12:
        raise ValueError("Outside reviewed December 2026 scope")
    fmt = (rf"(?<!\d)0?{expected.day}\s*(?:[./-]\s*12\s*[./-]\s*"
           rf"{expected.year}|dicembre\s+{expected.year})(?!\d)")
    # A dated phrase in a heading is evidence only when bound to an
    # edition/update. A bare date may be a protocol or legal reference.
    candidate = re.compile(fmt)
    counts = Counter()
    dates = _DATE_SHAPE.findall(text)
    counts["candidate_date_occurrences"] = sum(bool(candidate.fullmatch(v)) for v in dates)
    counts["overview_dec22_occurrences"] = sum(
        bool(re.fullmatch(r"22\s*(?:[./-]\s*12\s*[./-]\s*2026|dicembre\s+2026)", v))
        for v in dates) if authority == "catanzaro" else 0
    counts["other_date_occurrences"] = (
        len(dates) - counts["candidate_date_occurrences"] - counts["overview_dec22_occurrences"])
    counts["mentions_authority"] = int(bool(re.search(r"\bprefettura\b", text))
                                        and bool(re.search(r"\b" + re.escape(authority) + r"\b", text)))
    counts["mentions_expected_role"] = int(_population_label(text) == role)
    counts["mentions_edition_context"] = int(bool(re.search(
        r"\b(?:aggiornat[oaie]|aggiornamento|situazione|edizione|alla data del)\b", text)))
    counts["candidate_labelled_as_edition"] = int(
        len(dates) == 1 and counts["candidate_date_occurrences"] == 1 and _date_label(text, day))
    return dict(counts)



# These diagnostic cues are deliberately narrower than _date_label's generic
# "del". A statutory reference may contain a date followed by a list date.
_LINE_EDITION = re.compile(
    r"\b(?:aggiornat[oaie]\s+(?:al|all['’])|aggiornamento\s*(?:al|del|:)|"
    r"(?:situazione|edizione)\s*(?:al|del|:)|alla\s+data\s+del|"
    r"(?:iscritt[ei]|richiedent[ie])(?:\s+(?:l['’]\s*)?iscrizion[ei])?"
    r"(?:\s+in\s+white\s+list)?\s+al)\s*$")
_LINE_LEGAL = re.compile(
    r"\b(?:legge|d\.?\s*lgs\.?|d\.?\s*l\.?|d\.?\s*p\.?\s*c\.?\s*m\.?|"
    r"d\.?\s*p\.?\s*r\.?|decreto|circolare|art\.?|protocollo|prot\.?)\s*"
    r"[^;:()]{0,90}$")


def line_date_context(text, day):
    """Partition heading date occurrences using local wording, not page-level co-occurrence.

    An adjacent line can supply a cue only if the date occupies the entire
    following line. Return counts alone; do not treat them as edition proof.
    """
    lines = [_collapse(line) for line in (text or "").splitlines()]
    if len(" ".join(lines)) > 2500 or len(lines) > 100:
        raise ValueError("Heading outside bound")
    expected = date.fromisoformat(day)
    if expected.year != 2026 or expected.month != 12:
        raise ValueError("Outside reviewed December 2026 scope")
    candidate = re.compile(rf"0?{expected.day}(?:[./-]12[./-]2026|\s+dicembre\s+2026)")
    counts = Counter()
    for i, line in enumerate(lines):
        for match in _DATE_SHAPE.finditer(line):
            previous = lines[i - 1] if i and match.group() == line else ""
            prefix = (line[:match.start()] or previous).rstrip()
            edition = bool(_LINE_EDITION.search(prefix))
            legal = bool(_LINE_LEGAL.search(prefix))
            kind = "edition_cue" if edition and not legal else "legal_cue" if legal and not edition else "unattributed"
            identity = "candidate" if candidate.fullmatch(match.group()) else "other"
            counts[f"{identity}_{kind}"] += 1
    return dict(counts)


def title_row_context(row, authority, role, day):
    """Recognize sparse title candidates only, not row admission evidence."""
    cells = [_collapse(value) for value in row if _collapse(value)]
    if not 0 < len(cells) <= 2:
        return None
    joined = " ".join(cells)
    if not re.search(r"\b(?:prefettura|elenco|elenchi)\b", joined):
        return None
    if not (re.search(r"\bwhite\s*list\b", joined)
            and _population_label(joined) == role):
        return None
    return date_context(joined, authority, role, day)

def pdf_profile(raw, authority, role, day):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Not a PDF")
    counts = Counter()
    widths = Counter()
    heads = Counter()
    date_contexts = Counter()
    title_contexts = Counter()
    line_contexts = Counter()
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= 100:
            raise ValueError("Page count outside bounds")
        for page in pdf.pages:
            counts["pages"] += 1
            if not (0 < page.width <= 3000 and 0 < page.height <= 3000):
                raise ValueError("Page geometry outside bounds")
            tables = page.find_tables()
            if len(tables) > 16:
                raise ValueError("Too many tables")
            counts["pages_without_table"] += not tables
            if tables:
                top = min(170, min(table.bbox[1] for table in tables))
                if 0 < top <= page.height:
                    counts["bounded_headings"] += 1
                    text = page.crop((0, 0, page.width, top)).extract_text()
                    heads.update({k: int(v) for k, v in heading(text, authority, role, day).items()})
                    date_contexts.update(date_context(text, authority, role, day))
                    line_contexts.update(line_date_context(text, day))
            for table in tables:
                for ordinal, row in enumerate(table.extract()):
                    if ordinal < 2:
                        title = title_row_context(row, authority, role, day)
                        if title is not None:
                            title_contexts["title_rows"] += 1
                            title_contexts.update(title)
                    counts["physical_rows"] += 1
                    if counts["physical_rows"] > 12000:
                        raise ValueError("Physical row count outside bound")
                    widths[len(row)] += 1
                    counts["blank_rows"] += not any(_collapse(c) for c in row)
    return {"physical_shape": dict(counts), "physical_widths": dict(sorted(widths.items())),
            "bounded_heading_counts": dict(heads),
            "bounded_heading_date_context": dict(date_contexts),
            "bounded_table_title_context": dict(title_contexts),
            "bounded_heading_line_date_context": dict(line_contexts)}


def audit(store, pins=PINS, inspect=pdf_profile):
    output = []
    for authority, (landing, attachments) in pins.items():
        if (len(attachments) != 2 or {x[0] for x in attachments} != {"listed", "applicant"}
                or len({x[1] for x in attachments}) != 2 or len({x[2] for x in attachments}) != 2
                or len({x[4] for x in attachments}) != 1):
            raise ValueError("Two distinct same-candidate-date roles required")
        item = {"authority": authority, "landing_sha256": landing[1],
                "landing_readback_verified": False}
        try:
            labels = review_html(_read(store, landing[1], landing[2], MAX_HTML), landing[0], attachments)
            item["landing_readback_verified"] = True
        except Exception as exc:
            item["landing_error_type"] = type(exc).__name__
            labels = [{"population": x[0], "attachment_sha256": x[2], "attachment_bytes": x[3]}
                      for x in attachments]
        for row, (role, _, digest, size, day) in zip(labels, attachments, strict=True):
            row["candidate_date_not_approved"] = day
            row["attachment_readback_verified"] = False
            try:
                raw = _read(store, digest, size, MAX_ATTACHMENT)
                row["attachment_readback_verified"] = raw.startswith(b"%PDF-")
                row.update(inspect(raw, authority, role, day))
            except Exception as exc:
                row["attachment_error_type"] = type(exc).__name__
            h = row.get("bounded_heading_counts", {})
            # Catanzaro overview says 22 December while the two anchors
            # name the 23rd. Never resolve that discrepancy from the label.
            explicit_heading = h.get("explicit_candidate_date", 0) > 0
            conflict = h.get("other_or_conflicting_date", 0) > 0
            anchor_date = (row.get("explicit_candidate_date_label_matches") == 1
                           and row.get("population_label_matches") == 1)
            row["explicit_edition_evidence"] = (
                row["attachment_readback_verified"] and "attachment_error_type" not in row
                and row.get("matched_exact_attachment_anchors") == 1
                and row.get("conflicting_population_labels") == 0 and not conflict
                and (explicit_heading or (authority != "catanzaro" and anchor_date))
            )
        item["rows"] = labels
        item["pair_explicit_evidence"] = (
            item["landing_readback_verified"] and all(r["explicit_edition_evidence"] for r in labels))
        output.append(item)
    return {"scope": "december_successor_exact_pair_preflight", "robot_revision": REVISION,
            "state_blob": STATE_BLOB, "results": output, "source_edition_approved": False,
            "population_complete": False, "privacy_approved": False, "public_release_eligible": False,
            "public_promotions": 0, "postgresql_writes": 0}


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    cfg = StoreConfig.from_env()
    report = audit(EvidenceStore(client_for(cfg), cfg))
    print(json.dumps(report, sort_keys=True))
    return int(not all(item["landing_readback_verified"] and all(
        r["attachment_readback_verified"] and "attachment_error_type" not in r for r in item["rows"])
        for item in report["results"]))


if __name__ == "__main__":
    raise SystemExit(main())
