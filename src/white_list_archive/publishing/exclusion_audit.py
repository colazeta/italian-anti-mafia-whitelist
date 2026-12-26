"""Aggregate diagnosis only. The reviewed projection remains authoritative."""
from collections import Counter, defaultdict

from . import companies
from white_list_archive.acquisition.reuse_profile import _row_flags, _SHAPE, _texts


def reason(row, number, form, variants):
    if not number:
        ids = row.get("identifiers", [])
        if not ids:
            return "missing_id"
        if len(ids) != 1:
            return "multiple_ids"
        token = ids[0]
        if isinstance(token, dict):
            token = token.get("raw_value")
        return "raw_label_or_mismatch" if companies.valid_number(token) else "id_format_or_check"
    if not form:
        if not companies._FORM.search(companies._fold(row["name"])):
            return "unrecognised_suffix"
        return "name_or_form_conflict"
    if row["source_status"] not in companies.STATUS:
        return "status"
    flags = _row_flags(row)
    if flags["contact_clue_rows"] or flags["identifier_shape_rows"]:
        return "contact_or_shape"
    if flags['other_field_shape_rows'] and (
        _SHAPE.search(row['name']) or any(
            any(c.isdigit() for c in m[0]) for text in _texts([
                row.get(k) for k in ('registered_office','secondary_office','outcome_raw',
                                     'requested_activities_raw','requested_activities','source_fields')])
            for m in _SHAPE.finditer(text))):
        return "other_field"
    if len(variants) != 1:
        return "identity_conflict"
    return "admitted"


def diagnose(registry, base, merged, national):
    """Match the historic filter context, but count only still-selected editions."""
    identities = defaultdict(set)
    analysed = defaultdict(list)
    for row in registry["records"]:
        number = companies._identifier(row)
        form = companies.corporate_name(row["name"]) if number else None
        if number:
            identities[number].add(form[2] if form else None)
        analysed[row["source_key"]].append((row, number, form))
    previous = {s["key"]: s for s in base["series"]}
    current = {s["key"]: s for s in merged["series"]}
    totals = Counter()
    residual = 0
    for series in national["series"]:
        if series.get("coverage", "national") != "national":
            continue
        key = series["source_key"]
        old = previous[key]
        active = current[key]
        gap = series["presences"] - len(active["rows"])
        residual += gap
        if old["date"] != active["date"]:
            totals["replacement_requires_replay"] += gap
            continue
        counts = Counter(reason(row, number, form, identities[number])
                         for row, number, form in analysed[key])
        admitted = counts.pop("admitted", 0)
        if (admitted != len(old["rows"]) or admitted < len(active["rows"])
                or sum(counts.values()) + admitted != series["presences"]):
            raise ValueError("Corporate diagnostic drift")
        totals.update(counts)
        totals["combined_conflicts"] += admitted - len(active["rows"])
    if sum(totals.values()) != residual:
        raise ValueError("Residual diagnostic drift")
    return dict(total=residual, first_failure=dict(totals))
