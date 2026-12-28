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
FIELDS = """rows names structured raw raw_only no_field unresolved recoverable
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
    counts["with_token"] = counts["rows"] - counts["no_field"] - counts["unresolved"]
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


def reconcile(authorities, series, records, supplement=()):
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


def main(path, *, supplement=()):
    from white_list_archive.publishing import presences
    from white_list_archive.semantic.national_census import census

    raw = Path(path).read_bytes()
    checked = census(raw=raw)
    sources = json.loads(presences.exports(Path("data/publication"), raw)["presenze.json"])
    areas = [a["authority_key"] for a in checked["authorities"]]
    result = reconcile(areas, sources["series"], json.loads(raw)["records"], supplement)
    if len(result["authorities"]) != 106 or result["selected"]["presences"] != sources["total"]:
        raise ValueError("National reconciliation failed")
    print("Fiscal edition", checked["summary"]["archive_tag"])
    for group in ("selected", "historical"):
        print(group, json.dumps(result[group], sort_keys=True))
    with open(os.environ.get("GITHUB_STEP_SUMMARY", os.devnull), "a") as out:
        print("## Audit fiscale nazionale" + (" con supplementi verificati in archivio" if supplement else " di base") + "\n", file=out)
        print("Serie correnti confrontabili con lo storico. Ricevute riservate separate dai conteggi di dettaglio. Pending indica le altre righe da verificare. "
              "CF e IVA richiedono evidenza specifica. I conteggi *_valid indicano posizioni con validità formale e possono sovrapporsi. Nessuna attribuzione di titolarità.\n", file=out)
        fields = ["presences", "pending", "receipt_rows", "receipt_numeric_pass", "rows", "names", "with_token", "cf", "vat", "both",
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
