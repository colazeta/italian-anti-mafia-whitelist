"""Finite source-only check of the new December Rovigo pair."""
import json

from .dec03_landing_review import MAX_ATTACHMENT, MAX_HTML, _read, review_html
from .new_authority_archive_probe import _rovigo_doc_profile

REVISION = "b78d66562504a2907a221a39eaf475c12e708799"
HOST = "https://prefettura.interno.gov.it"
LANDING = (HOST + "/it/prefetture/rovigo/evidenza/white-list",
           "e5c50ec409a0dd54fc675a9c7bf6d2f9075d647df00afa16910cd01a1cf8e5fa", 145976)
DIRECTORY = HOST + "/sites/default/files/0/2026-12/"
# The 7 December anchor check is a hypothesis, not a document edition.
PINS = (
    ("listed", DIRECTORY + "elenco-ditte-iscritte-wl.doc",
     "943f4c678828980475baba338ab44f17fd0a88f72482b6f4e8d46bb4004ce8e9", 493056, "2026-12-07"),
    ("applicant", DIRECTORY + "elenco-ditte-richiedenti-iscrizione-wl.doc",
     "65c63bff1c95e252e23fddc4b0ca8111bb2fccce60b27efb22926d904420ee36", 101888, "2026-12-07"),
)


def audit(store, *, landing=LANDING, pins=PINS, scanner=_rovigo_doc_profile):
    if len(pins) != 2 or {p[0] for p in pins} != {"listed", "applicant"} or len({p[1] for p in pins}) != 2 or len({p[2] for p in pins}) != 2:
        raise ValueError("Two distinct population originals required")
    links = None
    try:
        page_url, page_digest, page_size = landing
        raw_html = _read(store, page_digest, page_size, MAX_HTML)
        links = review_html(raw_html, page_url, pins)
    except Exception:
        pass
    results = []
    for i, (population, _, digest, size, day) in enumerate(pins):
        links_for_pin = links[i] if links is not None else {}
        item = {"population": population, "attachment_sha256": digest,
                "attachment_readback_verified": False}
        if links_for_pin:
            item["exact_anchor_count"] = links_for_pin["matched_exact_attachment_anchors"]
            item["correct_role_label_count"] = links_for_pin["population_label_matches"]
            item["conflicting_role_label_count"] = links_for_pin["conflicting_population_labels"]
            item["explicit_candidate_anchor_date_count"] = links_for_pin["explicit_candidate_date_label_matches"]
        try:
            raw = _read(store, digest, size, MAX_ATTACHMENT)
            item["attachment_readback_verified"] = True
            profile = scanner(raw, population)
            item["physical_docbook_profile"] = profile
            if (item.get("exact_anchor_count") == item.get("correct_role_label_count") == 1
                    and item.get("conflicting_role_label_count") == 0):
                # DOC metadata / HTTP headers are never accepted as edition evidence.
                dates = profile["labelled_heading_date_clues"]
                trusted_header = profile["authority_heading_cue"] and profile["population_heading_cue"]
                if (trusted_header and dates == [day]) or (
                    item["explicit_candidate_anchor_date_count"] == 1 and (not dates or dates == [day])
                ):
                    item["candidate_edition_source_evidence"] = day
        except Exception as exc:
            item["error_type"] = type(exc).__name__
        results.append(item)
    return {
        "scope": "rovigo_december_exact_doc_pair_source_only", "robot_revision": REVISION,
        "official_landing_sha256": landing[1], "official_landing_verified": links is not None,
        "review_only": True, "population_complete": False, "source_edition_approved": False,
        "privacy_approved": False, "public_release_eligible": False, "public_promotions": 0,
        "postgresql_writes": 0, "results": results,
    }


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    cfg = StoreConfig.from_env()
    report = audit(EvidenceStore(client_for(cfg), cfg))
    print(json.dumps(report, sort_keys=True))
    return int(not report["official_landing_verified"] or
               any("physical_docbook_profile" not in row for row in report["results"]))


if __name__ == "__main__":
    raise SystemExit(main())
