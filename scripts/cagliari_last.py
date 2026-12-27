"""Private cross-edition check. Never transfer codes, dates or status between editions."""
from observation_history import encoded, retain
from withheld_recovery import read, BASE, INDEX
from white_list_archive.publishing import companies
from residual_review import detail

KEY = "cagliari-listed"


def spelling(text):
    return "".join(text.casefold().split())


def compare(prior, current):
    if (prior["source_key"] != KEY or current["source_key"] != KEY
            or current["reference_date"] != "2026-12-13" or prior["reference_date"] >= current["reference_date"]):
        return "edition"
    code = companies._identifier(prior)
    if not code or companies._identifier(current) != code:
        return "identity"
    if not detail(prior)[1] or detail(prior)[1] != detail(current)[1]:
        return "listing_date"
    if spelling(prior["name"]) != spelling(current["name"]):
        return "different_text"
    return "verified"


def run(store):
    prior = [r for r in read(store, "registry", BASE)["records"] if r["source_key"] == KEY]
    anchor = prior[506]
    if companies.digest(anchor["name"].encode()) != "813915a477c49c3c446976c0cadd1effb4fd8744879cbc9038ddae633e0d1863":
        raise ValueError("Unverified anchor")
    current = []
    for entry in read(store, "selection", INDEX).values():
        current.extend(r for r in read(store,"observations",entry["digest"])["records"] if r["source_key"]==KEY)
    if len(current) != 806:
        raise ValueError("Changed source")
    matches = [(i,r) for i,r in enumerate(current,1) if compare(anchor,r) not in {"identity","edition"}]
    if len(matches) != 1:
        return {"result":"no_unique_code"}
    i,row = matches[0]
    reason = compare(anchor,row)
    if reason != "verified":
        return {"result":reason}
    status, listed, expiry, application, sections = detail(row)
    if status not in companies.STATUS:
        return {"result":"status"}
    name = " ".join(row["name"].split())
    day = row["reference_date"]
    candidate = dict(position=f"{KEY}/{day}/{i}",name=name,form="",identifier="",source_codes=[],
                     status=status,status_text=status,listed=listed,expiry=expiry,
                     application=application,sections=list(sections))
    raw = encoded([[KEY,day,candidate]])
    return dict(result=reason, size=len(raw), digest=retain(store,"observations",raw))
