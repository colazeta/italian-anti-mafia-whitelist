"""One physical application plus its independent, non-additive corroboration."""
from collections import Counter

import fiscal_bound_sheets as bound
import fiscal_vibo_status as status
from fiscal_bound_sheets import companies, consultation, dossier, fiscal, residue, _require, _retain
from fiscal_sequence_sheets import BASE, _pending

KEY = "vibo-valentia-observed-20261226"
LISTED = "vibo-valentia-listed-observed-20261228"


def _literal(pair):
    row, second = pair
    if len(second) != 3 or not all(isinstance(row[k], str) for k in (0, 3, 5)):
        return None
    original = (bound._display(row[0]), row[3].strip(bound.EDGE), row[5].strip(bound.EDGE))
    if original != (bound._display(second[0]), second[1].strip(bound.EDGE), second[2].strip(bound.EDGE)):
        return None
    name, code, day = original
    stamp = dossier._stamp(day)
    if (name and name.isprintable() and companies.valid_number(code) and stamp
            and "2012-01-01" <= stamp <= "2026-12-14"):
        return original


def _confirmed(first, other):
    literal = _literal(first)
    if not literal or literal != _literal(other):
        return None
    for row, _ in (first, other):
        label = status.vibo.normal(row[-3])
        if (not label or any(row[-2:]) or len(row) == 11 and any(row[6:8])
                or not (_pending(label) or label in {
                    "istruttoria", "richiesta", "richiesta di iscrizione", "richiesta iscrizione",
                    "in attesa di iscrizione", "in attesa di istruttoria", "istanza presentata",
                    "domanda presentata", "richiedente iscrizione", "in istruttoria per iscrizione",
                    "richiesta pervenuta", "in corso di verifica", "in fase istruttoria"})):
            return None
    return literal


def _projection(store, path, current, supplement):
    index = dossier._products(path, current)
    sources, groups, _ = dossier._selection(path, current, supplement)
    source = sources[KEY]
    plan = dossier._plan(sources)
    _require(source["population_scope"] == "applicant" and source["presences"] == 218)
    evidence = {"applicant": {}, status.COMBINED: {}}
    pages = status._sources(store, evidence)
    matches = []
    result = status._compare(pages["applicant"], pages[status.COMBINED], matches=matches)
    _require(result.get("agreed") == len(matches) == 208 and result["held"] == 10
             and all(len(set(col)) == 208 for col in zip(*matches)))
    selected = []
    status.vibo._applicant_review(pages["applicant"], status.HEADER, status.date(2026, 12, 14), fiscal=selected)
    scope = fiscal.key(source)
    _require(Counter(selected) == Counter((r["name"], r["identifier_field_raw"]) for r in groups[scope]))
    restored = {}
    for loc, witness in matches:
        literal = _confirmed(evidence["applicant"][loc], evidence[status.COMBINED][witness])
        if literal:
            name, code, day = literal
            _require(code not in restored)
            restored[code] = (name, day, loc, witness)
    comparison = groups.copy()
    comparison[scope] = []
    for row in groups[scope]:
        code = row["identifier_field_raw"]
        if code in restored:
            name = restored[code][0]
            _require("".join(name.casefold().split()) == row["name"])
            row = dict(row, name=name)
        comparison[scope].append(row)
    reviews = []
    residue._classify({KEY: source}, comparison, reviews=reviews)
    targets = {k: sources[k] for k in (KEY, LISTED)}
    candidates = [r for r in reviews if r[2] in restored]
    view = dossier._Review(targets, candidates)
    peer = dossier._Review(targets, candidates)
    view.compare(comparison, index)
    for role, reader in (("applicant", view), (status.COMBINED, peer)):
        digest = status.vibo.PINS[role][1][1]
        for (p, j), (row, _) in evidence[role].items():
            for cells in (row, *pages[role][p-1][j-1]):
                reader.observe((digest, p, j), cells)
    pin, = plan[LISTED]
    dossier._pdf(dossier._original(store, pin), pin, sources[LISTED], view)
    for key, name, code, queue in candidates:
        original, day, loc, witness = restored[code]
        _require(original == name and queue == "source_review" and key == KEY)
        if code in peer.veto or peer.places[code] != {(status.vibo.PINS[status.COMBINED][1][1], *witness)}:
            continue
        view.fields[code].append(dossier._Field(((source["sha256"], *loc), (0, 3, 5)),
                                                name, code, dossier._stamp(day), True, True))
    payload = bound._extend(store, current, view, {}, BASE, 66670, 294)
    links = dict(schema_version=1, method="vibo_request_witness_v1", source=source,
                 witness_sha256=status.vibo.PINS[status.COMBINED][1][1],
                 coordinates=sorted(matches), publication_approved=False)
    return payload, links


def retain(store, path, current, supplement):
    payload, links = _projection(store, path, current, supplement)
    count = len(payload["observations"])
    _require(count == 294 or 304 <= count <= 502 and dossier.national._safe(count-294, 208))
    membership, reused = _retain(store, links)
    result = dict(status="private", membership=membership, membership_reused=reused, agreed=208, publications=0)
    if count > 294:
        body = companies.encode(payload)
        _require(len(body) <= consultation.LIMIT)
        snapshot, reused = _retain(store, payload)
        _require(snapshot == companies.digest(body))
        result.update(count=count, sha256=snapshot, bytes=len(body), reused=reused)
    return result
