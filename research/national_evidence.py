"""Combine independently reviewed aggregate checks without moving rows between cohorts."""
from collections import Counter, defaultdict
from datetime import datetime
import re

from white_list_archive.semantic.fiscal_audit import audit_queue

SCOPE = ("authority_key", "register_key", "population_scope")
LEVELS = ("observed", "derived", "replayed_row", "replayed_page", "unavailable")
FISCAL = ("rows", "receipt_rows", "receipt_numeric_pass", "pending", "no_field", "unresolved", "valid_rows",
          "confirmed_single", "cf", "cf_valid", "vat", "vat_valid", "mixed_number", "mixed_number_valid",
          "multiple", "failed_rows", "held_conflict", "held_documentary", "held_formula", "with_token")
TITLES = {"semantic": "Censimento storico", "archive": "Riscontro in archivio", "fiscal": "Verifica fiscale"}


def require(condition):
    if not condition:
        raise ValueError("Inconsistent aggregate evidence")


def count(n):
    require(type(n) is int and n >= 0)
    return n


def reference(item, files, kind):
    """Project metadata only. The reviewer must verify the workflow and job independently."""
    require(item["kind"] == kind and item["conclusion"] == "success")
    for field in ("job", "run", "attempt"):
        require(count(item[field]) > 0)
    require(re.fullmatch(r"[a-f0-9]{40}", item["revision"]))
    stamp = datetime.fromisoformat(item["checked_at"])
    require(stamp.tzinfo is not None)
    pins = {"registry.json"} | ({"presenze.json"} if kind == "fiscal" else set())
    require(set(item["files"]) == pins and all(item["files"][p] == files[p] for p in pins))
    return dict(titolo=TITLES[kind], esito="success", revisione=item["revision"], verifica=stamp.isoformat(),
                run=item["run"], tentativo=item["attempt"], job=item["job"], file=item["files"])


def scope(cfg):
    return tuple(cfg[k] for k in SCOPE)


def positions(sources, item, extra=None):
    """Validate all scope denominators. A combined source belongs to a single scope."""
    expected = defaultdict(dict)
    for source in sources:
        name = source["source_key"]
        require(name not in expected[scope(source)])
        expected[scope(source)][name] = count(source["expected_source_rows"])
    configs = {c["source_key"]: c for c in sources}
    require(len(configs) == len(sources) > 0)
    groups = {}
    total = Counter()
    for entry in item["scopes"]:
        key = scope(entry)
        require(key in expected and key not in groups)
        series = expected[key]
        require(count(entry["series"]) == len(series))
        denominator = count(entry["denominator"])
        counts = {k: count(entry[k]) for k in LEVELS}
        require(denominator == sum(counts.values()) == sum(series.values()))
        reasons = entry["unavailable_by_reason"]
        require(sum(count(x) for x in reasons.values()) == counts["unavailable"])
        groups[key] = dict(denominator=denominator, **counts, archive_row=0)
        total.update(counts)
    require(groups.keys() == expected.keys() and set(item["combined"]) == set(LEVELS))
    require(all(count(item["combined"][k]) == total[k] for k in LEVELS))
    if extra is not None:
        attach_archive(configs, groups, item, extra["result"])
    by_owner = defaultdict(Counter)
    for key, counts in groups.items():
        require(counts["denominator"] == sum(n for k, n in counts.items() if k != "denominator"))
        by_owner[key[0]].update(counts)
    return by_owner


