"""Second reading of rejected forms. Never log text, identifiers or raw fields."""
from collections import Counter, defaultdict
import re

from white_list_archive.publishing import companies as c
from suffix_markers import classify, subtype

FORM = re.compile(r"\b(?:" + "|".join(c.FORMS.values()) + r")\b")
QUALIFIERS = {"CON UNICO SOCIO", "CON SOCIO UNICO", "AD UNICO SOCIO", "A UNICO SOCIO",
              "A SOCIO UNICO", "UNIPERSONALE", "SOCIO UNICO"}
PROCEDURE = re.compile(r"\b(?:LIQUIDAZIONE|FALLIMENTO|CONCORDATO|PROCEDURA)\b")


def internal(name):
    """Use a reordered string for recognition only. Never return it as a name."""
    text = c._fold(name)
    hits = list(FORM.finditer(text))
    if PROCEDURE.search(text):
        return "procedure", None
    if len(hits) != 1:
        return "multiple", None
    hit, = hits
    left, right = text[:hit.start()].strip(), text[hit.end():].strip()
    if not c._ALLOWED_NAME.fullmatch(name) or re.search(r"WWW\.|\.IT\b|\.COM\b", name, re.I):
        return "mixed", None
    if not left and right:
        mode, stem = "prefix", right
    elif left and right in QUALIFIERS:
        mode, stem = "qualifier", left
    else:
        if c._LINK.search(text):
            return "link", None
        if re.search(r"\b(?:SOCIETA|COOPERATIVA|CONSORTILE|RESPONSABILITA|LIMITATA|SEMPLIFICATA)\b", right):
            return "legal_words", None
        if re.search(r"\d", right):
            return "numeric_tail", None
        return "one_word" if len(right.split()) == 1 else "long_tail", None
    parsed = c.corporate_name(stem + " " + hit[0])
    if not parsed or c._LINK.search(stem) or (mode == "qualifier" and parsed[0] not in {"SRL","SRLS","SPA"}):
        return mode + "_hold", None
    return mode, (parsed[0], "", parsed[2])


def scan(records, selected):
    from company_index import reason, suffix_group
    variants = defaultdict(set)
    rows = []
    stats = Counter()
    additions = defaultdict(list)
    for row in records:
        number = c._identifier(row)
        if not number:
            continue
        name = row["name"]
        form = c.corporate_name(name)
        if not c._FORM.search(c._fold(name)):
            group = classify(name, suffix_group(name))
            if group == "corporate_inside":
                mode, form = internal(name)
                if row["source_key"] in selected:
                    rows.append((mode, row, number, form))
            elif group in {"partnership_marker", "other_form_inside"} and row["source_key"] in selected:
                kind = subtype(name, group)
                if kind in {"snc", "sas", "ss"}:
                    text = c._fold(name)
                    stats["person_link" if c._LINK.search(text) else "person_no_link"] += 1
                    stats["person_status" if row["source_status"] in c.STATUS else "person_status_hold"] += 1
                    if c._sections(row.get("requested_activities", [])):
                        stats["person_sections"] += 1
        variants[number].add(form[2] if form else None)
    for mode, row, number, form in rows:
        if form:
            why = reason(row, number, form, variants[number])
            if why == "admitted":
                additions[row["source_key"]].append(dict(
                    name="", identifier=number, form=form[0], status=row["source_status"],
                    listed=c._date(row.get("observed_listing_date")), expiry=c._date(row.get("observed_expiry_date")),
                    application=c._date(row.get("application_date")), sections=c._sections(row.get("requested_activities", []))))
            else:
                mode += "_veto"
        stats["form_" + mode] += 1
    return stats, additions
