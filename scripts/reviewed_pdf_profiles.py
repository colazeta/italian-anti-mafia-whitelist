"""Archive-only measurement of exact replacement PDFs.

No production parser imports this script. Only consider a per-version
review once all source rows, sections and header exceptions are reconciled.
"""
from collections import Counter
import hashlib
import re

import pdfplumber
from white_list_archive.parsers import brindisi_tables as b, cagliari_tables as c, lucca_tables as l
from white_list_archive.parsers.multi_prefecture_tables import ParsedBatch, _clean, _record


# Day supplied by the independent documentary review, byte length, original
# hash and grid census from job 156783210527. The last two are physical checks.
PINS = {
    'brindisi-listed': ('2026-12-18', 2487460,
        '378ac4858b473f62441edbe658c52963121229aae8c587efa0c057fce64ccc6d',
        [16, 27, 27, 27, 16, 20, 27, 9, 21, 27, 27, 27, 27, 11, 20, 27, 10, 21, 27, 27, 27, 27, 22, 21, 27, 27, 27, 27, 27, 8, 5, 16, 21, 10, 16, 27, 27, 27, 26, 0],
        {'empty': 1, 'matches_prior_shape': 845, 'review_header': 10}),
    'brindisi-applicants': ('2026-12-18', 334162,
        'a359ba6b7c90582aa81f7efb628381420f1af91a49540c0e2dd2ed16852c34b1',
        [18, 27, 17],
        {'empty': 29, 'review_column_bands': 29, 'review_other': 4}),
    'cagliari-listed': ('2026-12-13', 1523560,
        '623df45a962a0e29b3758683207888969f837faff089c294e30b89019c54f9aa',
        [62, 78, 80, 77, 78, 77, 78, 80, 79, 76, 80, 77, 78, 80, 80, 79, 77, 80, 80, 77, 73, 77, 80, 80, 78, 9],
        {'empty': 5, 'matches_prior_shape': 1913, 'review_other': 32}),
    'cagliari-applicants': ('2026-12-13', 109857,
        'f6a91e023bcdd3fa5b3dc138cce3d873836f4d13f9d38e926c8ee124bf81c2fe',
        [50],
        {'empty': 5, 'matches_prior_shape': 31, 'review_other': 14}),
    'lucca-listed': ('2026-12-15', 542991,
        'fb0f9f4d8a223379d90a8bae07797522115eadc0aecaf90b0f6dae48c0bb2553',
        [6, 14, 12, 11, 13, 13, 13, 13, 13, 14, 13, 14, 15, 14, 14, 14, 14, 16, 13, 13, 15, 14, 13, 11, 13, 12, 0],
        {'column_header': 1, 'matches_prior_shape': 339}),
    'lucca-applicants': ('2026-12-15', 203678,
        'eb8944fa21c310c25a95d824c21f0c92c011500aa02e0132b6d3131ce9f202f7',
        [2, 16, 18, 15, 15, 18, 18, 0],
        {'column_header': 1, 'matches_prior_shape': 101}),
}


# Archive-only geometry from the 23 December pair. Job 161865274534.
BRINDISI_23 = {
    'brindisi-listed': ('2026-12-23', 2487931,
        '7a8cc2bd0c57f862d68d67c9d8888e392ca1c37401c4fdc9d63eaca72791fbc7',
        [16, 27, 27, 27, 16, 20, 27, 9, 21, 27, 27, 27, 27, 11, 20, 27, 10, 21, 27, 27, 27, 27, 22, 21, 27, 27, 27, 27, 27, 8, 5, 16, 21, 10, 16, 27, 27, 27, 26, 0],
        {'empty': 1, 'matches_prior_shape': 845, 'review_header': 10}),
    'brindisi-applicants': ('2026-12-23', 342757,
        'f1e12116e7b0c06ae7989b3aebaacab4b3ca971feff29d71a03194c86b80aabe',
        [18, 26, 22],
        {'empty': 31, 'review_column_bands': 31, 'review_other': 4}),
}


def known_profile(cfg):
    """Select a measurement by source, date and digest. Unknown versions stay on hold."""
    for collection in (PINS, BRINDISI_23):
        pin = collection.get(cfg["source_key"])
        if pin and pin[0] == cfg["reference_date"] and pin[2] == cfg["sha256"]:
            return pin
    return None


