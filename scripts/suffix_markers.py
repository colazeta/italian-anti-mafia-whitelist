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
