"""Closed reconstruction of the two reviewed Brindisi pairs of 18 and 23 December."""
from collections import Counter
import hashlib
import re

import pdfplumber
from white_list_archive.parsers import brindisi_tables as b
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
}


# Separate geometry, page counts and byte identity. Job 161871689984.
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


def require_binding(cfg, raw):
    key = cfg['source_key']
    versions = BRINDISI_23 if cfg['reference_date'] == '2026-12-23' else PINS
    day, size, sha, pages, shapes = versions[key]
    owner, population = key.split('-')
    role = 'applicant' if population == 'applicants' else 'listed'
    if (cfg['authority_key'] != owner or cfg['register_key'] != owner+'-ordinary'
            or cfg['population_scope'] != role or cfg['parser'] != key.replace('-','_')
            or cfg['reference_date'] != day or cfg['sha256'] != sha
            or len(raw) != size or hashlib.sha256(raw).hexdigest() != sha):
        raise ValueError('Unbound PDF profile')
    return pages, shapes


def december_label(role, page, grid, cells, day='2026-12-18'):
    """Call only after require_binding on one of the two reviewed editions."""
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


def shape(authority, role, values):
    n = len(values)
    if not any(values):
        return 'empty'
    if authority == 'brindisi':
        if role == 'listed' and n >= 7 and values[0]:
            if any(token in ' | '.join(values).casefold() for token in b._ADMIN_TOKENS):
                return 'review_header'
            if b._VALID_DATE.fullmatch(values[4]):
                return 'matches_prior_shape'
        if role == 'applicant' and b._IDENTIFIER_LIKE.search(' '.join(values)):
            return 'review_column_bands'
    return 'review_other'



def measure(path, cfg, classify=shape, *, locations=None):
    expected, shapes = require_binding(cfg, path.read_bytes())
    owner, role, key = cfg['authority_key'], cfg['population_scope'], cfg['source_key']
    counts, sections, flags = Counter(), Counter(), Counter()
    administrative = Counter()
    groups, applications, ordinals = {}, [], set()
    seen_markers = []
    application_locations = []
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
            grid = 0
            for table in tables:
                for raw, geometry in zip(table.extract() or [],table.rows,strict=True):
                    grid += 1
                    cells = [_clean(x) for x in raw]
                    kind = classify(owner,role,cells)
                    counts[kind] += 1
                    blob = ' '.join(cells)
                    short = False
                    if key == 'brindisi-applicants' and number == 3 and kind == 'review_other':
                        if cfg['reference_date'] == '2026-12-18':
                            short = grid == 10
                        else:
                            _, top, _, bottom = geometry.bbox
                            short = short_application({
                                field: b._band_text(words, left, right, top, bottom)
                                for field, (left, right) in b._APPLICANT_BANDS.items()})
                    if short:
                        kind = 'review_column_bands'
                    if kind == 'empty':
                        continue
                    if kind == 'column_header':
                        if number != 1 or grid != 1:
                            flags['header_position'] += 1
                        continue
                    if kind in {'review_header','review_other'}:
                        if key == 'brindisi-applicants' and december_label(role, number, grid, cells, cfg['reference_date']):
                            administrative['applicant_labels'] += 1
                            continue
                        if role == 'listed' and kind == 'review_header':
                            continue
                        if (role == 'applicant' and number == 3
                                and ((cfg['reference_date'] == '2026-12-18' and grid == 17
                                      and _clean(blob) == 'AGGIORNATO AL 18/12/2026')
                                     or (cfg['reference_date'] == '2026-12-23'
                                         and _clean(blob) == 'AGGIORNATO AL 23/12/2026'))):
                            administrative['applicant_labels'] += 1
                            continue
                        raise ValueError('Unclassified row')
                    if kind not in {'matches_prior_shape','review_column_bands'}:
                        flags['unclassified_layout'] += 1
                        continue
                    if role == 'applicant':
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
                        if locations is not None:
                            boxes = {field: (left, top, right, bottom)
                                     for field, (left, right) in b._APPLICANT_BANDS.items()
                                     if field in ('name', 'identifier')}
                            application_locations.append(dict(page=number, grid=grid, **boxes))
                        applications.append((data['name'],data['office'],'',data['identifier'],
                            [data['activity']] if data['activity'] else [],data['activity'],raw_date,day,
                            data['outcome'] or 'richiedente iscrizione',[] if short else b._strict_identifiers(data['identifier'])))
                        continue
                    if role == 'listed':
                        name,office,secondary,identity,raw_date,expiry_raw,note = cells
                        sector = b._ROMAN_TO_NUMBER[section]
                        identifiers = b._strict_identifiers(identity)
                        day = b._parse_source_date(raw_date,source_key=key,page=number,row=grid)
                        expires = b._parse_source_date(expiry_raw,source_key=key,page=number,row=grid,allow_blank=True)
                        status = ('renewal_update_in_progress' if any(s in note.casefold()
                                  for s in ('rinnovo','aggiornamento')) else 'listed')
                    else:
                        raise ValueError('Unknown population')
                    # No fuzzy identity merging or office selection between sources.
                    group = groups.setdefault(tuple(v.casefold() for v in
                        (name,office,secondary,identity,raw_date,expiry_raw,note,status)),
                        dict(name=name,office=office,secondary=secondary,identity=identity,ids=identifiers,
                             listing=day,expiry=expires,raw_date=raw_date,expiry_raw=expiry_raw,status=status,
                             note=note,activities=[],notes=[]))
                    if locations is not None:
                        group.setdefault('locations', []).append(dict(
                            page=number, grid=grid, section=sector,
                            name=geometry.cells[0], identifier=geometry.cells[3]))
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
        raise ValueError('Incomplete reviewed source')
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
        if locations is not None:
            locations[row['record_locator']] = g['locations']
        rows.append(row)
    for name,office,secondary,identity,activities,actual_activity,raw_date,day,note,identifiers in applications:
        row = _record(cfg,len(rows)+1,name=name,office=office,secondary=secondary,
                      identifier_raw=identity,activities=activities,status='pending',outcome_raw=note,
                      application_date=day,primary_date_label='Data presentazione istanza' if day else '',
                      source_fields=dict(application_date_raw_variants=[raw_date] if raw_date else [],
                                         requested_activities_source=actual_activity))
        row['identifiers'] = identifiers
        if locations is not None:
            locations[row['record_locator']] = [application_locations[len(rows)]]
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



