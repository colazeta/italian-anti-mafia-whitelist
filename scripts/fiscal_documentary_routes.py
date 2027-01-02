"""Private triage of the frozen v2 residuals against the selected national population."""
from collections import Counter
import json
from pathlib import Path

import fiscal_access_dossier as dossier
import fiscal_documentary_recovery as recovery
import fiscal_minimal_review as national
import reconcile_successors as selection
from recover_five_cells import _read
from white_list_archive.publishing import companies, consultation, presences
from white_list_archive.semantic import fiscal_audit as fiscal


# Whole receipt from job 164148510799. No identifier or per-record hash in logs.
RECEIPT = "bb97c32c88f817bb04d33a1b3ea119e79dc2e55d9c0f92b2ca7088bbca8d0e66"

# This receipt predates La Spezia. The live subtraction still has to match
# every byte of the five historical cohorts before any downstream use.
V2_CONSULTATION = "af699cc79114e1f8d509f7eed8962c2a03c62866e37af626a668edc5f8cd4966"


def _require(ok):
    if not ok:
        raise ValueError("Unverified documentary comparison")


def _groups(path, current, measured):
    series, groups = selection.selected(path)
    _require(list(series.values()) == current and len(series) == 188)
    extra = {fiscal.key(row) for row in measured}
    _require(extra <= series.keys() and not extra & groups.keys())
    for row in measured:
        groups[fiscal.key(row)].append(row)
    _require(groups.keys() == series.keys() and sum(map(len, groups.values())) == 85088
             and all(len(groups[k]) == s["presences"] for k, s in series.items()))
    return groups


def _bind(store, current, groups, index, pages, remaining, *, by_source=None):
    """Prove the entire original subtraction again, including statuses and locators."""
    saved = _read(store, RECEIPT)
    cohorts = []
    for source in current:
        if source["authority_key"] not in recovery.TARGETS:
            continue
        key = source["source_key"]
        _require(source["coverage"] == "documentary_only")
        c = recovery.recover(source, groups[fiscal.key(source)], index.get(key, []),
                             pages.get(key, []), remaining[key])
        _require(c["isolated"] == c["expected"] == len(c["rows"]) and not c["pending"])
        cohorts.append(c)
    bound = dict(schema_version=1, method="documentary_occurrences_v2",
                 national=consultation.NATIONAL, index=consultation.INDEX,
                 consultation=V2_CONSULTATION, cohorts=cohorts, publication_approved=False)
    _require(companies.encode(bound) == saved)
    counts = Counter()
    residual = []
    for c in cohorts:
        counts[c["source"]["authority_key"]] += c["expected"]
        if by_source is not None:
            by_source[c["source"]["source_key"]] = c["rows"]
        residual.extend(c["rows"])
    _require(dict(counts) == recovery.TARGETS)
    return residual


def _signals(row):
    values = selection.tokens(row)
    values.add(row.get("identifier_field_raw") or "")
    return {signal for value in values for signal in national._ids(value)}


def _comparison(groups, index, pages):
    """Count once per occurrence. Broad matches veto only, never infer an identity."""
    signals, stems, labels = Counter(), Counter(), Counter()
    for rows in groups.values():
        for row in rows:
            signals.update(_signals(row))
            name = row.get("name") or ""
            stems[dossier._stem(name)] += 1
            labels[national._label(name)] += 1
    published_numbers, published_names = set(), set()
    for cards in index.values():
        for card in cards:
            for field in ("name", "source_name", "previous_name", "abbreviation"):
                if card.get(field):
                    published_names.add(card[field])
            for value in (card["identifier"], *(e["value"] for e in card.get("source_codes", []))):
                published_numbers.update(national._ids(value))
    for names in pages.values():
        published_names.update(names)
    visible_stems = {dossier._stem(name) for name in published_names}
    visible_labels = {national._label(name) for name in published_names}

    def overlap(name, code):
        stem, label, signal = dossier._stem(name), national._label(name), code.lstrip("0")
        _require(stem and label and signals[signal] and stems[stem] and labels[label])
        if signal in published_numbers or stem in visible_stems or label in visible_labels:
            return "visible_overlap"
        if signals[signal] > 1 or stems[stem] > 1 or labels[label] > 1:
            return "national_overlap"
        return None

    return overlap


