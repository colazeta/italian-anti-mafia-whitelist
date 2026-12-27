"""Private, aggregate-only diagnostic for the exact December Rovigo pair."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import re
import depth_rovigo as reader
from depth_siena import _fiscal

EXPECTED = dict(listed=285, listed_rows=297, applicant=37, applicant_rows=48,
                doc_body_rows=42, applicant_agree_rows=42, doc_layout_equal=1,
                doc_roles=2, doc_reader_ready=1, doc_unclassified_rows=5,
                doc_complete_rows=37, doc_duplicate_rows=0, doc_overlap_rows=0,
                valid_code=37, named=42, complete_dates=42, no_note=42)


def _require(ok):
    if not ok:
        raise ValueError("Unverified Rovigo hold audit")


def _shape(raw):
    # No correction, reconstruction, extracted identifiers or status decisions.
    if reader._identifier(raw):
        return "valid_exact_eleven_digit"
    if not raw.strip():
        return "blank"
    if re.fullmatch(r"[0-9]{11}", raw):
        return "zero_prefix" if raw[:7] == "0000000" else "checksum_failure"
    if re.fullmatch(r"[0-9]+", raw):
        return "short_digits" if len(raw) < 11 else "long_digits"
    if _fiscal(raw):
        return "literal_fiscal_checksum_valid"
    if re.fullmatch(r"[A-Za-z0-9]{16}", raw):
        return "literal_fiscal_shape_unverified"
    if len(re.findall(r"[0-9]{11}", raw)) > 1:
        return "multiple_digit_runs"
    if re.search(r"[0-9]{11}", raw):
        return "embedded_digit_run"
    return "other_nonexact"


def _classify(native, other, veto):
    receipt = reader._screen(native, other, veto)
    _require(all(receipt.get(k) == v for k, v in EXPECTED.items()))
    left, right = reader._layout(*native), reader._layout(*other)
    _require(left and right and left == right)
    col, table, okay = left
    _require(okay and len(table) == 43)
    shapes = Counter()
    held_other = 0
    for row in table[1:]:
        shape = _shape(row[col["identifier"]])
        if shape == "valid_exact_eleven_digit":
            continue
        shapes[shape] += 1
        # Independently report co-occurring semantic vetoes without repairing
        # or treating a literal fiscal-code shape as an admissible company.
        held_other += int(any(reader._HOLD.search(reader._token(c)) for c in row)
                          or any(reader.word._DATE.search(c) for j, c in enumerate(row)
                                 if j != col["application_date"]))
    _require(sum(shapes.values()) == EXPECTED["doc_unclassified_rows"])
    return {"identifier_hold_rows": EXPECTED["doc_unclassified_rows"],
            "restricted_shape_counts": dict(sorted(shapes.items())),
            "held_rows_with_additional_semantic_veto": held_other,
            "approval": False, "publications": 0}


def audit(listed, applicant):
    # Reuse the exact existing pin, two readers, and listing veto. Do not
    # access a new source, change the reader, or emit exception details.
    try:
        for role, raw in (("listed", listed), ("applicant", applicant)):
            digest, size = reader.word._DEC21_PINS[role]
            _require(type(raw) is bytes and len(raw) == size and sha256(raw).hexdigest() == digest)
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            veto = reader._legacy(listed, applicant)
            native, other = reader.word._native(applicant), reader._writer(applicant)
            return _classify(native, other, veto)
    except Exception:
        raise ValueError("Unverified Rovigo hold audit") from None
