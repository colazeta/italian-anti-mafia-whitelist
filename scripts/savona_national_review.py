"""Private, read-only national check for the 23 December Savona name proposal."""
import json

from white_list_archive.publishing import companies, documentary_depth as depth
from white_list_archive.publishing import public_snapshot as snapshot
from white_list_archive.publishing.access_audit import partition
from white_list_archive.publishing.official_names import FIELDS
from white_list_archive.publishing.public_artifact import index_summary

# #986 protected replay, then the three exact Pages inputs observed together.
PROPOSAL = (14418, "f47c988cb190656253b25ec10d0ceb2836e409cd01eff0b7e3cfe0b638ac9dc9")
INDEX = (22231965, "b885620100dceee86e2813552c2cdc8ed85363eeca79f1e06d432a265babfd87")
SELECTION = (86008, "3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09")
MINIMAL = (11321, "5e9b130d4217fb3b1bb024380bf5588ecec9128428ad8062babaf876c4da6c6a")


def _check(body, pin):
    if (len(body), companies.digest(body)) != pin:
        raise ValueError("Savona national evidence changed")


def _read(name, pin):
    body = snapshot.download(snapshot.PAGES_URL + "data/" + name, pin[0])
    _check(body, pin)
    return body


def _replace(published, entries):
    """Build fresh containers only for the target group. Reject any other use of a code."""
    selected = [s for s in published["series"] if s["key"] in depth.SAVONA_COUNTS]
    if companies.summary(dict(schema_version=1, series=selected))["sha256"] != depth.SAVONA_INDEX_SHA:
        raise ValueError("Savona national exclusions changed")
    changes = {r["identifier"]: r for k, day, r in entries
               if k == "savona-listed" and day == depth.SAVONA_DAY}
    if len(changes) != 51 or len(entries) != 51:
        raise ValueError("Incorrect Savona targets")
    result = []
    replaced = 0
    for group in published["series"]:
        rows = []
        for old in group["rows"]:
            if any(code["value"] in changes for code in old.get("source_codes", ())):
                raise ValueError("Savona source code overlap")
            new = changes.get(old["identifier"])
            if new is None:
                rows.append(old)
                continue
            if (group["key"] != "savona-listed" or old["name"] or not new["name"]
                    or set(new) != set(old) | FIELDS
                    or companies.encode(dict(old, **{k: new[k] for k in FIELDS | {"name"}}))
                    != companies.encode(new)):
                raise ValueError("Savona overlap or observation mismatch")
            rows.append(new)
            replaced += 1
        result.append(dict(group, rows=sorted(rows, key=companies.encode))
                      if group["key"] == "savona-listed" else group)
    if replaced != len(changes):
        raise ValueError("Missing Savona targets")
    return dict(published, series=result)


def review(body, published, national, matched):
    """Called after the national census. Return aggregates only, never the candidate."""
    _check(body, INDEX)
    if companies.encode(published) != body or companies.encode(national) != _read("presenze.json", SELECTION):
        raise ValueError("Savona baseline mismatch")
    minimal = json.loads(_read("minime.json", MINIMAL))
    entries = sorted((entry for entry in matched if entry[0] in depth.SAVONA_COUNTS), key=companies.encode)
    _check(companies.encode(entries), PROPOSAL)
    names_before = sum(bool(r["name"]) for g in published["series"] for r in g["rows"])
    before, series = partition(national, published, minimal)
    candidate = _replace(published, entries)
    if partition(national, candidate, minimal) != (before, series):
        raise ValueError("Savona access partition changed")
    totals = index_summary(candidate)
    local = index_summary(dict(schema_version=1, series=[
        s for s in candidate["series"] if s["key"] in depth.SAVONA_COUNTS]))
    if (local["names"] != 134 or totals["corporate"] != before["corporate"]
            or totals["names"] != names_before + len(entries)):
        raise ValueError("Savona name balance changed")
    return dict(proposal_sha256=PROPOSAL[1], baseline_sha256=INDEX[1], selection_sha256=SELECTION[1],
                minimal_sha256=MINIMAL[1], national_candidate=totals, savona_candidate=local,
                names_before=names_before, restored=len(entries),
                minimal=before["minimal"], presences=before["total"], series_checked=len(series),
                code_overlaps=0, publications=0, approvals=0)
