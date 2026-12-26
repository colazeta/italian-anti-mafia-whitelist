"""Private replay of the bounded Latina application review, aggregate output only."""
import sys
from pathlib import Path

from white_list_archive.acquisition import paired_intake


def verify(listed, applicant, expected=None):
    if paired_intake.PAIRS["latina"] != paired_intake._LATINA_REVIEW_PAIR:
        raise ValueError("Unsupported source revision")
    originals = {}
    for role, path in (("listed", listed), ("applicant", applicant)):
        size = paired_intake._LATINA_REVIEW_PAIR[role][1]
        with Path(path).open("rb") as source:
            originals[role] = source.read(size + 1)
    report = paired_intake.inspect_pair(originals, "latina")["applicant"]
    review = report["latina_application_review"]
    count = review.get("candidate_keys")
    if (review.get("threshold_met") is not True or type(count) is not int or count < 10
            or count + review["held_or_repeated_keys"] != report["dated_intersection"]["common_dated_keys"]
            or (expected is not None and count != expected)):
        raise ValueError("Aggregate check failed")
    return count


def main(args):
    try:
        if len(args) not in (2, 3):
            raise ValueError()
        count = verify(args[0], args[1], int(args[2]) if len(args) == 3 else None)
    except Exception:
        print("Latina application review unavailable or mismatched", file=sys.stderr)
        return 1
    print("latina applicant candidate_keys", count)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