def _routes(item, overlap):
    """First unmet check for each product. The output is never a release decision."""
    _require(item["state"] == "residual")
    row = item["evidence"]
    name = row.get("name") or ""
    if row.get("reader_review") or row.get("fiscal_hold"):
        return "source_hold", "source_hold"
    numbers = recovery._numbers(row)
    if not item["single"] or len(numbers) != 1:
        return "field_review", "field_review"
    code, = numbers
    if not companies.valid_number(code) or _signals(row) != {code.lstrip("0")}:
        return "field_review", "field_review"
    if not name or not item["corporate_name"] or name != recovery._name(name) or not dossier._stem(name):
        return "name_review", "name_review"
    conflict = overlap(name, code)
    if conflict:
        return conflict, conflict
    if not dossier._privacy(name):
        return "privacy_review", "privacy_review"
    # Separate HTML requires physical proof and a group check. It conveys no
    # individual identifier or status. Never derive status from the series role.
    documentary = "physical_review"
    if companies._identifier(row) != code:
        return documentary, "index_field_review"
    if row.get("source_status") not in companies.STATUS:
        return documentary, "status_review"
    return documentary, "projection_review"


def _safe(counts):
    """Pool small counts and a complementary category, never expose a rare remainder."""
    shown = dict(counts)
    small = [k for k, n in shown.items() if n < 10]
    if small:
        rest = sum(shown.pop(k) for k in small)
        if shown:
            rest += shown.pop(min(shown, key=lambda k: (shown[k], k)))
        if rest < 10:
            return {}
        shown["pooled_review"] = rest
    return shown


def _report(residual, overlap):
    documentary, corporate = Counter(), Counter()
    for item in residual:
        first, second = _routes(item, overlap)
        documentary[first] += 1
        corporate[second] += 1
    total = sum(recovery.TARGETS.values())
    _require(documentary.total() == corporate.total() == total)
    # Both products share the same initial checks. Do not disclose a small
    # split of the final group through comparison of the two tables.
    split = {"index_field_review", "status_review", "projection_review"}
    a = _safe(documentary)
    b = a.copy()
    if "physical_review" in b:
        n = b.pop("physical_review")
        _require(n == sum(corporate[k] for k in split))
        if any(0 < corporate[k] < 10 for k in split):
            b["index_review"] = n
        else:
            b.update({k: corporate[k] for k in split if corporate[k]})
    _require(sum(a.values()) == sum(b.values()) == total)
    result = dict(residual=total, documentary=a, corporate=b,
                  publication_approved=False, new_cards=0)
    # The two previously released margins cannot be added. Withhold the
    # intersection if any cell of the underlying 2 x 2 is small.
    joint = Counter((r["single"], r["corporate_name"]) for r in residual)
    if len(joint) == 4 and min(joint.values()) >= 10:
        result["both_flags"] = joint[True, True]
    return result


def run(store, path, current, measured, checks, *, fields=False, literal_inputs=None, spans=False):
    raw = presences.exports(Path("data/publication"))["presenze.json"]
    selection_data = json.loads(raw)
    _require(companies.digest(raw) == consultation.NATIONAL and selection_data["series"] == current)
    groups = _groups(path, current, measured)
    index, pages, remaining = recovery._live(selection_data)
    by_source = {} if fields or literal_inputs is not None else None
    residual = _bind(store, current, groups, index, pages, remaining, by_source=by_source)
    _require(len([s for s in current if s["authority_key"] in recovery.TARGETS]) == 9)
    _require(len(residual) == 2421 and sum(r["single"] for r in residual) == 1901
             and sum(r["corporate_name"] for r in residual) == 872)
    # Use the same reviewed evidence as the national fiscal run. The two
    # overlays must never change a target row or its membership.
    reviewed = fiscal._selected_evidence(groups, current, checks)
    _require(all(reviewed[k] == rows for k, rows in groups.items() if k[0] in recovery.TARGETS))
    overlap = _comparison(reviewed, index, pages)
    result = _report(residual, overlap)
    if literal_inputs is not None:
        import fiscal_documentary_literals as literals
        candidates = literals.project(store, current, by_source, reviewed, overlap, literal_inputs,
                                      fiscal_only=spans)
        if spans:
            result["sequences"] = literals.retain_spans(store, candidates)
        else:
            result["literals"] = literals.report(candidates)
    elif fields:
        import fiscal_documentary_fields
        result["checks"] = fiscal_documentary_fields.run(store, current, by_source, overlap)
    return result