def attach_archive(configs, groups, item, result):
    """Only add a previously unlocated, unambiguous single series. Never allocate a subtotal."""
    require(result["failed"] == [] and count(result["approvals"]) == count(result["publications"]) == 0)
    require(count(result["objects_verified"]) == count(result["objects_requested"]))
    require(result["series"])
    original = {scope(entry): entry for entry in item["scopes"]}
    sums = Counter()
    hashes = set()
    for name, row in result["series"].items():
        require(name in configs)
        cfg = configs[name]
        key = scope(cfg)
        hashes.add(cfg["sha256"])
        target = groups[key]
        n = count(row["records"])
        require(row["authority"] == key[0] and row["role"] == key[2] and n == cfg["expected_source_rows"])
        for field in ("already_covered", "delegated", "held", "replayed_page"):
            require(count(row[field]) == 0)
        require(row["stage"] == "verified" and count(row["replayed_row"]) == n > 0)
        require(count(row["source_rows"]) >= n)
        require(all(count(row[k]) <= n for k in ("name_cells", "identifier_cells", "pdf_rows")))
        require(original[key]["series"] == 1 and original[key]["unavailable_by_reason"] == {"not_routed": n})
        require(target["unavailable"] == n and target["archive_row"] == 0)
        target.update(unavailable=0, archive_row=n)
        sums.update({k: count(row[k]) for k in result["totals"]})
    require(len(hashes) == result["objects_verified"])
    require({"records", "replayed_row", "held"} <= result["totals"].keys())
    require(all(count(v) == sums[k] for k, v in result["totals"].items()))


def fiscal(owners, item):
    areas = item["areas"]
    total = item["selected"]
    require(set(areas) == {a["id"] for a in owners})
    audit_queue(dict(authorities=areas, selected=total))
    for owner in owners:
        row = areas[owner["id"]]
        require(row["presences"] == owner["presenze"])
        require(all(count(row[k]) <= row["presences"] for k in FISCAL))
        for kind in ("cf", "vat", "mixed_number"):
            require(row[kind+"_valid"] <= row[kind] <= row["rows"])
    require(all(count(total[k]) == sum(row[k] for row in areas.values()) for k in FISCAL))
    return areas


def attach(metrics, owners, sources, reviews):
    """Only the fixed list of numeric fields is carried into any exported authority row."""
    require(reviews and reviews.keys() <= TITLES.keys())
    require("archive" not in reviews or "semantic" in reviews)
    proofs = {k: reference(x, metrics["files"], k) for k, x in reviews.items()}
    metrics["prove"] = proofs
    facts = metrics["indicatori"]

    def add(key, description, n, base):
        require(key not in facts and 0 <= n <= base)
        facts[key] = dict(definizione=description, numeratore=n if base else None, denominatore=base or None)

    if "semantic" in reviews:
        by_owner = positions(sources, reviews["semantic"], reviews.get("archive"))
        require(set(by_owner) <= {a["id"] for a in owners})
        total = sum(by_owner.values(), Counter())
        for row in owners:
            group = by_owner.get(row["id"])
            for key in ("denominator", *LEVELS, "archive_row"):
                row["storico_"+key] = group[key] if group else None
        n = total["denominator"]
        add("localizzate", "Osservazioni storiche con riferimento fisico", n-total["unavailable"], n)
        for k, title in zip((*LEVELS, "archive_row"), ("Osservato", "Derivato", "Riga riletta",
                            "Pagina riletta", "Non localizzato", "Riga riletta in archivio"), strict=True):
            if k != "archive_row" or "archive" in reviews:
                add("storico_"+k, "Censimento storico · "+title, total[k], n)
        metrics["limiti"].append("I riferimenti di pagina non localizzano la singola cella. "
                                 "Le osservazioni storiche hanno una selezione distinta dal registro corrente.")
    if "fiscal" in reviews:
        areas = fiscal(owners, reviews["fiscal"])
        for owner in owners:
            owner.update({"fisco_"+k: areas[owner["id"]][k] for k in FISCAL})
        v = reviews["fiscal"]["selected"]
        add("dettaglio", "Presenze con dettaglio fiscale", v["rows"], v["presences"])
        add("ricevuta", "Presenze con la sola ricevuta fiscale", v["receipt_rows"], v["presences"])
        for key, title in (("valid_rows", "Identificativi formalmente validi"), ("confirmed_single", "Conferme singole"),
                           ("unresolved", "Campi fiscali irrisolti"), ("no_field", "Campo assente"),
                           ("cf", "Codice fiscale esplicito"), ("vat", "Partita IVA esplicita"),
                           ("multiple", "Identificativi multipli")):
            add("fisco_"+key, "Presenze con dettaglio · "+title, v[key], v["rows"])
        metrics["limiti"].append("Validità formale e titolarità sono verifiche distinte. "
                                 "Le classificazioni fiscali possono sovrapporsi. Nessun identificativo è esportato.")
