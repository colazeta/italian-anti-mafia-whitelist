"""Private replay of the exact 18 December Vicenza workbook pair.

The archive binds both populations. No edition date is inferred. A repeated
listing in another section needs the same identifier and every other field.
Applications have no tax identifier column and remain documentary occurrences.
"""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta
from hashlib import sha256
from io import BytesIO, StringIO
import re
from unicodedata import normalize
import warnings
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import check_first_observations as previous
from white_list_archive.acquisition import vicenza_intake as intake


# Only the byte pair independently bound in reviewed_capture_bindings.json.
PINS = {
    "listed": ("1742e122f107470d29257734722175ad02aa6dc7b036e2dc4f432d3bac53ef89", 82187),
    "applicant": ("00c791dac8791a7b48c0aec05154f3bc23793d68f885dfc7c8ab54b6166a3916", 15143),
}
# Protected physical census of this pair, Actions job 156650074931.
_PARTITIONS = {
    "listed": dict(blank=9, header=10, record_candidate=1200, unresolved_multi=1, unresolved_single=23),
    "applicant": dict(header=1, application_without_identifier_candidate=91, unresolved_single=1),
}
# Current 28 December pair, protected physical census 52317081550.
PINS_28 = {
    "listed": ("f30cb448c69fcb78c083230584136c28cb135fe74404703da3925d88b6bdf0f5", 67535),
    "applicant": ("20fa6c78c683dc39d89005c944e99e60cb7b579500cbb485cd7538c714c68327", 11314),
}
_PARTITIONS_28 = {
    "listed": dict(blank=9, header=10, record_candidate=1200, unresolved_multi=1, unresolved_single=23),
    "applicant": dict(header=1, application_without_identifier_candidate=95, unresolved_single=1),
}
_CAPTURE_28 = date(2026, 12, 28)
_COMMON = {"name", "address", "secondary_office", "status"}
_FIELDS = {"listed": _COMMON | {"identifier", "listing_date", "expiry_date"},
           "applicant": _COMMON | {"sector", "application_date"}}
_NS = intake._NS
_FIRST, _CAPTURE = date(2012, 1, 1), date(2026, 12, 21)


def _require(ok):
    if not ok:
        raise ValueError()


def _text(node):
    # Literal shared strings, including rich text runs without phonetic hints.
    return "".join(t.text or "" for t in node.iter(_NS + "t"))


def _check_xml(raw, path, rows):
    """Independently match every payload, including excluded cells, to openpyxl."""
    with ZipFile(BytesIO(raw)) as archive:
        shared = []
        if "xl/sharedStrings.xml" in archive.namelist():
            shared = [_text(n) for n in ET.fromstring(archive.read("xl/sharedStrings.xml")).findall(_NS + "si")]
        properties = ET.fromstring(archive.read("xl/workbook.xml")).find(_NS + "workbookPr")
        _require(properties is None or properties.get("date1904", "0") in ("0", "false"))
        sheet = ET.fromstring(archive.read(path))
    _require(not any(c.get("hidden") in ("1", "true") for c in sheet.iter(_NS + "col")))
    seen = set()
    for cell in sheet.iter(_NS + "c"):
        r, c = intake.probe._coordinate_numbers(cell.attrib["r"])
        v = rows[r - 1].values[c - 1]
        tag = cell.get("t", "n")
        raw_value = cell.findtext(_NS + "v")
        inline = cell.find(_NS + "is")
        _require(cell.find(_NS + "f") is None)
        if inline is not None:
            _require(tag == "inlineStr" and _text(inline) == v)
        elif raw_value in (None, ""):
            _require(v is None)
            continue
        elif tag == "s":
            _require(raw_value.isdecimal() and shared[int(raw_value)] == v)
        elif tag == "n" and isinstance(v, datetime):
            number = float(raw_value)
            _require(number >= 61 and datetime(1899, 12, 30) + timedelta(days=number) == v)
        elif tag == "n":
            _require(type(v) in (int, float) and float(raw_value) == v)
        elif tag == "d":
            _require(datetime.fromisoformat(raw_value) == v)
        else:
            _require(tag == "str" and raw_value == v)
        _require((r, c) not in seen)
        seen.add((r, c))
    _require(seen == {(r.number, i) for r in rows for i, v in enumerate(r.values, 1) if v is not None})


