"""Private comparison of two exact Reggio PDF pairs, with aggregate output only."""
from collections import Counter
from hashlib import sha256
import re

from .reggio_archive_census import PINS, candidate_record, content_profile, source_date
from ..parsers.multi_prefecture_tables import _clean
from ..publishing.publication_handoff import records_digest

MARKER = "Compare the exact Reggio December margins and exception contexts"

# Full candidate digests from protected runs 44825613270 and 48889756063.
# These bind review evidence only.
_DIGESTS = {
    "listed": ("e78258b4a61f9e8df9e378cb8a79ec622055082cb89b4ebb80371c7621994049",
               "30847caa1337caf8d44c950f3e008e5b3dc8c4823c36beb76872458a54697a4c"),
    "applicant": ("884582c859d5d272b16084d5e3f79334229a6d02097db53e5ff0111591be9b7f",
                  "b9af34547d703160f51e1c8bcbe0221fe53f642d322b13fb42264a0353691635"),
}
_DATE = r"(?<!\w)0?2(?:\s*[/.-]\s*12\s*[/.-]\s*|[\s.-]+dic(?:embre)?[\s.-]+)2026(?!\w)"
_LABEL = r"\b(?:aggiornat[oaie]\s+al|(?:data\s+(?:di\s+)?)?aggiornamento(?:\s+al)?)\s*:?\s*"
_PAGE = r"\bpag(?:ina)?\.?\s*(\d{1,3})\s*(?:di|/)\s*(\d{1,3})\b"


def _margin_flags(header, footer, population, pno, total):
    """Distinguish a printed footer from a labelled update or a title."""
    def text(line):
        return re.sub(r"\S*\.pdf\b\S*|https?://\S+", "", _clean(line).casefold())

    lines = [text(line) for line in header.splitlines() if line.strip()]
    below = text(footer)
    heading = (r"\b(?:iscritt[ei]|iscrizion[ei]\s+effettuate)\b" if population == "listed"
               else r"\b(?:richiedent[ei]|richiest[ae]|istanz[ae])\b")
    titles = [i for i, line in enumerate(lines) if re.search(r"\b(?:elenco|foglio)\b", line)
              and re.search(heading, line)]
    date_near_title = any(re.search(_DATE, lines[i]) or
                          (i + 1 < len(lines) and re.match(_LABEL + _DATE, lines[i + 1]))
                          for i in titles)
    pagination = [(int(a), int(b)) for a, b in re.findall(_PAGE, below)]
    dated = bool(re.search(_DATE, below))
    paginated = pagination == [(pno, total)]
    return {
        "pages_checked": 1,
        "authority_above_table": bool(re.search(r"\bprefettura\s+di\s+reggio\s+calabria\b", " ".join(lines))),
        "population_title_above_table": bool(titles),
        "dec02_near_population_title": date_near_title,
        "dec02_above_table": any(re.search(_DATE, s) for s in lines),
        "dec02_update_label": any(re.search(_LABEL + _DATE, s) for s in lines + [below]),
        "dec02_below_table": dated,
        "exact_footer_pagination": paginated,
        "dec02_with_exact_footer_pagination": dated and paginated,
    }


def local_dates(raw, base, attachments):
    """Count dates in bounded, single-link blocks independently of the link text."""
    from .dec03_landing_review import _population_label, MAX_HTML
    from .novara_dec08_local_context import _Probe, _normalise

    if len(raw) > MAX_HTML:
        raise ValueError("Reggio landing size bound")
    probe = _Probe(base, {item[1]: item[0] for item in attachments})
    probe.feed(raw.decode("utf-8", errors="strict"))
    probe.close()
    counts = {}
    for population, url, *_ in attachments:
        eligible = dated = labelled = conflicts = 0
        for link in probe.links[url]:
            if not link.closed:
                raise ValueError("Reggio anchor unclosed")
            if _population_label(_normalise(link.parts)) != population:
                continue
            blocks = [_normalise(c.parts) for c in link.contexts
                      if c.links == 1 and not c.overflow and not c.unrelated_links
                      and c.roles == {population} and c.parts]
            blocks = [b for b in blocks if b and ".pdf" not in b and "://" not in b]
            if any(_population_label(b) not in {None, population} for b in blocks):
                conflicts += 1
                continue
            eligible += int(bool(blocks))
            dated += int(any(re.search(_DATE, b) for b in blocks))
            labelled += int(any(re.search(_LABEL + _DATE, b) for b in blocks))
        counts[population] = {"eligible_link_contexts": eligible, "conflicting_link_contexts": conflicts,
                              "dec02_in_local_text": dated, "dec02_local_update_label": labelled}
    return counts


