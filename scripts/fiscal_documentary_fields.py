"""Read-only second checks of the frozen national documentary queues."""
from collections import Counter
import re

import fiscal_documentary_routes as first
from fiscal_documentary_routes import _require, companies, dossier, fiscal
from white_list_archive.publishing import official_names, source_positions

BASE = dict(source_hold=22, field_review=645, name_review=1103, visible_overlap=195,
            national_overlap=234, privacy_review=161, physical_review=61)


def _field(row):
    flags = fiscal.measure([row])
    for key in ("no_field", "conflicts", "multiple", "unresolved", "failed_rows", "alpha",
                "recoverable", "confirmed_single"):
        if flags[key]:
            return key if key != "confirmed_single" else "signal_review"
    _require(flags["valid_rows"])
    return "format_review"


def _name(row):
    value = row.get("name") or ""
    if not value.strip():
        return "empty"
    if value != first.recovery._name(value):
        return "spacing"
    parsed = official_names.parse(value, companies.FORMS)
    if parsed:
        if parsed["form"] in official_names.PARTNERS:
            return "partnership"
        if parsed["name"] != value or parsed["annotation"] or parsed["abbreviation"]:
            return "qualified"
        return "literal_form"
    form = source_positions.literal(value, companies)
    if form is None:
        return "text_review"
    return "structured" if form else "no_recognised_form"


def _vicenza(store, targets):
    import fiscal_access_sources as sources

    selected = {s["population_scope"]: s for s in targets.values() if s["authority_key"] == "vicenza"}
    parts = []
    for role, pin in zip(("listed", "applicant"), sources.catalog.pins("vicenza-28"), strict=True):
        _require(selected[role]["sha256"] == pin["sha256"])
        parts.append(dossier._original(store, pin))
    return list(sources._vicenza(parts, selected))


def _trace(traces, role, name, code):
    matches = [t for t in traces if t.role == role and t.pair == (name, code)]
    if len(matches) != 1 or len(matches[0].positions) != 1:
        return "position_review"
    hit, = matches
    if not (hit.same_text and hit.columns and hit.fiscal_heading and hit.event_date):
        return "semantic_review"
    return "fields_checked"


def _physical(store, targets, wanted):
    import fiscal_terni_pair as terni

    pairs = [(key, row["name"], code, "source_review") for key, row, code in wanted]
    review = dossier._Review(targets, pairs)
    _require(len(review.pairs) == len(review.signals) == len(wanted))
    areas = {targets[k]["authority_key"] for k, _, _ in wanted}
    plan = {k: dossier._pins(s) for k, s in targets.items()
            if s["authority_key"] in areas & {"terni", "rovigo"}}
    sheets = []
    dossier._physical(store, plan, review, terni=sheets)
    sections = {}
    if "terni" in areas:
        sheet, = sheets
        sections = terni._sections(sheet[:3], sheet[3])
    traces = _vicenza(store, targets) if "vicenza" in areas else []
    counts = Counter()
    for key, row, code in wanted:
        source = targets[key]
        area = source["authority_key"]
        if area in ("venezia", "savona"):
            # Only a locator check on the earlier two-reader projection.
            # Neither a date nor an individual status follows from the PDF role.
            pattern = r"page-\d+!group-\d+" if area == "venezia" else r"page-\d+!\d+"
            located = re.fullmatch(pattern, row.get("physical_locator") or "")
            result = "pdf_date_role_review" if located else "position_review"
        elif area == "vicenza":
            result = _trace(traces, source["population_scope"], row["name"], code)
        else:
            _require(area in {"terni", "rovigo"})
            result = review.reason(code, {})
            if result == "privacy_review":
                result = "fields_checked"
                if area == "terni":
                    i = review.fields[code][0].location[0][-1]
                    if i not in sections or not terni._listed(sheets[0][0][i]):
                        result = "semantic_review"
        counts[result] += 1
    return counts


def run(store, current, by_source, overlap):
    targets = {s["source_key"]: s for s in current if s["source_key"] in by_source}
    _require(targets.keys() == by_source.keys() and len(targets) == 9)
    tally, names, fields = Counter(), Counter(), Counter()
    wanted = []
    for key, items in by_source.items():
        for item in items:
            reason = first._routes(item, overlap)[0]
            tally[reason] += 1
            row = item["evidence"]
            if reason == "field_review":
                fields[_field(row)] += 1
            elif reason == "name_review":
                names[_name(row)] += 1
            elif reason == "physical_review":
                code, = first.recovery._numbers(row)
                wanted.append((key, row, code))
    _require(tally == BASE)
    physical = _physical(store, targets, wanted)
    output = {}
    for key, counts in (("name_review", names), ("field_review", fields), ("physical_review", physical)):
        output[key] = first._safe(counts)
        _require(sum(output[key].values()) == BASE[key])
    return output
