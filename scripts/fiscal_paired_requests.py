"""Corroborate only existing applications with identical complete workbook rows."""
from collections import Counter, defaultdict
from datetime import datetime
import json
import re

import fiscal_sequence_sheets as prior
from fiscal_sequence_sheets import bound, companies, consultation, depth_rieti as r, dossier, fiscal
from fiscal_sequence_sheets import novara as n, remaining, residue, _read, _require, _retain

BASE = "8befa3ac6e900c24fff39a5e4af00774c006b8f90cb9dcbbd39b878c0c8d8192"
NOVARA = "novara-observed-20261221"
RIETI = "rieti-observed-20261221"


def _pending(value):
    return prior._pending(value) or isinstance(value, str) and " ".join(value.upper().split()) in {
        "ISTRUTTORIA", "IN FASE ISTRUTTORIA", "RICHIESTA", "RICHIESTA DI ISCRIZIONE",
        "RICHIESTA ISCRIZIONE", "DOMANDA PRESENTATA", "ISTANZA PRESENTATA", "RICHIESTA PERVENUTA",
        "RICHIESTA DA EVADERE", "DA EVADERE", "IN ATTESA DI ISCRIZIONE", "IN CORSO DI VERIFICA",
        "IN ISTRUTTORIA PER ISCRIZIONE", "RICHIEDENTE ISCRIZIONE",
    }


def _heading(value):
    if not isinstance(value, str):
        return False
    label = " ".join(re.sub("[’']", " ", value.casefold()).split())
    return r._request_header(label) or bool(re.fullmatch(
        r"data (?:di )?(?:ricevimento|arrivo|presentazione|ricezione|inoltro|invio) "
        r"(?:(?:della|dell|del) )?(?:domanda|istanza|richiesta)(?: (?:di |per |d )?iscrizione)?", label))


def _matches(rows, newer, excluded, blocked):
    # Compare every cell with its original type. Even inaccessible duplicates
    # veto a match. Both sets of coordinates are one-based in the receipt.
    def positions(grid):
        result = defaultdict(list)
        for i, row in enumerate(grid, 1):
            result[tuple((type(v), v) for v in row)].append(i)
        return result

    left, right = positions(rows), positions(newer)
    return {hits[0]: right[k][0] for k, hits in left.items()
            if len(hits) == len(right.get(k, ())) == 1 and hits[0] not in excluded
            and right[k][0] not in blocked}


def _raw(store, pin):
    return dossier._original(store, dict(sha256=pin[0], byte_size=pin[1]))


def _novara(store, item, records):
    role = "applicant"
    old, new = n.PINS[role], n.CURRENT_PINS[role]
    _require(item["sha256"] == old[0])
    rows, hidden, formulas, clean = n._grid(_raw(store, old), role)
    n._prior(rows, clean)
    other, masked, cached, _ = n._grid(_raw(store, new), role, current=True)
    name, seat, number, day, state = n._header(rows[0], n._APPLICATION)
    _require(name == 0 and seat == 1 and day == 5 and 1 not in hidden | formulas)
    if (1 in masked | cached or rows[0] != other[0]
            or any(n._header(row, n._APPLICATION) for row in other[1:])):
        return rows, other, {}, {}
    same = _matches(rows, other, hidden | formulas, masked | cached)
    groups = defaultdict(list)
    for i, row in enumerate(rows[1:], 2):
        a, b = n.previous.clean(row[0]), n.previous.clean(row[1])
        if a and b and type(row[5]) is datetime and n._START <= row[5].date() <= n.date(2026, 12, 21):
            groups[a, b, row[5].date()].append(i)
    _require(len(groups) == len(records) == 244)
    entries, links = {}, {}
    for j, (lines, record) in enumerate(zip(groups.values(), records, strict=True)):
        if len(lines) != 1 or lines[0] not in same:
            continue
        i, = lines
        row = rows[i-1]
        _require(record == dict(item, name=row[0], identifier_field_raw=remaining.cells(row[number])))
        links[i] = same[i]
        value = row[number]
        if isinstance(value, str) and _pending(row[state]) and n._date(row[day]):
            entries[j] = (i, number, day, value.strip(bound.EDGE))
    return rows, other, links, entries


def _verified_cell(field, column, i, j, rows, other, integers):
    # The old XML was already verified by _rieti_fields and the pinned
    # receipt. Require a second literal at the matched row, never pad a number.
    raw = field["raw"]
    if any(type(cell) is not type(raw) or cell != raw
           for cell in (rows[i-1][column], other[j-1][column])):
        return False
    if isinstance(raw, str):
        return field["literal"] == raw.strip(" \t\r\n\xa0")
    letter = chr(65+column)
    return (field["role"] == "vat" and type(raw) is int
            and field["cells"] == [f"{letter}{i}"]
            and str(raw) == field["literal"] == integers.get(f"{letter}{j}")
            and companies.valid_number(str(raw)))


