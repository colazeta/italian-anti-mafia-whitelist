"""Bound December measurements. No implicit reuse on a subsequent PDF."""
from collections import Counter
import hashlib
import re

import pdfplumber
from . import cagliari_tables as c, lucca_tables as l
from .multi_prefecture_tables import ParsedBatch, _clean, _record

PINS = {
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


def require_binding(cfg, raw):
    key = cfg['source_key']
    day, size, sha, pages, shapes = PINS[key]
    owner, population = key.split('-')
    role = 'applicant' if population == 'applicants' else 'listed'
    if (cfg['authority_key'] != owner or cfg['register_key'] != owner+'-ordinary'
            or cfg['population_scope'] != role or cfg['parser'] != key.replace('-','_')
            or cfg['reference_date'] != day or cfg['sha256'] != sha
            or len(raw) != size or hashlib.sha256(raw).hexdigest() != sha):
        raise ValueError('Unbound PDF profile')
    return pages, shapes



# On these exact PDFs, opening rows without a top rule are invisible to
# find_tables. Page breaks within a record have a closed field mask.
CONT = {8: (5,), 14: (5,), 16: (0, 2, 3), 20: (2,), 21: (2, 5), 26: (5,)}
SHORT = {(6, 14): '23/10/26', (7, 14): '15/092026'}
SECTORS = [278,127,308,133,367,279,44,30,67,280]


def opening(page, number, listed, tables):
    bounds = ([21,199,319,461,574,666,759] if listed else
              [82,288,436,578,678,798] if number % 2 == 0 else
              [55,261,410,551,651,771])
    bottom = tables[0].bbox[1] if tables else page.height
    words = [w for w in page.extract_words() if (128 if listed else 43) <= w['top'] < bottom]
    fields = [_clean(' '.join(w['text'] for w in words
                     if left <= (w['x0'] + w['x1']) / 2 < right))
              for left, right in zip(bounds, bounds[1:])]
    if any(not bounds[0] <= (w['x0'] + w['x1']) / 2 < bounds[-1] for w in words):
        raise ValueError('Opening field outside columns')
    return fields


def carry(previous, number, cells):
    if number not in CONT or tuple(i for i,v in enumerate(cells) if v) != CONT[number]:
        raise ValueError('Unexpected continuation')
    return [_clean(a + ' ' + b) for a,b in zip(previous,cells,strict=True)]


def grid_rows(path, key, expected):
    listed = key.endswith('-listed')
    lucca = key.startswith('lucca-')
    records = []
    section = 0
    with pdfplumber.open(path) as pdf:
        if len(pdf.pages) != len(expected):
            raise ValueError('Page drift')
        for n, page in enumerate(pdf.pages, 1):
            tables = page.find_tables()
            grid = [[_clean(v) for v in row] for t in tables for row in t.extract()]
            if len(grid) != expected[n-1]:
                raise ValueError('Grid drift')
            if lucca:
                left,right = ((574,666) if listed else
                              (678,798) if n % 2 == 0 else (651,771))
                signals = sum(left <= (w['x0']+w['x1'])/2 < right
                              and (n > 1 or w['top'] >= (335 if listed else 429))
                              and bool(re.fullmatch(r'\d{1,2}[./]\d{1,2}[./]?\d{2,4}', w['text']))
                              for w in page.extract_words())
                start = len(records)
            if lucca and n > 1:
                cells = opening(page, n, listed, tables)
                if listed and n in CONT:
                    records[-1][2] = carry(records[-1][2], n, cells)
                elif n in ((12,13,22) if listed else (8,)):
                    if any(cells):
                        raise ValueError('Unreviewed opening')
                elif all(cells[:5]):
                    records.append([n,0,cells])
                else:
                    raise ValueError('Missing opening')
            for j, cells in enumerate(grid,1):
                if lucca:
                    if (n,j) == (1,1) and cells[0].casefold().startswith('ragione sociale'):
                        continue
                    if len(cells) != (6 if listed else 5) or not all(cells[:4]):
                        raise ValueError('Incomplete Lucca row')
                elif not cells[0].isdigit():
                    if n == 1 and j <= 17:
                        if re.search(r'\d{10}', ' '.join(cells)):
                            raise ValueError('Unexpected legend data')
                        continue
                    if listed and cells[0].startswith('Sezione '):
                        section += 1
                        if cells[0].split()[1] != 'I II III IV V VI VII VIII IX X'.split()[section-1]:
                            raise ValueError('Section order')
                        continue
                    if not listed and (n,j)==(1,18) and cells[0]=='richiedenti':
                        continue
                    if cells[0]=='n' and 'RAGIONE SOCIALE' in cells:
                        continue
                    raise ValueError('Unexpected Cagliari label')
                elif listed and c._section_number(cells[1]) != section:
                    raise ValueError('Section mismatch')
                records.append([n,j,cells])
            if lucca and len(records)-start != signals:
                raise ValueError('Primary date census mismatch')
            page.close()
    return records


def measure(path, cfg):
    expected, _ = require_binding(cfg, path.read_bytes())
    owner, role, key = cfg['authority_key'], cfg['population_scope'], cfg['source_key']
    groups, applications, sections = {}, [], Counter()
    seen = set()
    missing_expiries = 0
    physical = grid_rows(path, key, expected)
    for n,j,cells in physical:
        if owner == 'lucca':
            name,office,identity,activity,raw_date,*extra = cells
            identifiers = l._source_identifiers(identity)
            day = l._source_date(raw_date)
            if not day and (role != 'applicant' or SHORT.get((n,j)) != raw_date):
                raise ValueError('Unexpected raw date')
            if role == 'applicant':
                applications.append((name,office,'',identity,[activity],activity,raw_date,day,'',identifiers))
                continue
            expiry, = extra
            if expiry == '18/05/2027 Aggiornata Compagine soc. il 12.3.2026':
                status = 'listed'
            else:
                status = l._listed_status(expiry)
            expires, token = l._first_source_date(expiry)
            if not expires and expiry.casefold() != 'in agg.':
                raise ValueError('Unsupported expiry')
            missing_expiries += int(not expires)
            groups[n,j] = dict(name=name,office=office,secondary='',identity=identity,
                ids=identifiers,listing=day,expiry=expires,raw_date=raw_date,expiry_raw=token,
                status=status,note=expiry if status!='listed' else '',activities=[activity],
                notes=[expiry] if status=='listed' and re.search('[a-zA-Z]',expiry) else [])
            continue
        if role == 'applicant':
            ordinal,name,office,secondary,identity,activity,raw_date,note = cells
            if 'istruttoria' not in note.casefold() or int(ordinal) in seen:
                raise ValueError('Application status or ordinal')
            seen.add(int(ordinal))
            applications.append((name,office,secondary,identity,c._requested_sections(activity),activity,
                                 raw_date,c._parse_source_date(raw_date),note,c._strict_identifiers(identity)))
            continue
        ordinal,field,name,office,secondary,identity,raw_date,expiry_raw,note = cells
        sector = c._section_number(field)
        sections[str(sector)] += 1
        if int(ordinal) != sections[str(sector)]:
            raise ValueError('Sector ordinal drift')
        status = c._listed_status(note)
        group = groups.setdefault(tuple(v.casefold() for v in
            (name,office,secondary,identity,raw_date,expiry_raw,note,status)),
            dict(name=name,office=office,secondary=secondary,identity=identity,ids=c._strict_identifiers(identity),
                 listing=c._parse_source_date(raw_date),expiry=c._parse_source_date(expiry_raw),
                 raw_date=raw_date,expiry_raw=expiry_raw,status=status,note=note,activities=[],notes=[]))
        label = f'Sezione {sector}'
        if label in group['activities']:
            raise ValueError('Duplicate sector')
        group['activities'].append(label)
    if sections and [sections[str(i)] for i in range(1,11)] != SECTORS:
        raise ValueError('Incomplete coverage')
    if seen and seen != set(range(1,32)):
        raise ValueError('Application coverage')
    actual = len(physical)
    if actual != {'cagliari-listed':1913,'cagliari-applicants':31,
                  'lucca-listed':356,'lucca-applicants':107}[key]:
        raise ValueError('Source coverage')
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
                physical_rows=sum(expected) + (17 if key == 'lucca-listed' else
                              6 if key == 'lucca-applicants' else 0),source_rows=actual,
                missing_application_dates=sum(not item[6] for item in applications),
                missing_expiries=missing_expiries, dropped_date_rows=0)
    if key == 'lucca-applicants':
        info['malformed_application_dates'] = sum(not item[7] for item in applications)
        if info['malformed_application_dates'] != 2:
            raise ValueError('Unreviewed date count')
    if sections:
        info.update(sector_rows=actual,section_counts=dict(sections))
    return ParsedBatch(rows,info)
