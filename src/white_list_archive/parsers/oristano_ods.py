"""Private first-edition replay for the pinned Oristano ODS pair.

An occurrence is a line in a section, not a company. Repeated occurrences
preserve physical coordinates. The two dated notices must also be verified by
the protected caller. No digest here authorises reuse or selects a release.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import re

from .multi_prefecture_tables import ParsedBatch, _record
from ..acquisition import oristano_intake as intake
from ..publishing.public_contract import public_record

PARSER_VERSION = "1"
# Reviewed physical controls from 151146483855. Do not refresh by reading a new file.
_EXPECTED = {
    "listed": dict(nonempty=390, direct_candidates=283, peer_candidates=70,
                   header_rows=10, section_headings=11, leading_context=14, unresolved=2,
                   headers_with_listing=10, headers_with_expiry=10),
    "applicant": dict(nonempty=79, direct_candidates=19, peer_candidates=0,
                      header_rows=10, section_headings=10, leading_context=40, unresolved=0,
                      headers_with_application=10),
}


def config(role):
    url, digest, _ = intake.ods.SUCCESSOR_PINS[role]
    scope = "applicants" if role == "applicant" else "listed"
    suffix = "richiedenti-iscrizione" if role == "applicant" else "iscritte"
    day = intake.ods.SUCCESSOR_DATE_CLUE
    return dict(source_key="oristano-" + scope, parser="oristano_ods_" + scope,
                authority_key="oristano", authority_name="Prefettura di Oristano",
                register_key="oristano-ordinary", register_name="White List ordinaria",
                population_scope=role, reference_date=day, last_source_update=day,
                last_source_update_basis="Explicit date on the attachment link and the matching role notice.",
                source_page_url="https://prefettura.interno.gov.it/it/prefetture/oristano/"
                                "white-list-elenco-imprese-" + suffix,
                resource_url=url, sha256=digest, approval_mode="raw_sha256",
                expected_source_rows=_EXPECTED[role]["direct_candidates"] + _EXPECTED[role]["peer_candidates"])


# Literal activity captions that can occur on their own line under a section title.
# A name or note that merely contains a sector keyword must remain in review.
_ACTIVITY = re.compile(
    r"(?:(?:attivit[aà]|settore|categoria) )?(?:(?:[1-9]|10|i{1,3}|iv|vi{0,3}|ix|x) )?"
    r"(?:estrazione fornitura e trasporto di terra e materiali inerti|"
    r"confezionamento fornitura e trasporto (?:di |del )?calcestruzzo e (?:di |del )?bitume|"
    r"noli a (?:caldo|freddo) (?:di|con) macchinari|"
    r"fornitura di ferro lavorato|autotrasport(?:o|i) per conto (?:di )?terzi|"
    r"guardiania (?:dei|di) cantieri|servizi funerari e cimiteriali|"
    r"ristorazione gestione (?:delle )?mense e catering|"
    r"servizi ambientali|trasporto di materiali a discarica per conto (?:di )?terzi|"
    r"trasporto anche transfrontaliero e smaltimento di rifiuti per conto (?:di )?terzi)"
)
_TITLE = re.compile(
    r"(?:prefettura (?:di )?oristano|(?:prefettura )?ufficio territoriale del governo (?:di )?oristano|"
    r"white list|elenco (?:delle )?(?:imprese |ditte )?iscritt[ei](?: (?:in|alla) white list)?|"
    r"elenco (?:dei |di )?fornitori prestatori di servizi ed esecutori di lavori "
    r"non soggetti a tentativ[oi] di infiltrazione mafiosa(?: white list)?)"
)


def _context_key(slot):
    # The ODS exporter varies whitespace and punctuation around wrapped captions.
    text = intake._heading(slot)
    if not text or not next(iter(slot.cells.values())).merged:
        return ""
    if not re.fullmatch(r"[A-Za-zÀ-ÿ ’'.,:;()/–—-]+", text):
        return ""
    return intake.ods._header_key(text)


def _context_witnesses(book, slot):
    key = _context_key(slot)
    if not key or len(key.split()) < 2:
        return set()
    return {p.sheet for p in book.context if p.sheet != slot.sheet
            and book.sheets[p.sheet - 1]["header_rows"] == 1
            and p.cells.keys() == slot.cells.keys() and _context_key(p) == key}


def _split_caption(book, slot):
    """Only join adjacent merged fragments of one exact, closed caption."""
    parts = sorted((p for p in book.held if p.sheet == slot.sheet), key=lambda p:p.row)
    if (len(parts) != 2 or parts[1].row != parts[0].row + 1
            or parts[0].cells.keys() != parts[1].cells.keys()
            or any(c.iso for p in parts for c in p.cells.values())
            or any(r.slot.sheet == slot.sheet and r.slot.row <= parts[1].row for r in book.records)):
        return False
    keys = [_context_key(p) for p in parts]
    if not all(keys):
        return False
    joined = " ".join(keys)
    return bool(_TITLE.fullmatch(joined) or _ACTIVITY.fullmatch(joined)
                or re.fullmatch(r"prefettura (?:di )?oristano ufficio territoriale del governo"
                                r"(?: di oristano)?", joined))


def _leading_context(book, slot):
    """Prove an exception by content and position, never by position alone."""
    text = intake._heading(slot)
    if (slot.sheet != intake.ods.EXCEPTION_SHEET_INDEX + 1
            or book.sheets[slot.sheet - 1]["header_rows"] or not text
            or not next(iter(slot.cells.values())).merged
            or intake.ods.IDENTIFIER_TOKEN.search(text.upper()) or intake.DAY.search(text)
            or any(c.iso for c in slot.cells.values())):
        return False
    rows = [r.slot.row for r in book.records if r.slot.sheet == slot.sheet]
    if not rows or slot.row >= min(rows):
        return False
    title = intake.ods._header_key(text)
    # ODF paragraphs and explicit line breaks have been flattened by _text.
    # Require two different headed witnesses to accept repeated context. Do not
    # elevate repeated contacts or a fiscal header into a non-record exception.
    if not title or title in intake.ods.NAME_HEADERS | intake.ods.ID_HEADERS or "@" in text:
        return False
    if _split_caption(book, slot):
        return True
    matching_sheets = {p.sheet for p in book.context
                       if p.sheet != slot.sheet and p.cells.keys() == slot.cells.keys()
                       and intake._heading(p).casefold() == text.casefold()
                       and next(iter(p.cells.values())).merged}
    # Handle a separate activity heading with an explicit article, or an
    # institutional title split across paragraphs. Never use a substring hit.
    if re.fullmatch(r"prefettura (?:di )?oristano ufficio territoriale del governo(?: di oristano)?", title):
        return True
    if re.fullmatch(r"(?:attività di |attivita di )?confezionamento fornitura e trasporto "
                    r"(?:di |del )?calcestruzzo e (?:di |del )?bitume", title):
        return True
    # Require the entire institutional heading and two independently headed
    # sheets. A generic company name or free text is not an activity label.
    words = set(title.split())
    if (words <= set("prefettura di oristano ufficio territoriale del governo white list elenco "
                     "delle imprese iscritte alla dei fornitori prestatori servizi ed esecutori "
                     "lavori non soggetti a tentativi infiltrazione mafiosa".split())
            and words & {"prefettura", "elenco", "ufficio", "white"}
            and len(_context_witnesses(book, slot)) >= 2):
        return True
    return bool(len(matching_sheets) >= 2 or _ACTIVITY.fullmatch(title) or _TITLE.fullmatch(title))


def _valid_number(value):
    # The checksum is a necessary lexical test, not a CF or VAT attribution.
    if not re.fullmatch(r"[0-9]{11}", value) or len(set(value)) < 3:
        return False
    digits = list(map(int, value))
    return (sum(digits[::2]) + sum(2*n - 9*(n >= 5) for n in digits[1::2])) % 10 == 0


def _project(book, role):
    """Keep ambiguous cells in the original only. Never copy a peer's dates or status."""
    cfg = config(role)
    identities, calendars = defaultdict(set), defaultdict(set)
    for r in book.records:
        if r.raw_identifier:
            identities[r.raw_identifier].add(r.name)
            calendar = intake._calendar_cells(r.slot)
            if calendar:
                calendars[r.name, r.raw_identifier].add(calendar)
    records, counts = [], Counter()
    for ordinal, r in enumerate(book.records, 1):
        number = r.raw_identifier
        certain = r.header_bound and _valid_number(number) and len(identities[number]) == 1
        counts["trial_identity_holds"] += not certain
        counts["trial_peer_holds"] += not r.header_bound
        # The role is documentary. Eligibility for a known status also requires
        # a direct, complete, internally coherent dated row in this exact edition.
        dates = r.dates
        day = cfg["reference_date"]
        if role == "listed":
            dated = ("1900-01-01" <= dates.get("listing", "") <= day
                     <= dates.get("expiry", "") <= "2100-12-31")
        else:
            dated = "1900-01-01" <= dates.get("application", "") <= day
        dated = dated and r.header_bound and len(calendars[r.name, number]) <= 1
        counts["trial_date_holds"] += not dated
        # A note embedded in another column cannot be silently treated as a
        # clean documentary status. Keep such occurrences outside the index.
        disputed = any(re.search(r"\b(?:rinnov\w*|aggiornamento|in istruttoria|sospes\w*|"
                                 r"scadut\w*|dinieg\w*|rigett\w*|interdittiv\w*|cancellat\w*)\b",
                                 c.text, re.I) for c in r.slot.cells.values())
        known = dated and not disputed and r.status == "not_stated"
        status = ("listed" if role == "listed" else "pending") if known else "other_or_unknown"
        counts["trial_unknown_status"] += not known
        # Physical coordinates resolve even ambiguous cells back to the exact
        # original, without leaking arbitrary worksheet names or free text.
        record = _record(
            cfg, ordinal, name=r.name if r.header_bound else "", identifier_raw=number if certain else "",
            activities=["Sezione " + r.section] if r.section else [], status=status,
            listing_date=dates.get("listing", "") if dated else "",
            expiry_date=dates.get("expiry", "") if dated else "",
            application_date=dates.get("application", "") if dated else "",
            primary_date_label=(("Data iscrizione" if role == "listed" else "Data presentazione istanza")
                                if dated else ""),
            source_fields={"physical_locator": f"sheet-{r.slot.sheet}!{r.slot.row}"})
        record.update(parser_name=cfg["parser"], parser_version=PARSER_VERSION)
        records.append(public_record(record))

    confirmed = 0
    for slot in book.held:
        if _leading_context(book, slot):
            confirmed += 1
            continue
        # Closed evidence only. No raw captions or per-cell hashes.
        title = intake.ods._header_key(intake._heading(slot))
        tokens = set(title.split())
        counts["trial_context_repeated"] += len(_context_witnesses(book, slot))
        counts["trial_context_single_word"] += len(tokens) == 1
        counts["trial_context_section_word"] += bool(tokens & {"sez", "sezione", "categoria", "settore"})
        counts["trial_context_legal"] += bool(tokens & {"legge", "art", "comma", "dpcm", "lavori"})
        counts["trial_context_heading"] += bool(tokens & {"n", "impresa", "ditte", "ragione", "sede", "data"})
        counts["trial_context_notice"] += bool(tokens & {"aggiornato", "aggiornamento", "iscrizione", "rinnovo"})
        counts["trial_context_company"] += bool(tokens & {"srl", "spa", "sas", "snc", "società"})
        counts["trial_context_caption"] += bool(tokens & set(
            "trasporto fornitura estrazione guardiania cantieri servizi ristorazione catering "
            "funerari cimiteriali lavorato caldo freddo discarica terzi trasporti".split()))
        counts["trial_context_empty"] += not title
        counts["trial_context_numeric"] += any(c.isdigit() for c in title)
        counts["trial_context_date"] += bool(intake.DAY.search(title))
        counts["trial_context_merged"] += any(c.merged for c in slot.cells.values())
        counts["trial_context_activity"] += bool(tokens & set(
            "calcestruzzo bitume inerti macchinari ferro autotrasporto noli mense rifiuti ambientali".split()))
        counts["trial_context_institution"] += bool(tokens & {"prefettura", "governo", "white", "elenco"})
        counts["trial_context_column"] += bool(tokens & {"denominazione", "fiscale", "iva", "scadenza"})
    expected = _EXPECTED[role]
    reconciled = (
        len(records) == cfg["expected_source_rows"] and len(records) > 0
        and len({r["source_fields"]["physical_locator"] for r in records}) == len(records)
        and all(r.section and r.population == role for r in book.records)
        and all(book.counts[k] == v for k, v in expected.items())
        and not any(book.counts[k] for k in ("formula_cells", "repeated_cells", "section_conflicts",
            "cross_role_status", "headers_with_status", "headers_with_note", "leading_role_conflict",
            "leading_role_inconclusive", "no_layout", "complex_candidate_rows")))
    return records, dict(counts, trial_context_confirmed=confirmed,
                         trial_context_unresolved=len(book.held) - confirmed,
                         trial_records=len(records), trial_structure_verified=reconciled,
                         trial_reconciled=reconciled and confirmed == len(book.held))


def parse(path, cfg):
    """Only these exact reviewed sources can be used in a protected replay."""
    role = cfg["population_scope"]
    if cfg != config(role) or path.stat().st_size != intake.ods.SUCCESSOR_PINS[role][2]:
        raise ValueError("Unexpected Oristano trial configuration or length")
    body = path.read_bytes()
    if sha256(body).hexdigest() != cfg["sha256"]:
        raise ValueError("Oristano trial identity changed")
    rows, report = _project(intake._read_book(body, role), role)
    if not report["trial_reconciled"]:
        raise ValueError("Oristano trial census did not reconcile")
    return ParsedBatch(rows, dict(parser=cfg["parser"], parser_version=PARSER_VERSION,
                                  public_records=len(rows), source_rows=len(rows), **report))


PARSERS = {"oristano_ods_listed": parse, "oristano_ods_applicants": parse}
