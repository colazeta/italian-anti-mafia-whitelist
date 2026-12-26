"""Private replay of an exact single PDF. Print no row or cell values."""
from pathlib import Path
import sys

from white_list_archive.acquisition import single_pdf_intake as pdf


def verify(key, path, expected=None):
    if key not in REVIEWED:
        raise ValueError("Unsupported source revision")
    role, _, _, _, size, _ = pdf.PINS[key]
    with Path(path).open("rb") as source:
        report = pdf.profile(key, source.read(size + 1))
    n = report.get("candidate_keys")
    if (report.get("role") != role or report.get("threshold_met") is not True
            or type(n) is not int or n != REVIEWED[key] or n < 10
            or not report["verified_headers"] or report["unavailable_pages"]
            or not n <= report["aligned_rows"] <= report["bound_rows"] <= report["physical_rows"]
            or n + report["held_bound_rows"] != report["bound_rows"]
            or (expected is not None and (type(expected) is not int or n != expected))):
        raise ValueError("Aggregate check failed")
    return n


def main(args):
    try:
        if len(args) not in (2, 3):
            raise ValueError()
        key = args[0]
        n = verify(key, args[1], int(args[2]) if len(args) == 3 else None)
    except Exception:
        print("PDF review unavailable or mismatched", file=sys.stderr)
        return 1
    print(key, pdf.PINS[key][0], "candidate_keys", n)
    return 0


REVIEWED = {"isernia": 42}


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
