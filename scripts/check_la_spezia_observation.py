"""Private replay of one complete dated applicant table. Never accept a later wrapper."""
from hashlib import sha256
from pathlib import Path
import sys

from white_list_archive.acquisition.la_spezia_applicant import inspect_applicant
from white_list_archive.acquisition.la_spezia_archive_preflight import review_source_content
from white_list_archive.acquisition.landing_drift import _read
from white_list_archive.acquisition.release_readiness import explicit_update_date


DIGEST = "c1b8b81d88f283e74ddde34735a4753938aff464d9de40afb98472f1baa07bb7"
SIZE = 81614
CAPTURED = "2026-12-26T00:08:43.622438+00:00"
OBSERVED = "2026-12-26"
PAGE_UPDATED = "2026-12-21"
COUNT = 13
URL = ("https://prefettura.interno.gov.it/it/prefetture/spezia/"
       "elenco-ditte-hanno-richiesto-iscrizione-alla-white-list")


def verify(path, expected=None):
    """Use the exact original checked by the protected census, with no row output."""
    with Path(path).open("rb") as source:
        raw = source.read(SIZE + 1)
    if (len(raw) != SIZE or sha256(raw).hexdigest() != DIGEST or COUNT < 10
            or (expected is not None and (type(expected) is not int or expected != COUNT))):
        raise ValueError("Unreviewed observation")
    page = _read(raw, "applicant")
    if len(page.tables) != 1 or explicit_update_date(raw, CAPTURED) != PAGE_UPDATED:
        raise ValueError("Unverified page")
    physical = review_source_content(raw, "applicant")
    counts = physical["counts"]
    checked = inspect_applicant(raw, digest=DIGEST, size=SIZE, observed=OBSERVED)
    if (page.rows != COUNT + 1 or physical["physical_rows"] != page.rows
            or counts.get("exact_header_rows") != 1
            or counts.get("data_shaped_rows_under_exact_header") != COUNT
            or counts.get("outcome_nonblank_review_required", 0)
            or physical["residual_table_review"]["unresolved_nonblank_rows"]
            or checked["physical_rows"] != page.rows or checked["header_rows"] != 1
            or checked["held_duplicate"] or checked["held_invalid"]
            or checked["unique_dated_documentary_candidates"] != COUNT):
        raise ValueError("Applicant table not fully reconciled")
    return COUNT


def main(args):
    try:
        if len(args) not in (1, 2):
            raise ValueError()
        count = verify(args[0], int(args[1]) if len(args) == 2 else None)
    except Exception:
        print("La Spezia application review unavailable or mismatched", file=sys.stderr)
        return 1
    print("la-spezia applicant candidate_keys", count)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
