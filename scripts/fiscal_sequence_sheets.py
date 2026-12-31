"""Private handoff from pinned workbook cells. Never expose a fiscal sequence."""
from collections import Counter, defaultdict
import json
import re

import depth_novara as novara
import depth_rieti
import depth_terni
import fiscal_bound_sheets as bound
import fiscal_remaining as remaining
from fiscal_bound_sheets import companies, consultation, dossier, fiscal, residue, terni, _read, _require, _retain

BASE = "cca414450dec0867849e4ffa2c76c57c50cdba85b627494203d1979ed3df57ad"
RIETI = "c61d3b696c713e251aa41119ab22ccd0674375bc333d3e05bfefd1d8d92b2bd5"


def _number(raw, values):
    if not values or len(set(values)) != 1 or not companies.valid_number(values[0]):
        return None
    if fiscal.TOKEN.findall(raw) != values:
        return None
    residue_text = fiscal.TOKEN.sub(" ", raw)
    # Only fiscal labels and separators may surround the repeated literal.
    if re.fullmatch(r"(?i)(?:[\s./:|,;()&-]|C\.?\s*F|P\.?\s*I\.?\s*V\.?\s*A|\bE\b|CODICE\s+FISCALE|PARTITA\s+IVA)*", residue_text):
        return values[0]


def _terni(store, item, records, pin, *, number=_number, evidence=None):
    raw = dossier._original(store, pin)
    grid = depth_terni._grid(raw)
    links = json.loads(_read(store, terni.MEMBERSHIP))["links"]
    fields = terni._project(item, records, links, grid, dossier._terni_hidden(raw))
    _require(dossier._digest(dict(schema_version=1, method="terni_literal_positions_v1", source=item,
                                 membership=terni.MEMBERSHIP, fields=fields,
                                 publication_approved=False, binding_approved=False)) == terni.LITERALS)
    if evidence is not None:
        evidence.append((grid, links))
    projected = terni._balanced(records, fields)
    eligible = {}
    for field in fields:
        if len(field["rows"]) != 1:
            continue
        i = field["ordinal"]-1
        cell = records[i]["identifier_field_raw"]
        code = number(cell, projected[i].get("identifiers"))
        if code:
            eligible[i] = (code, cell, (item["sha256"], 1, field["rows"][0]))
    return raw, eligible


def _rieti(store, item, records):
    pin = remaining.pins("rieti")[-1]
    _require(item["sha256"] == pin["sha256"] and item["source_url"] == pin["url"])
    raw = dossier._original(store, pin)
    trace = {}
    remaining.rieti(raw, trace=trace)
    trace["item"] = item
    labels, positions, _ = remaining._rieti_fields(trace, records)
    receipt = json.loads(_read(store, RIETI))
    _require(receipt["selection"] == item and receipt["headers"] == labels and receipt["positions"] == positions
             and receipt["method"] == "rieti_applicant_columns_v1" and receipt["original_bytes"] == len(raw))
    rows, _, hidden, formulas, errors, _ = depth_rieti._grid(raw, "applicant")
    header, cols = trace["header"], trace["columns"]
    fields = {tuple(p["rows"]): p["fields"] for p in positions}
    status = cols["status"]
    eligible = {}
    if (7 in cols.values() or not depth_rieti._request_header(rows[header][7])
            or any((header, j) in hidden for j in (7, status))):
        return rows, eligible
    for i, group in enumerate(trace["groups"]):
        if len(group) != 1:
            continue
        (line, (_, first, second)), = group
        known = fields.get((line+1,), [])
        if (len(known) != 1 or line in errors or (line, status) in hidden
                or any((line, j) in formulas for j in range(len(rows[line])))):
            continue
        field, = known
        column, other = ((cols["tax_code"], second) if field["role"] == "cf"
                         else (cols["vat_number"], first))
        cell, state = rows[line][column], rows[line][status]
        if (other in ("", None) and isinstance(cell, str) and cell == field["raw"]
                and companies.valid_number(field["literal"])
                and _pending(state)):
            eligible[i] = (field["literal"], cell, (item["sha256"], 1, line+1), column)
    return rows, eligible


