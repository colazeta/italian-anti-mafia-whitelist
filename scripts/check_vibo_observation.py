"""Private replay of Vibo Valentia's dated requests on the exact archived landing and PDF."""
from hashlib import sha256
from pathlib import Path
import sys

import vibo_successor_review as vibo

LANDING = ("d79e2117fd9722d469414577e8af4ee069a4c9fe709109d2c8364ffae211fb6d", 79758)


def verify(landing, applicant, expected=None):
    page, original = vibo.PINS["applicant"]
    documents = []
    for path, (digest, size) in ((landing, LANDING), (applicant, original[1:])):
        with Path(path).open("rb") as source:
            raw = source.read(size + 1)
        if len(raw) != size or sha256(raw).hexdigest() != digest:
            raise ValueError("Unsupported source revision")
        documents.append(raw)
    links = vibo.landing_clues(documents[0], vibo.HOST+page[0], vibo.HOST+original[0], "applicant")
    if links["role_association"] is not True:
        raise ValueError("Unbound source")
    report = vibo.document_profile(documents[1], "applicant")
    review = report["application_review"]
    n = review.get("candidate_keys")
    if (review.get("header_verified") is not True or review.get("threshold_met") is not True
            or type(n) is not int or n < 10 or review["exact_candidate_rows"] < n
            or n + review["held_or_repeated_rows"] + review["blank_agreement_rows"]
            + report["header_rows"] != report["physical_rows"]
            or (expected is not None and n != expected)):
        raise ValueError("Aggregate check failed")
    return n


def main(args):
    try:
        if len(args) not in (2, 3):
            raise ValueError()
        n = verify(args[0], args[1], int(args[2]) if len(args) == 3 else None)
    except Exception:
        print("Vibo application review unavailable or mismatched", file=sys.stderr)
        return 1
    print("vibo-valentia applicant candidate_keys", n)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
