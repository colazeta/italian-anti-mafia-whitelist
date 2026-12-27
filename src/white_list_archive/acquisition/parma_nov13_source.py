"""One exact Parma pair: original identity, source-associated roles and edition date."""
import json
import re

from .dec03_landing_review import HOST, MAX_HTML, _date_label, _population_label, _read, review_html
from .napoli_dec07_heading import DATES, MAX_HEADER_CHARS, inspect_heading

REVISION = "b78d66562504a2907a221a39eaf475c12e708799"
DAY = "2026-11-13"
ROOT = HOST + "/sites/default/files/0/2026-11/"
LANDING = (HOST + "/it/prefetture/parma/evidenza/white-list",
           "fafba26247751ec32ee8b41eb56caa81477cb82c218b3144aa31a7f84a72dddf", 130333)
PINS = (
    ("listed", ROOT + "elenco-white-list-iscritte-13-novembre-2026.pdf",
     "6e1d270efb48e5725709b25e20a84dde80ba3b4e1f78adddd75a857728cfa946", 1004579, DAY),
    ("applicant", ROOT + "elenco-imprese-richiedenti-white-list-13-novembre-2026-3.pdf",
     "5d3823958dcc57b92487aaa6c4c8aef733876e80940fd5c59f3debcbeddc81c1", 1366119, DAY),
)


def heading(text, population):
    text = " ".join((text or "").casefold().split())
    if not text or len(text) > MAX_HEADER_CHARS:
        return {"explicit_edition_heading": False, "date_tokens_in_title": 0}
    count = len(DATES.findall(text))
    raw_date = r"(?:13 novembre 2026|13[./-]11[./-]2026)"
    date_attributed = bool(re.search(
        rf"\b(?:aggiornat[oaie]\s+al|aggiornamento\s*(?:al|del|:)|"
        rf"edizione\s*(?:del|:)|iscritt[ei]\s+al|richiedent[ie]\s+al)\s*{raw_date}(?!\d)", text
    ))
    return {"date_tokens_in_title": count, "explicit_edition_heading": count == 1
            and bool(re.search(r"\bprefettura\s+di\s+parma\b", text))
            and _population_label(text) == population and date_attributed and _date_label(text, DAY)}


def pdf_heading(raw, population):
    return inspect_heading(raw, population, matcher=heading)


def audit(store, *, landing=LANDING, pins=PINS, inspect=pdf_heading):
    try:
        labels = review_html(_read(store, landing[1], landing[2], MAX_HTML), landing[0], pins)
    except Exception:
        labels = None
    results = []
    for i, (population, _, digest, size, _) in enumerate(pins):
        row = {"population": population, "attachment_sha256": digest,
               "attachment_readback_verified": False}
        if labels is not None:
            row.update(labels[i])
        try:
            raw = _read(store, digest, size, 1_400_000)
            row["attachment_readback_verified"] = raw.startswith(b"%PDF-")
            if row["attachment_readback_verified"] and row.get("explicit_candidate_date_label_matches") != 1:
                row.update(inspect(raw, population))
        except Exception:
            row["inspection_failed"] = True
        row["explicit_edition_evidence"] = (
            row["attachment_readback_verified"] and row.get("matched_exact_attachment_anchors") == 1
            and row.get("population_label_matches") == 1 and row.get("conflicting_population_labels") == 0
            and (row.get("explicit_candidate_date_label_matches") == 1
                 or row.get("explicit_edition_heading", False))
        )
        results.append(row)
    return {"scope": "parma_november_13_two_exact_sources_only", "robot_revision": REVISION,
            "landing_sha256": landing[1], "official_landing_verified": labels is not None,
            "results": results, "source_edition_approved": False, "population_complete": False,
            "public_release_eligible": False, "public_promotions": 0, "postgresql_writes": 0}


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    cfg = StoreConfig.from_env()
    report = audit(EvidenceStore(client_for(cfg), cfg))
    print(json.dumps(report, sort_keys=True))
    return int(not report["official_landing_verified"] or not all(
        r["attachment_readback_verified"] and not r.get("inspection_failed") for r in report["results"]
    ))


if __name__ == "__main__":
    raise SystemExit(main())
