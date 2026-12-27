"""Mutually exclusive lexical cues, never legal classifications."""
import re

from white_list_archive.publishing import companies


def classify(name, group):
    if group != "unresolved":
        return group
    folded = companies._fold(name)
    if re.search(r"\b(?:S *N *C|S *A *S|S *A *P *A|SOCIETA IN NOME COLLETTIVO|SOCIETA IN ACCOMANDITA SEMPLICE)\b", folded):
        return "other_form_inside"
    if re.search(r"\b(?:UNIPERSONALE|SOCIO UNICO)\b", folded):
        return "other_single_member_marker"
    if any(re.search(r"\b(?:" + pattern + r")\b", folded) for pattern in companies.FORMS.values()):
        return "corporate_inside"
    if re.search(r"\b(?:COOP|COOPERATIVA|CONSORZIO|CONSORTILE)\b", folded):
        return "collective_marker"
    if re.search(r"\b(?:DITTA|DI|TITOLARE|EREDI)\b", folded):
        return "possible_person_link"
    return "no_selected_marker"


def subtype(name, group):
    """Describe the first lexical cue without inferring the holder's identity."""
    text = companies._fold(name)
    if group == "corporate_inside":
        if re.search(r"\b(?:LIQUIDAZIONE|FALLIMENTO|CONCORDATO|PROCEDURA)\b", text):
            return "procedure"
        pattern = r"\b(?:" + "|".join(companies.FORMS.values()) + r")\b"
        matches = list(re.finditer(pattern, text))
        if len(matches) > 1:
            return "multiple"
        if matches[0].start() == 0:
            return "prefix"
        if companies._LINK.search(text):
            return "link"
        return "other_tail"
    if group == "collective_marker":
        return "consortium" if re.search(r"\b(?:CONSORZIO|CONSORTILE)\b", text) else "cooperative"
    if group in {"partnership_marker", "other_form_inside"}:
        for label, pattern in (("snc", "S *N *C|SOCIETA IN NOME COLLETTIVO"),
                               ("sas", "S *A *S|SOCIETA IN ACCOMANDITA SEMPLICE"),
                               ("sapa", "S *A *P *A")):
            if re.search(r"\b(?:" + pattern + r")\b", text):
                return label
        return "ss"
    if group == "individual_marker":
        return "individual" if re.search(r"\b(?:INDIVIDUALE|PERSONA FISICA)\b", text) else "holder"
    return "other"


def breakdown(rows, suffix_group):
    from collections import Counter
    result = Counter()
    for row in rows:
        name = row["name"]
        if companies._identifier(row) and not companies._FORM.search(companies._fold(name)):
            group = classify(name, suffix_group(name))
            result[group + "/" + subtype(name, group)] += 1
    return result
