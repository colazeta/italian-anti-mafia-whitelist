"""Recover literal PDF names behind compact comparison keys, in private only."""
from collections import Counter, defaultdict
import json

import fiscal_access_dossier as dossier
import fiscal_access_eligibility as proof
from fiscal_access_dossier import _require, companies, fiscal, national, residue
from recover_five_cells import _read, _retain
from white_list_archive.publishing import consultation


# Job 163397445972. The input of this replay remains fixed after promotion.
BASE_RECEIPT = "f9a790dc6b51e493291a6588d735bff64ec82034585f64b58cbbf891a9ba8e04"
BASE_SIZE = 43593
BASE_COUNT = 194


def _literal(area, role, original, stored):
    if not original or not stored or not original.isprintable():
        return False
    if area == "vibo-valentia":
        return "".join(original.casefold().split()) == stored
    if area == "ragusa" and role == "listed":
        return "".join(original.split()) == stored
    return False


def _restore(store, targets, groups):
    # Never infer spaces, case or legal form from the comparison key. Require
    # a unique whole field on a unique physical row, including excluded rows.
    subset = {k: s for k, s in targets.items() if s["authority_key"] in ("vibo-valentia", "ragusa")}
    _require(len(subset) == 4 and sum(s["presences"] for s in subset.values()) == 585)
    candidates = [(k, r["name"], r["identifier_field_raw"]) for k, s in subset.items()
                  for r in groups[fiscal.key(s)] if companies.valid_number(r["identifier_field_raw"])]
    isolated = [(k, name, code, "source_review")
                for k, name, code, outcome in national._pair_outcomes(groups, candidates)
                if outcome == "single_pair"]
    _require(len({r[2] for r in isolated}) == len(isolated))
    physical = dossier._Review(subset, isolated)
    plan = dossier._plan(targets)
    dossier._physical(store, {k: plan[k] for k in subset}, physical)
    revised = groups.copy()
    recovered = {}
    for key, source in subset.items():
        scope = fiscal.key(source)
        revised[scope] = []
        for record in groups[scope]:
            code = record["identifier_field_raw"]
            hits = physical.fields.get(code, ())
            if physical.wanted(key, code) and len(hits) == 1 and code not in physical.veto:
                field, = hits
                loc = field.location[0]
                name = physical.layout.get(loc)
                if (field.semantic and field.day and physical.places[code] == {loc}
                        and _literal(source["authority_key"], source["population_scope"], name, record["name"])
                        and dossier._display(field.name) == name and code == field.number):
                    record = dict(record, name=name)
                    recovered[code] = field._replace(name=name, corroborated=True)
            revised[scope].append(record)
    return revised, recovered, physical


def _project(store, path, current, supplement):
    index = dossier._products(path, current)
    targets, groups, _ = dossier._selection(path, current, supplement)
    revised, recovered, physical = _restore(store, targets, groups)
    # Run the same two name readers, personal-data filters and the national
    # isolation check again with the original spelling, never the compact key.
    reviews = []
    residue._classify(targets, revised, reviews=reviews)
    selected = [r for r in reviews if r[2] in recovered]
    view = dossier._Review(targets, selected)
    view.compare(revised, index)
    raw = _read(store, BASE_RECEIPT)
    rows = json.loads(raw)["observations"]
    _require(consultation.authorised() and len(raw) == BASE_SIZE and len(rows) == BASE_COUNT)
    prior = {dossier._stem(r["name"]) for r in rows}
    previous = Counter(companies.encode({k: v for k, v in r.items() if k != "name"}) for r in rows)
    origins = Counter(companies.encode(proof._origin(s)) for s in current)
    additions = defaultdict(list)
    for code, (key, name, queue) in view.pairs.items():
        _require(queue == "source_review" and physical.wanted(key, code))
        view.fields[code] = [recovered[code]]
        view.places[code] = physical.places[code]
        if (view.reason(code, {}) != "privacy_review" or dossier._stem(name) in prior
                or proof._RESTRICTION.search(companies._fold(name))):
            continue
        origin = proof._origin(targets[key])
        _require(origins[companies.encode(origin)] == 1
                 and origin["source_url"].startswith("https://prefettura.interno.gov.it/"))
        additions[key].append(dict(origin, name=name))
    for key, batch in additions.items():
        source = targets[key]
        available = source["presences"] - previous[companies.encode(proof._origin(source))]
        if len(batch) <= available and national._safe(len(batch), available):
            rows.extend(batch)
    _require(len(set(map(companies.encode, rows))) == len(rows))
    return dict(schema_version=1, observations=sorted(rows, key=companies.encode))


def retain(store, path, current, supplement):
    payload = _project(store, path, current, supplement)
    count = len(payload["observations"])
    if count == BASE_COUNT:
        return dict(status="held", publications=0)
    body = companies.encode(payload)
    _require(BASE_COUNT+10 <= count <= BASE_COUNT+585 and len(body) <= consultation.LIMIT)
    digest, reused = _retain(store, payload)
    _require(companies.digest(body) == digest and type(reused) is bool)
    return dict(status="private", count=count, bytes=len(body), sha256=digest, reused=reused, publications=0)
