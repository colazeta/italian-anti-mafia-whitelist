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



def _authority_summary(first, second):
    """Fixed booleans only, no source heading text or alternative authority names."""
    keys = ("literal_authority", "spaced_authority_clue", "other_authority_clue", "territory_clue")
    return {"pdfplumber": {k: first.get(k) is True for k in keys},
            "pdfium": {k: second.get(k) is True for k in keys},
            "pdfium_available": second.get("available") is True,
            "conflict_excluded": all(signal.get("other_authority_clue") is False
                                     for signal in (first, second)),
            "both_positive": all(signal.get("literal_authority") is True
                                 or signal.get("spaced_authority_clue") is True
                                 for signal in (first, second))}

def _discover(raw, role, width, stage):
    records, counts = [], Counter()
    candidate = None
    stage[0] = "pdf_open"
    with pdfplumber.open(BytesIO(raw)) as document:
        stage[0] = "page_count"
        total = len(document.pages)
        if not 1 <= total <= sv.qa.MAX_PAGES:
            raise ValueError
        for number, page in enumerate(document.pages, 1):
            stage[0] = "page_geometry"
            if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                raise ValueError
            stage[0] = "footer_margin"
            margin = page.crop((0, page.height * .84, page.width, page.height)).extract_text() or ""
            if len(margin) > sv.qa.MAX_TEXT:
                raise ValueError
            stage[0] = "footer_label"
            labels = [sv._text(line) for line in margin.splitlines()
                      if sv._text(line).casefold().startswith("aggiornato")]
            if len(labels) != 1:
                raise ValueError
            stage[0] = "footer_date"
            day = sv.qa._savona_update_date(labels[0], latest_date=CAPTURE_CEILING)
            if day is None or (candidate is not None and candidate != day):
                raise ValueError
            candidate = day
            spec = SimpleNamespace(day=date.fromisoformat(day), profile={role: (total, width)})
            stage[0] = "footer_numbering"
            counts["numbered_footers"] += sv._footer(page, number, total, spec.day)
            if number == 1:
                stage[0] = "population_title"
                boundary = sv.qa._savona_first_preheader_bottom(page, role)
                prefix = sv.qa._savona_first_preheader(page, role)
                opposite = "applicant" if role == "listed" else "listed"
                if (boundary is None or not sv.qa._SAVONA_TITLES[role].search(prefix)
                        or sv.qa._SAVONA_TITLES[opposite].search(prefix)):
                    raise ValueError
                stage[0] = "authority_readback"
                first = sv._authority(prefix)
                try:
                    second = sv._second_reading(raw, page, boundary)
                except Exception:
                    second = {"available": False}
                authority = _authority_summary(first, second)
                stage[1:] = [authority]
                if not authority["pdfium_available"] or not authority["conflict_excluded"]:
                    raise ValueError
                if not authority["both_positive"]:
                    # No conflict is not proof of the authority. Reuse the
                    # existing bounded optical reader as a clue only. Still
                    # collect the independent physical balances below, but
                    # never return an admitted profile for this role.
                    clue = sv.qa._savona_december_optical_authority(raw, page, role)
                    allowed = {"exact_authority_clue", "conflicting_role_clue", "not_found",
                               "not_eligible", "unavailable"}
                    authority["optical_clue"] = clue if clue in allowed else "unavailable"
                    if authority["optical_clue"] == "conflicting_role_clue":
                        raise ValueError
            stage[0] = "row_geometry"
            records.extend(sv._rows(page, role, number, len(records), counts, spec))
            page.close()
        stage[0] = "whole_document_balance"
        if (counts["footers_outside_table"] != total or counts["role_in_title_rows"] != total
                or counts["physical_rows"] != len(records) + 2 * total
                or counts["physical_cells"] != width * counts["physical_rows"]):
            raise ValueError
    stage[0] = "dual_reader"
    comparison = sv._cross_check(raw, records)
    n = len(records)
    if (comparison.get("available") is not True or comparison.get("rows") != n
            or comparison.get("ordinal_matches") != n or comparison.get("name_matches") != n
            or (role == "listed" and comparison.get("outcome_matches") != n)):
        raise ValueError
    stage[0] = "wording_census"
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
    """Only exact observed bytes; return aggregate candidate or fixed failure stages."""
    if type(originals) is not dict or set(originals) != set(PINS):
        return None
    for role, (digest, size, _) in PINS.items():
        raw = originals[role]
        if (type(raw) is not bytes or len(raw) != size or not raw.startswith(b"%PDF-")
                or sha256(raw).hexdigest() != digest):
            return None
    vetoes = dict(distribution=False, publication_approved=False,
                  integral_approved=False, profile_approved=False)
    profiles, failures, authority_checks, diagnostic = {}, {}, {}, {}
    for role, spec in PINS.items():
        stage = ["pdf_open"]
        try:
            profile = _discover(originals[role], role, spec[2], stage)
        except Exception:
            # Never include exception messages, field values, or part profiles.
            failures[role] = stage[0]
        else:
            if len(stage) == 2 and not stage[1]["both_positive"]:
                failures[role] = "authority_readback"
                diagnostic[role] = profile
            else:
                profiles[role] = profile
        if len(stage) == 2:
            authority_checks[role] = stage[1]
    if failures:
        result = dict(failure_stages=failures, **vetoes)
        if authority_checks:
            result["authority_checks"] = authority_checks
        if diagnostic:
            result["unconfirmed_authority_physical_census"] = diagnostic
        return result
    if len({item["footer_candidate"] for item in profiles.values()}) != 1:
        return dict(failure_stages={"pair": "footer_date_disagreement"}, **vetoes)
    return dict(profiles=profiles, **vetoes)
