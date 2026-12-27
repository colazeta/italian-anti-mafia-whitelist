"""Private replay of the exact Rovigo pair. Return aggregate checks only."""
from hashlib import sha256
from pathlib import Path
import sys

from white_list_archive.acquisition import rovigo_intake as word


def verify(listed, applicant, expected=None):
    originals = {}
    for role, file in (("listed", listed), ("applicant", applicant)):
        digest, size = word._DEC21_PINS[role]
        with Path(file).open("rb") as source:
            raw = source.read(size + 1)
        if len(raw) != size or sha256(raw).hexdigest() != digest:
            raise ValueError("Unsupported source revision")
        originals[role] = raw
    report = word.inspect_pair(originals)["listed"]
    strict = report["rovigo_listing_review"]
    review = report["rovigo_ordered_review"]
    n = review.get("candidate_keys")
    if (strict.get("header_verified") is not True or review.get("threshold_met") is not True
            or review.get("order_verified") is not True or review.get("contiguous") is not True
            or review.get("ambiguous_gap") is not False
            or review["aligned_rows"] != review["shared_candidates"]
            or review["prefix_matches"] + review["suffix_matches"] != review["aligned_rows"]
            or review["aligned_rows"] != report["docbook"]["candidate_rows"]
            or review["aligned_rows"] + 1 != report["native"]["candidate_rows"]
            or type(n) is not int or n < 10 or review["aligned_rows"] < n
            or any(n + review["held_" + engine] != report[engine]["candidate_rows"]
                   for engine in ("native", "docbook"))
            or (expected is not None and (type(expected) is not int or n != expected))):
        raise ValueError("Aggregate check failed")
    return n


def main(args):
    try:
        if len(args) not in (2, 3):
            raise ValueError()
        n = verify(args[0], args[1], int(args[2]) if len(args) == 3 else None)
    except Exception:
        print("Rovigo listing review unavailable or mismatched", file=sys.stderr)
        return 1
    print("rovigo listed candidate_keys", n)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
