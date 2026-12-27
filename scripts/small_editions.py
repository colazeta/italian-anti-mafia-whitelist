"""Review the smallest replacement cohorts. Never log source text."""
from collections import Counter, defaultdict
import json
import re

from observation_history import encoded, retain, snapshot
from withheld_recovery import read, INDEX, checked
from white_list_archive.publishing import companies
from white_list_archive.publishing.source_positions import MIXED, BLOCK, literal

EXPECTED = {"brindisi": 1, "cagliari": 2, "lucca": 3, "brescia": 7}


def screen(name):
    value, reason = checked(name)
    if value and literal(value, companies):
        return value, reason
    if BLOCK.search(name):
        return "", "web_or_digits"
    if MIXED.search(companies._fold(name)):
        return "", "label"
    if not name.strip():
        return "", "empty"
    if re.search(r"[+!*°:@?]", name):
        return "", "typography"
    return "", "other"


def replacements(store):
    from residual_review import difference, detail
    data = snapshot.download(snapshot.PAGES_URL+"data/companies.json", 50000000)
    if companies.digest(data) != "0872cec34e6629384972f142ec01e142ec014314108ff837c1cdf66ae2e1fbc7":
        return {"baseline_changed": True}
    by_key = defaultdict(list)
    for entry in read(store, "selection", INDEX).values():
        for r in read(store, "observations", entry["digest"])["records"]:
            by_key[r["source_key"]].append(r)
    results = {}
    for authority, expected in EXPECTED.items():
        stats = Counter()
        changes = []
        for g in json.loads(data)["series"]:
            if g["authority"] != authority or len(g["rows"]) == g["total"]:
                continue
            for i, record in difference(by_key[g["key"]], g):
                name, reason = screen(record["name"]) if i else ("", "ambiguous")
                stats[reason] += 1
                status, listed, expiry, application, sections = detail(record)
                if name and status in companies.STATUS:
                    changes.append([g["key"], g["date"], dict(
                        position=f'{g["key"]}/{g["date"]}/{i}', name=name, form=literal(name, companies),
                        identifier="", source_codes=[], sections=list(sections), listed=listed, expiry=expiry,
                        application=application, status=status, status_text=status)])
        if sum(stats.values()) != expected:
            raise ValueError("Edition mismatch")
        results[authority] = dict(reasons=stats, eligible=len(changes))
        if changes:
            body = encoded(changes)
            results[authority].update(size=len(body), digest=retain(store,"observations",body))
    return results