def _table(raw, role, stage, *, partitions=None, current=False, history=None):
    partitions = _PARTITIONS if partitions is None else partitions
    stage[0] += 1
    options = {} if history is None else dict(history=history)
    summary, rows, _, _ = intake._read(raw, role, **options)
    if history is not None:
        counts = summary["row_partition"]
        candidate = "record_candidate" if role == "listed" else "application_without_identifier_candidate"
        _require(current and counts.get("header") == (10 if role == "listed" else 1)
                 and counts.get(candidate, 0) >= 10 and counts.get("unresolved_multi", 0) <= int(role == "listed")
                 and counts.keys() <= {"header", "blank", "unresolved_single", "unresolved_multi", candidate}
                 and sum(counts.values()) == len(rows) == summary["physical_rows"])
        partitions = {role: dict(Counter(r.kind for r in rows))}
    _require(summary["xml_reconciled"] and summary["row_partition_reconciled"]
             and summary["active_sheet_visible"] and summary["row_partition"] == partitions[role]
             and not any(summary[k] for k in ("formula_cells", "error_cells", "hidden_rows",
                                              "caption_role_conflicts", "distinct_caption_date_candidates"))
             and not summary["relationships"].get("external"))
    stage[0] += 1
    path, _, _, _, _, _, merged = intake._physical(raw, role, **options)
    _check_xml(raw, path, rows)
    stage[0] += 1
    columns = summary["header_columns"]
    _require(set(columns) == _FIELDS[role] and all(len(indices) == 1 for indices in columns.values()))
    mapping = {k: col - 1 for k, (col,) in columns.items()}
    _require(len(set(mapping.values())) == len(mapping))
    header = summary["header_review"]
    _require(not any(header[k] for k in ("unknown_columns", "unlabelled_populated_columns", "conflicting_repeats")))
    stage[0] += 1
    section, pending, counts, data = 0, 0, Counter(), []
    for row in rows:
        if row.kind == "blank":
            continue
        if row.kind == "unresolved_single":
            _require(row.number in merged)
            value, = [v for v in row.values if intake._shape(v) != "blank"]
            pending += int(bool(re.match(r"^(?:sezione|settore)\b", intake._token(value))))
            continue
        if row.kind == "header":
            _require(pending == int(role == "listed"))
            section += 1
            pending = 0
            continue
        _require(section > 0 and not pending)
        counts[section] += 1
        # On the new pair an unresolved multi-cell row remains in the
        # veto/count input but never becomes an eligible occurrence.
        held = current and row.kind not in {"record_candidate", "application_without_identifier_candidate"}
        data.append((section, row.number in merged or held, {k: row.values[i] for k, i in mapping.items()}))
    _require(not pending and len(counts) == section == partitions[role]["header"])
    return data


def _name(value):
    return re.sub(r"[\W_]", "", normalize("NFKC", value).casefold()) if isinstance(value, str) else ""


def _label(value):
    return bool(_name(value) and any(c.isalpha() for c in value) and not value.strip().startswith(("=", "#"))
                and _name(value) not in {"omissis", "nd", "nondisponibile", "totale", "subtotale"})


def _identifier(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9]{11}", value) or value == "0" * 11:
        return False
    digits = list(map(int, value))
    return (sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])) % 10 == 0


def _keys(value):
    # A partial or numeric occurrence can veto, but never repair a tax identifier.
    token = re.sub(r"[\s.\-/]", "", str(value))
    return {digits[i:i + 11].lstrip("0") for digits in re.findall("[0-9]{8,}", token)
            for i in range(max(1, len(digits) - 10))}


def _day(value):
    if isinstance(value, datetime) and value.time() != datetime.min.time():
        return None
    return intake._date(value)


