"""Reconcile La Spezia's dated tables after independent series readback."""
from hashlib import sha256

from .la_spezia_archive_preflight import review_source_content

PINS = {
    "listed": ("6ab4bdba19b186db5371a7827f4b12b4ace4d30f1437c2dbacccec3d00d8620a", 148187, 358),
    "applicant": ("513d1d126cb538e693239d9f38fb85cf016f4acc767b041cb110e908b31e179e", 81784, 15),
}


def inspect_pair(originals):
    if originals.keys() != PINS.keys():
        raise ValueError("Both La Spezia populations required")
    result = {}
    for role, (digest, size, expected) in PINS.items():
        raw = originals[role]
        if len(raw) != size or sha256(raw).hexdigest() != digest:
            raise ValueError("Unreviewed La Spezia input")
        report = review_source_content(raw, role)
        residual = report["residual_table_review"]
        counts = report["counts"]
        headers = counts.get("exact_header_rows", 0)
        blanks = counts.get("blank_rows", 0)
        candidates = residual["attributed_physical_rows"]
        held = residual["unresolved_nonblank_rows"]
        if (report["physical_rows"] != expected or not candidates
                or headers + blanks + candidates + held != expected):
            raise ValueError("Incomplete physical census")
        result[role] = dict(
            physical_rows=expected, header_rows=headers, blank_rows=blanks,
            candidates=candidates, residual_rows=held,
            exact_overlap=residual["unresolved_shape_counts"].get("exact_tuple_overlap_with_attributed_rows", 0),
            unheaded_tables=sum(not t["exact_first_row_header"] for t in report["tables"]),
            missing_section_tables=sum(not t["single_section_label_candidate"]
                                       for t in report["tables"] if role == "listed"))
    return result
