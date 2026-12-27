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


# Literal cells reviewed on the older public registry. A matching name is a
# format decision only. All dates and status must come from the selected row.
REVIEWED = {
    ("brindisi-listed", "366456058349fc551e27bf4e879a437dd7cdf23542bb90094d368165691a3961"): "SRL",
    ("cagliari-listed", "813915a477c49c3c446976c0cadd1effb4fd8744879cbc9038ddae633e0d1863"): "",
    ("cagliari-listed", "f9ad4a8dd01ca232bdfbd23c9b765ce940b5cafdf9753046c2a8d87aef3b0fad"): "SRLS",
    ("lucca-listed", "1d1a4248c714caad30075178359a22d7eef86be8666230357669f6b3e651f5ac"): "SNC",
    ("lucca-listed", "34ddc586d4c9097cfb36280b0ecd3809df504fffa63b3c0314e69b7eb2b3d725"): "COOP",
    ("lucca-applicants", "6dc60c897f0b8f862ed7398db28589554a6a5560604d992228863ed5333e32b1"): "SNC",
    ("brescia-listed", "f0c7f75b0e364c3ec5f17d6176525cdc2d7f9048034954344f6d8432344d85a0"): "SRL",
    ("brescia-listed", "7336d505fa2db3b18eb3f554c29411ae06c9aa9426287c7e36614335e1f735a0"): "",
    ("brescia-listed", "d7f0ddda942ee21ff1e1fb4159f09f07e5c6b9a509d92af3f7c0ca37a5d0d08a"): "SRL",
    ("brescia-listed", "99c38a382a3b893eb250413213450a7c539801fa58192990345ac7592a0d8eb3"): "SRL",
    ("brescia-listed", "815242f25e0c357787f30e4ae3f329b06f45fb504c56dc3c44ef54ba40197614"): "SRL",
    ("brescia-applicants", "406e0cbab68450a23e7e09d2116913de4bf601de29ada6910df13659771880bb"): "SRL",
    ("brescia-applicants", "7f4790fe8c912fe68448cd048b591cebb0d7503e264dff9c8d555cd35aa52dee"): "SRL",
    ("brescia-applicants", "dc6e2a6d1189ea321c195700c1e6ff11f13ced86bf90b903f42f84c0247f229c"): "SRL",
    ("brescia-applicants", "bb6e5951364cd8dd50ceec486bf03ab19406e7a1ff091434c0a1450beee13bee"): "SRL",
}


def reviewed_cell(key, raw):
    pin = key, companies.digest(raw.encode("utf-8"))
    if pin not in REVIEWED:
        return None
    if key == "cagliari-listed" and ", via " in raw:
        raw = raw.split(", via ", 1)[0]
    return raw, REVIEWED[pin]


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
    bundle = []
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
                verified = reviewed_cell(g["key"], record["name"]) if i else None
                if verified is not None:
                    name, form = verified
                    reason = "reviewed_cell"
                else:
                    form = edition_form(name, companies) if name else None
                stats[reason] += 1
                status, listed, expiry, application, sections = detail(record)
                if name and status in companies.STATUS:
                    changes.append([g["key"], g["date"], dict(
                        position=f'{g["key"]}/{g["date"]}/{i}', name=name, form=form,
                        identifier="", source_codes=[], sections=list(sections), listed=listed, expiry=expiry,
                        application=application, status=status, status_text=status)])
        if sum(stats.values()) != expected:
            raise ValueError("Edition mismatch")
        results[authority] = dict(reasons=stats, eligible=len(changes))
        if changes:
            bundle.extend(changes)
            body = encoded(changes)
            results[authority].update(size=len(body), digest=retain(store,"observations",body))
    if bundle:
        body = encoded(sorted(bundle,key=companies.encode))
        results["bundle"] = dict(size=len(body), rows=len(bundle), digest=retain(store,"observations",body))
    return results
