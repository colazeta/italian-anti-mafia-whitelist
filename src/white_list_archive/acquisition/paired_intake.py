"""Physical diagnostics for three finite pairs. No status, edition or release decision."""
from collections import Counter
from functools import partial
from hashlib import sha256
from io import BytesIO
import re

# Exact candidate digests from the 18 December state. Keep the two roles inseparable and
# reject new bytes even if a future operator changes the robot bindings.
PAIRS = {
    "latina": {
        "listed": ("d9adc0f12df6ae0426b59768548bba1d7a7c9be976472393dfe9d94eee957d64", 1154048),
        "applicant": ("46d88a802bac3664f30bcff6f714f02420cdd987523db03517a480561ca9f764", 400896),
    },
    "teramo": {
        "listed": ("de0cc88bb21704dca4ba0fde3f0012483271377a3c23a02920f683f1cf4799b5", 2607559),
        "applicant": ("d497292647e2e7d70efe94362243daa1c5bf9624643773917f96f515879ae39e", 1191065),
    },
    "treviso": {
        "listed": ("a5927f45ab686a07a51e78ce23c3db76a8e3b0da51bd6050872d0d84be3ad3f8", 812364),
        "applicant": ("0c6a6caa39ea0d4f954d3855ea5ae4aff87be4e51f27aa87a07b490c530ab20d", 220111),
    },
}


# Both raw files verified 2026-12-25 UTC, job 160348362309. A change to
# the general intake pins must never transfer this review to a successor.
_LATINA_REVIEW_PAIR = {
    "listed": ("d9adc0f12df6ae0426b59768548bba1d7a7c9be976472393dfe9d94eee957d64", 1154048),
    "applicant": ("46d88a802bac3664f30bcff6f714f02420cdd987523db03517a480561ca9f764", 400896),
}


def _word(raw, role, *, review_applications=False):
    from . import rovigo_intake as word
    review = {}
    compare = _dated_word_intersection
    if role == "applicant" and review_applications:
        compare = partial(compare, documentary=review)
    result = word._inspect(raw, role, compare)
    if review and result.get("same_geometry") is True and all(
            _application_layout(result.get(reader, {})) for reader in ("native", "docbook")):
        result["latina_application_review"] = review
    # Keep only structural counts. The reusable reader also contains hard-coded
    # Rovigo location and December 7/11 hypotheses, inapplicable to Latina.
    for name in ("native", "docbook"):
        for key in list(result.get(name, {})):
            if (key in {"authority_cue", "outside_place_date", "labelled_document_dates"}
                    or key.endswith(("_dec07", "_dec11"))):
                del result[name][key]
    return result



def _application_layout(report):
    return (report.get("role_cue") is True and report.get("explicit_empty_cue") is False
            and report.get("header_cells") == 7
            and all(report.get(k) == 1 for k in ("header_rows", "header_name",
                                                  "header_identifier", "header_application_date")))


def _documentary_applications(common, left_variants, right_variants, numeric):
    """Subset only. Apply check_first_observations.clean and its application window.

    Hold variants across both complete candidate pools, even if a variant is
    absent from the positional intersection. Never use an address in place of
    the identifier. A position alone is not a deduplication key.
    """
    def clean(value):
        return "".join(value.upper().split())

    def identity(key):
        name, _, identifier, day = key
        return clean(name), clean(identifier), day

    variants = {}
    for readings in (left_variants, right_variants):
        for key, rows in readings.items():
            if key[1] != "identifier":
                continue
            for indices, cells in rows:
                # Name and identifier differences removed by the historical
                # normalisation collapse only if every other cell still agrees.
                canonical = list(cells)
                canonical[indices[0]], canonical[indices[1]], _ = identity(key)
                variants.setdefault(identity(key), set()).add((indices, tuple(canonical)))
    unique = {identity(k) for k in common & numeric
              if k[1] == "identifier" and "2012-01-01" <= k[3] <= "2026-12-25"
              and len(variants[identity(k)]) == 1}
    if len(unique) < 10:
        return {"threshold_met": False}
    return {"threshold_met": True, "candidate_keys": len(unique),
            "held_or_repeated_keys": len(common) - len(unique)}


