"""Anonymous census of an already authenticated Potenza list response.

The caller verifies URL, bytes and archive provenance. The list supplies no
edition date. No observation locators or public records are constructed.
"""
from collections import Counter
import json
import re

from white_list_archive.parsers import potenza_webapp as parser

_PAGE_SIZE = 2000  # jtStartIndex=0, jtPageSize=2000 on the reviewed request.
_DATES = ("data_istanza", "data_iscriz", "data_scad_iscriz")


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Ambiguous JSON")
    return result


def _invalid_number(_):
    raise ValueError("Invalid JSON number")


def _empty():
    return dict(well_formed_json=False, result_ok=False, declared_total=0,
                total_available=False, physical_rows=0, total_matches=False,
                page_limit_reached=False, observations=0, distinct_source_ids=0,
                duplicate_source_ids=0, invalid_source_ids=0, schema_drift_rows=0,
                blank_names=0, blank_identifiers=0, malformed_date_cells=0,
                unclassified_rows=0, listed=0, pending=0, renewal_update_in_progress=0,
                complete=False, reference_date_verified=False, publication_approved=False)


def _inspect(raw):
    report = _empty()
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_invalid_number)
    report["well_formed_json"] = True
    if not isinstance(data, dict):
        return report
    report["result_ok"] = data.get("Result") == "OK"
    total = str(data.get("TotalRecordCount"))
    if re.fullmatch(r"[0-9]{1,9}", total):
        report.update(total_available=True, declared_total=int(total))
    rows = data.get("Records")
    if not isinstance(rows, list):
        return report
    report.update(physical_rows=len(rows), page_limit_reached=len(rows) >= _PAGE_SIZE,
                  total_matches=report["total_available"] and report["declared_total"] == len(rows))

    ids = Counter()
    candidates = []
    for row in rows:
        if (not isinstance(row, dict) or set(row) != parser._EXPECTED_ROW_KEYS
                or any(isinstance(v, (dict, list, bool)) for v in row.values())):
            report["schema_drift_rows"] += 1
            continue
        key = parser._text(row["id"])
        valid_id = bool(parser._NUMERIC_ID.fullmatch(key))
        if valid_id:
            ids[key] += 1
        else:
            report["invalid_source_ids"] += 1
        name = parser._text(row["ragione_sociale"])
        report["blank_names"] += not name
        report["blank_identifiers"] += not parser._text(row["partita_iva_cf"])
        dates = {}
        for field in _DATES:
            try:
                dates[field] = parser._strict_date(row[field], source_id="", field=field)
            except RuntimeError:
                report["malformed_date_cells"] += 1
        if not valid_id or not name or len(dates) != len(_DATES):
            continue
        try:
            status = parser._status(row, source_id="", listing_date=dates["data_iscriz"],
                                    expiry_date=dates["data_scad_iscriz"])
        except RuntimeError:
            continue
        candidates.append((key, status))

    # Never choose between duplicate occurrences, even when their statuses agree.
    report["distinct_source_ids"] = len(ids)
    report["duplicate_source_ids"] = sum(n > 1 for n in ids.values())
    for key, status in candidates:
        if ids[key] == 1:
            report["observations"] += 1
            report[status] += 1
    report["unclassified_rows"] = len(rows) - report["observations"]
    report["complete"] = (report["result_ok"] and report["total_matches"]
                          and 0 < len(rows) < _PAGE_SIZE and not report["unclassified_rows"])
    return report


def inspect(raw: bytes) -> dict[str, int | bool]:
    """Return only closed counters. Completeness concerns this response alone."""
    try:
        return _inspect(raw)
    except Exception:
        # Even a helper exception may contain original text. Do not propagate it.
        return _empty()
