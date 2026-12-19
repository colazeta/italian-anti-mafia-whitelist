"""Private longitudinal research on verified corporate projections only."""

from collections import Counter, defaultdict
from datetime import date
from functools import reduce
from itertools import pairwise
import hmac
import json

from white_list_archive.publishing.companies import (
    ROMAN, corporate_name, digest, encode, validate,
)


def _token(secret, number):
    return "WL1_" + hmac.digest(secret, b"white-list/company/v1\0" + number.encode("ascii"),
                                "sha256").hex()[:32]


def _collect(inputs):
    """Keep each series-day version once. File order is not a time dimension."""
    versions = defaultdict(dict)
    origins = []
    scope = {}
    for source, batch in inputs:
        validate(batch)
        for s in batch["series"]:
            key, day = s["key"], s["date"]
            identity = (s["authority"], s["register"], s["population"])
            if scope.setdefault(key, identity) != identity:
                raise ValueError("Series changed scope")
            ordered = {**s, "rows": sorted(s["rows"], key=encode)}
            signature = digest(encode(ordered))
            versions[key, day].setdefault(signature, ordered)
            origins.append(dict(fonte=source, serie=key, data=day, versione=signature,
                                righe_fonte=s["total"]))
    if not versions:
        raise ValueError("No verified projections")
    return versions, sorted(origins, key=lambda x: (x["fonte"], x["serie"], x["data"]))


def _conflicts(versions):
    forms, names = defaultdict(set), defaultdict(set)
    for choices in versions.values():
        for variant in choices.values():
            for row in variant["rows"]:
                code = row["identifier"]
                forms[code].add(row["form"])
                if row["name"]:
                    names[code].add(corporate_name(row["name"])[2][1])
    return {c for c in forms if len(forms[c]) > 1 or len(names[c]) > 1}


def _common(choices):
    items = list(choices.values())
    first = items[0]
    if len(items) == 1:
        return first, first["rows"]
    # A same-day correction can change the source denominator even if all
    # filtered rows are identical. Keep every other piece of metadata bound.
    def scope(s):
        return {k: v for k, v in s.items() if k not in {"rows", "total"}}

    if any(scope(s) != scope(first) for s in items[1:]):
        raise ValueError("Incompatible metadata on the same day")
    common = reduce(Counter.__and__, (Counter(map(encode, s["rows"])) for s in items))
    return first, [json.loads(body) for body in sorted(common.elements())]


def _observations(versions, conflicts, secret):
    assigned = {}
    editions, rows = [], []
    for (key, day), variants in sorted(versions.items()):
        s, common = _common(variants)
        by_id = defaultdict(list)
        for row in common:
            number = row["identifier"]
            if number in conflicts:
                continue
            token = _token(secret, number)
            if assigned.setdefault(token, number) != number:
                raise ValueError("Research ID collision")
            by_id[token].append(row)
        totals = [v["total"] for v in variants.values()]
        counts = [len(v["rows"]) for v in variants.values()]
        editions.append(dict(
            serie=key, data=day, autorita=s["authority"], registro=s["register"],
            popolazione=s["population"], url=s["url"],
            data_osservazione=int(s["authority"] in {"lodi", "milano", "potenza"}),
            righe_fonte=max(totals), min_righe_fonte=min(totals),
            versioni=len(variants), min_filtro=min(counts),
            max_filtro=max(counts), comuni=len(common), incluse=sum(map(len, by_id.values())),
            id_distinti=len(by_id),
        ))
        for token, group in sorted(by_id.items()):
            states = sorted({r["status"] for r in group})
            sections = {v for r in group for v in r["sections"]}
            rows.append(dict(id_studio=token, serie=key, data=day, forma=group[0]["form"],
                             righe=len(group), stati="|".join(states),
                             sezioni="|".join(v for v in ROMAN if v in sections)))
    return editions, rows


def _entities(rows, metadata):
    groups = defaultdict(list)
    for r in rows:
        groups[r["id_studio"]].append(r)
    result = []
    for token, group in sorted(groups.items()):
        days = {r["data"] for r in group}
        series = Counter(r["serie"] for r in group)
        authorities = {metadata[k]["autorita"] for k in series}
        result.append(dict(id_studio=token, forma=group[0]["forma"], prima_data=min(days),
                           ultima_data=max(days), date_distinte=len(days), presenze=len(group),
                           autorita=len(authorities), serie=len(series),
                           serie_ripetute=sum(n > 1 for n in series.values())))
    return result


