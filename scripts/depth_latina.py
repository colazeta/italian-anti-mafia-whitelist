"""Private paired replay. Retain the 202 applications, reconcile the ten listing grids."""
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
import re
import unicodedata

from white_list_archive.acquisition import paired_intake as paired
from white_list_archive.acquisition import rovigo_intake as word


# Positions include all headers, blank rows and residual material in both DOCs.
_SHAPES = {"listed": (919, 6433, 857, 268), "applicant": (243, 1695, 233, 202)}
_FIELDS = ("name", "address", "identifier", "listing_date", "expiry_date")
_PREVIOUS = 202


def _check(ok):
    if not ok:
        raise ValueError()


def _token(text):
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", text).casefold())


def _ids(text):
    # These are vetoes only. Never complete a truncated or embedded identifier.
    return {digits[i:i + 11].lstrip("0") for digits in re.findall("[0-9]{9,}", _token(text))
            for i in range(max(1, len(digits) - 10))}


def _valid(code):
    if not re.fullmatch("[0-9]{11}", code) or code[:7] == "0000000":
        return False
    digits = list(map(int, code))
    return (sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])) % 10 == 0


def _stamp(value):
    if not re.fullmatch(r"[0-9]{1,2}([./-])[0-9]{1,2}\1[0-9]{4}", value):
        return None
    try:
        return datetime.strptime(re.sub("[.-]", "/", value), "%d/%m/%Y").date().isoformat()
    except ValueError:
        return None


def _grids(data, role):
    # Reproduce the original paired comparison and its identity rule for the
    # already counted applications before using any part of the listing file.
    buffers, candidates = [], []
    for read in (word._native, word._docbook):
        rows, outside = read(data)
        report, selected, _ = word._reconcile(rows, outside, role)
        _check(not report["explicit_empty_cue"])
        if role == "applicant":
            _check(paired._application_layout(report))
        else:
            _check(report["header_rows"] == 10 and report["header_cells"] == 70
                   and all(report["header_" + field] == 10 for field in _FIELDS))
        buffers.append(([tuple(map(word._normal, row)) for row in rows], outside))
        candidates.append(selected)
    left, right = (buf[0] for buf in buffers)
    _check(list(map(len, left)) == list(map(len, right)))
    prior = {} if role == "applicant" else None
    agreement = paired._dated_word_intersection(*candidates, role, documentary=prior)
    _check((len(left), sum(map(len, left)), sum(a == b for a, b in zip(left, right)),
            agreement["common_dated_keys"]) == _SHAPES[role])
    if role == "applicant":
        _check(prior == dict(threshold_met=True, candidate_keys=_PREVIOUS, held_or_repeated_keys=0))
    return buffers


def _headers(rows):
    result = {}
    for i, row in enumerate(rows):
        if len(row) != 7:
            continue
        bindings = word._columns(row)
        if all(len(bindings.get(field, [])) == 1 for field in _FIELDS):
            offsets = tuple(bindings[f][0] for f in _FIELDS)
            _check(len(set(offsets)) == 5 and not bindings.get("application_date"))
            result[i] = (offsets, row)
    _check(len(result) == 10)
    return result


def _screen(listings, applications, *, fiscal=None):
    # A conflict in any row, even a residual without a recognised name, vetoes
    # the whole key. No records are realigned to compensate for a missing cell.
    left, right = (buf[0] for buf in listings)
    headers = _headers(left)
    _check(headers == _headers(right))
    locations, names, forbidden, applicant_names = defaultdict(set), defaultdict(set), set(), set()
    for rows, outside in applications:
        for row in rows:
            for cell in row:
                forbidden.update(_ids(cell))
                if cell:
                    applicant_names.add(_token(cell))
        for text in outside:
            forbidden.update(_ids(text))
    for rows, outside in listings:
        for text in outside:
            forbidden.update(_ids(text))
        for i, row in enumerate(rows):
            for value in row:
                for key in _ids(value):
                    locations[key].add(i)
    counts = dict(listed_rows=len(left), applicant_rows=len(applications[0][0]),
                  applicant=_PREVIOUS, listed_agree_rows=sum(a == b for a, b in zip(left, right)),
                  sections=len(headers), complete_dates=0, valid_code=0, named=0)
    section = 0
    eligible = defaultdict(list)
    for i, (a, b) in enumerate(zip(left, right, strict=True)):
        if i in headers:
            section += 1
            offsets, _ = headers[i]
            continue
        if not section or len(a) != 7:
            continue
        for row in (a, b):
            names[_token(row[offsets[0]])].add(i)
        if a != b:
            continue
        name, seat, code, start, end = (a[k] for k in offsets)
        if not _valid(code):
            continue
        counts["valid_code"] += 1
        start, end = _stamp(start), _stamp(end)
        if not start or not end or not "2012-01-01" <= start <= "2026-12-18" or not "2026-12-26" <= end <= "2028-12-18":
            continue
        counts["complete_dates"] += 1
        if not all(sum(c.isalpha() for c in value) >= 2 for value in (name, seat)):
            continue
        counts["named"] += 1
        # Both remaining fields must be blank. No status or secondary-seat
        # interpretation is inferred from an unmapped header.
        if any(value for k, value in enumerate(a) if k not in offsets):
            continue
        key = code.lstrip("0")
        if key in forbidden or _token(name) in applicant_names:
            continue
        eligible[key].append((i, section, offsets, a))
    selected = accepted = 0
    for key, group in eligible.items():
        positions = {i for i, *_ in group}
        name = _token(group[0][3][group[0][2][0]])
        if (len(group) != len({item[1] for item in group})
                or len({item[2:] for item in group}) != 1
                or positions != locations[key] or names[name] != positions):
            continue
        if fiscal is not None:
            _, _, fields, row = group[0]
            fiscal.append((row[fields[0]], row[fields[2]]))
        selected += 1
        accepted += len(group)
    counts.update(listed=selected, listed_repetitions=accepted-selected, listed_excluded_rows=len(left)-accepted)
    return counts


def diagnostics(listed: bytes, applicants: bytes) -> dict:
    try:
        inputs = {"listed": listed, "applicant": applicants}
        _check(paired.PAIRS["latina"] == paired._LATINA_REVIEW_PAIR)
        for role, raw in inputs.items():
            _check(type(raw) is bytes and (sha256(raw).hexdigest(), len(raw)) == paired._LATINA_REVIEW_PAIR[role])
        return _screen(_grids(listed, "listed"), _grids(applicants, "applicant"))
    except Exception:
        raise ValueError("Latina private review failed") from None


def review(listed: bytes, applicants: bytes) -> dict:
    values = diagnostics(listed, applicants)
    if values["listed"] < 10:
        raise ValueError("Latina private review failed")
    return {k: values[k] for k in ("listed", "applicant", "listed_rows", "applicant_rows")}
