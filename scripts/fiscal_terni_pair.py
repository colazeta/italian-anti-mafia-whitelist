"""Private replay of isolated Terni rows in the ten December sections."""
from collections import Counter, defaultdict
from datetime import datetime

import depth_terni as tr
import fiscal_paired_requests as paired
from fiscal_paired_requests import bound, companies, consultation, dossier, fiscal, prior, residue, _require, _retain

OLD = "4f17418efbfb97d0f962118ecd3178804099d7c88f586bc972c39355dfa1ae2a"
KEY = prior.terni.members.SOURCE
DAY = datetime(2026, 12, 10)


def _sections(grid, excluded):
    rows, _, physical = grid
    # Fixed layouts of these two pinned sources only. Require a local
    # listing/expiry heading and retain its column labels for comparison.
    section, head, result = 0, None, {}
    for i in range(11, max(rows)+1):
        row = tuple(physical.get((i, j)) for j in range(1, 8))
        start, end = map(tr._clean, row[4:6])
        if "ISCRIZ" in start or "SCADEN" in end:
            section += 1
            head = None
            if (i not in excluded and "ISCRIZ" in start and "SCADEN" in end
                    and not any(w in start for w in ("DOMANDA", "ISTANZA", "RICHIESTA"))
                    and tr._clean(row[0]) and tr._clean(row[3])):
                head = (section, row)
        elif head and i not in excluded:
            result[i] = head
    return result if section == 10 else {}


def _listed(row):
    name, seat, _, code, start, end, status = row
    expiry = tr._day(end)
    return (all(isinstance(c, str) and c.strip() for c in (name, seat, code))
            and type(start) is datetime and start == tr._day(start)
            and expiry is not None and tr._FIRST <= start <= DAY <= tr._DAY <= expiry
            and (status is None or isinstance(status, str) and " ".join(status.upper().split()) in
                 {"ISCRITTA", "ISCRITTO", "ISCRIZIONE RINNOVATA", "RINNOVATA", "RINNOVATO"}))


def _projection(store, path, current, supplement):
    index = dossier._products(path, current)
    sources, groups, _ = dossier._selection(path, current, supplement)
    item = sources[KEY]
    scope = fiscal.key(item)
    _require(item["sha256"] == tr.DIGEST and item["presences"] == 383
             and item["population_scope"] == "listed" and item["reference_date"] == "2026-12-21")
    raw, singles = prior._terni(store, item, groups[scope], dossier._plan(sources)[KEY][0])
    old = paired._raw(store, (OLD, 68774))
    grids = [tr._grid(raw), tr._grid(old, earlier=True)]
    masks = [dossier._terni_hidden(data, last=max(rows)) | {i for i, _ in formulas}
             for data, (rows, formulas, _) in zip((raw, old), grids, strict=True)]
    heads, peer_heads = [_sections(grid, mask) for grid, mask in zip(grids, masks, strict=True)]
    rows, other = (g[0] for g in grids)
    same = paired._matches([()] * 11 + list(rows.values()), [()] * 11 + list(other.values()), *masks)
    comparison = groups.copy()
    comparison[scope] = list(groups[scope])
    candidates, originals, locations, links = [], defaultdict(list), {}, []
    for j, (code, cell, loc) in singles.items():
        i = loc[2]
        if i not in same:
            continue
        row, record = rows[i], groups[scope][j]
        _require(row[3] == cell and "fiscal_hold" not in record)
        links.append((j+1, i, same[i]))
        name = bound._display(record["name"])
        if (i not in heads or heads[i] != peer_heads.get(same[i]) or not _listed(row)
                or row[0] != record["name"] or residue._literal_screen(name, code)):
            continue
        comparison[scope][j] = dict(record, name=name, identifier_field_raw=code)
        candidates.append((KEY, name, code))
        locations[code] = loc
        originals[KEY, code].append((record["name"], cell))
    reviews, targets = [], {KEY: item}
    residue._pairs(targets, comparison, candidates, reviews, defaultdict(Counter))
    view = bound._Bound(targets, reviews, originals)
    peer = dossier._Review(targets, reviews)
    view.compare(groups, index)
    for reader, grid, digest in ((view, rows, tr.DIGEST), (peer, other, OLD)):
        for i, row in grid.items():
            reader.observe((digest, 1, i), row)
    for _, _, code, _ in reviews:
        loc = locations[code]
        if code not in peer.veto and peer.places[code] == {(OLD, 1, same[loc[2]])}:
            view.add(KEY, loc, rows[loc[2]], (0, 3, 4), True, True)
    payload = bound._extend(store, current, view, locations, paired.BASE, 77112, 333)
    return payload, links


def retain(store, path, current, supplement):
    payload, links = _projection(store, path, current, supplement)
    result = dict(status="held", publications=0)
    if 10 <= len(links) <= 383:
        digest, reused = _retain(store, dict(schema_version=1, method="terni_singletons_v1",
                                            source=tr.DIGEST, witness=OLD, membership=prior.terni.MEMBERSHIP,
                                            rows=links, publication_approved=False))
        result.update(status="private", membership=digest, membership_reused=reused)
    count = len(payload["observations"])
    if count > 333:
        body = companies.encode(payload)
        _require(343 <= count <= 333+len(links) and len(body) <= consultation.LIMIT)
        snapshot, reused = _retain(store, payload)
        _require(snapshot == companies.digest(body))
        result.update(count=count, sha256=snapshot, bytes=len(body), reused=reused)
    return result
