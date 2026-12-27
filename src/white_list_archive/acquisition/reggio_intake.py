"""Private, byte-pinned replay of the December Reggio Calabria PDF pair.

The earlier protected comparisons independently pinned both the physical
profiles (all cells, including headers and placeholders) and every field of
the source projections. A newly captured pair must pass both comparisons.
No reference date is inferred from filenames, PDF metadata or row dates.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
import re

import pdfplumber

from . import dec03_family_census as family
from . import dec03_projection_review as projection
from . import reggio_december_comparison as comparison
from ..parsers.multi_prefecture_tables import _clean
from ..publishing.publication_handoff import records_digest

AUTHORITY = "reggio-calabria"
ROLES = ("listed", "applicant")
TARGET = "2026-12-02"
_MONTHS = ("gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic")
_SEP = r"(?:\s*[-–—./]\s*|\s+)"
_STAMP = re.compile(
    r"(?<!\w)(?:([0-3]?\d)" + _SEP +
    r"([01]?\d|gen(?:naio)?|feb(?:braio)?|mar(?:zo)?|apr(?:ile)?|mag(?:gio)?|giu(?:gno)?|"
    r"lug(?:lio)?|ago(?:sto)?|set(?:tembre)?|ott(?:obre)?|nov(?:embre)?|dic(?:embre)?)\.?"
    + _SEP + r"(20\d\d|\d\d)|(20\d\d)-([01]\d)-([0-3]\d))(?!\w)")
_UPDATE = re.compile(r"\b(?:aggiornat[oaie]\s+(?:al|il)|(?:data\s+(?:di\s+)?)?aggiornamento"
                     r"(?:\s+(?:al|del))?|agg\.\s*al)\s*[:\-]?\s*$")
_TITLES = {"listed": re.compile(r"\b(?:iscritt[ei]|iscrizioni effettuate)\b"),
           "applicant": re.compile(r"\b(?:richiedent[ei]|richiest[ae]|istanz[ae]|domand[ae])\b")}


@dataclass(frozen=True)
class PrivateBatch:
    # Never log or serialise this object. Only diagnostics can leave the worker.
    records: tuple[dict, ...] = field(repr=False)
    diagnostics: dict


def _stamp(m):
    if m[4]:
        return date(int(m[4]), int(m[5]), int(m[6])).isoformat()
    month = int(m[2]) if m[2].isdigit() else _MONTHS.index(m[2][:3]) + 1
    # Short years are compared only as a clue for the pinned 2026 pair.
    year = int(m[3]) if len(m[3]) == 4 else 2000 + int(m[3])
    return date(year, month, int(m[1])).isoformat()


def _signals(text, role):
    """Report only fixed page-level categories. Never return dates from rows."""
    lines = [_clean(re.sub(r"\S*\.pdf\b\S*|https?://\S+", "", line.casefold()))
             for line in text.splitlines() if line.strip()]
    signals = set()
    prior = ""
    for line in lines:
        for m in _STAMP.finditer(line):
            try:
                stamp = _stamp(m)
            except ValueError:
                signals.add("invalid_date")
                continue
            prefix = line[:m.start()].strip()
            labelled = bool(_UPDATE.search(prefix or prior))
            title = (bool(re.search(r"\b(?:elenco|foglio|white\s*list)\b", prefix))
                     and bool(_TITLES[role].search(prefix))
                     and not _TITLES[ROLES[1 - ROLES.index(role)]].search(prefix))
            if stamp == TARGET:
                signals.add("dec02")
                signals.add("dec02_short_year" if m[3] and len(m[3]) == 2 else "dec02_full_year")
                if labelled:
                    signals.add("dec02_update_label")
                if title:
                    signals.add("dec02_population_title")
            else:
                signals.add("other_calendar_date")
                if title or labelled:
                    signals.add("conflicting_title_or_update")
        prior = line
    return signals


def _observe(counts, role, total_pages):
    def observe(pno, page, table, rows):
        top, bottom = table.bbox[1], table.bbox[3]
        if not page.bbox[1] <= top < bottom <= page.bbox[3]:
            raise ValueError("Invalid grid boundary")
        above = page.filter(lambda obj: obj["bottom"] < top).extract_text() or ""
        below = page.filter(lambda obj: obj["top"] > bottom).extract_text() or ""
        headings = "\n".join(" ".join(map(_clean, row)) for row in rows
                              if family._header(tuple(map(_clean, row))))
        if len(above) + len(below) + len(headings) > 16000:
            raise ValueError("Invalid margin length")
        old = comparison._margin_flags(above, below, role, pno, total_pages)
        for key in ("pages_checked", "exact_footer_pagination", "population_title_above_table",
                    "authority_above_table"):
            counts[key] += int(old[key])
        for zone, text in (("above", above), ("table_header", headings), ("below", below)):
            found = _signals(text, role)
            counts.update(zone+"_"+key for key in sorted(found))
            if zone == "below" and old["exact_footer_pagination"] and "dec02" in found:
                counts["dec02_with_pagination"] += 1
    return observe


def _scan(pages, role, digest):
    """Keep row coordinates and number-only gaps. Never fill gaps by renumbering."""
    key = AUTHORITY, role
    pages_expected, expected = family.CURRENT_PHYSICAL_COUNTS[key]
    pin, physical, candidates, observations = projection.REVIEW_PINS[key]
    if digest != pin or len(pages) != pages_expected:
        raise ValueError("Unexpected original or page count")
    cfg = projection._configuration(*key)
    if cfg["sha256"] != digest or cfg["reference_date"]:
        raise ValueError("Unexpected candidate scope")
    # Match the versioned whole-physical-profile contract in dec03_family_census.
    fingerprint = sha256(json.dumps([*key, digest]).encode())
    data, ordinals = [], set()
    markers, n = Counter(), Counter()
    seen_headers = set()
    observe = _observe(markers, role, len(pages))
    for page, row, _, cells in family._bounded_rows(pages, observe=observe):
        fingerprint.update(json.dumps([page, row, cells], ensure_ascii=False,
                                      separators=(",", ":")).encode() + b"\n")
        n["physical"] += 1
        if len(cells) != family._width(*key):
            raise ValueError("Unexpected source width")
        if family._header(cells):
            if page in seen_headers or (role == "listed" and page != 1):
                raise ValueError("Unexpected heading")
            seen_headers.add(page)
            n["headers"] += 1
            continue
        if not any(cells):
            n["blank"] += 1
            continue
        if (page if role == "applicant" else 1) not in seen_headers:
            raise ValueError("Missing header")
        if not re.fullmatch(r"[0-9]{1,8}", cells[0]) or int(cells[0]) in ordinals:
            raise ValueError("Invalid or repeated ordinal")
        ordinals.add(int(cells[0]))
        if not any(cells[1:]):
            n["number_only"] += 1
        elif cells[1]:
            data.append((page, row, None, cells))
        else:
            raise ValueError("Unresolved row")

    if (fingerprint.hexdigest() != physical or len(data) != candidates
            or n["physical"] != expected or markers["pages_checked"] != pages_expected
            or n["physical"] != n["headers"] + n["blank"] + n["number_only"] + len(data)
            or n["headers"] != (1 if role == "listed" else pages_expected)
            or ordinals != set(range(1, len(ordinals)+1))):
        raise ValueError("Physical profile mismatch")
    records, dates, outcomes = projection._project_rows(cfg, data)
    if (len(records) != observations or records_digest(records) != comparison._DIGESTS[role][1]
            or len(records) != len(data) or any(r["reference_date"] for r in records)):
        raise ValueError("Candidate projection mismatch")

    # Count date anomalies separately from source-edition evidence.
    after = sum(r["primary_date"] > TARGET for r in records)
    inverted = sum(1 for r in records if r["observed_expiry_date"] and r["observed_listing_date"]
                   and r["observed_expiry_date"] < r["observed_listing_date"])
    statuses = Counter(r["source_status"] for r in records)
    if outcomes.total() != statuses["other_or_unknown"]:
        raise ValueError("Outcome denominator mismatch")
    review = projection._review_record_fields(records)
    return PrivateBatch(tuple(records), dict(
        pages=pages_expected, physical_rows=n["physical"], header_rows=n["headers"],
        blank_rows=n["blank"], number_only_rows=n["number_only"], observations=len(records),
        complete_ordinals=True, physical_profile_verified=True, candidate_digest_verified=True,
        status_counts=dict(statuses), unknown_outcome_counts=dict(outcomes),
        date_cells=dict(dates), primary_after_dec02=after, expiry_before_listing=inverted,
        identifier_counts=review["structured_identifier_review_counts"], date_page_counts=dict(markers),
        edition_date_approved=False, privacy_approved=False, public_release_eligible=False))


def reconcile_pair(originals):
    """Return both private batches only after verifying all bytes and projections."""
    if type(originals) is not dict or set(originals) != set(ROLES):
        raise ValueError("Expected both Reggio originals")
    verified = {}
    for role, _, digest, size, _ in projection.PINS[AUTHORITY][1]:
        raw = originals[role]
        if type(raw) is not bytes or len(raw) != size or sha256(raw).hexdigest() != digest:
            raise ValueError("Unexpected Reggio original")
        verified[role] = digest
    if set(verified) != set(ROLES):
        raise ValueError("Missing original pin")
    result = {}
    for role in ROLES:
        with pdfplumber.open(BytesIO(originals[role])) as pdf:
            result[role] = _scan(pdf.pages, role, verified[role])
    return result


def inspect_pair(originals):
    """Public worker boundary. No raw cells, exceptions, locators or record digests."""
    try:
        pair = reconcile_pair(originals)
        return {role: batch.diagnostics for role, batch in pair.items()}
    except Exception:
        pass
    raise ValueError("Reggio pair could not be reconciled")
