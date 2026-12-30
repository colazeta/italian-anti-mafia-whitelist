"""Aggregate fiscal evidence. No person, company or identifier leaves the audit."""
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from white_list_archive.publishing import companies
from white_list_archive.publishing.source_positions import PERSONAL

NUMBER = re.compile(r"[0-9]{11}")
CF = r"(?:C\.?\s*F\.?|CODICE\s+FISCALE)"
VAT = r"(?:P\.?\s*I\.?(?:VA)?\.?|PARTITA\s+IVA)"
LABEL = re.compile(rf"(?<!\w)({CF}|{VAT})\s*[:=-]?\s*([0-9]{{11}})(?!\w)")
TOKEN = re.compile(r"(?<!\w)([0-9]{11}|[A-Z0-9]{16})(?!\w)")
HOLDS = ("held_formula", "held_conflict", "held_documentary")
FIELDS = list(HOLDS) + """rows names structured raw raw_only no_field unresolved recoverable
numeric alpha cf vat both mixed_number valid_rows failed_rows multiple
confirmed_single conflicts cf_valid vat_valid both_valid mixed_number_valid""".split()


def valid_cf(value):
    """Format and check letter only, including substitution letters."""
    if not PERSONAL.fullmatch(value) or value[8] not in "ABCDEHLMPRST":
        return False
    odd = (1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18,
           20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23)
    total = 0
    for i, char in enumerate(value[:-1]):
        n = int(char) if char.isdigit() else ord(char) - 65
        total += n if i % 2 else odd[n]
    return ord(value[-1]) - 65 == total % 26


def clean(value):
    return value.strip().upper() if isinstance(value, str) else ""


def measure(records):
    counts = Counter(dict.fromkeys(FIELDS, 0))
    distinct, passed, confirmed = set(), set(), set()
    for row in records:
        hold = row.get("fiscal_hold")
        if hold is not None:
            if hold not in ("formula", "conflict", "documentary") or row.get("identifier_field_raw") or row.get("identifiers") or row.get("verified_fiscal_columns"):
                raise ValueError("Held cell must not carry a fiscal value")
            counts["rows"] += 1
            counts["names"] += bool(clean(row.get("name")))
            counts["held_" + hold] += 1
            continue
        raw = clean(row.get("identifier_field_raw"))
        parts = row.get("identifiers") or []
        if not isinstance(parts, list):
            parts = [parts]
        parts = {clean(v.get("raw_value") if isinstance(v, dict) else v)
                 for v in parts} - {""}
        structured = {v for v in parts if NUMBER.fullmatch(v) or PERSONAL.fullmatch(v)}
        observed = {v for v in TOKEN.findall(raw) if NUMBER.fullmatch(v) or PERSONAL.fullmatch(v)}
        tokens = structured | observed
        numbers = {v for v in tokens if NUMBER.fullmatch(v)}
        alpha = tokens - numbers
        good = {v for v in numbers if companies.valid_number(v)} | {v for v in alpha if valid_cf(v)}
        # Do not let the second half of a mixed header assign a scheme.
        mixed = re.search(rf"(?:{CF}\s*[/&-]?\s*{VAT}|{VAT}\s*[/&-]?\s*{CF})", raw)
        labels = [] if mixed else LABEL.findall(raw)
        cf = alpha | {v for label, v in labels if re.fullmatch(CF, label)}
        vat = {v for label, v in labels if re.fullmatch(VAT, label)}
        # Exact, separately labelled PDF columns. Do not assign a type to
        # mixed columns or count a number absent from the extracted cells.
        for scheme, value in row.get("verified_fiscal_columns", ()):
            if value not in (numbers & structured):
                raise ValueError("Unbound fiscal column")
            if scheme == "cf":
                cf.add(value)
            elif scheme == "vat":
                vat.add(value)
            else:
                raise ValueError("Invalid fiscal column")
        conflict = bool(structured and observed and structured != observed)
        single = len(good) == 1 and structured == observed == good == parts and (
            raw in good or bool(labels and len(labels) == 1 and LABEL.fullmatch(raw))
            or bool(companies._identifier(dict(identifiers=list(parts), identifier_field_raw=raw)))
        )
        if single:
            confirmed.update(good)
        distinct.update(tokens)
        passed.update(good)
        counts.update(dict(
            rows=1, names=bool(clean(row.get("name"))), structured=bool(parts), raw=bool(raw),
            raw_only=bool(raw and not parts), no_field=not (raw or parts),
            unresolved=bool((raw or parts) and not tokens),
            recoverable=bool((observed - structured) & good and not conflict),
            numeric=bool(numbers), alpha=bool(alpha), cf=bool(cf), vat=bool(vat),
            both=bool(cf and vat), mixed_number=bool(numbers - cf - vat),
            cf_valid=bool(good & cf), vat_valid=bool(good & vat),
            both_valid=bool((good & cf) and (good & vat)),
            mixed_number_valid=bool((numbers - cf - vat) & good),
            valid_rows=bool(good), failed_rows=bool(tokens - good),
            multiple=len(tokens) > 1, confirmed_single=bool(single), conflicts=conflict,
        ))
    counts["with_token"] = counts["rows"] - counts["no_field"] - counts["unresolved"] - sum(counts[k] for k in HOLDS)
    counts.update(distinct=len(distinct), distinct_valid=len(passed),
                  distinct_confirmed=len(confirmed))
    return dict(counts)


