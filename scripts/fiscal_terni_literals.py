"""Private, untyped Terni fiscal literals bound to every original D cell."""
import json

import fiscal_workbooks as books
import terni_members as members
from fiscal_access_dossier import _terni_hidden
from recover_five_cells import _read, _retain
from white_list_archive.publishing import companies
from white_list_archive.semantic import fiscal_audit as fiscal

# Protected job 163131331220. Never use an ordinal without replaying the complete group.
MEMBERSHIP = "c31546c6c1cf3f4af1c0966ed8dfae80f82d4061910d3b0dc45c1dde7e45eec2"
_require = books.require


def _literals(record, positions, rows, excluded):
    if "fiscal_hold" in record or excluded.intersection(positions):
        return []
    raw = record["identifier_field_raw"]
    if not raw or any(rows[i][3] != raw for i in positions):
        return []
    # Keep offsets and repetitions. Do not repair case, convert numeric cells,
    # choose a favourite from a list, or infer a VAT number from eleven digits.
    values = []
    for match in fiscal.TOKEN.finditer(raw):
        token = match.group()
        if not (companies.valid_number(token) or fiscal.valid_cf(token)):
            return []
        values.append(dict(raw_value=token, start=match.start(), end=match.end()))
    if {v["raw_value"] for v in values} != set(fiscal.TOKEN.findall(fiscal.clean(raw))):
        return []
    return values


def _project(item, selected, links, grid, hidden):
    rows, formulas, physical = grid
    positions = []
    cohort = books.terni_groups(rows, formulas, physical, members=positions)
    pin, = books.pins("terni")
    expected = books.project("terni", [item], cohort, {"listed": dict(pin, day=pin["observed_on"])})
    _require(expected == selected and len(links) == len(selected) == 383
             and sum(map(len, positions)) == 716 and item["sha256"] == members.reader.DIGEST)
    excluded = hidden | {i for i, _ in formulas}
    fields, projected = [], []
    for ordinal, (record, link, group) in enumerate(zip(selected, links, positions, strict=True), 1):
        _require(link["ordinal"] == ordinal and link["workbook_rows"] == group)
        literals = _literals(record, group, rows, excluded)
        if literals:
            fields.append(dict(ordinal=ordinal, rows=group, column=4, literals=literals))
            projected.append(dict(record, identifiers=[v["raw_value"] for v in literals]))
        else:
            projected.append(record)
    before, after = fiscal.measure(selected), fiscal.measure(projected)
    n = len(fields)
    _require(before["structured"] == 0 and before["raw_only"] == 365
             and before["valid_rows"] == before["recoverable"] == 358
             and before["held_formula"] == 4 and before["held_conflict"] == 12
             and 10 <= n <= 358 and after["structured"] == n
             and after["raw_only"] == 365-n and after["recoverable"] == 358-n)
    changed = {"structured", "recoverable", "raw_only", "confirmed_single", "distinct_confirmed"}
    _require(all(after[k] == v for k, v in before.items() if k not in changed))
    return fields


def retain(store, current, supplement, raw, grid):
    item, = (s for s in current if s["authority_key"] == "terni")
    _require(companies.digest(companies.encode(current)) == members.national.SELECTION
             and item["source_key"] == members.SOURCE and companies.digest(raw) == item["sha256"])
    receipt = json.loads(_read(store, MEMBERSHIP))
    _require(receipt["source"] == members.SOURCE and receipt["selection"] == members.national.SELECTION
             and receipt["original"] == item["sha256"] and receipt["worksheet"] == 1
             and receipt["publication_approved"] is False)
    selected = [r for r in supplement if r["authority_key"] == "terni"]
    fields = _project(item, selected, receipt["links"], grid, _terni_hidden(raw))
    payload = dict(schema_version=1, method="terni_literal_positions_v1", source=item,
                   membership=MEMBERSHIP, fields=fields, publication_approved=False, binding_approved=False)
    digest, reused = _retain(store, payload)
    _require(digest == companies.digest(companies.encode(payload)) and type(reused) is bool)
    n = len(fields)
    # Avoid disclosing a small remainder against earlier aggregate counts.
    shown = n if n == 358 or n <= 345 else None
    return dict(status="retained_private", observations=383, structured=shown,
                at_least_300=n >= 300,
                snapshot=digest, reused=reused, newly_valid=0, publications=0)


# Complete private projection from job 163139478468. The number of all
# accepted fields (including composites) remains suppressed.
LITERALS = "d07ebe8829dd5945c37609a77d68b72a2144da81dc85f991ceb99a98becad9de"


def _whole(selected, fields):
    result = list(selected)
    for field in fields:
        i = field["ordinal"] - 1
        row = selected[i]
        value = row["identifier_field_raw"]
        # The verified offsets, not a match within a longer expression,
        # must span every non-padding character of the original cell.
        padding = " \t\r\n\xa0"
        token = value.strip(padding)
        start = len(value) - len(value.lstrip(padding))
        if (field["literals"] == [dict(start=start, end=start+len(token), raw_value=token)]
                and companies.valid_number(token)):
            _require("fiscal_hold" not in row and "identifiers" not in row)
            result[i] = dict(row, identifiers=[token])
    return result


def national(store, current, supplement, inputs):
    """Reuse the verified grid. Only whole numeric D cells enter the aggregate."""
    if companies.digest(companies.encode(current)) != members.national.SELECTION:
        return supplement
    (raw, grid), = inputs
    item, = (s for s in current if s["authority_key"] == "terni")
    _require(item["source_key"] == members.SOURCE and companies.digest(raw) == item["sha256"])
    selected = [r for r in supplement if r["authority_key"] == "terni"]
    membership = json.loads(_read(store, MEMBERSHIP))
    fields = _project(item, selected, membership["links"], grid, _terni_hidden(raw))
    payload = dict(schema_version=1, method="terni_literal_positions_v1", source=item,
                   membership=MEMBERSHIP, fields=fields, publication_approved=False, binding_approved=False)
    # The receipt is content-addressed. Verify the replay directly against
    # the complete digest, as retain() did before its successful readback.
    _require(companies.digest(companies.encode(payload)) == LITERALS)
    updated = _whole(selected, fields)
    counts = fiscal.measure(updated)
    n = counts["structured"]
    _require(n == counts["confirmed_single"] and 10 <= n <= 335 and counts["valid_rows"] == 358
             and counts["recoverable"] == 358-n and counts["raw_only"] == 365-n
             and counts["held_formula"] == 4 and counts["held_conflict"] == 12)
    it = iter(updated)
    return [next(it) if r["authority_key"] == "terni" else r for r in supplement]