def _contexts(rows, population):
    """Hold only in memory. Preserve multiplicity and field position."""
    groups = {k: Counter() for k in ("data_rows", "unknown_outcomes", "malformed_dates",
              "raw_only_identifiers", "blank_identifiers", "sixteen_character_identifiers",
              "blank_activities", "blank_offices", "blank_dates")}
    listed = population == "listed"
    for cells in rows:
        cues = Counter()
        content_profile(cells, population, cues)
        groups["data_rows"][cells[1:]] += 1
        context = cells[1], cells[4]
        if cues["outcome_other"] or (not listed and not cells[-1]):
            groups["unknown_outcomes"][context, cells[-1]] += 1
        if not cells[4]:
            groups["blank_identifiers"][context] += 1
        elif cues["identifier_other_shape"]:
            groups["raw_only_identifiers"][context] += 1
        elif len(cells[4]) == 16:
            groups["sixteen_character_identifiers"][context] += 1
        if not cells[2]:
            groups["blank_offices"][context] += 1
        if not cells[7 if listed else 5]:
            groups["blank_activities"][context] += 1
        for index in ((5, 6) if listed else (6,)):
            if not cells[index]:
                groups["blank_dates"][context, index] += 1
            elif not source_date(cells[index]):
                groups["malformed_dates"][context, index, cells[index]] += 1
    return groups


def _comparison(earlier, later, population):
    old, new = (_contexts(rows, population) for rows in (earlier, later))
    return {k: {"common": (new[k] & old[k]).total(),
                "december_unmatched": (new[k] - old[k]).total(),
                "november_unmatched": (old[k] - new[k]).total()} for k in new}


class Comparison:
    """Observe the two bounded table scans without opening either PDF again."""

    def __init__(self, population, previous, current, digest):
        from .dec03_projection_review import REVIEW_PINS
        self.population = population
        _, self.previous_digest, size = next(p for p in PINS if p[0] == population)
        if (len(previous) != size or sha256(previous).hexdigest() != self.previous_digest
                or digest != REVIEW_PINS["reggio-calabria", population][0]
                or sha256(current).hexdigest() != digest):
            raise ValueError("Reggio comparison original mismatch")
        self.records = []
        self.before = []
        self.margins = Counter()

    def prior_table(self, pno, page, table, rows):
        for rno, row in enumerate(rows, 1):
            values = [str(cell or "").strip() for cell in row]
            if values and re.fullmatch(r"[0-9]+", values[0]) and any(values[1:]):
                self.records.append(candidate_record(values, self.population, self.previous_digest, pno, rno))
                self.before.append(tuple(map(_clean, values)))

    def current_table(self, pno, page, table, rows):
        # Exclude every glyph touching or crossing the grid, even on sparse pages.
        top, bottom = table.bbox[1], table.bbox[3]
        if not page.bbox[1] <= top < bottom <= page.bbox[3]:
            raise ValueError("Reggio margin bounds")
        header = page.filter(lambda obj: obj["bottom"] < top).extract_text()
        footer = page.filter(lambda obj: obj["top"] > bottom).extract_text()
        if len(header) + len(footer) > 16000:
            raise ValueError("Reggio margin text bound")
        self.margins.update(_margin_flags(header, footer, self.population, pno, len(page.pdf.pages)))

    def finish(self, rows, projection, pages):
        if (self.margins["pages_checked"] != pages or
                (records_digest(self.records), projection["candidate_records_sha256"]) != _DIGESTS[self.population]):
            raise ValueError("Reggio comparison projection or page mismatch")
        contexts = _comparison(self.before, (r[3] for r in rows), self.population)
        unknown = contexts["unknown_outcomes"]
        if (unknown["common"] + unknown["december_unmatched"]
                != projection["candidate_status_counts"].get("other_or_unknown", 0)):
            raise ValueError("Reggio unknown outcome denominator")
        return {"margin_page_counts": dict(self.margins), "context_counts": contexts,
                "both_candidate_digests_verified": True, "edition_date_approved": False,
                "privacy_approved": False, "public_release_eligible": False}