def key(row):
    return tuple(row[k] for k in ("authority_key", "register_key", "source_key",
                                  "population_scope", "reference_date"))


# Full source pins for the six separately verified receipts from job 161698447137.
# No field or distinct count is extrapolated to a successor or across cohorts.
RECEIPTS = {
    "isernia": ("listed", 42, 42, "5f4272d304079c9cb81dce645aa8e0ff95e564f08c31a11fe476ccb8612dd57b"),
    "la-spezia": ("applicant", 13, 12, "c1b8b81d88f283e74ddde34735a4753938aff464d9de40afb98472f1baa07bb7"),
    "siena": ("listed", 14, 14, "219f281e59707e60301674589ded240346e462fd5b016a06b77288c07bbc6dc7"),
    "trieste": ("listed", 39, 39, "a3dcb7c53d445acccdd5aea389f170d376be327257f16588de8a80b03f9ecfeb"),
    "verbano-cusio-ossola": ("applicant", 73, 73, "b4b778d73dc4c9fe785af68b48317b3a18397302b02020f0d52abe642a1890e5"),
    "vercelli": ("listed", 85, 85, "33862dbee87e6855998f05520cfe268b46661dc1144e6971ae11872a23898e43"),
}


def receipt(item):
    area = item["authority_key"]
    if area in RECEIPTS:
        role, count, passed, digest = RECEIPTS[area]
        if (item.get("sha256") == digest and item["presences"] == count
                and item["population_scope"] == role and item["reference_date"] == "2026-12-26"
                and item["source_key"] == area + "-observed-20261226"
                and item["register_key"] == area + "-white-list"):
            return count, passed
    return 0, 0


def _selected_evidence(groups, series, reviews):
    """Apply verified literals only to private, selected groups. Never mutate the archive."""
    from copy import deepcopy

    active = {key(s) for s in series}
    updated = groups.copy()
    touched = set()
    for sources, apply, expected in reviews:
        if type(expected) is not int or expected < 1:
            raise ValueError("Invalid reviewed count")
        subset = {k: rows for k, rows in groups.items() if k in active and k[2] in sources}
        if not subset or touched.intersection(subset):
            raise ValueError("Unselected or repeated fiscal review")
        reviewed = apply(deepcopy(subset))
        if reviewed.keys() != subset.keys():
            raise ValueError("Fiscal scope changed")
        count = 0
        for scope, rows in subset.items():
            for old, new in zip(rows, reviewed[scope], strict=True):
                if old == new:
                    continue
                if (old.get("identifiers") or old.get("verified_fiscal_columns")
                        or not measure([old])["unresolved"] or not measure([new])["valid_rows"]):
                    raise ValueError("Fiscal review must resolve one suspended field")
                token, = new["identifiers"]
                raw = old["identifier_field_raw"]
                allowed = dict(old, identifiers=[token])
                if not raw.isascii() or not isinstance(token, str):
                    raise ValueError("Non-literal fiscal review")
                value = raw.upper().replace(" ", "")
                if valid_cf(token) and value in (token, "C.F."+token):
                    pass
                elif companies.valid_number(token) and value == "P.IVA"+token:
                    allowed["verified_fiscal_columns"] = [["vat", token]]
                else:
                    raise ValueError("Unsupported fiscal literal")
                if allowed != new:
                    raise ValueError("Unexpected fiscal substitution")
                count += 1
        if count != expected:
            raise ValueError("Reviewed count mismatch")
        touched.update(subset)
        updated.update(reviewed)
    return updated


