"""Review the smallest replacement cohorts. Never log source text."""
from collections import Counter, defaultdict
import json
import re

from observation_history import encoded, retain, snapshot
from withheld_recovery import read, INDEX, checked
from white_list_archive.publishing import companies
from white_list_archive.publishing.source_positions import MIXED, BLOCK, edition_form

EXPECTED = {"brindisi": 1, "cagliari": 2, "lucca": 3, "brescia": 7}


def screen(name):
    value, reason = checked(name)
    if value and edition_form(value, companies) is not None:
        return value, reason
    if re.search(r"\bVIA\b", companies._fold(name)):
        return "", "via"
    if re.search(r"\.(?:it|com)\b", name, re.I):
        return "", "domain_like"
    if BLOCK.search(name):
        return "", "web_or_digits"
    if MIXED.search(companies._fold(name)):
        return "", "label"
    if not name.strip():
        return "", "empty"
    if re.search(r"[+!*°:@?]", name):
        return "", "typography"
    if not name.isprintable():
        return "", "controls"
    if name.startswith(("-", "+", "=", "@")):
        return "", "initial"
    if len(name)>300:
        return "", "length"
    return "", "other"


def corroborate(record, rows):
    from residual_review import detail
    token = companies._identifier(record)
    if not token:
        return ""
    dates = detail(record)[1:4]
    if not any(dates):
        return ""
    readings = {r["name"] for r in rows if r["source_key"] == record["source_key"]
                and r["reference_date"] == record["reference_date"]
                and companies._identifier(r) == token and detail(r)[1:4] == dates
                and r["name"] != record["name"]}
    if len(readings) != 1:
        return ""
    return screen(readings.pop())[0]


def replacements(store):
    from residual_review import difference, detail
    data = snapshot.download(snapshot.PAGES_URL+"data/companies.json", 50000000)
    groups = [g for g in json.loads(data)["series"] if g["authority"] in EXPECTED]
    if companies.digest(companies.encode(groups)) != "a829f3e3a762906e8ea5edb004a02d329c3679add8812694b209c317c172e24a":
        return {"baseline_changed": True}
    by_key = defaultdict(list)
    for entry in read(store, "selection", INDEX).values():
        for r in read(store, "observations", entry["digest"])["records"]:
            by_key[r["source_key"]].append(r)
    results = {}
    for authority, expected in EXPECTED.items():
        stats = Counter()
        changes = []
        for g in groups:
            if g["authority"] != authority or len(g["rows"]) == g["total"]:
                continue
            for i, record in difference(by_key[g["key"]], g):
                name, reason = screen(record["name"]) if i else ("", "ambiguous")
                if i and not name:
                    name = corroborate(record, by_key[g["key"]])
                    if name:
                        reason = "same_dates"
                stats[reason] += 1
                status, listed, expiry, application, sections = detail(record)
                if name and status in companies.STATUS:
                    changes.append([g["key"], g["date"], dict(
                        position=f'{g["key"]}/{g["date"]}/{i}', name=name, form=edition_form(name, companies),
                        identifier="", source_codes=[], sections=list(sections), listed=listed, expiry=expiry,
                        application=application, status=status, status_text=status)])
        if sum(stats.values()) != expected:
            raise ValueError("Edition mismatch")
        results[authority] = dict(reasons=stats, eligible=len(changes))
        if changes:
            body = encoded(changes)
            results[authority].update(size=len(body), digest=retain(store,"observations",body))
    return results