def _pending(value):
    # Exact procedural labels only. No substring matches, no comments.
    return value in (None, "") or isinstance(value, str) and " ".join(value.upper().split()) in {
        "IN ISTRUTTORIA", "RICHIEDENTE", "ISTRUTTORIA IN CORSO", "IN FASE DI ISTRUTTORIA",
        "IN ATTESA DI ISTRUTTORIA", "IN CORSO DI ISTRUTTORIA", "ISTANZA IN ISTRUTTORIA",
        "RICHIESTA IN ISTRUTTORIA", "DOMANDA IN ISTRUTTORIA",
    }


def _novara(store, plan, targets, view):
    for key, item in targets.items():
        if item["authority_key"] != "novara":
            continue
        pin, = plan[key]
        raw = dossier._original(store, pin)
        if item["population_scope"] == "listed":
            # Counterpart veto only.
            dossier._workbook(raw, item, view)
            continue
        rows, hidden, formulas, clean = novara._grid(raw, "applicant")
        novara._prior(rows, clean)
        name, seat, code, day, state = novara._header(rows[0], novara._APPLICATION)
        _require(1 not in hidden | formulas)
        for i, row in enumerate(rows, 1):
            loc = item["sha256"], 1, i
            view.observe(loc, row)
            if i > 1 and i not in hidden | formulas and view.wanted(key, row[code]):
                valid = bool(row[seat] and novara._date(row[day]) and _pending(row[state]))
                view.add(key, loc, row, (name, code, day), True, valid)


def _projection(store, path, current, supplement):
    index = dossier._products(path, current)
    sources, groups, _ = dossier._selection(path, current, supplement)
    plan = dossier._plan(sources)
    t = terni.members.SOURCE
    r = "rieti-observed-20261221"
    targets = {k: sources[k] for k in (t, r)}
    raw, listed = _terni(store, targets[t], groups[fiscal.key(targets[t])], plan[t][0])
    rows, requests = _rieti(store, targets[r], groups[fiscal.key(targets[r])])
    other = {k: v for k, v in sources.items() if v["authority_key"] == "novara"}
    _require(len(other) == 2 and sum(v["presences"] for v in other.values()) == 254)
    targets.update(other)
    comparison, pairs = bound._comparison(other, groups)
    originals, singletons, candidates = defaultdict(list, pairs), {}, []
    for key, source in other.items():
        if source["population_scope"] == "applicant":
            candidates.extend((key, row["name"], row["identifier_field_raw"])
                              for row in comparison[fiscal.key(source)] if not residue._screen(row))
    for key, entries in ((t, listed), (r, requests)):
        scope = fiscal.key(targets[key])
        comparison[scope] = list(groups[scope])
        for i, (code, cell, loc, *_) in entries.items():
            record = groups[scope][i]
            name = bound._display(record["name"])
            if residue._literal_screen(name, code) or "fiscal_hold" in record:
                continue
            comparison[scope][i] = dict(record, name=name, identifier_field_raw=code)
            candidates.append((key, name, code))
            originals[key, code].append((record["name"], cell))
            if key == t:
                singletons[code] = loc
    reviews = []
    residue._pairs(targets, comparison, candidates, reviews, defaultdict(Counter))
    view = bound._Bound(targets, reviews, originals)
    view.compare(groups, index)
    _novara(store, plan, targets, view)
    dossier._workbook(raw, targets[t], view)
    counterpart = remaining.pins("rieti")[0]
    for i, row in enumerate(depth_rieti._grid(dossier._original(store, counterpart), "listed")[0], 1):
        view.observe((counterpart["sha256"], 1, i), row)
    for i, row in enumerate(rows, 1):
        view.observe((targets[r]["sha256"], 1, i), row)
    for _, _, loc, column in requests.values():
        view.add(r, loc, rows[loc[2]-1], (0, column, 7), True, True)
    return bound._extend(store, current, view, singletons, BASE, 66670, 294)


def retain(store, path, current, supplement):
    payload = _projection(store, path, current, supplement)
    count = len(payload["observations"])
    if count == 294:
        return dict(status="held", publications=0)
    body = companies.encode(payload)
    _require(304 <= count <= 294+383+277+244 and len(body) <= consultation.LIMIT)
    digest, reused = _retain(store, payload)
    _require(companies.digest(body) == digest and type(reused) is bool)
    return dict(status="private", count=count, bytes=len(body), sha256=digest, reused=reused, publications=0)
