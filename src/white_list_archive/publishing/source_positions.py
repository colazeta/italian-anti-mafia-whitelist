"""Edition-local observations. Never create an entity link from a source token."""
from collections import Counter, defaultdict
import re

from . import companies
from .official_names import structured

TOKEN = re.compile(r"[0-9]{11}")
PERSONAL = re.compile(r"[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]", re.I)
MIXED = re.compile(r"\b(?:PEC|TEL|CELL|FAX|EMAIL|DOMICILIO|CODICE FISCALE|CF|P IVA|PIAZZA|SEDE LEGALE|RESIDENTE|NAT[OA] A|LEGALE RAPPRESENTANTE|PARTITA IVA|IN PERSONA|RECAPITO|INDIRIZZO|PROTOCOLLO|SCADENZA|ISCRITTA|ANNOTAZIONI|RAPPRESENTAT[OA] DA|AMMINISTRATOR[EI]|SOSPESA|REVOCATA|CANCELLATA|INTERDITTIVA)\b")
BLOCK = re.compile(r"www\.|\.(?:it|com)\b|(?:\d[ .-]*){5}|[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]", re.I)
NAME = re.compile(r"""[A-Za-zÀ-ÖØ-öø-ÿ0-9 .&'’‘"“”(),/–-]{2,300}""")


def literal(name):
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


def codes(record):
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


def detail(record):
    return (record["source_status"], companies._date(record.get("observed_listing_date")),
            companies._date(record.get("observed_expiry_date")), companies._date(record.get("application_date")),
            tuple(companies._sections(record.get("requested_activities", []))))


def difference(records, group):
    """Match literal source observations before consuming unnamed occurrences."""
    buckets = defaultdict(list)
    for i, record in enumerate(records, 1):
        if record["source_key"] != group["key"] or record["reference_date"] != group["date"]:
            raise ValueError("Wrong source edition")
        buckets[(companies._identifier(record), *detail(record))].append((i, record))
    if len(records) != group["total"]:
        raise ValueError("Source population changed")
    used = {int(r["position"].split("/")[-1]) for r in group["rows"] if "position" in r}
    for item in sorted(group["rows"], key=lambda r: not r["name"]):
        if "position" in item:
            continue
        signature = (item["identifier"], item["status"], item["listed"], item["expiry"],
                     item["application"], tuple(item["sections"]))
        pool = buckets[signature]
        if not pool:
            raise ValueError("Observation mismatch")
        name = item.get("source_name", item["name"])
        index = next((i for i, (_, r) in enumerate(pool) if r["name"] == name), None)
        if index is None and len({r["name"] for _, r in pool}) > 1:
            pool.pop()
            buckets[signature] = [(0, r) for _, r in pool]
        else:
            pool.pop(index if index is not None else -1)
    return [pair for pool in buckets.values() for pair in pool if pair[0] not in used]


def project(records, group, counts):
    entries = []
    for ordinal, record in difference(records, group):
        form = literal(record["name"])
        status, listed, expiry, application, sections = detail(record)
        if not ordinal or form is None or not re.fullmatch(r"[a-z][a-z_]{0,60}", status):
            counts["mixed_or_ambiguous"] += 1
            continue
        ids = codes(record)
        identifier = ids[0]["value"] if len(ids) == 1 and len(record["identifiers"]) == 1 and ids[0]["valid"] else ""
        pos = f'{group["key"]}/{group["date"]}/{ordinal}'
        outcome = record.get("outcome_raw", "")
        source_status = outcome if outcome.isprintable() and OUTCOME.fullmatch(outcome) else status
        row = dict(position=pos, status_text=source_status, name=record["name"], form=form, status=status,
                   identifier=identifier, source_codes=ids, listed=listed, expiry=expiry,
                   application=application, sections=list(sections))
        entries.append([group["key"], group["date"], row])
        counts["visible"] += 1
        counts["no_form"] += int(not form)
        counts["multiple"] += int(len(ids) > 1)
        counts["invalid"] += int(any(not i["valid"] for i in ids))
        counts["no_identifiers"] += int(not record["identifiers"])
        counts["personal"] += int(any(PERSONAL.fullmatch(v) for v in tokens(record)))
        if status not in companies.STATUS:
            counts["status_" + status] += 1
    return entries


def batch(records, groups, keys):
    rows = defaultdict(list)
    for r in records:
        if r["source_key"] in keys:
            rows[r["source_key"]].append(r)
    counts = Counter()
    output = []
    for group in groups:
        if group["key"] in keys:
            output.extend(project(rows.pop(group["key"]), group, counts))
    if rows:
        raise ValueError("Missing selected edition")
    return sorted(output, key=companies.encode), counts