def reconcile(authorities, series, records, supplement=(), *, coverage=None, reviews=()):
    from white_list_archive.publishing.structural_rows import excluded
    from white_list_archive.semantic.ferrara_sections import section_link

    groups = defaultdict(list)
    history = []
    for row in records:
        if excluded(row):
            continue
        link = section_link(row)
        if link and link["detached_heading"]:
            row = dict(row, identifiers=[], identifier_field_raw="")
        groups[key(row)].append(row)
        history.append(row)
    extra = defaultdict(list)
    for row in supplement:
        k = key(row)
        if k in groups:
            raise ValueError("Duplicate observation cohort")
        extra[k].append(row)
    groups.update(extra)
    if reviews:
        groups = _selected_evidence(groups, series, reviews)
    by_area = {a: [] for a in authorities}
    totals = Counter()
    private = Counter()
    passed = Counter()
    seen = set()
    for item in series:
        k = key(item)
        if k in seen or k[0] not in by_area:
            raise ValueError("Unexpected or duplicate fiscal scope")
        seen.add(k)
        totals[k[0]] += item["presences"]
        if coverage is not None:
            coverage[k] = "detail" if k in groups else ("receipt" if receipt(item)[0] else "pending")
        if k in groups:
            if len(groups[k]) != item["presences"]:
                raise ValueError("Fiscal denominator drift")
            by_area[k[0]].extend(groups[k])
        else:
            count, valid = receipt(item)
            private[k[0]] += count
            passed[k[0]] += valid

    if extra.keys() - seen:
        raise ValueError("Unselected supplement")

    def summary(rows, total):
        return dict(measure(rows), presences=total, unmeasured=total-len(rows))

    areas = {a: summary(rows, totals[a]) for a, rows in sorted(by_area.items())}
    active = summary([r for rows in by_area.values() for r in rows], sum(totals.values()))
    for area, metrics in [*areas.items(), (None, active)]:
        n = private[area] if area else sum(private.values())
        metrics["receipt_rows"] = n
        metrics["receipt_numeric_pass"] = passed[area] if area else sum(passed.values())
        metrics["pending"] = metrics["unmeasured"] - n
    return dict(authorities=areas, selected=active, historical=measure(history))


def audit_queue(result):
    """Balance disjoint evidence layers before ranking remaining selected positions."""
    areas, total = result["authorities"], result["selected"]
    fields = ("presences", "rows", "receipt_rows", "pending", "receipt_numeric_pass",
              "with_token", "valid_rows", "confirmed_single", "no_field", "unresolved")
    if any(k in m for m in [total, *areas.values()] for k in HOLDS):
        fields += HOLDS
    for area, metrics in [*areas.items(), ("Italia", total)]:
        if (not re.fullmatch("[a-z0-9_-]+", area, re.I | re.ASCII)
                or any(type(metrics.get(k)) is not int or metrics[k] < 0 for k in fields)
                or metrics["rows"] + metrics["receipt_rows"] + metrics["pending"] != metrics["presences"]
                or metrics["receipt_numeric_pass"] > metrics["receipt_rows"]
                or metrics["with_token"] + metrics["no_field"] + metrics["unresolved"]
                   + sum(metrics.get(k, 0) for k in HOLDS) != metrics["rows"]
                or not metrics["confirmed_single"] <= metrics["valid_rows"] <= metrics["with_token"]):
            raise ValueError("Inconsistent fiscal evidence")
    if any(total[k] != sum(a[k] for a in areas.values()) for k in fields):
        raise ValueError("National fiscal balance changed")
    n = total["presences"]
    audited = total["rows"] + total["receipt_rows"]
    target = n * 95 // 100 + 1 if n else None
    projection = audited
    order = []
    for area in sorted(areas, key=lambda a: (-areas[a]["pending"], a)):
        gap = areas[area]["pending"]
        if gap:
            projection += gap
            order.append(dict(authority=area, pending=gap, projected_audited=projection))
    return dict(presences=n, detailed=total["rows"], receipt_only=total["receipt_rows"],
                audited=audited, remaining=total["pending"], target_over_95=target,
                needed_over_95=max(0, target-audited) if n else None, queue=order)


