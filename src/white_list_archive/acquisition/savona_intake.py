"""Private reconciliation of Savona's two exact December PDFs.

An observation is one document row. Never merge by identifier, infer a live
status from a date, or interpret a footer as approval of an edition.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from io import BytesIO
from itertools import groupby
import re
import unicodedata

import pdfplumber
import pypdfium2

from . import late_november_pdf_preflight as qa
from .reuse_profile import _CONTACT, _SHAPE
from ..publishing.companies import corporate_name, valid_number

_DAY = date(2026, 12, 3)
# Independent physical profile, run 47976135424 / job 147173921381.
# pages, width, ordinal rows, exact eleven-digit fields, extra occurrences
_PROFILE = {"listed": (110, 10, 438, 424, 1), "applicant": (7, 7, 27, 26, 0)}
_OUTCOMES = {"nulla_osta": 36, "rinnovo": 131, "nulla_osta_scaduto": 128,
             "rinnovo_scaduto": 76, "in_fase_di_rinnovo": 67}
_STATUS = {"nulla_osta": "listed", "rinnovo": "listed",
           "nulla_osta_scaduto": "expired_observed", "rinnovo_scaduto": "expired_observed",
           "in_fase_di_rinnovo": "renewal_update_in_progress"}
_OUTCOME_HEADERS = {"esito", "statopratica", "statodellapratica"}


@dataclass(frozen=True)
class Edition:
    day: date
    sources: tuple
    profile: dict
    outcomes: dict


# Finite profiles only. The previous trial must still reproduce its own originals,
# page counts and wording after a new capture binding becomes active.
DEC18 = Edition(
    date(2026, 12, 18),
    (("listed", "whitelist-175-3.pdf",
      "2a1cc92579061b2d374db85a9f8f2dbd6d8ed7c2375f1dcc5ead7df9e5bb1ed2", 347003),
     ("applicant", "richieste-175-2.pdf",
      "b8893f4a9ddb8fe092e334c980679957b9d39dffa8b2a6c32efc3f903d2dacf7", 27738)),
    {"listed": (110, 10, 438, 424, 1), "applicant": (7, 7, 28, 27, 0)},
    {"nulla_osta": 36, "rinnovo": 130, "nulla_osta_scaduto": 128,
     "rinnovo_scaduto": 76, "in_fase_di_rinnovo": 68},
)


# Physical census from protected run 52253509241 / job 161590240591.
# These are the new exact originals, not the 18 December pair. In both
# documents every page carries the 23 December footer and the roles have
# distinct official attachment bindings. Neither text reader found a
# positive authority heading, and neither detected a conflicting one.
# This finite profile permits private reconciliation only; documentary_date
# must still bind the official landing and both exact originals.
DEC23 = Edition(
    date(2026, 12, 23),
    (("listed", "whitelist-226-1.pdf",
      "9c836659bdb172982f6f53225de69fd9c356890d1a31687241753af7ed095bfc", 346908),
     ("applicant", "richieste-226-1.pdf",
      "8aa6a54cf13ace64ae60a4a1376b966a8e8acd7500c8a04942fba824bfe21008", 29524)),
    {"listed": (110, 10, 437, 423, 1), "applicant": (8, 7, 29, 28, 0)},
    {"nulla_osta": 33, "rinnovo": 131, "nulla_osta_scaduto": 131,
     "rinnovo_scaduto": 79, "in_fase_di_rinnovo": 63},
)


def edition(day=None):
    if day is None or day == _DAY.isoformat():
        return Edition(_DAY, qa.SAVONA_DECEMBER_SOURCES, _PROFILE, _OUTCOMES)
    if day == DEC18.day.isoformat():
        return DEC18
    if day == DEC23.day.isoformat():
        return DEC23
    raise ValueError("Unreviewed Savona edition")


def matched_edition(digests):
    for item in (edition(), DEC18, DEC23):
        if digests == {role: digest for role, _, digest, _ in item.sources}:
            return item
    raise ValueError("Unrecognised or mixed Savona pair")


@dataclass(frozen=True, repr=False)
class _Observation:
    """Preserve all original cells, including nulls, line breaks and unassigned fields."""
    role: str
    page: int
    row: int
    header: tuple
    cells: tuple
    bounds: tuple
    wording: str
    status_candidate: str
    dates: tuple


@dataclass(frozen=True, repr=False)
class _PrivatePair:
    observations: dict[str, tuple[_Observation, ...]]
    diagnostics: dict


def _text(cell):
    return " ".join((cell or "").split())


def _label(cell):
    return re.sub("[^a-z0-9]", "", _text(cell).casefold())


def _date_columns(header, role, slots):
    """Match only explicit local labels. Unmapped columns keep their raw cells."""
    labels = [_label(cell) for cell in header]
    columns = {}
    if role == "listed":
        if qa._savona_expiry_slots(header, slots).get("renewal_expiry") == 8:
            columns["renewal_expiry"] = 8
        period = labels[5] + labels[6]
        if (re.search(r"(?:1a?|prima)iscrizione", period)
                and re.search(r"(?:inizio|iniziale|dal)$", labels[5])
                and re.fullmatch(r"(?:data)?(?:fine|finale|al)", labels[6])):
            columns.update(first_start=5, first_end=6)
    else:
        matches = [i for i in (5, 6) if re.fullmatch(
            r"data(?:di)?(?:presentazione|ricezione)?(?:della)?(?:istanza|domanda|richiesta)(?:diiscrizione)?",
            labels[i])]
        if len(matches) == 1:
            columns["application"] = matches[0]
    return columns


def _classify(cells, header, role):
    if role == "listed":
        value = _text(cells[7]).casefold()
        code = qa._SAVONA_OUTCOMES.get(value, "other" if value else "blank")
        return code, _STATUS.get(code, "other_or_unknown")
    # Mere presence on the applicant list does not prove a pending procedure.
    indices = [i for i in (5, 6) if _label(header[i]) in _OUTCOME_HEADERS]
    if len(indices) != 1:
        return "unbound", "other_or_unknown"
    value = _text(cells[indices[0]]).casefold()
    if value == "in istruttoria":
        return "in_istruttoria", "pending"
    return ("other" if value else "blank"), "other_or_unknown"


def _authority(prefix):
    """Separate an exact authority string from a clue in letter-spaced type."""
    normal = " ".join(unicodedata.normalize("NFKC", prefix).casefold().split())
    compact = re.sub(r"\s+", "", normal)
    return {"literal_authority": bool(qa._SAVONA_OPTICAL_AUTHORITY.search(normal)),
            "other_authority_clue": bool(re.search(
                r"\bprefettura (?:[-–—]? ?ufficio territoriale del governo )?di (?!savona\b)\w", normal)),
            "spaced_authority_clue": bool(re.search(
                r"prefettura(?:[-–—]?ufficioterritorialedelgoverno)?disavona", compact)),
            "territory_clue": "savona" in compact}


def _second_reading(raw, page, boundary):
    """Independent text layer, cropped above the first column heading only."""
    with pypdfium2.PdfDocument(raw) as document, closing(document[0]) as first:
        w, h = first.get_size()
        if (first.get_rotation() != 0 or abs(w - page.width) > .25 or abs(h - page.height) > .25
                or not 0 < boundary <= h * .45):
            return {"available": False}
        with closing(first.get_textpage()) as layer:
            prefix = layer.get_text_bounded(0, h - boundary, w, h, errors="strict")
    if len(prefix) > 4000:
        return {"available": False}
    return dict(available=True, **_authority(prefix))


def _glyph_check(layer, box, height, grid, bounded):
    """Compare PDFium glyph centres with the grid. Never supply a replacement value."""
    import math
    x0, top, x1, bottom = box
    chars = []
    n = layer.count_chars()
    if not 0 < n <= 30000:
        return "glyph_unavailable"
    for i in range(n):
        left, low, right, high = layer.get_charbox(i)
        if not all(map(math.isfinite, (left, low, right, high))):
            return "glyph_unavailable"
        x, y = (left + right) / 2, height - (low + high) / 2
        if x0 <= x < x1 and top <= y < bottom:
            ch = layer.get_text_range(i, 1, errors="strict")
            if ch.isspace():
                continue
            if len(ch) != 1 or not ch.isprintable() or min(
                    x-x0, x1-x, y-top, bottom-y) < 0.1:
                return "glyph_ambiguous"
            chars.append(ch)
    token = "".join(chars)
    if not token:
        return "glyph_unavailable"
    a, b = "".join((grid or "").split()), "".join(bounded.split())
    if token == a and token != b:
        return "glyph_grid_only"
    if token == b and token != a:
        return "glyph_bounded_only"
    return "glyph_ambiguous"


def _cross_check(raw, records, held=None):
    """Re-read each bounded cell with PDFium. Report drift, never replace grid values."""
    counts = Counter()
    with pypdfium2.PdfDocument(raw) as document:
        for number, rows in groupby(records, key=lambda r: r.page):
            with closing(document[number - 1]) as page, closing(page.get_textpage()) as layer:
                w, h = page.get_size()
                if page.get_rotation() != 0:
                    raise ValueError
                for record in rows:
                    same = []
                    for box, cell in zip(record.bounds, record.cells, strict=True):
                        if box is None:
                            counts["absent_boxes"] += 1
                            same.append(False)
                            continue
                        x0, top, x1, bottom = box
                        if not (0 <= x0 < x1 <= w and 0 <= top < bottom <= h):
                            raise ValueError
                        value = layer.get_text_bounded(x0, h - bottom, x1, h - top, errors="strict")
                        same.append(_text(value) == _text(cell))
                        if len(same) == 5 and not same[-1]:
                            # Independent diagnostics only. Never repair, reorder or release a value.
                            a, b = "".join(value.split()), "".join((cell or "").split())
                            if a and a == b:
                                counts["identifier_spacing_only"] += 1
                            elif not a or not b:
                                counts["identifier_missing_extraction"] += 1
                            else:
                                counts["identifier_text_difference"] += 1
                                try:
                                    outcome = _glyph_check(layer, box, h, cell, value)
                                except Exception:
                                    outcome = "glyph_unavailable"
                                counts[outcome] += 1
                                counts["grid_checksum_valid"] += bool(valid_number(a))
                                counts["bounded_checksum_valid"] += bool(valid_number(b))
                                counts["same_character_inventory"] += Counter(a) == Counter(b)
                                counts["one_reader_contains_other"] += a in b or b in a
                    counts["rows"] += 1
                    counts["all_cells_match"] += all(same)
                    if held is not None and not all(same):
                        held.add((record.page, record.row))
                    counts["ordinal_matches"] += same[0]
                    counts["name_matches"] += same[1]
                    counts["identifier_matches"] += same[4]
                    if record.role == "listed":
                        counts["outcome_matches"] += same[7]
    return dict(available=True, **counts)


def _footer(page, number, total, day):
    text = page.crop((0, page.height * .84, page.width, page.height)).extract_text() or ""
    if len(text) > qa.MAX_TEXT:
        raise ValueError
    lines = [_text(line).casefold() for line in text.splitlines()]
    labels = [line for line in lines if line.startswith("aggiornato")]
    if len(labels) != 1 or qa._savona_update_date(labels[0], latest_date=day) != day.isoformat():
        raise ValueError
    pagination = re.search(r" pagina ([0-9]+) di ([0-9]+)$", labels[0])
    if pagination and tuple(map(int, pagination.groups())) != (number, total):
        raise ValueError
    return pagination is not None


def _rows(page, role, number, offset, counts, spec):
    tables = page.find_tables()
    if len(tables) != 1:
        raise ValueError
    table = tables[0]
    # Check geometrically independent footer evidence as well as the fixed
    # margin used in the original profile. Do not treat table dates as labels.
    bottom = table.bbox[3]
    if not 0 < bottom < page.height:
        raise ValueError
    outside = page.filter(lambda obj: obj["top"] > bottom).extract_text() or ""
    counts["footers_outside_table"] += any(
        qa._savona_update_date(line, latest_date=spec.day) == spec.day.isoformat() for line in outside.splitlines())
    rows = table.extract()
    width = spec.profile[role][1]
    if (not 3 <= len(rows) <= 24 or len(table.rows) != len(rows)
            or any(len(row) != width for row in rows)
            or any(cell is not None and (not isinstance(cell, str) or len(cell) > 8000)
                   for row in rows for cell in row)):
        raise ValueError
    headers = [qa._savona_header_slots([_text(cell) for cell in row], role) for row in rows]
    expected = {"ordinal": 0, "name": 1, "identifier": 4}
    if role == "listed":
        expected["outcome"] = 7
    if headers[1] != expected or sum(h is not None for h in headers) != 1:
        raise ValueError
    title = _text(" ".join(cell or "" for cell in rows[0])).casefold()
    opposite = "applicant" if role == "listed" else "listed"
    if (not title or qa._SAVONA_TITLES[opposite].search(title)
            or re.fullmatch(r"[0-9]+", _text(rows[0][0]))):
        raise ValueError
    counts["role_in_title_rows"] += bool(qa._SAVONA_TITLES[role].search(title))
    header = tuple(rows[1])
    columns = _date_columns([_text(c) for c in header], role, expected)
    labels = [_label(cell) for cell in header]
    counts["office_heading"] += "sedelegale" in labels[2]
    counts["activity_heading"] += "attivit" in labels[3]
    if role == "applicant":
        counts["application_heading"] += "application" in columns
        counts["outcome_heading"] += sum(label in _OUTCOME_HEADERS for label in labels[5:]) == 1
        counts["note_heading"] += labels[6] in {"note", "annotazioni"}
    else:
        counts["first_period_heading"] += "first_start" in columns
        counts["renewal_expiry_heading"] += "renewal_expiry" in columns
        counts["governance_heading"] += "organisocietari" in labels[9]
    counts["physical_rows"] += len(rows)
    counts["physical_cells"] += len(rows) * width
    counts["header_rows"] += 1
    counts["preheader_rows"] += 1
    result = []
    for index, row in enumerate(rows[2:], 3):
        if _text(row[0]) != str(offset + index - 2) or not _text(row[1]):
            raise ValueError
        wording, status = _classify(row, header, role)
        dates = tuple((key, slot, qa._savona_expiry_date(_text(row[slot])))
                      for key, slot in columns.items())
        bounds = tuple(table.rows[index - 1].cells)
        result.append(_Observation(role, number, index, header, tuple(row), bounds, wording, status, dates))
    return result


def _read(raw, role, spec=None):
    spec = spec or edition()
    total, width, expected, _, _ = spec.profile[role]
    counts, records = Counter(), []
    signals = {}
    opposite = "applicant" if role == "listed" else "listed"
    with pdfplumber.open(BytesIO(raw)) as document:
        if len(document.pages) != total:
            raise ValueError
        for number, page in enumerate(document.pages, 1):
            if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                raise ValueError
            if number == 1:
                top = qa._savona_first_preheader_bottom(page, role)
                if top is None:
                    raise ValueError
                prefix = qa._savona_first_preheader(page, role)
                if not qa._SAVONA_TITLES[role].search(prefix) or qa._SAVONA_TITLES[opposite].search(prefix):
                    raise ValueError
                signals["text"] = _authority(prefix)
                try:
                    signals["pdfium"] = _second_reading(raw, page, top)
                except Exception:
                    signals["pdfium"] = {"available": False}
            counts["numbered_footers"] += _footer(page, number, total, spec.day)
            counts[spec.day.strftime("footers_%Y_%m_%d")] += 1
            records.extend(_rows(page, role, number, len(records), counts, spec))
            page.close()
    if (len(records) != expected or counts["physical_rows"] != expected + 2 * total
            or counts["physical_cells"] != width * counts["physical_rows"]):
        raise ValueError
    signals.update(first_title_matches=True, counts=dict(counts))
    if counts["footers_outside_table"] == counts[spec.day.strftime("footers_%Y_%m_%d")] == total:
        signals["footer_update_date"] = spec.day.isoformat()
    try:
        signals["pdfium_comparison"] = _cross_check(raw, records)
    except Exception:
        signals["pdfium_comparison"] = {"available": False}
    return records, signals


def _confirmed_wording(records, comparison, spec=None):
    """Independent documentary counts only. No identifier or company attribution."""
    spec = spec or edition()
    n = spec.profile["listed"][2]
    if (len(records) != n or comparison.get("available") is not True
            or any(comparison.get(k) != n for k in ("rows", "ordinal_matches", "outcome_matches"))
            or any(r.role != "listed" or _text(r.cells[0]) != str(i)
                   or _classify(r.cells, r.header, r.role)[0] != r.wording
                   for i, r in enumerate(records, 1))):
        return {}
    totals = Counter(r.wording for r in records)
    return dict(totals) if totals == spec.outcomes else {}


def _summarise(records, role, spec=None):
    spec = spec or edition()
    identifiers = defaultdict(list)
    shapes, outcomes, statuses, review = Counter(), Counter(), Counter(), Counter()
    calendars = defaultdict(Counter)
    for record in records:
        name, identifier = _text(record.cells[1]), _text(record.cells[4]).upper()
        if identifier:
            identifiers[identifier].append(record)
        shape = qa._savona_identifier_shape(identifier)
        shapes[shape] += 1
        if shape == "unclassified":
            review["unclassified_numeric"] += bool(re.fullmatch(r"[0-9]+", identifier))
            review["unclassified_line_break"] += "\n" in record.cells[4]
        outcomes[record.wording] += 1
        statuses[record.status_candidate] += 1
        review["invalid_eleven_digit_check"] += bool(re.fullmatch("[0-9]{11}", identifier)
                                                      and not valid_number(identifier))
        review["identifier_code_clue"] += bool(_SHAPE.search(identifier))
        review["other_field_code_clue"] += any(_SHAPE.search(c or "") for i, c in enumerate(record.cells) if i != 4)
        review["contact_clue"] += any(_CONTACT.search(c or "") for c in record.cells)
        form = corporate_name(name)
        review["corporate_form_clue"] += form is not None
        review["corporate_name_hold"] += bool(form and not form[1])
        review["last_column_nonblank"] += bool(_text(record.cells[-1]))
        review["third_column_blank"] += not _text(record.cells[2])
        review["fourth_column_blank"] += not _text(record.cells[3])
        bound, calendar = set(), {}
        for key, index, day in record.dates:
            bound.add(index)
            calendar[key] = day
            relation = ("before" if day < spec.day else "after" if day > spec.day else "same_day") if day else (
                "unparsed" if _text(record.cells[index]) else "blank")
            calendars[key][relation] += 1
        if calendar.get("first_start") and calendar.get("first_end"):
            review["inverted_first_period"] += calendar["first_start"] > calendar["first_end"]
        if record.status_candidate == "expired_observed":
            expiry = calendar.get("first_end" if record.wording == "nulla_osta_scaduto" else "renewal_expiry")
            review["expiry_date_unresolved"] += expiry is None
            review["expiry_on_or_after_footer"] += bool(expiry and expiry >= spec.day)
        for slot in ((5, 6, 8) if role == "listed" else (5, 6)):
            if slot not in bound and qa._savona_expiry_date(_text(record.cells[slot])):
                review["calendar_cells_without_role"] += 1
    repeated = [group for group in identifiers.values() if len(group) > 1]
    excess = sum(len(group) - 1 for group in repeated)
    if ((shapes["eleven_digits"], excess) != spec.profile[role][3:]
            or (role == "listed" and outcomes != spec.outcomes)):
        raise ValueError
    review["extra_identifier_occurrences"] = excess
    review["repeated_different_names"] = sum(
        len({_text(r.cells[1]).casefold() for r in group}) > 1 for group in repeated)
    review["repeated_different_outcomes"] = sum(len({r.wording for r in group}) > 1 for group in repeated)
    return set(identifiers), dict(observations=len(records), identifier_shapes=dict(shapes),
                                  outcome_wording=dict(outcomes), status_candidates=dict(statuses),
                                  date_relations={k: dict(v) for k, v in calendars.items()}, review=dict(review))


def _reconcile(originals):
    """Keep the reconciled pair in memory. Return no observations on a partial failure."""
    stage = "originals"
    try:
        if type(originals) is not dict or set(originals) != set(_PROFILE):
            raise ValueError
        spec = matched_edition({role: sha256(raw).hexdigest() for role, raw in originals.items()
                                if type(raw) is bytes})
        for role, _, digest, size in spec.sources:
            raw = originals[role]
            if (type(raw) is not bytes or len(raw) != size or not raw.startswith(b"%PDF-")):
                raise ValueError
        result, keys, observations = {}, {}, {}
        for role in spec.profile:
            stage = role + "_document"
            records, signals = _read(originals[role], role, spec)
            stage = role + "_reconciliation"
            keys[role], summary = _summarise(records, role, spec)
            if role == "listed":
                wording = _confirmed_wording(records, signals.get("pdfium_comparison", {}), spec)
                if wording:
                    summary["confirmed_wording"] = wording
            observations[role] = tuple(records)
            result[role] = dict(signals, **summary)
        return _PrivatePair(observations, dict(status="diagnostic_only",
                             shared_identifiers=len(keys["listed"] & keys["applicant"]), **result))
    except Exception:
        return _PrivatePair({}, {"status": "unverified", "stage": stage})


def inspect_pair(originals: dict[str, bytes]) -> dict:
    """Validate both byte identities before opening either PDF. Return closed aggregates only."""
    return _reconcile(originals).diagnostics


def documentary_date(row, pins):
    """Date of the linked PDFs only. A matching footer cannot cure an identity conflict."""
    page = "https://prefettura.interno.gov.it/it/prefetture/savona/evidenza/white-list"
    if (row.get("authority") != "savona" or row.get("status") != "distinct_labelled_pair"
            or row.get("pages") != row.get("expected") or not row.get("pages")
            or row["intake"].get("status") != "receipts_verified"):
        return None
    try:
        spec = matched_edition({r: p.get("sha256") for r, p in pins.items()})
    except ValueError:
        return None
    for role, filename, digest, size in spec.sources:
        source = pins[role]
        item = row["intake"].get("physical", {}).get(role, {})
        if (source["landing_url"] != page or source["url"] !=
                "https://prefettura.interno.gov.it/sites/default/files/0/2026-12/" + filename
                or source["sha256"] != digest or source["byte_size"] != size
                or row["verified"].get(role) != [digest] or row["links"].get(role) != 1
                or item.get("first_title_matches") is not True
                or item.get("footer_update_date") != spec.day.isoformat()
                or item.get("counts", {}).get("footers_outside_table") != spec.profile[role][0]
                or item.get("pdfium", {}).get("available") is not True
                or any(item.get(k, {}).get("other_authority_clue") is not False
                       for k in ("text","pdfium"))):
            return None
    return spec.day.isoformat()
