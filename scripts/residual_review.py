"""Reconcile each selected series to published observations, never log literals."""
from collections import Counter, defaultdict
import json
import re

from white_list_archive.publishing import companies
from white_list_archive.publishing.official_names import structured, parse, PARTNERS, MIXED


def proposals(records, keys):
    from company_index import reason
    result = []
    for r in records:
        if r["source_key"] not in keys:
            continue
        number = companies._identifier(r)
        if not number or parse(r["name"], companies.FORMS):
            continue
        fields = structured(r["name"], companies.FORMS)
        if not fields or reason(r, number, fields, {r["name"]}) != "admitted":
            continue
        row = dict(fields, identifier=number, status=r["source_status"],
                   listed=companies._date(r.get("observed_listing_date")),
                   expiry=companies._date(r.get("observed_expiry_date")),
                   application=companies._date(r.get("application_date")),
                   sections=companies._sections(r.get("requested_activities", [])))
        result.append([r["source_key"], r["reference_date"], row])
    return result


FORM = re.compile(r"\b(?:" + "|".join([*companies.FORMS.values(), *PARTNERS.values()]) + r")\b")


def category(r):
    from company_index import reason
    name = companies._fold(r["name"])
    forms = list(FORM.finditer(name))
    number = companies._identifier(r)
    if not number:
        issue = reason(r, None, None, set())
        if issue == "id_format_or_check":
            token = r["identifiers"][0]
            token = token.get("raw_value") if isinstance(token, dict) else token
            if re.fullmatch(r"[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]", str(token), re.I):
                issue = "personal_pattern"
            elif re.fullmatch(r"\d{11}", str(token)):
                issue = "eleven_invalid"
        return issue, bool(forms)
    item = structured(r["name"], companies.FORMS)
    if item:
        why = reason(r, number, item, {name})
        if why != "admitted":
            return why, bool(forms)
        return ("new_rule" if not parse(r["name"], companies.FORMS) else "reconcile"), bool(forms)
    if len(forms) > 1:
        return "multiple_forms", True
    if forms:
        return ("mixed" if MIXED.search(name) else "form_text"), True
    if re.search(r"\b(?:DITTA|INDIVIDUALE|TITOLARE|IMPRESA INDIVIDUALE)\b", name):
        return "individual_marker", False
    if re.search(r"\b(?:CONSORZIO|COOP|COOPERATIVA|SOCIETA|S S|ONLUS|ASSOCIAZIONE|FONDAZIONE|SOCIETÀ|CONSORTILE)\b", name):
        return "collective_clue", False
    if re.search(r"\bDI\b", name):
        return "di_without_form", False
    return "no_form", False


def census(replacements, keys, *, package=None, collect=None):
    from company_index import SELECTOR, snapshot, REVIEWED_REGISTRY
    manifest = json.loads(SELECTOR.read_bytes())
    spec = manifest["files"]["registry.json"]
    raw = snapshot.download(snapshot.PAGES_URL + "data/registry.json", spec["bytes"])
    snapshot.verify(raw, spec, "registry.json")
    if companies.digest(raw) != REVIEWED_REGISTRY:
        raise ValueError("Changed baseline")
    body = snapshot.download(snapshot.PAGES_URL + "data/companies.json", 200_000_000)
    from white_list_archive.publishing.public_artifact import validate_index
    published = json.loads(body)
    validate_index(published)
    from white_list_archive.publishing.presences import exports
    national = json.loads(exports(SELECTOR.parent)["presenze.json"])
    active = {s["source_key"]: s for s in national["series"] if s.get("coverage", "national") == "national"}
    original = set(active) - keys
    records = [r for r in json.loads(raw)["records"] if r["source_key"] in original]
    base = proposals(records, original)
    records.extend(replacements)
    from white_list_archive.publishing.source_positions import batch, difference
    changes, changed = batch(replacements, published["series"], keys)
    if package is not None:
        if companies.digest(body) != "19a18840fd878e9e8fb548130409ce262c670a40b6e29010acf7b0e13a0f5535":
            raise ValueError("Different reference edition")
        return companies.encode(sorted(package + changes, key=companies.encode))
    main, stats = batch(records, published["series"], original)
    by_key = defaultdict(list)
    for r in records:
        by_key[r["source_key"]].append(r)
    totals, markers, vacant, extra = Counter(), Counter(), Counter(), Counter()
    seen = set()
    for s in published["series"]:
        k = s["key"]
        if k not in active:
            continue
        if (k in seen or len(by_key[k]) != active[k]["presences"] or s["date"] != active[k]["reference_date"]
                or any(r["reference_date"] != s["date"] for r in by_key[k])):
            raise ValueError("Unmatched scope")
        seen.add(k)
        for _, r in difference(by_key[k], s):
            why, marker = category(r)
            totals[why] += 1
            if marker:
                markers[why] += 1
            vacant[s["authority"]] += 1
    documentary = Counter()
    for entry in national["series"]:
        if entry.get("coverage") == "documentary_only":
            documentary[entry["authority_key"]] += entry["presences"]
    expected = sum(s["presences"] for s in active.values())
    expected -= sum(len(s["rows"]) for s in published["series"] if s["key"] in active)
    if (seen != set(active) or sum(totals.values()) != expected
            or expected + sum(documentary.values()) != national["total"] - sum(len(s["rows"]) for s in published["series"])):
        raise ValueError("Unbalanced census")
    if collect is not None:
        collect.extend(changes)
    return dict(observations=stats, replacements=changed, proof=companies.digest(companies.encode(main)),
                total=sum(totals.values()), documentary=documentary, reasons=totals, explicit=markers, largest=vacant.most_common(10),
                matches=extra, baseline=companies.digest(body), base_count=len(base),
                base_sha=companies.digest(companies.encode(sorted(base, key=companies.encode))))
