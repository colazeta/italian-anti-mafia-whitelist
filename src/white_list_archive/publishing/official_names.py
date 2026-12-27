"""Literal company field, separate from contacts, representatives and notes."""
from collections import Counter, defaultdict
import re
import unicodedata

PARTNERS = {
    "SNC": r"S *N *C|SOCIETA IN NOME COLLETTIVO",
    "SAS": r"S *A *S|SOCIETA IN ACCOMANDITA SEMPLICE",
    "SS": r"SOCIETA SEMPLICE",
    "SAPA": r"S *A *P *A|SOCIETA IN ACCOMANDITA PER AZIONI",
}
NOTE = re.compile(r"(?:\s+|\s*[,(/–-]\s*)(IN\s+(?:LIQUIDAZIONE(?:\s+VOLONTARIA)?|CONCORDATO\s+PREVENTIVO|AMMINISTRAZIONE\s+STRAORDINARIA|FALLIMENTO))\s*\)?$", re.I)
ALIAS = re.compile(r"\b(?:IN\s+(?:FORMA\s+)?BREVE|IN\s+FORMA\s+ABBREVIATA|IN\s+SIGLA|ABBREVIAT[AO]\s+IN|SIGLA\s*:)\s*[:\-]?\s*", re.I)
UNICO = re.compile(r"\b(?:UNIPERSONALE|(?:A|CON|AD)? *(?:SOCIO UNICO|UNICO SOCIO))\b")
MIXED = re.compile(r"\b(?:PEC|TEL|FAX|CELL|EMAIL|DOMICILIO|CODICE FISCALE|CF|P IVA|VIA|PIAZZA|SEDE LEGALE|RESIDENTE|NAT[OA] A|TITOLARE|LEGALE RAPPRESENTANTE|AMMINISTRATOR[EI]|PARTITA IVA|PROPRIETARIO|DITTA INDIVIDUALE|IN PERSONA|RECAPITO|INDIRIZZO|PROTOCOLLO|SCADENZA|ISCRITTA|ANNOTAZIONI|RAPPRESENTAT[OA] DA)\b")
FIELDS = {"source_name", "annotation", "abbreviation", "single_member"}


def parse(value, forms, *, via=False):
    if (not isinstance(value, str) or not 2 <= len(value) <= 300
            or not re.fullmatch(r"""[A-Za-zÀ-ÖØ-öø-ÿ0-9 .&'’‘"“”(),/:\-–]+""", value)
            or re.search(r"www\.|\.(?:it|com)\b|\d{5}|(?:\d[ .-]*){7}|\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b", value, re.I)):
        return None

    def fold(s):
        return " ".join(re.findall("[A-Z0-9]+", "".join(
            c for c in unicodedata.normalize("NFD", s.upper()) if not unicodedata.combining(c))))

    if MIXED.search(re.sub(r"\bVIA\b", "", fold(value)) if via else fold(value)):
        return None
    raw = value.strip()
    annotation = abbreviation = ""
    note = NOTE.search(raw)
    if note:
        annotation = note[1]
        raw = raw[:note.start()].rstrip(" ,-/(")
    matches = list(ALIAS.finditer(raw))
    if matches:
        if len(matches) != 1:
            return None
        marker, = matches
        abbreviation = raw[marker.end():].strip()
        head = raw[:marker.start()].rstrip()
        if head.endswith("(") and abbreviation.endswith(")"):
            abbreviation = abbreviation[:-1].rstrip()
        raw = head.rstrip(" ,-/(")
        if not fold(abbreviation):
            return None
        note = NOTE.search(raw)
        if note:
            if annotation:
                return None
            annotation = note[1]
            raw = raw[:note.start()].rstrip(" ,-/(")
    if ":" in raw + abbreviation:
        return None
    text = fold(raw)
    variants = {**forms, **PARTNERS}
    pattern = r"\b(?:" + "|".join(f"(?P<{k}>{v})" for k, v in variants.items()) + r")\b"
    hits = list(re.finditer(pattern, text))
    if len(hits) != 1:
        return None
    hit, = hits
    form = hit.lastgroup
    if any(m.lastgroup != form for m in re.finditer(pattern, fold(abbreviation))):
        return None
    left, right = text[:hit.start()].strip(), text[hit.end():].strip()
    if via and (re.search(r"\bVIA\b", right) or re.search(r"\bVIA\b.*(?:\d|\bSNC\b|\bCIVICO\b)", left)):
        return None
    if not re.search("[A-Z]", left + right):
        return None
    if re.search(r"\b(?:LIQUIDAZIONE|FALLIMENTO|CONCORDATO|PROCEDURA|GIA|CESSIONARI[AO])\b", text):
        return None
    single = bool(UNICO.search(text))
    if form not in PARTNERS and left and right and not (
            UNICO.fullmatch(right) or right == "SOCIETA BENEFIT" or right.startswith("DI ")):
        return None
    return dict(name=raw, form=form, source_name=value, abbreviation=abbreviation,
                annotation=annotation, single_member=single)


