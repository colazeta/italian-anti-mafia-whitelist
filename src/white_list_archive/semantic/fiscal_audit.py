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
confirmed_single conflicts""".split()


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


def reconcile(authorities, series, records):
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
    by_area = {a: [] for a in authorities}
    totals = Counter()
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

    def summary(rows, total):
        return dict(measure(rows), presences=total, unmeasured=total-len(rows))

    areas = {a: summary(rows, totals[a]) for a, rows in sorted(by_area.items())}
    active = summary([r for rows in by_area.values() for r in rows], sum(totals.values()))
    return dict(authorities=areas, selected=active, historical=measure(history))


def main(path):
    from white_list_archive.publishing import presences
    from white_list_archive.semantic.national_census import census

    raw = Path(path).read_bytes()
    checked = census(raw=raw)
    sources = json.loads(presences.exports(Path("data/publication"), raw)["presenze.json"])
    areas = [a["authority_key"] for a in checked["authorities"]]
    result = reconcile(areas, sources["series"], json.loads(raw)["records"])
    if len(result["authorities"]) != 106 or result["selected"]["presences"] != sources["total"]:
        raise ValueError("National reconciliation failed")
    print("Fiscal edition", checked["summary"]["archive_tag"])
    for group in ("selected", "historical"):
        print(group, json.dumps(result[group], sort_keys=True))
    with open(os.environ.get("GITHUB_STEP_SUMMARY", os.devnull), "a") as out:
        print("## Audit fiscale nazionale\n", file=out)
        print("Serie correnti confrontabili con lo storico. Le righe non misurate restano fuori dai conteggi fiscali. "
              "CF e IVA richiedono evidenza specifica. Nessuna attribuzione di titolarità.\n", file=out)
        fields = ["presences", "unmeasured", "rows", "names", "with_token", "cf", "vat", "both",
                  "mixed_number", "valid_rows", "distinct_valid", "recoverable", "unresolved", "no_field"]
        print("Autorità | " + " | ".join(fields), file=out)
        print(" | ".join(["---"] * (len(fields)+1)), file=out)
        for area, metrics in [("Italia", result["selected"]), *result["authorities"].items()]:
            if not re.fullmatch("[a-z0-9_-]+", area, re.I):
                raise ValueError("Invalid area")
            print(" | ".join([area] + [str(metrics[f]) if metrics["rows"] or f in
                  ("presences", "unmeasured", "rows") else "—" for f in fields]), file=out)
            print("fiscal_area", area, json.dumps(metrics, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1])