def _rieti(store, item, records):
    role = "applicant"
    old, new = r.PINS[role], r.PINS_26[role]
    _require(item["sha256"] == old[0])
    raw = _raw(store, old)
    trace = {}
    remaining.rieti(raw, trace=trace)
    trace["item"] = item
    labels, positions, _ = remaining._rieti_fields(trace, records)
    receipt = json.loads(_read(store, prior.RIETI))
    _require(receipt["selection"] == item and receipt["headers"] == labels and receipt["positions"] == positions
             and receipt["method"] == "rieti_applicant_columns_v1" and receipt["original_bytes"] == len(raw))
    latest = r._grid(_raw(store, new), role, current=True)
    r._applications(latest, current=True)
    rows, _, hidden, formulas, errors, _ = r._grid(raw, role)
    other, shapes, masked, cached, bad, clean = latest
    integers = remaining._integer_literals(clean)
    h, cols = trace["header"], trace["columns"]
    head, mapped = r._header(other, shapes, role, current=True)
    state = cols["status"]
    if (cols != mapped or rows[h] != other[head] or 7 in cols.values()
            or any((h, j) in hidden or (head, j) in masked for j in (*cols.values(), 7))):
        return rows, other, {}, {}
    def blocked(mask, fx, invalid):
        return {i+1 for i, j in mask if j in (*cols.values(), 7)} | {i+1 for i, _ in fx} | {i+1 for i in invalid}
    same = _matches(rows, other, blocked(hidden, formulas, errors), blocked(masked, cached, bad))
    fields = {tuple(p["rows"]): p["fields"] for p in positions}
    entries, links = {}, {}
    for j, group in enumerate(trace["groups"]):
        if len(group) != 1:
            continue
        (line, (_, first, second)), = group
        i = line+1
        if i not in same or same[i] <= max(head+1, 15):
            continue
        links[i] = same[i]
        known = fields.get((i,), [])
        if len(known) != 1 or not _heading(rows[h][7]) or not _pending(rows[line][state]):
            continue
        field, = known
        column, opposite = ((cols["tax_code"], second) if field["role"] == "cf"
                            else (cols["vat_number"], first))
        if (opposite in ("", None) and i > h+1
                and _verified_cell(field, column, i, same[i], rows, other, integers)):
            entries[j] = (i, column, 7, field["literal"])
    return rows, other, links, entries


class _Applications(bound._Bound):
    """Only entries passed by the paired XML reader may bind a native VAT cell."""

    def wanted(self, source, value):
        if source == RIETI and type(value) is int:
            pair = self.originals.get((source, value))
            return pair is not None and pair[1] == str(value) and companies.valid_number(pair[1])
        return super().wanted(source, value)


def _projection(store, path, current, supplement):
    index = dossier._products(path, current)
    sources, groups, _ = dossier._selection(path, current, supplement)
    targets = {k: sources[k] for k in (NOVARA, RIETI)}
    comparison = groups.copy()
    candidates, originals, grids, cells, links = [], defaultdict(list), {}, {}, {}
    for key, read, pins in ((NOVARA, _novara, n.CURRENT_PINS), (RIETI, _rieti, r.PINS_26)):
        item = targets[key]
        scope = fiscal.key(item)
        _require(item["population_scope"] == "applicant" and item["reference_date"] == "2026-12-21")
        rows, other, same, entries = read(store, item, groups[scope])
        links[key] = dict(source=item, witness=pins["applicant"][0], rows=sorted(same.items()))
        grids[key] = rows, other
        comparison[scope] = list(groups[scope])

        for j, (i, number, day, code) in entries.items():
            row, record = rows[i-1], groups[scope][j]
            name = bound._display(record["name"])
            if ("fiscal_hold" in record or residue._literal_screen(name, code)
                    or not companies.valid_number(code) or row[0] != record["name"]):
                continue
            comparison[scope][j] = dict(record, name=name, identifier_field_raw=code)
            candidates.append((key, name, code))
            originals[key, code].append((record["name"], row[number]))
            cells[key, code] = (i, number, day)
    reviews = []
    residue._pairs(targets, comparison, candidates, reviews, defaultdict(Counter))
    view = _Applications(targets, reviews, originals)
    peer = dossier._Review(targets, reviews)
    view.compare(groups, index)
    for key, (rows, other) in grids.items():
        for grid, reader in ((rows, view), (other, peer)):
            for i, row in enumerate(grid, 1):
                reader.observe((key, i), row)
    for reader in (n, r):
        listed = reader.PINS["listed"]
        for i, row in enumerate(reader._grid(_raw(store, listed), "listed")[0], 1):
            view.observe((listed[0], i), row)
    witnesses = {k: dict(v["rows"]) for k, v in links.items()}
    for key, _, code, _ in reviews:
        i, number, day = cells[key, code]
        if code not in peer.veto and peer.places[code] == {(key, witnesses[key][i])}:
            view.add(key, (key, i), grids[key][0][i-1], (0, number, day), True, True)
    _require(consultation.RECEIPT == "fc29ec0c82612e1aab720c2422b9ec750dcf35e56b21b7bd249946fd8ce82357")
    payload = bound._extend(store, current, view, {}, consultation.RECEIPT, consultation.SIZE, consultation.COUNT)
    return payload, links


def retain(store, path, current, supplement):
    payload, links = _projection(store, path, current, supplement)
    result = dict(status="held", publications=0)
    nlinks = sum(len(v["rows"]) for v in links.values())
    if 10 <= nlinks <= 521:
        membership, reused = _retain(store, dict(schema_version=1, method="identical_workbook_rows_v1",
                                                series=links, publication_approved=False))
        result.update(status="private", membership=membership, membership_reused=reused)
    count = len(payload["observations"])
    _require(count >= consultation.COUNT)
    if count > consultation.COUNT:
        body = companies.encode(payload)
        _require(consultation.COUNT + 10 <= count <= consultation.COUNT + nlinks and len(body) <= consultation.LIMIT)
        snapshot, reused = _retain(store, payload)
        _require(snapshot == companies.digest(body))
        result.update(count=count, sha256=snapshot, bytes=len(body), reused=reused)
    return result