def _analyse(rows, role, veto=frozenset(), *, cutoff=_CAPTURE, accepted=None):
    names, identifiers, reasons = Counter(), Counter(), Counter()
    groups = defaultdict(list)
    for section, merged, row in rows:
        name, code = _name(row["name"]), row.get("identifier")
        names[name] += 1
        identifiers.update(_keys(code))
        status = row["status"]
        if merged or not _label(row["name"]) or not _label(row["address"]):
            reasons["unusable"] += 1
        elif intake._shape(row["secondary_office"]) != "blank":
            reasons["secondary"] += 1
        elif intake._shape(status) != "blank" and intake._status(status) != (
                "pending" if role == "applicant" else "listed"):
            reasons["status"] += 1
        elif role == "listed":
            start, end = _day(row["listing_date"]), _day(row["expiry_date"])
            if not _identifier(code):
                reasons["identifier"] += 1
            elif not start or not end or not _FIRST <= start <= cutoff < end:
                reasons["date"] += 1
            else:
                groups[tuple(sorted(row.items()))].append(section)
        else:
            when = _day(row["application_date"])
            if not when or not _FIRST <= when <= cutoff:
                reasons["date"] += 1
            elif intake._shape(row["sector"]) == "blank":
                reasons["sector"] += 1
            else:
                groups[tuple(sorted(row.items()))].append(section)
    count = 0
    for fields, appearances in groups.items():
        row, n = dict(fields), len(appearances)
        if _name(row["name"]) in veto:
            reasons["overlap"] += n
        elif (len(set(appearances)) != n or names[_name(row["name"])] != n
                or (role == "listed" and identifiers[row["identifier"].lstrip("0")] != n)):
            reasons["collision"] += n
        else:
            if accepted is not None:
                accepted.append(row)
            count += 1
            reasons["repeated"] += n - 1
    _require(count + sum(reasons.values()) == len(rows))
    return {role: count, role + "_rows": len(rows), **{role + "_" + k: v for k, v in reasons.items() if v}}


def _prior(raw, rows, *, cutoff=_CAPTURE, expected=91):
    # Re-run the existing 2/1/4 reader and prove the exact same tuple set.
    # Neither a name match nor a stricter listing rule changes the application series.
    old = {(previous.clean(r[0]), previous.clean(r[1]), when.date())
           for r, when in previous.sheet_rows(BytesIO(raw), 2, 1, 4)
           if _FIRST <= when.date() <= cutoff}
    new = {(previous.clean(r["name"]), previous.clean(r["address"]), _day(r["application_date"]))
           for _, _, r in rows}
    _require(new == old and len(old) == len(rows) == expected)
    return len(old)


def profile(listed: bytes, applicants: bytes) -> dict:
    stage = [0]
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pair = dict(listed=listed, applicant=applicants)
            _require(all(type(b) is bytes and len(b) == PINS[role][1]
                         and sha256(b).hexdigest() == PINS[role][0] for role, b in pair.items()))
            listings = _table(listed, "listed", stage)
            applications = _table(applicants, "applicant", stage)
            stage[0] += 1
            result = _analyse(applications, "applicant")
            result["applicant_strict"] = result["applicant"]
            result["applicant"] = _prior(applicants, applications)
            stage[0] += 1
            veto = {_name(r["name"]) for _, _, r in applications}
            result.update(_analyse(listings, "listed", veto))
            return result
    except Exception:
        raise ValueError(f"Vicenza check {stage[0]}") from None


def review(listed: bytes, applicants: bytes) -> dict:
    result = profile(listed, applicants)
    if min(result["listed"], result["applicant"]) < 10:
        raise ValueError("Vicenza check 11")
    return {k: result[k] for k in ("listed", "applicant", "listed_rows", "applicant_rows")}



def profile_28(listed: bytes, applicants: bytes) -> dict:
    """Exact current-pair review, no delivery or new legal-effect conclusion."""
    stage = [0]
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pair = dict(listed=listed, applicant=applicants)
            _require(all(type(b) is bytes and len(b) == PINS_28[role][1]
                         and sha256(b).hexdigest() == PINS_28[role][0] for role,b in pair.items()))
            listings = _table(listed, "listed", stage, partitions=_PARTITIONS_28, current=True)
            applications = _table(applicants, "applicant", stage, partitions=_PARTITIONS_28, current=True)
            stage[0] += 1
            result = _analyse(applications, "applicant", cutoff=_CAPTURE_28)
            result["applicant_strict"] = result["applicant"]
            result["applicant"] = _prior(applicants, applications, cutoff=_CAPTURE_28,
                                            expected=_PARTITIONS_28["applicant"]["application_without_identifier_candidate"])
            stage[0] += 1
            veto = {_name(r["name"]) for _,_,r in applications}
            result.update(_analyse(listings, "listed", veto, cutoff=_CAPTURE_28))
            return result
    except Exception:
        raise ValueError(f"Vicenza check {stage[0]}") from None