def require_binding(cfg, raw):
    key = cfg['source_key']
    pin = known_profile(cfg)
    if not pin:
        raise ValueError('Unbound PDF profile')
    day, size, sha, pages, shapes = pin
    owner, population = key.split('-')
    role = 'applicant' if population == 'applicants' else 'listed'
    if (cfg['authority_key'] != owner or cfg['register_key'] != owner+'-ordinary'
            or cfg['population_scope'] != role or cfg['parser'] != key.replace('-','_')
            or cfg['reference_date'] != day or cfg['sha256'] != sha
            or len(raw) != size or hashlib.sha256(raw).hexdigest() != sha):
        raise ValueError('Unbound PDF profile')
    return pages, shapes


def brindisi_administrative_text(text, role, day, *, require_date=False,
                                  require_heading=False):
    """Recognise only whole institutional labels, never a row by absence of ID.

    The caller separately pins the original, geometry and exception page.
    The supplied day is already supported by documentary review; this function
    must not infer the edition date from administrative wording.
    """
    from datetime import date
    text = ' '.join(text.casefold().split()).strip(' -–—:;.')
    # PDF cells can split a date across lines. Only join separators
    # inside a numeric date, never join two adjacent numeric cells.
    text = re.sub(r'(?<=\d)\s*([./-])\s*(?=\d)', r'\1', text)
    expected = date.fromisoformat(day)
    day_part = f'0?{expected.day}' if expected.day < 10 else str(expected.day)
    month_part = f'0?{expected.month}' if expected.month < 10 else str(expected.month)
    date_token = rf'{day_part}(?P<date_sep>[./-]){month_part}(?P=date_sep){expected.year}'
    sep = r'\s*(?:[-–—:;,]\s*)?'
    authority = (r'prefettura(?:\s*[-–—]\s*ufficio territoriale del governo)?\s+di\s+brindisi'
                 r'(?:\s*[-–—]\s*ufficio territoriale del governo)?')
    white_list = r'white\s*[-–]?\s*list'
    if role == 'applicant':
        population = (r'elenco (?:delle )?(?:imprese|ditte) '
                      r'(?:richiedenti(?: (?:l[’\x27])?iscrizione)?|'
                      r'che hanno (?:presentato (?:istanza|domanda) di iscrizione|'
                      r'chiesto (?:l[’\x27])?iscrizione))'
                      r'(?: (?:alla|nella) '+white_list+r')?')
    elif role == 'listed':
        population = (r'elenco (?:delle )?(?:imprese|ditte) iscritte'
                      r'(?: (?:alla|nella) '+white_list+r')?')
    else:
        return False
    heading = rf'(?:{authority}|{white_list}|{population}|{white_list}{sep}{population})'
    # A listed-only title may carry a Roman section label. It must still
    # consume the entire string and contain a verified institutional heading.
    section_title = r'sezione\s+(?:viii|vii|iii|vi|iv|ix|ii|v|x|i)'
    headings = rf'{heading}(?:{sep}{heading})?'
    if role == 'listed' and require_heading and require_date:
        headings = rf'(?:{headings}(?:{sep}{section_title})?|{section_title}{sep}{headings})'
    label = (r'(?:ultimo aggiornamento|data (?:di )?aggiornamento|'
             r'aggiornamento|aggiornat[oa]|elenco aggiornat[oa]|situazione|'
             r'elenco delle imprese aggiornato)'
             r'(?:\s+(?:al|del|alla data del))?')
    dated = rf'{label}{sep}{date_token}'
    if re.fullmatch(rf'{headings}{sep}{dated}', text):
        return True
    if re.fullmatch(rf'{dated}{sep}{headings}', text):
        return True
    if not require_heading and re.fullmatch(dated, text):
        return True
    if not require_date and re.fullmatch(headings, text):
        return True
    return False


def december_label(role, page, grid, cells, day='2026-12-18'):
    """Only these two editions have reviewed footer wording and location."""
    if day not in ('2026-12-18', '2026-12-23'):
        return False
    labels = {
        ('applicant', 1, 1): ("ELENCO DELLE IMPRESE RICHIEDENTI L'ISCRIZIONE "
            "NELL'ELENCO DEI FORNITORI, PRESTATORI DI SERVIZI ED ESECUTORI DI LAVORI "
            "NON SOGGETTI A TENTATIVO DI INFILTRAZIONE MAFIOSA", '', '', '', '', '', ''),
        ('applicant', 1, 2): ('Ragione Sociale', 'Sede legale',
            'Sede secondaria con rappresentanza stabile in Italia', 'C.F./Partita IVA',
            "Attività per cui è richiesta l'iscrizione", "Data di presentazione dell'istanza", 'Esito'),
        ('listed', 40, 0): ('Prefettura -Ufficio territoriale del Governo di Brindisi '
                            f'Aggiornamento al {day[-2:]}/12/2026 40',),
    }
    return labels.get((role, page, grid)) == tuple(' '.join(x.split()) for x in cells)


