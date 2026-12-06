"""Finite field-shape review on four archive pins; not a publication parser."""
from collections import Counter
from datetime import date
from io import BytesIO
import json
import re

import pdfplumber

from .dec03_landing_review import MAX_ATTACHMENT, _read
from .roma_december_archive_qa import BASELINE_PDFS, MAX_PAGES, PINS
from ..parsers.roma_positioned import (
    _APPLICANT_UPDATE_NOTES, _LISTED_OTHER_NOTES, _LISTED_UPDATE_NOTES,
    _row_starts, _sections, _text_in_band,
)
from ..storage.evidence import EvidenceStore, StoreConfig, client_for

SCOPE = "roma_december_field_gate_source_only"
# Independent geometry receipt #440, not authenticated logical populations.
DECEMBER_GEOMETRY = {"listed": (171, 2196), "applicant": (149, 2373)}
BASELINE_VOCABULARY = {"listed": (954, 9, 2), "applicant": (3, 20, 2)}
DAY = re.compile(r"[0-9]{2}/[0-9]{2}/[0-9]{4}")
ID_ELEVEN = re.compile(r"[0-9]{11}")
ID_SIXTEEN = re.compile(r"[A-Z0-9]{16}")
STATUS_CATEGORIES = ("empty", "reviewed_update", "reviewed_other", "unclassified")
DAY_CATEGORIES = ("empty", "calendar", "unparseable")
FIELD_COUNTS = (
    "row_starts", "blank_name", "blank_identifier", "identifier_eleven_shape",
    "identifier_sixteen_shape", "identifier_other_shape", "section_recognised",
    "section_empty", "section_nonempty_unrecognised", "core_evidence_empty",
    "name_date_alignment_without_start",
) + tuple("note_" + x for x in STATUS_CATEGORIES) + tuple("date_" + x for x in DAY_CATEGORIES)


def _day(value):
    if not value:
        return "empty"
    if DAY.fullmatch(value):
        d, m, y = map(int, value.split("/"))
        try:
            date(y, m, d)
        except ValueError:
            pass
        else:
            return "calendar"
    return "unparseable"


def _note(value, listed):
    if not value:
        return "empty"
    if value in (_LISTED_UPDATE_NOTES if listed else _APPLICANT_UPDATE_NOTES):
        return "reviewed_update"
    if listed and value in _LISTED_OTHER_NOTES:
        return "reviewed_other"
    return "unclassified"


def scan_page(words, role, counts, identifier_occurrences):
    listed = role == "listed"
    starts, _ = _row_starts(words, listed=listed)
    counts["row_starts"] += len(starts)
    primary_end, section_end = (486, 723) if listed else (492, 564)
    # Independent indication only: a same-line name and date away from all
    # established starts. This may include a continuation, never an added row.
    day_tops = [
        float(w["top"]) for w in words
        if 426 <= float(w["x0"]) < primary_end and _day(str(w["text"])) == "calendar"
    ]
    clues = sorted({
        float(w["top"]) for w in words
        if 0 <= float(w["x0"]) < 168 and 55 < float(w["top"]) < 540
        and any(abs(float(w["top"]) - y) <= 1.6 for y in day_tops)
        and all(abs(float(w["top"]) - y) > 2.0 for y in starts)
    })
    previous = float("-inf")
    for top in clues:
        if top - previous > 2.0:
            previous = top
            counts["name_date_alignment_without_start"] += 1
    for i, top in enumerate(starts):
        hi = starts[i + 1] - 3 if i + 1 < len(starts) else 540
        def band(left, right):
            return _text_in_band(words, left, right, top - 3, hi)
        name, identifier = band(0, 168), band(325, 426)
        primary = band(426, primary_end)
        expiry = band(582, 648) if listed else ""
        protocol = band(486, 582) if listed else ""
        section = band(648 if listed else 492, section_end)
        counts["blank_name"] += int(not name)
        counts["core_evidence_empty"] += int(not (primary or expiry or protocol))
        counts["date_" + _day(primary)] += 1
        if listed:
            counts["date_" + _day(expiry)] += 1
        counts["note_" + _note(band(section_end, 850), listed)] += 1
        counts["section_" + ("recognised" if _sections(section)
                              else "nonempty_unrecognised" if section else "empty")] += 1
        if not identifier:
            counts["blank_identifier"] += 1
        else:
            identifier_occurrences[identifier] += 1
            shape = ("eleven" if ID_ELEVEN.fullmatch(identifier) else
                     "sixteen" if ID_SIXTEEN.fullmatch(identifier) else "other")
            counts["identifier_" + shape + "_shape"] += 1


def scan(raw, role):
    counts = Counter({field: 0 for field in FIELD_COUNTS})
    occurrences = Counter()
    with pdfplumber.open(BytesIO(raw)) as pdf:
        pages = len(pdf.pages)
        if not 0 < pages <= MAX_PAGES:
            raise ValueError("PDF page bound")
        for page in pdf.pages:
            words = page.extract_words(x_tolerance=1, y_tolerance=2,
                                       keep_blank_chars=False, use_text_flow=False)
            scan_page(words, role, counts, occurrences)
            page.close()
    # Do not log, return or persist raw identifiers, statuses, dates or rows.
    return {"pages": pages, **counts,
            "equal_raw_id_duplicate_excess": sum(n - 1 for n in occurrences.values())}


def audit(store, *, pins=PINS, baselines=BASELINE_PDFS, scanner=scan):
    results = []
    for role, _, (_, sha, size) in pins:
        old_sha, old_size, pages, rows = baselines[role]
        item = {"population": role, "baseline_sha256": old_sha, "candidate_sha256": sha,
                "baseline_vocabulary_and_geometry_reproduced": False, "candidate_geometry_reproduced": False}
        for label, digest, byte_count in (("september", old_sha, old_size), ("december", sha, size)):
            try:
                raw = _read(store, digest, byte_count, MAX_ATTACHMENT)
                item[f"{label}_readback_verified"] = True
                item[label] = scanner(raw, role)
            except Exception as exc:
                item[f"{label}_error_type"] = type(exc).__name__
        if "september" in item:
            old = item["september"]
            item["baseline_vocabulary_and_geometry_reproduced"] = (
                (old["pages"], old["row_starts"]) == (pages, rows)
                and (old["note_reviewed_update"], old["core_evidence_empty"], old["date_unparseable"])
                == BASELINE_VOCABULARY[role] and old["note_unclassified"] == 0
            )
        if "december" in item:
            new = item["december"]
            item["candidate_geometry_reproduced"] = (
                (new["pages"], new["row_starts"]) == DECEMBER_GEOMETRY[role]
            )
        results.append(item)
    return {
        "scope": SCOPE, "review_only": True, "edition_reference_date_approved": False,
        "logical_population_census_approved": False, "privacy_approved": False,
        "publication_approved": False, "results": results,
    }


def main():
    try:
        config = StoreConfig.from_env()
        report = audit(EvidenceStore(client_for(config), config))
    except Exception as exc:
        print(json.dumps({"scope": SCOPE, "review_only": True,
                          "error_type": type(exc).__name__}, sort_keys=True))
        return 1
    print(json.dumps(report, sort_keys=True))
    return int(any(not row["baseline_vocabulary_and_geometry_reproduced"]
                   or not row["candidate_geometry_reproduced"] for row in report["results"]))


if __name__ == "__main__":
    raise SystemExit(main())
