"""Private replay of Rovigo's pinned Word pair. Return only aggregate counts."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import check_rovigo_observation as baseline
from depth_siena import _identifier, _plain, _token, _writer
from white_list_archive.acquisition import rovigo_intake as word


_FIELDS = {"name", "address", "identifier", "application_date", "status"}
_HOLD = re.compile(r"rinnov|permanenz|aggiornament|cancellaz|revoca|rigett|diniego|sospens|rinunci")
_FAILURE = "Rovigo private review failed"


def _legacy(listed, applicants):
    """Repeat the frozen ordered review. Keep even rejected listing rows for the veto."""
    with TemporaryDirectory() as root:
        left, right = Path(root) / "listed.doc", Path(root) / "applications.doc"
        left.write_bytes(listed)
        right.write_bytes(applicants)
        if baseline.verify(left, right, 285) != 285:
            raise ValueError()
    veto = []
    for reader, expected in ((word._native, 297), (word._docbook, 292)):
        rows, outside = reader(listed)
        if len(rows) != expected:
            raise ValueError()
        veto.extend(_token(" ".join(row)) for row in rows)
        veto.extend(map(_token, outside))
    return veto


def _day(cell):
    dates = list(word._dates(cell))
    return bool(word._DATE.fullmatch(cell) and len(dates) == 1 and dates[0][0]
                and "2012-01-01" <= dates[0][0] <= "2026-12-21")


def _layout(rows, outside):
    # Anchor on the sole labelled header. Writer may render decorative leading
    # cells differently. Never shift or skip a row within the labelled table.
    summary, _, _ = word._reconcile(rows, outside, "applicant")
    heads = [(i, word._columns(row)) for i, row in enumerate(rows)
             if len(row) == 7 and _FIELDS <= word._columns(row).keys()]
    if summary["header_rows"] != 1 or len(heads) != 1:
        return None
    (start, fields), = heads
    if fields.keys() != _FIELDS or any(len(indices) != 1 for indices in fields.values()):
        return None
    col = {key: values[0] for key, values in fields.items()}
    if len(set(col.values())) != len(col) or _HOLD.search(_token(" ".join(rows[start]))):
        return None
    prefix = list(outside) + [cell for row in rows[:start] for cell in row]
    okay = (summary["authority_cue"] and summary["role_cue"] and not summary["explicit_empty_cue"]
            and not any(word._DATE.search(c) or word._IDS.search(c) or word._SHORT.search(c) for c in prefix))
    table = [tuple(map(_plain, row)) for row in rows[start:]]
    return col, table, okay


def _screen(native, other, veto, *, fiscal=None):
    source, paras = native
    converted, secondary = other if other is not None else ([], [])
    report, _, _ = word._reconcile(source, paras, "applicant")
    info = dict(listed=285, listed_rows=297, applicant_rows=len(source), applicant=0,
                doc_native_columns=max(map(len, source), default=0), doc_other_rows=len(converted),
                doc_other_columns=max(map(len, converted), default=0), doc_reader_ready=int(other is not None),
                doc_roles=0, doc_layout_equal=0, applicant_agree_rows=0,
                doc_header_rows=report["header_rows"], doc_body_rows=report["candidate_rows"],
                doc_dated_rows=sum(any(_day(c) for c in row) for row in source),
                doc_complete_rows=0, doc_unclassified_rows=report["candidate_rows"], doc_duplicate_rows=0,
                doc_overlap_rows=0, valid_code=0, named=0, complete_dates=0, no_note=0)
    for label, key in (("name", "name"), ("address", "address"), ("date", "application_date"), ("id", "identifier")):
        info["doc_" + label + "_headers"] = report.get("header_" + key, 0)
    if (len(source) != 48 or report["physical_cells"] != 348 or report["candidate_rows"] != 42
            or report.get("residual_before") != 5):
        raise ValueError()
    first, second = _layout(source, paras), _layout(converted, secondary)
    if not first or not second:
        return info
    col, left, a = first
    other_col, right, b = second
    info["doc_roles"] = int(a) + int(b)
    if (col != other_col or left[0] != right[0] or len(left) != 43 or len(right) != 43
            or any(len(row) != 7 for row in left + right)):
        return info
    info["doc_layout_equal"] = 1
    names, codes = Counter(), Counter()
    complete = []
    for row, check in zip(left[1:], right[1:], strict=True):
        # Both readings, including disagreements and rejected rows, can veto
        # an identity. Never repair a truncated code to admit a record.
        names.update({_token(r[col["name"]]) for r in (row, check)})
        codes.update({v.lstrip("0") for r in (row, check) for v in
                      re.findall(r"[0-9]{8,}", _token(r[col["identifier"]]))})
        if row != check:
            continue
        info["applicant_agree_rows"] += 1
        name, seat = (_token(row[col[k]]) for k in ("name", "address"))
        code = row[col["identifier"]]
        valid = _identifier(code)
        dated = _day(row[col["application_date"]])
        labelled = all(sum(c.isalpha() for c in v) >= 2 and v not in {"omissis", "nd"} for v in (name, seat))
        clean = row[col["status"]].casefold() in {"", "in istruttoria", "istruttoria in corso", "richiesta iscrizione"}
        info["named"] += int(labelled)
        info["valid_code"] += int(valid)
        info["complete_dates"] += int(dated)
        info["no_note"] += int(not row[col["status"]])
        if (valid and dated and labelled and clean and not any(_HOLD.search(_token(c)) for c in row)
                and not any(word._DATE.search(c) for j, c in enumerate(row) if j != col["application_date"])):
            complete.append((name, code.lstrip("0"), row[col["name"]], code))
    info["doc_unclassified_rows"] -= len(complete)
    info["doc_complete_rows"] = len(complete)
    accepted = 0
    for name, code, literal, original in complete:
        repeated = names[name] != 1 or codes[code] != 1
        overlap = any(name in text or code in text for text in veto)
        info["doc_duplicate_rows"] += int(repeated)
        info["doc_overlap_rows"] += int(overlap)
        if fiscal is not None and not repeated and not overlap and a and b:
            fiscal.append((literal, original))
        accepted += int(not repeated and not overlap)
    if a and b and accepted >= 10:
        info["applicant"] = accepted
    return info


def diagnostics(listed: bytes, applicants: bytes) -> dict:
    try:
        for role, raw in (("listed", listed), ("applicant", applicants)):
            digest, size = word._DEC21_PINS[role]
            if type(raw) is not bytes or len(raw) != size or sha256(raw).hexdigest() != digest:
                raise ValueError()
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            veto = _legacy(listed, applicants)
            native = word._native(applicants)
            try:
                other = _writer(applicants)
            except Exception:
                other = None
            return _screen(native, other, veto)
    except Exception:
        raise ValueError(_FAILURE) from None


def review(listed: bytes, applicants: bytes) -> dict:
    result = diagnostics(listed, applicants)
    if result["applicant"] < 10:
        raise ValueError(_FAILURE)
    return {k: result[k] for k in ("listed", "applicant", "listed_rows", "applicant_rows")}