def _dated_word_intersection(native, docbook, role, *, documentary=None):
    """Strict positional, deduplicated common dated rows, diagnostic only.

    Inputs are the private candidate tuples of the two independent DOC readers.
    No row, key, date, hash of identity, or source status leaves this function.
    """
    from . import rovigo_intake as word
    date_role = {"applicant": "application_date", "listed": "listing_date"}[role]

    def eligible(candidates):
        by_position = {}
        numeric_positions = set()
        variants = {}
        for position, raw, columns in candidates:
            secondary_role = "identifier" if "identifier" in columns else "address"
            fields = ("name", secondary_role, date_role)
            if any(len(columns.get(field, [])) != 1 for field in fields):
                continue
            indices = tuple(columns[field][0] for field in fields)
            if len(set(indices)) != 3 or any(not 0 <= i < len(raw) for i in indices):
                continue
            cells = list(map(word._normal, raw))
            name, secondary, day_text = (cells[i] for i in indices)
            if not name or not secondary or (secondary_role == "identifier"
                    and not word._IDS.fullmatch(secondary)):
                continue
            if not word._DATE.fullmatch(day_text):
                continue
            days = list(word._dates(day_text))
            if len(days) != 1 or days[0][0] is None:
                continue
            day = days[0][0]
            if documentary is not None and len(cells) == 7 and re.fullmatch(
                    r"\d{1,2}[./-]\d{1,2}[./-]\d{4}", "".join(day_text.split())):
                numeric_positions.add(position)
            cells[indices[2]] = day
            # A tuple avoids delimiter collisions; other cell differences are
            # never silently merged, even for the same key and position.
            key = (name, secondary_role, secondary, day)
            row = (indices, tuple(cells))
            if position in by_position:
                raise ValueError("Duplicate physical position")
            by_position[position] = (key, row)
            variants.setdefault(key, set()).add(row)
        return by_position, variants, numeric_positions

    left, lv, left_numeric = eligible(native)
    right, rv, right_numeric = eligible(docbook)
    conflicts = {key for key in lv.keys() | rv.keys()
                 if len(lv.get(key, set()) | rv.get(key, set())) > 1}
    common = {key for pos, (key, row) in left.items()
              if key not in conflicts and right.get(pos) == (key, row)}
    if documentary is not None and role == "applicant":
        numeric = {left[p][0] for p in left_numeric & right_numeric if left[p] == right[p]}
        documentary.update(_documentary_applications(common, lv, rv, numeric))
    # Preserve the strict conflict exclusion. Distinguish variants shared by
    # both readers (e.g. repeat sections) from divergent conversion results.
    variants = Counter()
    for key in conflicts:
        if key not in lv or key not in rv:
            variants["one_reader_variants"] += 1
        elif lv[key] == rv[key]:
            variants["shared_variants"] += 1
        else:
            variants["divergent_variants"] += 1
    date_disagreements = sum(left[p][0][:-1] == right[p][0][:-1]
                             and left[p][0][-1] != right[p][0][-1]
                             for p in left.keys() & right.keys())
    return dict(native_eligible_rows=len(left), docbook_eligible_rows=len(right),
                shared_variants=variants["shared_variants"],
                divergent_variants=variants["divergent_variants"],
                one_reader_variants=variants["one_reader_variants"],
                same_position_date_disagreements=date_disagreements,
                native_unique_keys=len(lv), docbook_unique_keys=len(rv),
                native_duplicate_rows=len(left)-len(lv), docbook_duplicate_rows=len(right)-len(rv),
                conflicting_keys=len(conflicts), common_dated_keys=len(common))


# These are explicit review hypotheses for the pinned Treviso pair, not
# edition dates. A matching filename or a row date cannot establish either.
_TREVISO_DATE_HYPOTHESES = {"listed": "2026-12-15", "applicant": "2026-11-19"}
_TREVISO_LABELS = {
    "ragione/denominazione sociale", "ragione sociale", "denominazione",
    "indirizzo", "sede legale", "codice fiscale", "sezione di iscrizione",
    "data iscrizione", "data scadenza iscrizione", "aggiornamento in corso",
}
_TREVISO_PAGE = re.compile(r"(?:pag(?:ina)?\.?\s*)?([0-9]{1,4})", re.I)


def _treviso_residual_class(row, pno):
    """One clue per unresolved physical row; no classification as a record."""
    from .treviso_archive_preflight import role as title_role
    from .treviso_edition_evidence import _DATE
    cells = [" ".join(str(cell or "").casefold().split()) for cell in row]
    filled = [cell for cell in cells if cell]
    if not filled:
        raise ValueError("Empty residual")
    if len(filled) == 1:
        marker = _TREVISO_PAGE.fullmatch(filled[0])
        if marker and int(marker[1]) == pno:
            return "page_number_clue"
    if all(cell in _TREVISO_LABELS for cell in filled):
        return "column_or_status_label_clue"
    text = " ".join(filled)
    if "white list" in text and title_role(text) in {"listed", "applicant"}:
        return "population_title_clue"
    if _DATE.search(text):
        return "calendar_shape_clue"
    return "unclassified"


def _treviso_date_context(counts, text, prefix, role):
    """Keep title and date contexts separate; emit no text or source dates."""
    from .treviso_archive_preflight import role as title_role
    from .treviso_edition_evidence import classify_header
    profile = classify_header(text, _TREVISO_DATE_HYPOTHESES[role])
    if profile["finding"] != "date_context_checked":
        counts[prefix + "_unavailable"] += 1
        return
    declared = title_role(" ".join(text.casefold().split()))
    counts[prefix + "_role_clue"] += declared == role
    counts[prefix + "_role_conflict"] += declared not in {None, role}
    for key in ("expected_long_edition_wording", "expected_short_edition_wording",
                "expected_unlabelled", "expected_administrative_or_publication",
                "other_edition_wording", "other_unlabelled_or_administrative",
                "unparsed_date_shapes"):
        counts[prefix + "_" + key] += profile[key]