def write_queue(result, out, *, protected, incomplete):
    # The base-only job cannot establish the remaining national private workload.
    plan = audit_queue(result)
    if incomplete or not protected:
        print("Verifica incompleta o limitata alla base. Graduatoria nazionale sospesa.\n", file=out)
        return
    print("fiscal_queue", json.dumps(plan, sort_keys=True))
    n, audited = plan["presences"], plan["audited"]
    if not n:
        print("Nessuna presenza selezionata. Percentuali non calcolabili.\n", file=out)
        return
    t = result["selected"]
    print(f"**Audit di {audited} presenze su {n} ({100*audited/n:.3f}%)** "
          f"con {plan['detailed']} dettagli e {plan['receipt_only']} sole ricevute. "
          f"Restano {plan['remaining']} posizioni. Per superare il 95% ne servono "
          f"{plan['needed_over_95']} a selezione invariata.\n", file=out)
    print(f"Nel dettaglio {t['with_token']} posizioni con un identificativo riconoscibile, "
          f"{t['valid_rows']} con almeno uno formalmente valido e {t['confirmed_single']} "
          f"con una conferma singola stretta. Separatamente, {t['receipt_numeric_pass']} "
          "controlli numerici positivi su sola ricevuta. La conferma singola richiede "
          "ancora la verifica dell’attribuzione e dell’unicità per il collegamento.\n", file=out)
    if plan["queue"]:
        print("### Residuo per autorità\n\nLa proiezione ipotizza la verifica di tutte le "
              "presenze residue nell’ordine indicato. Non misura identificativi validi o imprese.\n"
              "\nAutorità | Residuo | Totale ipotetico | Copertura ipotetica\n"
              "---|---:|---:|---:", file=out)
        for row in plan["queue"]:
            projected = row["projected_audited"]
            print(f"{row['authority']} | {row['pending']} | {projected} | {100*projected/n:.3f}%", file=out)
        print(file=out)


def access_balance(series, minimal, coverage):
    """The fiscal check covers entire selected series. Never infer individual validity."""
    cells = minimal["series"]
    if len(series) != len(cells) or set(cells) != {s["source_key"] for s in series}:
        raise ValueError("Access series mismatch")
    total = Counter()
    areas = defaultdict(Counter)
    for s in series:
        cell = cells[s["source_key"]]
        values = cell["cells"].values()
        if (cell["date"] != s["reference_date"] or any(type(n) is not int or n <= 0 for n in values)
                or sum(values) > s["presences"]):
            raise ValueError("Access edition mismatch")
        n = sum(values)
        status = coverage[key(s)]
        if status not in ("detail", "receipt", "pending"):
            raise ValueError("Unknown coverage")
        if n:
            areas[s["authority_key"]][status] += n
        total[status] += n
        total["cards_" + status] += s["presences"] - n
    if (sum(total[t] for t in ("detail", "receipt", "pending")) != minimal["minimal"]
            or sum(s["presences"] for s in series) != minimal["minimal"] + minimal["corporate"]):
        raise ValueError("Access denominator mismatch")
    return dict(total=dict(total), areas={a: dict(v) for a, v in areas.items()})


