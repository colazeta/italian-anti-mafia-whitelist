"""Read-only anchor evidence for the two pinned ordinary Napoli editions."""
import json
import re

from .dec03_landing_review import HOST, MAX_HTML, _Anchors, _read, review_html

REVISION = "b78d66562504a2907a221a39eaf475c12e708799"
DAY = "2026-12-07"
PAGE_ROOT = HOST + "/it/prefetture/napoli/white-list-elenco-imprese-"
FILE_ROOT = HOST + "/sites/default/files/79/2026-12/"
SOURCES = (
    ((PAGE_ROOT + "iscritte", "1c9196611c464a4c700424b1726a5b0fa918b4ddd4525730111809ed4a3b7acc", 84916),
     ("listed", FILE_ROOT + "whitelistprefnapoli_iscritte_07-12-26.pdf",
      "fa6af8a87f344d2d610eecf1dbf6e88487c7d991ab8baf7e4716f536fe888d1b", 3173117, DAY)),
    ((PAGE_ROOT + "richiedenti", "c238dd40285c0b6717e5ff268f80c3c52610b00d594aa4cd180a669477391ff7", 84746),
     ("applicant", FILE_ROOT + "ditterichiedenti_wl_07-12-26.pdf",
      "9ca4bbbddb0b7383a54adb199185a942acc50b7356dde715fa8190246bf9111d", 3583774, DAY)),
)
MAX_NAPOLI_BYTES = 3_600_000


def dated_napoli_title(raw, landing_url, attachment_url, population):
    # The institution also uses a complete title followed by the edition date,
    # without "al" or "del"; require authority and role in that same anchor.
    parser = _Anchors(landing_url, [attachment_url])
    parser.feed(raw.decode("utf-8", errors="strict"))
    parser.close()
    labels = parser.labels[attachment_url]
    role = r"iscritt[ei]" if population == "listed" else r"richiedent[ie](?:\s+(?:l['’]\s*)?iscrizion[ei])?"
    return len(labels) == 1 and bool(re.fullmatch(
        rf"elenco (?:ditte|imprese) {role} (?:alla |in )?white list(?: di)? napoli "
        rf"(?:0?7 dicembre 2026|0?7[./-]12[./-]2026)", labels[0]
    ))


def audit(store, sources=SOURCES):
    pins = tuple(pin for _, pin in sources)
    results = []
    for index, (landing, pin) in enumerate(sources):
        row = {"population": pin[0], "attachment_sha256": pin[2],
               "landing_sha256": landing[1], "official_landing_verified": False,
               "attachment_readback_verified": False, "explicit_edition_evidence": False}
        try:
            raw = _read(store, landing[1], landing[2], MAX_HTML)
            labels = review_html(raw, landing[0], pins)
            row["dated_napoli_attachment_title"] = dated_napoli_title(raw, landing[0], pin[1], pin[0])
            row.update(labels[index])
            row["opposite_attachment_anchors"] = sum(
                label["matched_exact_attachment_anchors"] for i, label in enumerate(labels) if i != index
            )
            row["official_landing_verified"] = True
        except Exception:
            pass  # Deliberately never emit remote or row text.
        try:
            row["attachment_readback_verified"] = _read(
                store, pin[2], pin[3], MAX_NAPOLI_BYTES
            ).startswith(b"%PDF-")
        except Exception:
            pass
        row["explicit_edition_evidence"] = (
            row["official_landing_verified"] and row["attachment_readback_verified"]
            and row.get("matched_exact_attachment_anchors") == 1
            and row.get("population_label_matches") == 1
            and row.get("conflicting_population_labels") == 0
            and (row.get("explicit_candidate_date_label_matches") == 1
                 or row.get("dated_napoli_attachment_title", False))
        )
        results.append(row)
    return {"scope": "napoli_december_07_two_exact_landings_source_only",
            "robot_revision": REVISION, "results": results,
            "source_edition_approved": False, "population_complete": False,
            "public_release_eligible": False, "public_promotions": 0, "postgresql_writes": 0}


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    cfg = StoreConfig.from_env()
    report = audit(EvidenceStore(client_for(cfg), cfg))
    print(json.dumps(report, sort_keys=True))
    return int(not all(row["official_landing_verified"] and row["attachment_readback_verified"]
                       for row in report["results"]))


if __name__ == "__main__":
    raise SystemExit(main())
