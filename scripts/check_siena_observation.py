"""Private replay of Siena's reviewed partial listing. No row-level output."""
from hashlib import sha256
from pathlib import Path

from white_list_archive.acquisition import siena_presence_audit as review

URL = "https://prefettura.interno.gov.it/sites/default/files/94/2026-12/white-nuova-28.pdf"
DIGEST = "219f281e59707e60301674589ded240346e462fd5b016a06b77288c07bbc6dc7"
SIZE = 951475
OBSERVED = "2026-12-26"
FIRST = "2026-12-18T10:42:39.338661+00:00"

# The decision concerns this entire protected comparison, not any PDF which
# happens to reach the disclosure threshold. See job 160531464270.
REVIEWED = dict(
    state="diagnostic_only", threshold_met=True,
    pages=13, rendered_pages=13, unavailable_pages=0, tables=20,
    physical_rows=493, physical_cells=3451, verified_headers=8,
    bound_rows=139, aligned_rows=136, image_checked_cells=3451,
    image_disagreeing_cells=33, image_held_rows=11, margin_regions=73,
    margin_text_disagreements=3, margin_held_pages=3,
    candidate_keys=14, held_bound_rows=125,
)


def verify(path, expected):
    """Stop if the archived pin, coverage, exclusions or candidate count change."""
    try:
        if (type(expected) is not int or expected != REVIEWED["candidate_keys"]
                or review.FIRST != FIRST or review.PINS["listed"][:3] != (URL, DIGEST, SIZE)):
            raise ValueError()
        with Path(path).open("rb") as source:
            raw = source.read(SIZE + 1)
        if len(raw) != SIZE or sha256(raw).hexdigest() != DIGEST:
            raise ValueError()
        report = review.audit(raw)
        if (report != REVIEWED
                or any(type(report[k]) is not type(v) for k, v in REVIEWED.items())
                or min(expected, report["held_bound_rows"]) < 10
                or expected + report["held_bound_rows"] != report["bound_rows"]):
            raise ValueError()
        return expected
    except Exception:
        raise ValueError("Siena aggregate verification failed") from None
