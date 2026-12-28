"""Private out-of-area checks of the local #933 hypotheses. No publication or entity merges."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import io
import json
import os
import re

import pdfplumber
import reconcile_successors as prior
from white_list_archive.semantic.fiscal_audit import clean, NUMBER, PERSONAL, TOKEN
from white_list_archive.semantic.fiscal_pairs import check, read_fields

# Verified applicant receipt from 52335488462 / 161865102415. A locator contains the
# original digest. Never replace the source at the URL or reuse it for a successor.
REVIEW = "cc767a48fdc7cff72755ec9aaf01704c4c055891460c10bd0fcb19de170660fe"
SOURCE = "151ca1698c62d02d778344e7d4b071574dc5a7c855bcf8caf19e4e5d9ccf4f0a"


def read_review(store, series):
    stream = store.client.get_object(Bucket=store.config.bucket,
                                     Key=f"history/v1/observations/{REVIEW}.json.gz")["Body"]
    try:
        with gzip.GzipFile(fileobj=stream) as f:
            raw = f.read(4_000_001)
    finally:
        stream.close()
    if len(raw) > 4_000_000 or sha256(raw).hexdigest() != REVIEW:
        raise ValueError("Unverified field review")
    payload = json.loads(raw)
    if (payload["schema_version"] != 2 or payload["method"] != "fiscal_fields_v1"
            or payload["publication_approved"] is not False
            or payload["revision"] != "9dd10fadf4ce45e1e48ac5aaa6f7cf9e956e1c6a"
            or [payload["selected"]] != [s for k,s in series.items() if k[0] == "palermo" and k[3] == "applicant"]
            or payload["other_selected"] != [s for k,s in series.items() if k[0] == "palermo" and k[3] != "applicant"]):
        raise ValueError("Selection or method changed")
    return payload


def restore(store, payload):
    """Recover names at the checked physical locators, not from a global name index."""
    raw = store.read_digest_verified(SOURCE)
    if len(raw) != 853258 or sha256(raw).hexdigest() != SOURCE:
        raise ValueError("Applicant PDF drift")
    with pdfplumber.open(io.BytesIO(raw)) as doc:
        if len(doc.pages) != 50:
            raise ValueError("Applicant pages")
        tables = []
        for p, page in enumerate(doc.pages, 1):
            tables.extend((p, t, grid) for t, grid in enumerate(page.extract_tables(), 1))
            page.close()
    originals = {tuple(loc): (name, cells) for loc, name, cells in prior.reader.palermo_grid(tables)}
    rows = payload["rows"]
    if len(rows) != 474 or len(payload["suspended"]) != 3 or len(originals) != 477:
        raise ValueError("Receipt count")
    items, groups = [], Counter()
    for locator, row in [*rows.items(), *((None, r) for r in payload["suspended"])]:
        if locator and not locator.startswith("palermo-robot-discovery:" + SOURCE + ":"):
            raise ValueError("Source identity")
        name, fields = originals.pop(tuple(row["position"]))
        if fields != row["cells"] or not row["confirmed"]:
            raise ValueError("Source row changed")
        if not locator and row["header"]:
            continue
        if not locator and not row["ordinal"]:
            raise ValueError("Unnumbered suspension")
        if row.get("outcome") == "absent_local":
            group = {"absent_from_selection": "original", "held": "additional"}[row["previous"]]
        elif not locator or row["outcome"] == "field_review":
            group = "defect"
        else:
            continue
        values, checks, shape = read_fields(fields, True)
        if (values, checks, shape) != (row["values"], row["checks"], row["shape"]):
            raise ValueError("Field drift")
        codes = sorted({v for k,v in values.items() if checks[k] == "pass"})
        if group != "defect" and (not codes or shape not in {"dual", "equal", "single"}):
            raise ValueError("Incomplete identity hypothesis")
        items.append(dict(position=row["position"], label=prior.name({"name": name}),
                          codes=codes, group=group, shape=shape))
        groups[group] += 1
    if groups != {"original": 57, "additional": 24, "defect": 6} or originals:
        raise ValueError("Unbalanced hypotheses")
    return items


def identifiers(row):
    """Search all valid tokens. Exact evidence requires agreement of raw and structured sets."""
    fields = row.get("identifiers") or []
    if not isinstance(fields, list):
        fields = [fields]
    parts = {clean(v.get("raw_value") if isinstance(v, dict) else v) for v in fields} - {""}
    field = clean(row.get("identifier_field_raw"))
    found = set(TOKEN.findall(field))
    raw = {v for v in found if NUMBER.fullmatch(v) or PERSONAL.fullmatch(v)}
    valid = {v for v in parts | raw if check(v, "cf") == "pass"}
    return valid, bool(valid and valid == parts == raw == found and not re.search("[0-9]", TOKEN.sub(" ", field)))


def compare(items, rows, series, *, area="palermo"):
    counts = Counter()
    labels, wanted = defaultdict(list), defaultdict(list)
    for i, item in enumerate(items):
        if not item["label"]:
            raise ValueError("Unnamed candidate")
        labels[item["label"]].append(i)
        for code in item["codes"]:
            wanted[code].append(i)
    for k,s in series.items():
        local = k[0] == area
        if not local:
            counts["outside_presences"] += s["presences"]
        if not rows.get(k):
            continue
        if len(rows[k]) != s["presences"]:
            raise ValueError("Incomplete comparison denominator")
        if not local:
            counts["outside_series"] += 1
        for n, row in enumerate(rows[k], 1):
            name = prior.name(row)
            valid, intact = identifiers(row)
            if not local:
                counts["outside_details"] += 1
                counts["outside_valid"] += int(bool(valid))
                counts["outside_intact_named"] += int(bool(intact and name))
            hits = {i for code in valid for i in wanted.get(code, ())}
            for i in hits.union(labels.get(name, ())):
                item = items[i]
                if local and item["group"] != "defect":
                    continue
                if i not in hits:
                    kind = "name_only"
                elif item["group"] == "defect":
                    kind = "one_field_name" if name == item["label"] else "conflict"
                elif name != item["label"] or valid != set(item["codes"]) or not intact:
                    kind = "conflict"
                else:
                    kind = "full"
                item.setdefault("evidence", []).append(dict(scope=list(k), local=local,
                    index=n, locator=row.get("record_locator") or row.get("ordinal"), kind=kind))
    counts["outside_authorities"] = len({k[0] for k in series if k[0] != area and rows.get(k)})
    counts["outside_not_detailed"] = counts["outside_presences"] - counts["outside_details"]
    for item in items:
        kinds = Counter(e["kind"] for e in item.get("evidence", ()))
        if kinds["conflict"] or (kinds["name_only"] and kinds["full"]):
            result = "conflict"
        elif kinds["one_field_name"]:
            result = "partial_review"
        elif kinds["full"]:
            result = "single_full" if kinds["full"] == 1 else "repeated_full"
        elif kinds["name_only"]:
            result = "name_only"
        else:
            result = "no_hit"
        item["result"] = result
        counts[item["group"] + "_" + result] += 1
    return counts


def run(store, path, supplement):
    series, rows = prior.selected(path)
    scoped = {prior.key(r) for r in supplement}
    if not scoped <= series.keys() or scoped & rows.keys():
        raise ValueError("Duplicate or unselected supplement")
    for row in supplement:
        rows[prior.key(row)].append(row)
    payload = read_review(store, series)
    items = restore(store, payload)
    counts = compare(items, rows, series)
    if (sum(map(len, rows.values())) != counts["outside_details"] + 1538
            or counts["outside_presences"] + 1538 != sum(s["presences"] for s in series.values())
            or counts["outside_not_detailed"] < 0 or len(series) < 3 or not scoped):
        raise ValueError("Population drift")
    digest = prior.save_snapshot(store, dict(schema_version=1, method="nonlocal_review_v1",
        revision=os.environ["GITHUB_SHA"], receipt=REVIEW, source=SOURCE, selected=list(series.values()),
        detailed=[list(k) for k,v in rows.items() if v], counts=dict(counts), hypotheses=items,
        publication_approved=False))
    return dict(counts, verified_sha256=digest)
