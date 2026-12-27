"""Edition-local observations. Never create an entity link from a source token."""
import re

from .official_names import structured

TOKEN = re.compile(r"[0-9]{11}")
PERSONAL = re.compile(r"[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]", re.I)
MIXED = re.compile(r"\b(?:PEC|TEL|CELL|FAX|EMAIL|DOMICILIO|CODICE FISCALE|CF|P IVA|PIAZZA|SEDE LEGALE|RESIDENTE|NAT[OA] A|LEGALE RAPPRESENTANTE|PARTITA IVA|IN PERSONA|RECAPITO|INDIRIZZO|PROTOCOLLO|SCADENZA|ISCRITTA|ANNOTAZIONI|RAPPRESENTAT[OA] DA|AMMINISTRATOR[EI]|SOSPESA|REVOCATA|CANCELLATA|INTERDITTIVA)\b")
BLOCK = re.compile(r"www\.|\.(?:it|com)\b|(?:\d[ .-]*){5}|[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]", re.I)
NAME = re.compile(r"""[A-Za-zÀ-ÖØ-öø-ÿ0-9 .&'’‘"“”(),/–-]{2,300}""")


def literal(name, companies):
    if (not isinstance(name, str) or not name.isprintable() or BLOCK.search(name)
            or re.match(r"^\s*[-+=@]", name)):
        return None
    known = structured(name, companies.FORMS)
    if known:
        return known["form"]
    folded = companies._fold(name)
    if (not NAME.fullmatch(name) or not re.search("[A-Z]", folded) or MIXED.search(folded)
            or re.search(r"\bVIA\b", folded)
            or folded in {"ND", "N D", "OMISSIS", "DENOMINAZIONE", "RAGIONE SOCIALE", "DITTA", "IMPRESA"}):
        return None
    return ""


def tokens(record):
    raw = record.get("identifier_field_raw", "")
    values = []
    for value in record.get("identifiers", []):
        token = value.get("raw_value") if isinstance(value, dict) else value
        if not isinstance(token, str):
            continue
        if TOKEN.fullmatch(token) or PERSONAL.fullmatch(token):
            if re.search(r"(?<![A-Za-z0-9])" + re.escape(token) + r"(?![A-Za-z0-9])", raw):
                values.append(token)
    return values


OUTCOME = re.compile(r"(?:iscritt[ao]|iscrizione|in corso di (?:iscrizione|aggiornamento|rinnovo)|rinnovo(?: richiesto)?|in aggiornamento|in istruttoria|richiedente|domanda(?: di iscrizione)?|in attesa|in verifica|aggiornamento|non disponibile|n\.?d\.?)(?:\s+dal\s+\d{1,2}/\d{1,2}/\d{4})?", re.I)


def codes(record, companies):
    raw = record.get("identifier_field_raw", "")
    result = []
    if re.search(r"\b(?:TEL|FAX|CELL|PEC|IBAN|TELEFONO|CELLULARE)\b|[@+]", raw, re.I):
        return result
    for value in tokens(record):
        if not TOKEN.fullmatch(value):
            continue
        label = "fonte"
        if re.fullmatch(r"\s*C\.?\s*F\.?\s*:?\s*" + value + r"\s*", raw, re.I):
            label = "CF"
        elif re.fullmatch(r"\s*P\.?\s*I(?:VA)?\.?\s*:?\s*" + value + r"\s*", raw, re.I):
            label = "PIVA"
        if raw.count(value) == 1:
            before = raw.split(value)[0]
            match = re.search(r"(?:^|[/,:;|\s-])(?P<label>C\.?\s*F\.?|CODICE FISCALE|P\.?\s*I(?:VA)?\.?|PARTITA IVA)\s*:?\s*$", before, re.I)
            if match and not re.search(r"(?:C\.?F\.?|P\.?I(?:VA)?\.?)\s*[/&-]\s*$", before[:match.start("label")], re.I):
                label = "CF" if match["label"][0].upper() == "C" else "PIVA"
            elif match:
                label = "fonte"
        result.append(dict(value=value, kind=label, valid=companies.valid_number(value)))
    return result


def edition_form(name, companies):
    """Extra rule only for reviewed, edition-specific corrections."""
    known = literal(name, companies)
    if known is not None:
        return known
    # A complete business name with no numbers, field delimiters, links or
    # contact details can contain a surname, initials or a trade abbreviation.
    if not isinstance(name, str) or BLOCK.search(name) or re.search(r"[\d:/@;=+]", name):
        return None
    form = companies.corporate_name(name)
    if not form:
        # A non-numeric TEL token inside a name can be a trade abbreviation.
        # Require a separate, explicit terminal form and no further labels.
        folded = companies._fold(name)
        stem = re.sub(r" +UNIPERSONALE$", "", folded)
        suffix = companies._FORM.search(stem)
        if (suffix and NAME.fullmatch(name) and not re.search(r"\bVIA\b",folded)
                and [m[0] for m in MIXED.finditer(folded)] == ["TEL"]
                and not companies._CONFLICT.search(folded[:suffix.start()])):
            return next(k for k in companies.FORMS if suffix[k])
        return None
    folded = companies._fold(name)
    markers = {m[0] for m in MIXED.finditer(folded)}
    if markers and markers <= {"PIAZZA", "TEL", "CF", "DOMICILIO"} and not re.search(r"\bVIA\b",folded):
        return form[0]
    return None