def short_application(data):
    return (re.fullmatch(r'[0-9]{9}', data['identifier']) is not None
            and all(data[k] for k in ('name', 'office', 'activity', 'application'))
            and not data['secondary_office'] and not data['outcome'])


def short_candidate(key, day, page, grid, kind, words, geometry):
    """Check all fiscal bands on the new page instead of assuming the previous row index."""
    if key != 'brindisi-applicants' or page != 3 or kind != 'review_other':
        return False
    if day == '2026-12-18':
        return grid == 10
    if day != '2026-12-23':
        return False
    _, top, _, bottom = geometry.bbox
    data = {field:b._band_text(words, left, right, top, bottom)
            for field,(left,right) in b._APPLICANT_BANDS.items()}
    return short_application(data)


def measure(path, cfg, classify):
    expected, shapes = require_binding(cfg, path.read_bytes())
    owner, role, key = cfg['authority_key'], cfg['population_scope'], cfg['source_key']
    counts, sections, flags = Counter(), Counter(), Counter()
    administrative = Counter()
    exceptions = []
    groups, applications, ordinals = {}, [], set()
    seen_markers = []
    section = None
    with pdfplumber.open(path) as pdf:
        if len(pdf.pages) != len(expected):
            raise ValueError('Unexpected page count')
        for number, (page, n) in enumerate(zip(pdf.pages,expected,strict=True), 1):
            words = None
            if owner == 'brindisi' and role == 'listed':
                match = b._SECTION_RE.search(page.extract_text() or '')
                if match:
                    section = match.group(1).upper()
                    seen_markers.append(section)
            if owner == 'brindisi' and role == 'applicant':
                if not 840 <= page.width <= 843:
                    raise ValueError('Applicant layout drift')
                if number == 1:
                    b._validate_applicant_header(page,key)
                words = page.extract_words(x_tolerance=1,y_tolerance=2,keep_blank_chars=False,use_text_flow=False)
            tables = page.find_tables()
            if tables:
                lines = {}
                for word in page.extract_words():
                    x, y = (word['x0']+word['x1'])/2, (word['top']+word['bottom'])/2
                    if not any(t.bbox[0] <= x <= t.bbox[2] and t.bbox[1] <= y <= t.bbox[3] for t in tables):
                        lines.setdefault(round(y/4),[]).append(word['text'])
                for parts in lines.values():
                    line = ' '.join(parts)
                    if (re.search(r'(?<!\d)\d{10,12}(?!\d)',line)
                            or len(re.findall(r'\b\d\d?[./-]\d\d?[./-]\d{4}\b',line)) > 1):
                        flags['data_outside_tables'] += 1
            if owner == 'lucca' and n and len(tables) != 1:
                raise ValueError('Unexpected layout')
            grid = 0
            for table in tables:
                for raw, geometry in zip(table.extract() or [],table.rows,strict=True):
                    grid += 1
                    cells = [_clean(x) for x in raw]
                    kind = classify(owner,role,cells)
                    counts[kind] += 1
                    blob = ' '.join(cells)
                    short = short_candidate(key, cfg['reference_date'], number, grid, kind, words, geometry)
                    if short:
                        kind = 'review_column_bands'
                    if kind == 'empty':
                        continue
                    if kind == 'column_header':
                        if number != 1 or grid != 1:
                            flags['header_position'] += 1
                        continue
                    if kind in {'review_header','review_other'}:
                        if key == 'brindisi-applicants' and december_label(
                                role, number, grid, cells, cfg['reference_date']):
                            administrative['applicant_labels'] += 1
                            continue
                        # Jobs 156843127436 and 161865274534. Only a whole
                        # institutional label can discharge a heading or date.
                        if (owner == 'brindisi' and role == 'applicant'
                                and kind == 'review_other' and number in (1, 3)
                                and brindisi_administrative_text(blob, role, cfg['reference_date'],
                                                                 require_date=number == 3)):
                            administrative['applicant_labels'] += 1
                            continue
                        if cells[0].isdigit() or re.search(r'(?<!\d)\d{7,}|\d+[./-]\d+[./-]\d{2,}',blob):
                            flags['unclassified_data'] += 1
                            exceptions.append((number, grid, 'unclassified_data'))
                        elif not re.search(r'(?:sezione|denominazione|prefettura|ragione sociale|white list|'
                                           r'pag(?:ina)?\.|codice fiscale|data di|sede legale|n[.°]|provincia)',blob,re.I):
                            flags['unclassified_text'] += 1
                            exceptions.append((number, grid, 'unclassified_text'))
                        elif kind == 'review_other':
                            flags['unclassified_text'] += 1
                            exceptions.append((number, grid, 'unclassified_text'))
                        continue
                    if kind not in {'matches_prior_shape','review_column_bands'}:
                        flags['unclassified_layout'] += 1
                        continue
                    if owner == 'lucca':
                        name, office, identity, activity, raw_date, *extra = cells
                        if not l._FULL_DATE.fullmatch(raw_date) or not l._source_date(raw_date):
                            flags['date'] += 1
                            continue
                        identifiers = l._source_identifiers(identity)
                        if role == 'applicant':
                            applications.append((name,office,'',identity,[activity],activity,raw_date,
                                                 l._source_date(raw_date),'',identifiers))
                        else:
                            expiry, = extra
                            try:
                                status = l._listed_status(expiry)
                            except RuntimeError:
                                flags['status'] += 1
                                continue
                            parsed, token = l._first_source_date(expiry)
                            if not parsed and expiry.casefold() != 'in agg.':
                                flags['expiry_date'] += 1
                                continue
                            if not parsed:
                                counts['no_expiry'] += 1
                            groups[number,grid] = dict(name=name,office=office,secondary='',identity=identity,
                                ids=identifiers,listing=l._source_date(raw_date),expiry=parsed,raw_date=raw_date,
                                expiry_raw=token,status=status,note=expiry if status!='listed' else '',
                                activities=[activity], notes=[expiry] if status=='listed' and
                                re.search('[a-zA-Z]',expiry) else [])
                        continue
                    if owner == 'brindisi' and role == 'applicant':
                        _, top, _, bottom = geometry.bbox
                        data = {field:b._band_text(words,x1,x2,top,bottom)
                                for field,(x1,x2) in b._APPLICANT_BANDS.items()}
                        if (not all(data[k] for k in ('name','office','identifier')) or data['secondary_office']):
                            flags['column_bands'] += 1
                            continue
                        if short:
                            if not short_application(data):
                                raise ValueError('Unverified short identifier row')
                            counts['short_application'] += 1
                        raw_date = data['application']
                        day = b._parse_source_date(raw_date, source_key=key,page=number,row=grid,allow_blank=True)
                        applications.append((data['name'],data['office'],'',data['identifier'],
                            [data['activity']] if data['activity'] else [],data['activity'],raw_date,day,
                            data['outcome'] or 'richiedente iscrizione',[] if short else b._strict_identifiers(data['identifier'])))
                        continue
                    if owner == 'cagliari' and role == 'applicant':
                        ordinal = int(cells[0])
                        if ordinal in ordinals:
                            flags['duplicate_ordinal'] += 1
                            continue
                        ordinals.add(ordinal)
                        name,office = cells[1:3]
                        secondary = cells[3] if len(cells)==8 else ''
                        identity, activity, raw_date, note = cells[-4:]
                        applications.append((name,office,secondary,identity,c._requested_sections(activity),activity,
                                             raw_date,c._parse_source_date(raw_date),note,c._strict_identifiers(identity)))
                        continue
                    if owner == 'brindisi':
                        name,office,secondary,identity,raw_date,expiry_raw,note = cells
                        sector = b._ROMAN_TO_NUMBER[section]
                        identifiers = b._strict_identifiers(identity)
                        day = b._parse_source_date(raw_date,source_key=key,page=number,row=grid)
                        expires = b._parse_source_date(expiry_raw,source_key=key,page=number,row=grid,allow_blank=True)
                        status = ('renewal_update_in_progress' if any(s in note.casefold()
                                  for s in ('rinnovo','aggiornamento')) else 'listed')
                    else:
                        _,field,name,office,secondary,identity,raw_date,expiry_raw,note = cells
                        sector = c._section_number(field)
                        identifiers = c._strict_identifiers(identity)
                        day, expires = c._parse_source_date(raw_date),c._parse_source_date(expiry_raw)
                        status = c._listed_status(note)
                    # No fuzzy identity merging or office selection between sources.
                    group = groups.setdefault(tuple(v.casefold() for v in
                        (name,office,secondary,identity,raw_date,expiry_raw,note,status)),
                        dict(name=name,office=office,secondary=secondary,identity=identity,ids=identifiers,
                             listing=day,expiry=expires,raw_date=raw_date,expiry_raw=expiry_raw,status=status,
                             note=note,activities=[],notes=[]))
                    label = f'Sezione {sector}'
                    if label in group['activities']:
                        flags['duplicate_section'] += 1
                    group['activities'].append(label)
                    sections[str(sector)] += 1
            if grid != n:
                raise ValueError('Grid layout drift')
            if not grid:
                text = _clean(page.extract_text() or '')
                if text and not re.fullmatch(r'(?i)(?:pag(?:ina)?\.?\s*)?\d+(?:(?:\s*di\s*|/)\d+)?',text):
                    # Only the exact tableless final page of this pinned
                    # Brindisi listed original may use the explicit grammar.
                    if (owner == 'brindisi' and role == 'listed' and number == 40
                            and december_label(role, number, grid, [text], cfg['reference_date'])):
                        administrative['listed_footer_pages'] += 1
                    else:
                        flags['unclassified_page'] += 1
                        exceptions.append((number, grid, 'unclassified_page'))
            page.close()

    missing_expiries = counts.pop('no_expiry', 0)
    recovered = counts.pop('short_application', 0)
    if key == 'brindisi-applicants' and recovered != 1:
        raise ValueError('Missing short identifier row')
    if dict(counts) != shapes:
        raise ValueError('Grid shape drift')
    actual = len(applications) if role == 'applicant' else sum(len(g['activities']) for g in groups.values())
    if actual != shapes.get('matches_prior_shape',0) + shapes.get('review_column_bands',0) + recovered:
        flags['row_reconciliation'] += 1
    if role == 'listed' and owner in ('brindisi','cagliari'):
        if set(sections) != {str(i) for i in range(1,11)} or sum(sections.values()) != actual:
            flags['section_coverage'] += 1
        if owner == 'brindisi' and seen_markers != [item[1] for item in b._EXPECTED_SECTION_MARKERS]:
            flags['section_order'] += 1
    if flags:
        hold = ReviewHold(flags, administrative)
        if key in PINS:
            from white_list_archive.acquisition.partial_reconciliation import reconcile
            try:
                hold.partial = reconcile(slots=sum(expected), parsed=actual,
                    excluded=counts['empty'] + counts['review_header'] + counts['column_header'] +
                    administrative['applicant_labels'],
                    exceptions=exceptions, flags=flags, pages=len(expected),
                    chronology={'edition': cfg['reference_date']})
            except ValueError:
                pass
        raise hold
    rows = []
    for g in groups.values():
        act = g['activities']
        note = g['note']
        fields = dict(sections=act, listing_date_raw_variants=[g['raw_date']],
                      expiry_date_raw_variants=[g['expiry_raw']] if g['expiry_raw'] else [],
                      in_aggiornamento=note if g['status']=='renewal_update_in_progress' else '')
        if g['notes']:
            fields['notes'] = g['notes']
        row = _record(cfg,len(rows)+1,name=g['name'],office=g['office'],secondary=g['secondary'],
                      identifier_raw=g['identity'],activities=act,status=g['status'],outcome_raw=note,
                      listing_date=g['listing'],expiry_date=g['expiry'],primary_date_label='Data iscrizione',
                      source_fields=fields)
        row['identifiers'] = g['ids']
        rows.append(row)
    for name,office,secondary,identity,activities,actual_activity,raw_date,day,note,identifiers in applications:
        row = _record(cfg,len(rows)+1,name=name,office=office,secondary=secondary,
                      identifier_raw=identity,activities=activities,status='pending',outcome_raw=note,
                      application_date=day,primary_date_label='Data presentazione istanza' if day else '',
                      source_fields=dict(application_date_raw_variants=[raw_date] if raw_date else [],
                                         requested_activities_source=actual_activity))
        row['identifiers'] = identifiers
        rows.append(row)
    if not rows or any(not r['name'] for r in rows):
        raise ValueError('Incomplete names')
    info = dict(parser=cfg['parser'], parser_version='2', public_records=len(rows),
                status_counts=dict(Counter(r['source_status'] for r in rows)),
                identifier_coverage=sum(bool(r['identifiers']) for r in rows),
                physical_rows=sum(expected),source_rows=actual,
                missing_application_dates=sum(not item[6] for item in applications),
                missing_expiries=missing_expiries, dropped_date_rows=0)
    if recovered:
        info['unresolved_short_identifiers'] = recovered
    if administrative:
        info['administrative_exceptions'] = dict(administrative)
    if sections:
        info.update(sector_rows=actual,section_counts=dict(sections))
    return ParsedBatch(rows,info)


class ReviewHold(ValueError):
    """Fixed aggregate reason codes only. No raw fields or authorisation."""
    def __init__(self, flags, reconciled=None):
        self.partial = None
        self.counts = dict(flags)
        self.reconciled = dict(reconciled or {})
        super().__init__('Review layout exceptions')