# Bind both the complete observation stream and the independent private measurement.
PROFILES = {
    "brindisi-applicants": "961bd6530ecafa7adfe6121dd3ee92124c653e9207a46e6210265b45a762ba10",
    "brindisi-listed": "2ea10463d31ad97b42843a3249d119e771bc0e08388c9cdfb7c236ba2bbff7c4"
}
MEASUREMENT = {
    "reviewed_pdf_profiles.py": "b35b73e6d7c5b189a581850b1203bb31954002bc56b261890242429636f7ca78",
    "reviewed_successors.py": "20fa61fa99bddf274759442cf01c0f42e76e974d950a6c942d5ac53abaeef5db"
}


PROFILES_23 = {
    "brindisi-applicants": "b9f776fbe17a95c37fd6c88b5f81a4c0497f0bc9d66bbd176753f3c3b9599b31",
    "brindisi-listed": "31cda4d334d077384de36be38a34a2620c541b09721b7061fd18b20b4e419495"
}
MEASUREMENT_23 = {
    "reviewed_pdf_profiles.py": "0e3541a6db94f170b0376aa70378dbb85ea2d82b6ceb394c2bf22305637023f7",
    "reviewed_successors.py": "d15c5580383ebb2003003e5c14067af1a13844a1b59c515afd337d004374990e"
}


def parse(path, cfg, *, private_locations=None):
    """Optionally return physical evidence separately, only after profile verification."""
    from white_list_archive.publishing.frozen_release import configuration_sha256
    from white_list_archive.publishing.public_contract import public_record
    from white_list_archive.publishing.public_national_registry import _apply_parser_lineage

    locations = {} if private_locations is not None else None
    batch = _apply_parser_lineage(measure(path, cfg, locations=locations), cfg['parser'], '2')
    profiles, evidence = ((PROFILES_23, MEASUREMENT_23) if cfg['reference_date'] == '2026-12-23'
                          else (PROFILES, MEASUREMENT))
    fingerprint = configuration_sha256(dict(
        source_sha256=cfg['sha256'], reference_date=cfg['reference_date'],
        role=cfg['population_scope'], diagnostics=batch.diagnostics,
        records_sha256=configuration_sha256(sorted(
            (public_record(r) for r in batch.records), key=lambda row: row['record_locator'])),
        measurement_code=evidence))
    if fingerprint != profiles[cfg['source_key']]:
        raise ValueError('Brindisi profile mismatch')
    if private_locations is not None:
        private_locations.update(locations)
    return batch
