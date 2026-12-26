"""Source-section evidence for the frozen ordinary Ferrara table. No identity merges."""

import re
from collections import Counter

KEY = "ferrara-provincial-listed"
REFERENCE = "2026-09-20"
SHA = "0d631e678b7f85bb84d265b09b8de6fcffa09cc4a49b84be37c6c1d7b9dcd6d9"
RULE = "ferrara-ordinary-source-section-v1"
# Physical anchors (page, row or sentinel after the table, section).
HEADINGS = (
    (1, 2, "I"),
    (12, 1, "II"),
    (18, 1, "III"),
    (29, 1, "IV"),
    (44, 1, "V"),
    (56, 1, "VI"),
    (69, 1, "VII"),
    (72, 1, "VIII"),
    (73, 1, "IX"),
    (75, 11, "X"),  # detached title below all ten table rows
)


def position(token):
    m = re.fullmatch(r"p([1-9][0-9]*):r([1-9][0-9]*)", token)
    if not m or int(m[1]) > 87:
        raise ValueError("Invalid Ferrara pointer")
    return int(m[1]), int(m[2])


def heading(token):
    point = position(token)
    for page, row, section in reversed(HEADINGS):
        if point == (page, row):
            raise ValueError("Section header is not a record")
        if point > (page, row):
            return section, (
                f"p{page}:r{row}" if section != "X" else f"p{page}:heading"
            )
    raise ValueError("No preceding section header")


def section_link(record):
    """Derive a separate edge. Preserve physical continuations and source wording."""
    if (
        record.get("source_key"),
        record.get("reference_date"),
        record.get("capture_sha256"),
    ) != (KEY, REFERENCE, SHA):
        return None
    if (
        record["authority_key"],
        record["register_key"],
        record["population_scope"],
    ) != ("ferrara", "ferrara-ordinary", "listed"):
        raise ValueError("Unexpected register")
    locators = record["source_fields"]["physical_locators"]
    if not locators or not isinstance(locators, list):
        raise ValueError("Missing Ferrara evidence")
    positions = [position(p) for p in locators]
    if positions != sorted(set(positions)):
        raise ValueError("Duplicate or unordered continuation")
    evidence = {heading(p) for p in locators}
    boundary = len(evidence) != 1
    if boundary and not (positions[0][0] == 75 and positions[-1][0] == 76):
        raise ValueError("Cross-section continuation")
    # The identifier and expiry are on the primary row. Preserve and isolate
    # any subsequent fragment across the detached title from the section claim.
    section, anchor = heading(locators[0])
    return {
        "rule": RULE,
        "capture_sha256": SHA,
        "section": section,
        "heading": anchor,
        "boundary_review": boundary,
        "record_locator": record["record_locator"],
        "physical_locators": tuple(locators),
    }


def verify_links(edges):
    if not edges:
        return None
    points = [p for e in edges for p in e["physical_locators"]]
    groups = Counter(e["section"] for e in edges)
    if (
        len(edges) != 868
        or len(set(points)) != 896
        or len(points) != 896
        or len({e["record_locator"] for e in edges}) != 868
        or set(groups) != {h[2] for h in HEADINGS}
    ):
        raise ValueError("Incomplete or overlapping Ferrara scope")
    return {
        "rule": RULE,
        "records": len(edges),
        "physical_rows": len(points),
        "continuations": len(points) - len(edges),
        "section_counts": groups,
        "boundary_review": sum(e["boundary_review"] for e in edges),
    }