def access_snapshot(raw, coverage):
    from hashlib import sha256
    from white_list_archive.publishing.public_snapshot import download, PAGES_URL
    if sha256(raw).hexdigest() != "3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09":
        return None
    from white_list_archive.publishing import consultation, presences
    data = download(PAGES_URL + "data/minime.json", 16384)
    if sha256(data).hexdigest() != consultation.BASE:
        # Only the approved, fully reversible partition may supersede this pin.
        updated = json.loads(data)
        if presences.encode(updated) != data or "consultation" not in updated:
            return None
        original = consultation.online(json.loads(raw), updated, consultation.INDEX, companies.corporate_name,
                                       lambda path, limit: download(PAGES_URL + path, limit))
        if sha256(original).hexdigest() != consultation.BASE:
            return None
    return access_balance(json.loads(raw)["series"], json.loads(data), coverage)


def main(path, *, supplement=(), incomplete=False, reviews=()):
    from white_list_archive.publishing import presences
    from white_list_archive.semantic.national_census import census

    raw = Path(path).read_bytes()
    checked = census(raw=raw)
    exported = presences.exports(Path("data/publication"), raw)["presenze.json"]
    sources = json.loads(exported)
    coverage = {}
    areas = [a["authority_key"] for a in checked["authorities"]]
    result = reconcile(areas, sources["series"], json.loads(raw)["records"], supplement,
                       coverage=coverage, reviews=reviews)
    if len(result["authorities"]) != 106 or result["selected"]["presences"] != sources["total"]:
        raise ValueError("National reconciliation failed")
    print("Fiscal edition", checked["summary"]["archive_tag"])
    for group in ("selected", "historical"):
        print(group, json.dumps(result[group], sort_keys=True))
    with open(os.environ.get("GITHUB_STEP_SUMMARY", os.devnull), "a") as out:
        print("## Audit fiscale nazionale" + (" con supplementi verificati in archivio" if supplement else " di base") + "\n", file=out)
        print("Serie correnti confrontabili con lo storico. Ricevute riservate separate dai conteggi di dettaglio. Pending indica le altre righe da verificare. "
              "CF e IVA richiedono evidenza specifica. I conteggi *_valid indicano posizioni con validità formale e possono sovrapporsi. Nessuna attribuzione di titolarità.\n", file=out)
        if supplement:
            try:
                balance = access_snapshot(exported, coverage)
            except (OSError, ValueError):
                balance = None
            print("access_balance", json.dumps(balance, sort_keys=True))
            if balance:
                print("Minimizzate per copertura fiscale della serie, senza inferire validità individuale.", file=out)
                print("Autorità | Dettaglio | Ricevuta | Da verificare", file=out)
                print("---|---:|---:|---:", file=out)
                for area, counts in [("Italia", balance["total"]), *sorted(balance["areas"].items())]:
                    print(area, *(counts.get(t, 0) for t in ("detail", "receipt", "pending")), sep=" | ", file=out)
                print(file=out)
            else:
                print("Confronto accesso non verificato. Controllare le due impronte Pages.", file=out)
        print("Le celle sospese sono esiti di controllo, escluse dai valori validi, mancanti e distinti. "
              "La copertura della verifica non equivale alla disponibilità del codice.\n", file=out)
        write_queue(result, out, protected=bool(supplement), incomplete=incomplete)
        fields = ["presences", "pending", "held_formula", "held_conflict", "held_documentary", "receipt_rows", "receipt_numeric_pass", "rows", "names", "with_token", "cf", "vat", "both",
                  "mixed_number", "cf_valid", "vat_valid", "both_valid", "mixed_number_valid",
                  "valid_rows", "distinct_valid", "recoverable", "unresolved", "no_field"]
        print("Autorità | " + " | ".join(fields), file=out)
        print(" | ".join(["---"] * (len(fields)+1)), file=out)
        for area, metrics in [("Italia", result["selected"]), *result["authorities"].items()]:
            if not re.fullmatch("[a-z0-9_-]+", area, re.I):
                raise ValueError("Invalid area")
            print(" | ".join([area] + [str(metrics[f]) if metrics["rows"] or f in
                  ("presences", "pending", "receipt_rows", "receipt_numeric_pass", "rows") else "—" for f in fields]), file=out)
            print("fiscal_area", area, json.dumps(metrics, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1])