def _grid(pages, authority, role):
    """Count every grid position and examine only margins fully outside tables."""
    from . import late_november_pdf_preflight as pdf
    from .rovigo_intake import _dates
    if not 0 < len(pages) <= pdf.MAX_PAGES:
        raise ValueError("Unexpected page count")
    counts = Counter(pages=len(pages))
    dates = set()
    for pno, page in enumerate(pages, 1):
        if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError("Invalid page size")
        tables = page.find_tables()
        counts["tables"] += len(tables)
        counts["tableless_pages"] += not tables
        counts["multiple_table_pages"] += len(tables) > 1
        if tables:
            top = min(t.bbox[1] for t in tables)
            bottom = max(t.bbox[3] for t in tables)
            if not 0 <= top < bottom <= page.height:
                raise ValueError("Invalid table geometry")
            margins = []
            for prefix, a, b in (("above", 0, top), ("below", bottom, page.height)):
                if b <= a:
                    continue
                margin = page.crop((0, a, page.width, b)).extract_text() or ""
                margins.append(margin)
                if authority == "treviso":
                    _treviso_date_context(counts, margin, prefix, role)
            text = "\n".join(margins).casefold()
            if len(text) > pdf.MAX_TEXT:
                raise ValueError("Margin size")
            counts["authority_margin_pages"] += bool(re.search(r"\bprefettura\s+(?:di\s+)?" + authority + r"\b", text))
            counts["population_margin_pages"] += bool(pdf._POPULATION[role].search(text))
            for line in text.splitlines():
                for day, labelled in _dates(line):
                    if day and labelled:
                        dates.add(day)
                        counts["labelled_margin_dates"] += 1
                    else:
                        counts["other_margin_dates"] += 1
        for table in tables:
            rows = table.extract() or []
            for index, row in enumerate(rows):
                counts["physical_rows"] += 1
                counts["physical_cells"] += len(row)
                if counts["physical_rows"] > pdf.MAX_ROWS or counts["physical_cells"] > pdf.MAX_CELLS:
                    raise ValueError("Grid limits")
                flags = pdf.row_shape_clues(row)
                bucket = ("blank_rows" if flags["empty_table_rows"] else
                          "header_shape_rows" if flags["header_like_rows"] else
                          "single_cell_rows" if flags["single_nonblank_cell_rows"] else
                          "unresolved_multicell_rows" if flags["unanchored_nonheader_nonblank_rows"] else
                          "multicell_identifier_shape_rows")
                counts[bucket] += 1
                if authority == "treviso":
                    if bucket in {"single_cell_rows", "unresolved_multicell_rows"}:
                        kind = _treviso_residual_class(row, pno)
                        counts["residual_" + kind] += 1
                        position = ("only" if len(rows) == 1 else "leading" if index == 0
                                    else "trailing" if index == len(rows) - 1 else "interior")
                        counts["residual_position_" + position] += 1
                    elif (bucket == "header_shape_rows"
                          and not flags["eleven_digit_whole_cell_rows"]
                          and not flags["sixteen_character_whole_cell_rows"]):
                        _treviso_date_context(counts, "\n".join(str(c or "") for c in row),
                                              "table_header", role)
        page.close()
    counts["distinct_labelled_dates"] = len(dates)
    if authority == "treviso":
        residual = counts["single_cell_rows"] + counts["unresolved_multicell_rows"]
        kinds = ("page_number_clue", "column_or_status_label_clue", "population_title_clue",
                 "calendar_shape_clue", "unclassified")
        positions = ("only", "leading", "trailing", "interior")
        if (sum(counts["residual_" + k] for k in kinds) != residual or
                sum(counts["residual_position_" + k] for k in positions) != residual):
            raise ValueError("Unreconciled residual partition")
    return dict(counts)


def _pdf(raw, authority, role):
    import pdfplumber
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Unexpected format")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return {"grid": _grid(pdf.pages, authority, role)}


def inspect_pair(originals, authority):
    pins = PAIRS[authority]
    if set(originals) != set(pins) or any(
            type(originals[r]) is not bytes or len(originals[r]) != size
            or sha256(originals[r]).hexdigest() != hashed for r, (hashed, size) in pins.items()):
        raise ValueError("Unexpected document pair")
    if authority == "latina":
        return {r: _word(originals[r], r, review_applications=pins == _LATINA_REVIEW_PAIR)
                for r in pins}
    return {r: _pdf(originals[r], authority, r) for r in pins}
