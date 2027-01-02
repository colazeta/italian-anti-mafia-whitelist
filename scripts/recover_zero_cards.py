"""Recover documentary occurrences for whole authorities without visible cards."""
from collections import Counter
import json
from pathlib import Path


def select_sources(current, remaining, snapshot):
    totals = Counter()
    residual = Counter()
    selected = []
    seen = set()
    for source in current:
        key, area = source["source_key"], source["authority_key"]
        n = source["presences"]
        left = remaining.get(key, 0)
        if key in seen or type(left) is not int or not 0 <= left <= n:
            raise ValueError("Invalid source partition")
        seen.add(key)
        totals[area] += n
        residual[area] += left
    if set(remaining) - seen or set(totals) != set(snapshot["authorities"]):
        raise ValueError("Unexpected roster")
    for area, row in snapshot["authorities"].items():
        if (totals[area], residual[area], totals[area] - residual[area]) != (
                row["presences"], row["minimized"], row["consultable"]):
            raise ValueError("Selection changed")
    for s in current:
        area = s["authority_key"]
        if totals[area] == residual[area] and s["presences"]:
            if s["coverage"] != "documentary_only":
                raise ValueError("Unexpected coverage")
            selected.append(s)
    return selected


def live_snapshot(current, snapshot, pages, count):
    """Keep the pinned index and roster. Recount only verified consultation pages."""
    sources = {s["source_key"]: s["authority_key"] for s in current}
    cards = Counter()
    for key, names in pages.items():
        cards[sources[key]] += len(names)
    if sum(cards.values()) != count:
        raise ValueError("Incomplete approved pages")
    rows = {}
    for area, old in snapshot["authorities"].items():
        visible = old["index_cards"] + cards[area]
        rows[area] = dict(old, consultation_cards=cards[area], consultable=visible,
                          minimized=old["presences"] - visible)
    return dict(authorities=rows)


def run(store, path, current, measured, checks):
    import fiscal_documentary_routes as routes
    from recover_five_cells import _retain
    from white_list_archive.publishing import presences, companies, consultation
    from white_list_archive.semantic import fiscal_audit as fiscal

    raw = presences.exports(Path("data/publication"))["presenze.json"]
    national = json.loads(raw)
    snapshot = json.loads(Path("data/monitoring/authority_gap_publication_snapshot.json").read_bytes())
    routes._require(companies.digest(raw) == consultation.NATIONAL == snapshot["presenze_sha256"]
                    and national["series"] == current and snapshot["companies_sha256"] == consultation.INDEX)
    index, pages, remaining = routes.recovery._live(national)
    selected = select_sources(current, remaining, live_snapshot(current, snapshot, pages, consultation.COUNT))
    groups = routes._groups(path, current, measured)
    routes._bind(store, current, groups, index, pages, remaining)
    reviewed = fiscal._selected_evidence(groups, current, checks)
    overlap = routes._comparison(reviewed, index, pages)
    queues = Counter()
    batches = []
    for source in selected:
        key = source["source_key"]
        rows = reviewed[fiscal.key(source)]
        routes._require(not index.get(key) and not pages.get(key))
        batch = routes.recovery.recover(source, rows, [], [], remaining[key])
        routes._require(batch["isolated"] == len(rows) == batch["expected"] and not batch["pending"])
        for item in batch["rows"]:
            doc, corporate = routes._routes(item, overlap)
            item.update(documentary_check=doc, index_check=corporate)
            queues[doc] += 1
        batches.append(batch)
    total = sum(s["presences"] for s in selected)
    routes._require(total == queues.total() and total >= 10)
    payload = dict(schema_version=1, method="zero_card_occurrences_v1",
                   national=consultation.NATIONAL, index=consultation.INDEX,
                   consultation=consultation.RECEIPT, cohorts=batches, publication_approved=False)
    digest, reused = _retain(store, payload)
    routes._require(digest == companies.digest(companies.encode(payload)))
    return dict(authorities=len({s["authority_key"] for s in selected}), series=len(selected),
                isolated=total, checks=routes._safe(queues), receipt=digest, reused=reused,
                publication_approved=False, new_cards=0)