def _interval(start, end):
    return dict(dal=start, al=end,
                giorni=(date.fromisoformat(end) - date.fromisoformat(start)).days)


def _compare(editions, states):
    series = defaultdict(list)
    for e in editions:
        series[e["serie"]].append(e)
    for key, group in series.items():
        for a, b in pairwise(group):
            left, right = (states[key, e["data"]] for e in (a, b))
            why = _hold((a, b))
            both = left.keys() & right.keys()
            yield dict(serie=key, **_interval(a["data"], b["data"]), esito=why,
                       prima=len(left), dopo=len(right), entrambe=None if why else len(both),
                       solo_prima=None if why else len(left) - len(both),
                       solo_dopo=None if why else len(right) - len(both),
                       stati_diversi=None if why else sum(left[t] != right[t] for t in both))


def _hold(group):
    if any(e["versioni"] > 1 for e in group):
        return "varianti"
    if any(not e["id_distinti"] for e in group):
        return "nessun_id"
    return ""


def _aligned(group, states):
    """Only concurrent, complementary populations. Use row states even in applicant files."""
    scopes = Counter(e["popolazione"] for e in group)
    if scopes not in (Counter(["listed", "applicant"]), Counter(["listed_and_applicant"])):
        return "copertura", {}, None
    if why := _hold(group):
        return why, {}, None
    result = defaultdict(set)
    for e in group:
        for token, values in states[e["serie"], e["data"]].items():
            result[token].update(values.split("|"))
    signature = sorted((e["serie"], e["popolazione"]) for e in group)
    return "", result, signature


def _changes(editions, states):
    registers = defaultdict(lambda: defaultdict(list))
    for e in editions:
        registers[e["autorita"], e["registro"]][e["data"]].append(e)
    for (authority, register), by_date in sorted(registers.items()):
        for start, end in pairwise(sorted(by_date)):
            h1, a, s1 = _aligned(by_date[start], states)
            h2, b, s2 = _aligned(by_date[end], states)
            why = h1 or h2 or ("serie_diverse" if s1 != s2 else "")
            pending = {t for t in a if a[t] == {"pending"}}
            listed = {t for t in b if b[t] == {"listed"}}
            yield dict(autorita=authority, registro=register, **_interval(start, end), esito=why,
                       solo_pending=None if why else len(pending),
                       poi_solo_listed=None if why else len(pending & listed),
                       poi_solo_pending=None if why else sum(b.get(t) == {"pending"} for t in pending),
                       poi_altri_stati=None if why else sum(
                           t in b and b[t] not in ({"listed"}, {"pending"}) for t in pending),
                       poi_non_osservati=None if why else len(pending - b.keys()))


def build_panel(inputs, secret):
    """Return bounded analytical tables. Input numbers and names never leave this function."""
    if type(secret) is not bytes or len(secret) != 32:
        raise ValueError("A 32-byte study key is required")
    versions, origins = _collect(inputs)
    conflicts = _conflicts(versions)
    editions, rows = _observations(versions, conflicts, secret)
    states = defaultdict(dict)
    for r in rows:
        states[r["serie"], r["data"]][r["id_studio"]] = r["stati"]
    metadata = {e["serie"]: e for e in editions}
    entities = _entities(rows, metadata)
    comparisons = list(_compare(editions, states))
    changes = list(_changes(editions, states))
    counts = dict(
        autorita=len({e["autorita"] for e in editions}), serie=len(metadata),
        edizioni=len(editions), versioni_multiple=sum(e["versioni"] > 1 for e in editions),
        serie_con_piu_date=len({p["serie"] for p in comparisons}),
        serie_con_confronti=len({p["serie"] for p in comparisons if not p["esito"]}),
        intervalli_confrontabili=sum(not p["esito"] for p in comparisons),
        righe_fonte=sum(e["righe_fonte"] for e in editions),
        min_righe_fonte=sum(e["min_righe_fonte"] for e in editions),
        righe_incluse=sum(e["incluse"] for e in editions),
        codici_incompatibili=len(conflicts), presenze=len(rows), id_distinti=len(entities),
        id_piu_date=sum(r["date_distinte"] > 1 for r in entities),
        id_ripetuti_stessa_serie=sum(r["serie_ripetute"] > 0 for r in entities),
    )
    tables = dict(edizioni=editions, presenze=rows, attivita=entities, confronti=comparisons,
                  stati_registro=changes, provenienza=origins)
    return tables, counts