def candidates(records, keys, companies, reason):
    result = []
    summary = Counter()
    seen = defaultdict(set)
    for row in records:
        if row["source_key"] not in keys:
            continue
        number = companies._identifier(row)
        if not number:
            continue
        parsed = parse(row["name"], companies.FORMS)
        if not parsed:
            seen[number].add(None)
            continue
        seen[number].add((parsed["form"], companies._fold(parsed["name"])))
        result.append((row, number, parsed))
    output = []
    for row, number, parsed in result:
        if len(seen[number]) != 1:
            summary["variant_hold"] += 1
            continue
        if reason(row, number, parsed, seen[number]) != "admitted":
            summary["field_hold"] += 1
            continue
        item = dict(parsed, identifier=number, status=row["source_status"],
                    listed=companies._date(row.get("observed_listing_date")),
                    expiry=companies._date(row.get("observed_expiry_date")),
                    application=companies._date(row.get("application_date")),
                    sections=companies._sections(row.get("requested_activities", [])))
        output.append([row["source_key"], row["reference_date"], item])
        summary[item["form"]] += 1
        for field in ("annotation", "abbreviation", "single_member"):
            summary[field] += int(bool(item[field]))
    return sorted(output, key=companies.encode), dict(summary)


DETAILS = {"previous_name", "annotation_type", "annotation_date"}
TAIL = re.compile(
    r"(?:\s+|\s*[,(/–-]\s*)(?P<note>(?:GI[ÀA]\s+(?P<old>.+?)"
    r"|IN\s+LIQUIDAZIONE(?:\s+VOLONTARIA)?\s+DAL\s+(?P<date>(?:\d{1,2}[./-]\d{1,2}[./-])?(?:19|20)\d{2})"
    r"|LEGALE\s+RAPPRESENTANTE\s*:?\s+(?P<rep>[A-Za-zÀ-ÖØ-öø-ÿ'’ -]{3,80})))\s*\)?$", re.I)


def structured(value, forms):
    """Keep the original literal, including the precision of any date."""
    from datetime import date
    if not isinstance(value, str) or not 2 <= len(value) <= 300 or not value.isprintable():
        return None
    tail = TAIL.search(value)
    head = value[:tail.start()].rstrip(" ,-/(") if tail else value
    item = parse(head, forms, via=True)
    if not item:
        return None
    old = when = kind = ""
    if tail:
        if item["annotation"]:
            return None
        if tail["old"]:
            old = tail["old"].strip()
            former = parse(old, forms, via=True)
            if not former or former["annotation"] or former["abbreviation"]:
                return None
            kind = "denominazione precedente"
        elif tail["date"]:
            raw = tail["date"]
            when = raw
            if len(raw) != 4:
                try:
                    d, m, y = map(int, re.split("[./-]", raw))
                    when = date(y, m, d).isoformat()
                except ValueError:
                    return None
            kind = "liquidazione"
        else:
            rep = tail["rep"].strip()
            if (not 2 <= len(rep.split()) <= 6 or MIXED.search(rep.upper())
                    or not all(re.search("[A-Za-zÀ-ÖØ-öø-ÿ]", w) for w in rep.split())):
                return None
            kind = "legale rappresentante"
        item.update(source_name=value, annotation=tail["note"])
    elif item["annotation"]:
        kind = re.sub(r"^in\s+", "", item["annotation"].lower())
    return dict(item, previous_name=old, annotation_date=when, annotation_type=kind)
