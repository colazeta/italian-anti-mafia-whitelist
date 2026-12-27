"""Read-only, finite preflight of two newly captured December pairs.

No earlier page-specific parser rules, dates or approvals carry forward.
Only aggregate flags leave the protected archive.
"""
from collections import Counter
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


def pdf_profile(raw, authority, role, day):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Not a PDF")
    counts = Counter()
    widths = Counter()
    heads = Counter()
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
                    heads.update({k: int(v) for k, v in heading(
                        page.crop((0, 0, page.width, top)).extract_text(), authority, role, day).items()})
            for table in tables:
                for row in table.extract():
                    counts["physical_rows"] += 1
                    if counts["physical_rows"] > 12000:
                        raise ValueError("Physical row count outside bound")
                    widths[len(row)] += 1
                    counts["blank_rows"] += not any(_collapse(c) for c in row)
    return {"physical_shape": dict(counts), "physical_widths": dict(sorted(widths.items())),
            "bounded_heading_counts": dict(heads)}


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
