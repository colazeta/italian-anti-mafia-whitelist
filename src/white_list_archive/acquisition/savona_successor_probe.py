"""Bounded profile discovery, never an approved Savona edition or a parser."""
from collections import Counter
from datetime import date
from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace

import pdfplumber
from . import savona_intake as sv

PINS = {
    "listed": ("9c836659bdb172982f6f53225de69fd9c356890d1a31687241753af7ed095bfc", 346908, 10),
    "applicant": ("8aa6a54cf13ace64ae60a4a1376b966a8e8acd7500c8a04942fba824bfe21008", 29524, 7),
}
# Earliest successfully captured date of these exact attachments; not the edition date.
CAPTURE_CEILING = date(2026, 12, 24)
WORDING = set(sv._STATUS) | {"other", "blank", "unbound", "in_istruttoria"}


def _discover(raw, role, width):
    records, counts = [], Counter()
    candidate = None
    with pdfplumber.open(BytesIO(raw)) as document:
        total = len(document.pages)
        if not 1 <= total <= sv.qa.MAX_PAGES:
            raise ValueError
        for number, page in enumerate(document.pages, 1):
            if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                raise ValueError
            margin = page.crop((0, page.height * .84, page.width, page.height)).extract_text() or ""
            if len(margin) > sv.qa.MAX_TEXT:
                raise ValueError
            labels = [sv._text(line) for line in margin.splitlines()
                      if sv._text(line).casefold().startswith("aggiornato")]
            if len(labels) != 1:
                raise ValueError
            day = sv.qa._savona_update_date(labels[0], latest_date=CAPTURE_CEILING)
            if day is None or (candidate is not None and candidate != day):
                raise ValueError
            candidate = day
            spec = SimpleNamespace(day=date.fromisoformat(day), profile={role: (total, width)})
            counts["numbered_footers"] += sv._footer(page, number, total, spec.day)
            if number == 1:
                boundary = sv.qa._savona_first_preheader_bottom(page, role)
                prefix = sv.qa._savona_first_preheader(page, role)
                opposite = "applicant" if role == "listed" else "listed"
                if (boundary is None or not sv.qa._SAVONA_TITLES[role].search(prefix)
                        or sv.qa._SAVONA_TITLES[opposite].search(prefix)):
                    raise ValueError
                first = sv._authority(prefix)
                second = sv._second_reading(raw, page, boundary)
                if (second.get("available") is not True or any(
                        signal.get("other_authority_clue") is not False
                        or not (signal.get("literal_authority") or signal.get("spaced_authority_clue"))
                        for signal in (first, second))):
                    raise ValueError
            records.extend(sv._rows(page, role, number, len(records), counts, spec))
            page.close()
        if (counts["footers_outside_table"] != total or counts["role_in_title_rows"] != total
                or counts["physical_rows"] != len(records) + 2 * total
                or counts["physical_cells"] != width * counts["physical_rows"]):
            raise ValueError
    comparison = sv._cross_check(raw, records)
    n = len(records)
    if (comparison.get("available") is not True or comparison.get("rows") != n
            or comparison.get("ordinal_matches") != n or comparison.get("name_matches") != n
            or (role == "listed" and comparison.get("outcome_matches") != n)):
        raise ValueError
    literal = Counter(sv._text(r.cells[4]).upper() for r in records if sv._text(r.cells[4]))
    wording = Counter(r.wording for r in records)
    if not set(wording) <= WORDING:
        raise ValueError
    return dict(footer_candidate=candidate, pages=total, width=width, document_positions=n,
                physical_rows=counts["physical_rows"], physical_cells=counts["physical_cells"],
                numbered_footers=counts["numbered_footers"],
                eleven_digit_fields=sum(sv.qa._savona_identifier_shape(k) == "eleven_digits" for k in
                                        (sv._text(r.cells[4]).upper() for r in records)),
                extra_identifier_occurrences=sum(v-1 for v in literal.values()),
                dual_read={k: comparison.get(k, 0) for k in
                           ("rows", "all_cells_match", "ordinal_matches", "name_matches",
                            "identifier_matches", "outcome_matches")},
                wording=dict(wording))


def candidate_profile(originals):
    """Only exact observed bytes; return aggregate candidate profile or no evidence."""
    try:
        if type(originals) is not dict or set(originals) != set(PINS):
            return None
        for role, (digest, size, _) in PINS.items():
            raw = originals[role]
            if (type(raw) is not bytes or len(raw) != size or not raw.startswith(b"%PDF-")
                    or sha256(raw).hexdigest() != digest):
                return None
        profiles = {role: _discover(originals[role], role, spec[2]) for role, spec in PINS.items()}
        if len({item["footer_candidate"] for item in profiles.values()}) != 1:
            return None
        return dict(profiles=profiles, distribution=False, publication_approved=False,
                    integral_approved=False, profile_approved=False)
    except Exception:
        return None
