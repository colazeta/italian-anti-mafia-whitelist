"""Small, deterministic corporate projection. Never serialise a registry row.

The input is either the complete selected registry or the exact verified
populations of one protected rehearsal. Do not mix the two approval scopes.
No classification is based on an identifier or a word in a name alone.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
import hashlib
import json
import re
import unicodedata
from urllib.parse import urlsplit

from .public_contract import validate_registry
from .publication_handoff import _groups, records_digest
from white_list_archive.acquisition.reuse_profile import _row_flags, _SHAPE, _texts

STATUS = {'listed', 'pending', 'renewal_update_in_progress', 'renewal_requested'}
SCOPES = {'listed', 'applicant', 'listed_and_applicant', 'operational_mixed'}
ROMAN = 'I II III IV V VI VII VIII IX X'.split()
FORMS = {
    'SCARL': r'S *C *A *R *L|SOC(?:IETA)? CONSORTILE A (?:R L|RESPONSABILITA LIMITATA)',
    'SRLS': r'S *R *L *S|S *R *L SEMPLIFICATA|SOCIETA A RESPONSABILITA LIMITATA SEMPLIFICATA',
    'SRL': r'S *R *L|SOCIETA A RESPONSABILITA LIMITATA',
    'SPA': r'S *P *A|SOCIETA PER AZIONI',
    'COOP': r'SOC(?:IETA)? COOP(?:ERATIVA)?(?: SOCIALE)?(?: A (?:R *L|RESPONSABILITA LIMITATA))?',
}
_FORM = re.compile(r'(?:^| )(' + '|'.join('(?P<'+k+'>'+v+')' for k,v in FORMS.items()) + r')$')
_CONFLICT = re.compile(r'\b(?:S *N *C|S *A *S|S *A *P *A|S *S|S *R *L *S?|S *P *A|S *C *A *R *L|'
                       r'DITTA|INDIVIDUALE|TITOLARE|PROPRIETARIO|SOCI[OA]|UNIPERSONALE|PERSONA FISICA|'
                       r'AMMINISTRATOR[EI]|LEGALE RAPPRESENTANTE|RAPPRESENTAT[OA]|EREDI|FALLIMENTO|'
                       r'GIA|IN LIQUIDAZIONE|CESSIONARI[AO]|IMPRESA INDIVIDUALE)\b')
_LINK = re.compile(r'\b(?:DI|DEL|DELLA|DEI|DELLE|DA|DE|DALLA|DALL|DELL|D|F LLI|FRATELLI|'
                   r'FIGLI[OA]?|SORELLE|FAMIGLIA|VEDOVA|C O|SIG|SIGRA|DOTT|ING|GEOM|AVV|VIA|PIAZZA|'
                   r'CELL|FAX|TEL|PEC|EMAIL|DOMICILIO|CODICE FISCALE|CF)\b')
# A distinctive mark plus activity/geography words can be the name of the
# company. Two unclassified words could identify an individual. In that case
# leave only the name blank. Never invent or partially rewrite a legal name.
_BUSINESS = frozenset("""
AGENCY AMBIENTE AMBIENTALI AMBIENTALE APPALTI APPALTO ASFALTI AUTOTRASPORTI
AUTOTRASPORTO AUTO AUTOSERVIZI AUTOGRU AUTODEMOLIZIONI AUTONOLEGGIO BONIFICHE
CALCESTRUZZI CALCESTRUZZO CANTIERE CANTIERI CAR CARS CARPENTERIA CAVE CEMENTI
CENTRO CHIMICA CIVILI COMMERCIALE COMMERCIO COMPANY CONSORZIO CONSORTILE
CONSULTING CONTRACTOR COSTRUZIONE COSTRUZIONI GENERALI
DEMOLIZIONI DISTRIBUZIONE DUE ECO ECOLOGIA ECOLOGICA ECOLOGICI ECOLOGICHE
EDIL EDILE EDILI EDILIZIA ELETTRICA ELETTRICI ELETTRICHE ELETTRONICA ENERGY
ENERGIA ENGINEERING ESCAVAZIONI ESPURGHI EURO EUROPA FACILITY FERROVIARIE FERRO
FOOD GLOBAL GRANDI GREEN GROUP GRUPPO HOLDING IDRAULICA IDRAULICHE IGIENE
IMMOBILIARE IMPIANTI IMPIANTISTICA IMPRESA IMPRESE INDUSTRIA INDUSTRIALE
INDUSTRIE INDUSTRIALI INFRASTRUTTURE INERTI INTERNATIONAL ITALIA ITALIANO ITALIANA
ITALIANE ITALY IT LAVORAZIONI LAVORI LOGISTIC LOGISTICS LOGISTICA MANUTENZIONE
MANUTENZIONI MARINE MATERIALI MECCANICA MECCANICHE METALLI METALLICA METAL
MONTAGGI MOVIMENTO MOVIMENTAZIONE MULTISERVIZI NOLEGGI NOLEGGIO NORD NUOVA
NUOVE OFFICINE OFFICINA OPERE ORTOFRUTTA PETROLI PUGLIA PREFABBRICATI PULIZIE
PULIZIA RECUPERI RECUPERO RECYCLING RETI RICICLO RIFIUTI RISORSE RISTORAZIONE
SANIFICAZIONE SCAVI SCAVO SERVIZI SERVIZIO SERVICE SERVICES SISTEMI SICUREZZA
SOLUTIONS SOLUZIONI SPEDIZIONI STRADE STRADALI STRADALE SUD SYSTEM SYSTEMS
TARANTO TECNOLOGIE TERRA TERRE TERRITORIO TRASPORTI TRASPORTO TRANS TRUCK
TURISMO VERDE VIGILANZA WORKS E AND THE LA LE IL LO
""".split())
_ALLOWED_NAME = re.compile(r"""[A-Za-zÀ-ÖØ-öø-ÿ0-9][A-Za-zÀ-ÖØ-öø-ÿ0-9 .&'’()/,\-]{1,149}""")
_SLUG = re.compile('[a-z0-9][a-z0-9_-]{0,119}')


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(body):
    return hashlib.sha256(body).hexdigest()


def valid_number(number):
    # Check digit only. Never assign CF / VAT semantics to a composite field.
    if not isinstance(number, str) or not re.fullmatch('[0-9]{11}', number) or len(set(number)) < 3:
        return False
    digits = list(map(int, number))
    return (sum(digits[::2]) + sum(2*n - 9*(n >= 5) for n in digits[1::2])) % 10 == 0


def _fold(value):
    value = unicodedata.normalize('NFD', value.upper())
    value = ''.join(c for c in value if not unicodedata.combining(c))
    return ' '.join(re.findall('[A-Z0-9]+', value))


def corporate_name(value):
    if (not _ALLOWED_NAME.fullmatch(value) or re.search('[0-9]{5}|[0-9][ .-]*[0-9](?:[ .-]*[0-9]){5}', value)
            or re.search(r'(?:WWW\.|\.IT\b|\.COM\b)',value,re.I)):
        return None
    folded = _fold(value)
    m = _FORM.search(folded)
    if not m:
        return None
    stem = folded[:m.start()]
    if not stem or not re.search('[A-Z]',stem) or _CONFLICT.search(stem) or _FORM.search(stem):
        return None
    form = next(k for k in FORMS if m[k])
    words = stem.split()
    distinct = [w for w in words if w not in _BUSINESS and not w.isdigit() and len(w)>1]
    # Explicit links, unresolved combinations and initial + potential surname
    # are field-level holds. A single word resembling a given name does not
    # establish a person/role link by itself.
    hold = bool(_LINK.search(stem) or len(distinct)>1 or
                (distinct and any(len(w)==1 and w not in _BUSINESS for w in words)))
    return form, ('' if hold else value), (form, ''.join(words))


def _identifier(row):
    values = row.get('identifiers', [])
    if len(values) != 1:
        return None
    token = values[0]
    if isinstance(token,dict):
        token = token.get('raw_value')
    raw = row.get('identifier_field_raw','').strip()
    # Admit only fixed source labels. Never strip arbitrary characters or
    # select the first number from a mixed or multiple-identifier field.
    match = re.fullmatch(r'(?:\* |(?:(?:C\.? *F\.? */? *)?P\.? *I\.?(?:VA)?\.?|C\.? *F\.?) *:? *)?([0-9]{11})',raw,re.I)
    if not valid_number(token) or not match or token != match[1]:
        return None
    return token


def _date(value):
    if not value:
        return ''
    try:
        dt = date.fromisoformat(value)
    except (TypeError, ValueError):
        return ''
    return value if dt.isoformat()==value and 1900<=dt.year<=2100 else ''


def _sections(values):
    out=[]
    for value in values:
        match = re.fullmatch(r'(?:Sezione |Sez\.? )?([IVX]+)', value.strip(), re.I)
        if not match or match[1].upper() not in ROMAN:
            return []
        out.append(match[1].upper())
    return list(dict.fromkeys(out))


def _metadata(key, report, rows):
    fields = ('authority_key','authority_name','register_key','reference_date','source_page_url','population_scope')
    if not all(all(r[k] == rows[0][k] for k in fields) for r in rows):
        raise ValueError('Inconsistent company source')
    authority,label,register,day,url,scope = (rows[0][k] for k in fields)
    if any(rows[0][k]!=report[k] for k in ('authority_key','register_key','reference_date','population_scope')):
        raise ValueError('Unbound corporate series')
    return dict(key=key,authority=authority,label=label,register=register,date=day,url=url,
                population=scope,total=len(rows),rows=[])


def validate(data):
    if (set(data) != {'schema_version','series'} or type(data['schema_version']) is not int
            or data['schema_version']!=1 or type(data['series']) is not list or not data['series']):
        raise ValueError('Invalid corporate projection')
    keys=set()
    for s in data['series']:
        if (set(s)!=set('key authority label register date url population total rows'.split())
                or not all(_SLUG.fullmatch(s[k]) for k in ('key','authority','register'))
                or s['key'] in keys or not s['date'] or _date(s['date'])!=s['date']
                or s['population'] not in SCOPES or type(s['rows']) is not list
                or type(s['total']) is not int or not 1<=s['total']<=500_000 or len(s['rows'])>s['total']
                or not re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ ·'’\-]{1,119}",s['label'])):
            raise ValueError('Invalid corporate metadata')
        keys.add(s['key'])
        url=urlsplit(s['url'])
        if (url.scheme!='https' or url.netloc not in {'prefettura.interno.gov.it','www.regione.vda.it'}
                or url.fragment or url.query or re.search(r'[\s\\@]',s['url'])):
            raise ValueError('Invalid corporate source link')
        for r in s['rows']:
            if (set(r)!=set('name form status identifier listed expiry application sections'.split())
                    or r['status'] not in STATUS or r['form'] not in FORMS or not valid_number(r['identifier'])
                    or type(r['name']) is not str or (r['name'] and
                        (corporate_name(r['name']) or ())[:2] != (r['form'],r['name']))
                    or any(_date(r[k])!=r[k] for k in ('listed','expiry','application'))
                    or not isinstance(r['sections'],list) or r['sections']!=_sections(r['sections'])):
                raise ValueError('Invalid corporate observation')


def project(registry, changes=None):
    """Only call with a verified release or a private, fully validated candidate."""
    validate_registry(registry)
    groups,reports=_groups(registry)
    keys=sorted(groups if changes is None else changes)
    result=[]
    identities=defaultdict(set)
    for k in keys:
        rows=groups[k]
        if changes is not None:
            c=changes[k]
            if (len(rows)!=c['count'] or records_digest(rows)!=c['records_sha256']
                    or any(c[f]!=reports[k][f] for f in ('sha256','reference_date','parser'))):
                raise ValueError('Unbound corporate trial')
        s=_metadata(k,reports[k],rows)
        result.append(s)
        for row in rows:
            number=_identifier(row)
            form=corporate_name(row['name']) if number else None
            if number:
                identities[number].add(form[2] if form else None)
            if not form or row['source_status'] not in STATUS:
                continue
            flags=_row_flags(row)
            if flags['contact_clue_rows'] or flags['identifier_shape_rows']:
                continue
            # A 16-letter activity label or internal provenance word (e.g.
            # Sassari) is never projected. Keep protection for mixed tokens
            # and for possible identifiers even outside the identifier field.
            if flags['other_field_shape_rows'] and (
                _SHAPE.search(row['name']) or any(
                    any(c.isdigit() for c in m[0]) for text in _texts([
                        row.get(k) for k in ('registered_office','secondary_office','outcome_raw',
                                             'requested_activities_raw','requested_activities','source_fields')])
                    for m in _SHAPE.finditer(text))):
                continue
            s['rows'].append(dict(name=form[1],form=form[0],status=row['source_status'],identifier=number,
                listed=_date(row.get('observed_listing_date')),expiry=_date(row.get('observed_expiry_date')),
                application=_date(row.get('application_date')),sections=_sections(row.get('requested_activities',[]))))
    for s in result:
        s['rows']=sorted([r for r in s['rows'] if len(identities[r['identifier']])==1],key=encode)
    out=dict(schema_version=1,series=result)
    validate(out)
    return out


def summary(data):
    validate(data)
    body=encode(data)
    rows=[r for s in data['series'] for r in s['rows']]
    return dict(schema_version=1,sha256=digest(body),bytes=len(body),series=len(data['series']),
                authorities=len({s['authority'] for s in data['series'] if s['rows']}),
                observations=sum(s['total'] for s in data['series']),corporate=len(rows),
                identifiers=len({r['identifier'] for r in rows}),names=sum(bool(r['name']) for r in rows))
