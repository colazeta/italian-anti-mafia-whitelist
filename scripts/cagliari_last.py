"""Private cross-edition check. Never transfer codes, dates or status between editions."""
import json
import re
from observation_history import encoded, retain, snapshot
from withheld_recovery import read, BASE, INDEX
from white_list_archive.publishing import companies
from residual_review import detail, difference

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


def review_residual(prior, current):
    """Confirm punctuation separately, never remove it from the exported name."""
    reason = compare(prior, current)
    if reason != "different_text":
        return reason
    def compact(value):
        return re.sub(r"[ .’'@_-]", "", value.casefold())
    name = current["name"]
    if re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ .’'@_-]{5,100}", name) and compact(prior["name"]) == compact(name):
        return "punctuation"
    return "different_text"


def verified_tokens(prior, current):
    """Allow an initial brand symbol, and reversal of the two proprietor tokens only."""
    if review_residual(prior, current) != "different_text":
        return False
    original = prior["name"].casefold().lstrip("@").split()
    if len(original) != 4 or original[1] != "di":
        return False
    text = " ".join(current["name"].casefold().split())
    if not re.fullmatch(r"@? ?[a-z]+ di [a-z]+ [a-z]+", text):
        return False
    tokens = text.lstrip("@ ").split()
    return (tokens[0] in {original[0], original[0].replace("posteoffice", "postoffice")}
            and sorted(tokens[2:]) == sorted(original[2:]))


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
    body = snapshot.download(snapshot.PAGES_URL+"data/companies.json", 50000000)
    group, = (g for g in json.loads(body)["series"] if g["key"] == KEY)
    if companies.digest(companies.encode(group)) != "23c68c1d550960151f385be35aa8c872f05f5d4e57bd4985887b3b9f6482076c":
        return {"result":"different_edition"}
    matches = difference(current, group)
    if len(matches) != 1:
        return {"result":"no_unique_code"}
    i,row = matches[0]
    if not i:
        return {"result":"ambiguous"}
    reason = review_residual(anchor,row)
    if reason == "different_text":
        reason = "brand_tokens" if verified_tokens(anchor,row) else "held_name"
    if reason not in ("verified", "punctuation", "brand_tokens", "held_name"):
        return {"result":reason}
    status, listed, expiry, application, sections = detail(row)
    if status not in companies.STATUS:
        return {"result":"status"}
    name = "" if reason == "held_name" else " ".join(row["name"].split())
    day = row["reference_date"]
    candidate = dict(position=f"{KEY}/{day}/{i}",name=name,form="",identifier="",source_codes=[],
                     status=status,status_text=status,listed=listed,expiry=expiry,
                     application=application,sections=list(sections))
    previous = read(store, "observations", "b0b8e7d40ee4a3e0a788302e31942bd39ccc2ef20a3a766f91b7891045d6bae3")
    if len(previous) != 12 or any(x[2]["position"] == candidate["position"] for x in previous):
        raise ValueError("Overlapping supplement")
    raw = encoded(previous + [[KEY,day,candidate]])
    return dict(result=reason, proof=companies.digest(encoded(candidate)), spelling_digest=companies.digest(name.encode()), size=len(raw), digest=retain(store,"observations",raw))
