"""Private diagnostics for the seven December replacements. Never return records."""
from collections import Counter
from datetime import date
import hashlib
import io
import json
from pathlib import Path
import re
import tempfile
from typing import NamedTuple

import openpyxl
import pdfplumber

from white_list_archive.parsers import catanzaro_tables, foggia_tables, prato_sources
from white_list_archive.parsers.bergamo_positioned import _text_band
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing.companies import valid_number
from white_list_archive.publishing.frozen_release import configuration_sha256 as digest
from white_list_archive.semantic.fiscal_audit import TOKEN, valid_cf


class Pin(NamedTuple):
    observed: str
    size: int
    sha256: str
    rows_per_page: tuple
    widths: dict


# First acquisition of these bytes on robot-state 2c4fe9b. PDF grids from
# job 162065571803. Prato has no prior Office geometry. Never infer a row
# denominator from an older edition or the number of records in its parser.
PINS = {
    'catanzaro-listed': Pin('2026-12-28', 645203,
        'a2292f3292c1aa332f9daa53266a4da68e9abe194ea5372213f5514c59f7b4d5',
        (23, 24, 25, 19, 22, 16, 19, 21, 21, 23, 24, 19, 23, 3, 22, 24, 15, 22, 22, 1, 11, 23, 26, 25, 23, 23, 22, 22, 24, 18, 21, 24, 21, 22, 23, 23, 20, 28, 15, 27, 7, 23, 26, 19, 24, 23, 12, 22, 26, 24, 26, 23, 20, 22, 19, 14, 22, 18, 19, 23, 24, 23, 19, 26, 15, 21, 20, 24, 21, 18, 23, 24, 25, 14, 2, 10, 19, 9, 19, 16, 18, 14, 21, 21, 20, 6), {7: 1713}),
    'catanzaro-applicants': Pin('2026-12-28', 320639,
        '05c1789717781e97117c47d96530328af66d16bf3276b84a26c67f0e6f76cc49',
        (6, 7, 7, 7, 8, 11, 5, 5, 8, 5, 10, 6, 9, 5, 5, 9, 12, 5, 11, 12, 6, 6, 10, 6, 6, 5, 6, 9, 9, 11, 8, 13, 7, 9, 12, 11, 2), {5: 289}),
    'cuneo-listed': Pin('2026-12-23', 680744,
        '25ad6d28e9f4f6425859af53b50d36a5f95c653f94f320d1fa4b35b48952cd3c',
        (2, 1, 3, 2, 1, 2, 2, 4, 5, 5, 1, 1, 1, 0, 1, 5, 4, 3, 2, 5, 6, 4, 6, 3, 1, 4, 6, 5, 2, 0, 5, 1, 2, 5, 3, 4, 5, 4, 3, 2, 5, 4, 4, 3, 3, 5, 2, 4, 1, 2, 5, 4, 5, 4, 3, 3, 3, 3, 5, 0, 2, 3, 4, 1, 2, 1, 1, 3, 1, 4, 4, 3, 3, 2, 7, 6, 4, 4, 2, 2, 5, 4, 2, 4, 5, 2, 4, 5, 2, 1, 2, 2, 3, 2, 4, 2, 4, 2, 1, 5, 3, 2, 2, 0, 3, 4, 2, 3, 2, 1, 7, 3, 3, 4, 0, 3, 2, 4, 2, 7, 4, 5, 3, 4, 5, 5, 1, 2, 2, 2, 5, 2, 3, 4, 3, 2, 4, 1, 1, 0, 3, 2, 5, 5, 2, 2), {1: 2, 2: 441}),
    'cuneo-applicants': Pin('2026-12-23', 211633,
        '4af52b6bcd0ae2bfc33860c433fe997b7522a13e3d801b3cb3cafcbe694b905d',
        (8, 13, 8, 8, 5), {1: 37, 2: 5}),
    'foggia-listed': Pin('2026-12-22', 616044,
        'd552067f33805df0b791f3324ca99ebb2a1f7391eca9a5f1a5f09c8c07a7915c',
        (22, 22, 22, 22, 21, 21, 22, 22, 21, 22, 22, 18, 13, 22, 22, 22, 22, 22, 20, 21, 20, 17, 22, 8), {9: 488}),
    'foggia-applicants': Pin('2026-12-22', 805757,
        'e74993bbc5e08118ef6ef7d7f3e04588e426df71fdd1da04c474e5bc3090b193',
        (16, 16, 18, 20, 19, 14, 25, 19, 16, 21, 21, 17, 21, 18, 18, 21, 17, 20, 23, 22, 25, 16, 23, 19, 25, 19, 20, 22, 24, 20, 19, 18, 22, 26, 20, 17, 18, 20, 27, 27, 29, 14), {7: 852}),
    'genova-listed': Pin('2026-12-24', 1043411,
        '38fbeb109e5179f6685e46252cd9494483c4a8f1642e969c1d7063713cf65ccb',
        (5, 8, 8, 7, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 5, 5, 5, 5, 5, 6, 6, 6, 6, 6, 6, 6, 5, 5, 6, 6, 6, 6, 5, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 7, 6, 5, 6, 6, 6, 6, 6, 7, 6, 5, 5, 6, 6, 6, 7, 6, 6, 6, 5, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 5, 6, 5, 5, 5, 6, 6, 6, 6, 6, 6, 7, 6, 6, 6, 6, 5, 5, 5, 6, 6, 7, 7, 6, 7, 6, 6, 6, 6, 6, 6, 7, 7, 7, 12, 11, 6), {8: 676, 9: 32}),
    'genova-applicants': Pin('2026-12-24', 332927,
        'db411830af0781ccdbf54a350a6e7c327cd3fde9526bac614c5d79e509bd8c7d',
        (3, 4, 4, 4, 4, 4, 4, 5, 6, 5, 6, 6, 5, 6, 5, 5, 6, 5, 5, 2), {7: 89, 8: 5}),
    'messina-listed': Pin('2026-12-18', 1042578,
        'd9add5621038fc856089dc5276845c0c13f450c3761336c3ac8ce55253838c51',
        (93, 102, 102, 102, 102, 102, 101, 102, 56), {8: 862}),
    'messina-applicants': Pin('2026-12-18', 883182,
        '989e2d4f5d48919d45943b0ab2b48f8974319ccd7e4a3db4d27017e5287d5f1d',
        (46, 70, 70, 27), {2: 1, 5: 212}),
    'prato-listed': Pin('2026-12-22', 72469,
        '149dbf22d358902aaf21f518aa0062292e1ab42539d58564a9e8929cebb338bb',
        (), {}),
    'prato-applicants': Pin('2026-12-22', 101376,
        'd422e8b02f2d1b252e56afb9efb7f028936a49de30d3a206b5fe7e5e48daf179',
        (), {}),
    'siracusa-listed': Pin('2026-12-24', 825232,
        '0d88fd9040c578f483e6214567270a9848091b8acb54975c0a408b5d0c2b5d1e',
        (1, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 6, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 3, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5), {7: 450}),
    'siracusa-applicants': Pin('2026-12-24', 287939,
        'f9b9dc8c28a1fc80409e2d79f9d5f519cd9c8088fae4d3c454692b3f96241e0c',
        (2, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5), {6: 112}),
}


def matches(source):
    pin = PINS.get(source.get('source_key'))
    return pin is not None and source.get('sha256') == pin.sha256


def _require_binding(source, raw):
    from edition_pipeline import OBSERVATION_BASIS

    if not matches(source):
        raise ValueError('Unbound source')
    key = source['source_key']
    pin = PINS[key]
    owner, suffix = key.split('-')
    role = 'applicant' if suffix == 'applicants' else 'listed'
    parser = {'prato-listed': 'prato_openxml_listed',
              'prato-applicants': 'prato_legacy_applicants'}.get(key, key.replace('-', '_'))
    margin = key == 'foggia-applicants'
    basis = 'Explicit date in the margin of the reviewed attachment.' if margin else OBSERVATION_BASIS
    path = Path(__file__).resolve().parents[1] / 'data/source_registry/reviewed_capture_bindings.json'
    binding, = [b for b in json.loads(path.read_bytes())['bindings'] if b['source_key'] == key]
    if (source['authority_key'] != owner or source['register_key'] != owner + '-ordinary'
            or source['population_scope'] != role or source['parser'] != parser
            or source.get('approval_mode', 'raw_sha256') != 'raw_sha256' or source.get('resources')
            or source['reference_date'] != pin.observed or source['last_source_update_basis'] != basis
            or source['last_source_update'] != (pin.observed if margin else None)
            or binding['authority_key'] != owner or binding['population_scope'] != role
            or binding['landing_url'] != source['source_page_url'] or binding['url'] != source['resource_url']
            or binding['sha256'] != pin.sha256 or binding['byte_size'] != pin.size
            or len(raw) != pin.size or hashlib.sha256(raw).hexdigest() != pin.sha256):
        raise ValueError('Unbound source')
    return pin


def _date(value):
    if isinstance(value, date):
        return True
    match = re.fullmatch(r'([0-9]{1,2})([./-])([0-9]{1,2})\2([0-9]{4})', _clean(value))
    if not match:
        return False
    try:
        date(int(match[4]), int(match[3]), int(match[1]))
        return True
    except ValueError:
        return False


def _identity(name, office, identifier, counts):
    counts['identity_slots'] += 1
    counts['missing_name'] += int(not _clean(name))
    counts['missing_office'] += int(not _clean(office))
    # No repair, type inference or promotion of an ambiguous composite field.
    tokens = TOKEN.findall(_clean(identifier).upper())
    if identifier is not None and not isinstance(identifier, str):
        reason = 'identifier_non_text'
    elif not _clean(identifier):
        reason = 'identifier_blank'
    elif not tokens:
        reason = 'identifier_unread'
    elif len(tokens) != 1:
        reason = 'identifier_multiple'
    elif valid_number(tokens[0]) or valid_cf(tokens[0]):
        reason = 'one_formal_token'
    else:
        reason = 'identifier_failed'
    counts[reason] += 1


def _dates(counts, field, value):
    category = 'blank' if not _clean(value) else 'valid' if _date(value) else 'review'
    counts[field + '_' + category] += 1


def _compact(value):
    return ''.join(_clean(value).casefold().split())


def _columns(cells, owner, role):
    """Use positive, unique heading anchors in this table. Never shift missing cells."""
    tokens = dict(name=('ragionesociale',), office=('sedelegale',),
                  identifier=('codicefiscale', 'partitaiva'))
    if role == 'listed':
        tokens['expiry'] = ('scadenz',)
        if owner != 'siracusa':
            tokens['listing'] = ('dataiscriz', 'datadiiscriz')
    elif owner != 'messina':
        tokens['application'] = ('presentaz', 'dataistanza', 'datarichiesta')
    if owner in ('messina', 'genova', 'siracusa') or role == 'applicant':
        tokens['activities'] = ('sezion', 'attivit')
    columns = {}
    for field, variants in tokens.items():
        indexes = [i for i, cell in enumerate(cells)
                   if any(token in _compact(cell) for token in variants)]
        if len(indexes) != 1:
            return None
        columns[field], = indexes
    return columns if len(set(columns.values())) == len(columns) else None


def _outside_dates(words, box):
    # Messina application dates are outside the five-column grid. Do not zip by ordinal.
    _, top, right, bottom = box
    return [_clean(word['text']) for word in words if word['x0'] >= max(540, right)
            and top <= (word['top'] + word['bottom']) / 2 < bottom
            and re.fullmatch(r'[0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{4}', word['text'])]


def _external_geometry(page, candidates, counts):
    """Keep row overlaps distinct from dates geometrically unique to one row."""
    from white_list_archive.acquisition.messina_archive_preflight import applicant_date_profile

    if len(candidates) != 1:
        counts['external_ambiguous_table_pages'] += 1
        return
    table, indexes = candidates[0]
    counts.update(applicant_date_profile(page, table, indexes))


def _grid(page, independent, owner, role, counts, groups, widths, signals):
    tables = page.find_tables()
    counts['tables'] += len(tables)
    counts['pages_without_table'] += int(not tables)
    side = owner == 'messina' and role == 'applicant'
    candidates = []
    words = page.extract_words() if side or owner == 'cuneo' else []
    if owner == 'cuneo':
        _positioned(words, independent, role, counts)
    if role == 'listed' and owner in ('catanzaro', 'foggia'):
        try:
            if owner == 'catanzaro':
                catanzaro_tables._section_from_page(page, page_number=page.page_number)
            else:
                foggia_tables._section_from_page(page.extract_text() or '')
        except (ValueError, RuntimeError):
            counts['unconfirmed_section_pages'] += 1
    headers = 0
    total = 0
    for table in tables:
        mapping = None
        header_agrees = False
        indexes = []
        for i, (row, geometry) in enumerate(zip(table.extract() or [], table.rows, strict=True)):
            cells = [_clean(x) for x in row]
            width = len(cells)
            if width != len(geometry.cells):
                raise ValueError('Grid width mismatch')
            widths[width] += 1
            total += 1
            boxes = geometry.cells
            agrees = False
            if any(box is None for box in boxes):
                counts['rows_without_full_geometry'] += 1
            else:
                comparison = [_text_band(independent, x0, x1, y0, y1) for x0, y0, x1, y1 in boxes]
                agrees = all(''.join(a.split()) == ''.join(b.split())
                             for a, b in zip(cells, comparison, strict=True))
                if agrees:
                    counts['agree_all_cells'] += 1
                else:
                    counts['cell_disagreement'] += 1
            if not any(cells):
                groups['empty'] += 1
                continue
            if owner == 'cuneo':
                groups['positioned_grid'] += 1
                continue
            if any('ragionesociale' in _compact(x) for x in cells):
                headers += 1
                mapping = _columns(cells, owner, role)
                header_agrees = agrees
                groups['header_anchor' if mapping else 'unmapped_header'] += 1
                continue
            # Column signals remain available even for a changed or unrecognised layout.
            series = signals.setdefault(width, [[0, 0, 0] for _ in cells])
            for signal, cell in zip(series, cells, strict=True):
                signal[0] += int(bool(cell))
                signal[1] += int(bool(TOKEN.search(cell.upper())))
                signal[2] += int(_date(cell))
            if not mapping:
                groups['review_other'] += 1
                continue
            fields = {key: cells[column] for key, column in mapping.items()}
            groups['under_header'] += 1
            counts['header_and_row_agree'] += int(agrees and header_agrees)
            if owner == 'catanzaro' and role == 'applicant' and cells == ['', '', '*', '', '']:
                counts['isolated_marker'] += 1
            if owner == 'siracusa' and role == 'listed' and not any(cells[:-1]) and cells[-1]:
                counts['last_column_only'] += 1
            _identity(fields['name'], fields['office'], fields['identifier'], counts)
            if 'activities' in fields and not fields['activities']:
                counts['missing_activity'] += 1
            for key in ('application', 'listing', 'expiry'):
                if key in fields:
                    _dates(counts, key, fields[key])
            if side:
                if width == 5 and mapping['name'] == 0 and mapping['office'] == 1:
                    indexes.append(i)
                primary = _outside_dates(words, geometry.bbox)
                if len(primary) == 1 and primary == _outside_dates(independent, geometry.bbox):
                    _dates(counts, 'matching_row_band_date', primary[0])
                else:
                    counts['external_date_unmatched'] += 1
        if indexes:
            candidates.append((table, indexes))
    if side:
        _external_geometry(page, candidates, counts)
    if owner != 'cuneo':
        counts['pages_without_header_anchor'] += int(not headers)
    return total


def _anchors(words, role):
    lines = {}
    for word in words:
        lines.setdefault(round(word['top'] / 3), []).append(word)
    result = []
    for _, line in sorted(lines.items()):
        text = _compact(' '.join(w['text'] for w in sorted(line, key=lambda w: w['x0'])))
        if role == 'listed':
            found = all(k in text for k in ('ragionesociale', 'sedelegale', 'codicefiscale'))
        else:
            found = 'datapresentazione' in text and 'istanza' in text
        if found:
            result.append(min(w['top'] for w in line))
    return result


def _positioned(primary, independent, role, counts):
    """Test Cuneo's previous word bands separately from its incidental grids."""
    listed = role == 'listed'
    anchors = _anchors(primary, role)
    other = _anchors(independent, role)
    counts['identity_anchors'] += len(anchors)
    counts['second_identity_anchors'] += len(other)
    counts['pages_without_anchor'] += int(not anchors)
    counts['shared_anchor_bands'] += sum(
        sum(abs(y - z) <= 3 for z in other) == 1 and sum(abs(y - a) <= 6 for a in anchors) == 1
        for y in anchors)
    for words, prefix in ((primary, ''), (independent, 'second_')):
        for w in words:
            if not _date(w['text']):
                continue
            counts[prefix + 'calendar_tokens'] += 1
            x = (w['x0'] + w['x1']) / 2
            in_band = 550 <= x < 680 if listed else x >= 700
            if in_band:
                counts[prefix + 'sector_date_band'] += 1
                if not prefix:
                    matches = [z for z in independent if z['text'] == w['text']
                               and abs(z['top'] - w['top']) <= 3 and abs(z['x0'] - w['x0']) <= 3]
                    if len(matches) == 1:
                        z = matches[0]
                        counts['shared_sector_dates'] += int(sum(
                            v['text'] == z['text'] and abs(v['top'] - z['top']) <= 3
                            and abs(v['x0'] - z['x0']) <= 3 for v in words) == 1)


def _pdf(source, raw, pin):
    from paired_pdf_review import _poppler, _words

    counts, groups, widths = Counter(), Counter(), Counter()
    rows, signals = [], {}
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        if len(pdf.pages) != len(pin.rows_per_page):
            raise ValueError('Page count drift')
        for page, secondary in zip(pdf.pages, _poppler(raw), strict=True):
            if (abs(float(secondary.get('width')) - float(page.width)) > 1
                    or abs(float(secondary.get('height')) - float(page.height)) > 1):
                raise ValueError('Reader dimensions disagree')
            words = _words(secondary)
            counts['second_textless_pages'] += int(not words)
            rows.append(_grid(page, words, source['authority_key'], source['population_scope'],
                              counts, groups, widths, signals))
            page.close()
    if (tuple(rows) != pin.rows_per_page or dict(widths) != pin.widths
            or sum(groups.values()) != sum(rows) or sum(widths.values()) != sum(rows)
            or sum(counts[k] for k in ('rows_without_full_geometry', 'agree_all_cells',
                                      'cell_disagreement')) != sum(rows)):
        raise ValueError('Grid accounting drift')
    return dict(unit='physical_grid_row', pages=len(rows), grid_rows=sum(rows),
                rows_per_page=rows, rows_by_columns=dict(widths), structure=dict(groups),
                column_signals=signals, diagnostics=dict(counts))


def _workbook(raw):
    # Use both views to detect formulas, missing caches and coordinate drift.
    # Neither a cached formula nor a numeric identifier is evidence of source text.
    counts, groups, per_sheet = Counter(), Counter(), []
    book = openpyxl.load_workbook(io.BytesIO(raw), data_only=False)
    cached = openpyxl.load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
    try:
        counts['sheet_set_drift'] = int(tuple(book.sheetnames) != prato_sources._LISTED_SHEETS)
        for sheet in book:
            counts['hidden_sheets'] += int(sheet.sheet_state != 'visible')
            counts['short_sheets'] += int(sheet.max_row < 5)
            counts['merged_data_ranges'] += sum(r.max_row >= 6 for r in sheet.merged_cells.ranges)
            header_ok = False
            total = 0
            values = cached[sheet.title].iter_rows(max_row=sheet.max_row, max_col=sheet.max_column)
            for n, (row, other) in enumerate(zip(sheet.iter_rows(), values, strict=True), 1):
                cells = [c.value for c in row]
                total += 1
                counts['rows_extra_values'] += int(any(_clean(x) for x in cells[7:]))
                formula = any(cell.data_type == 'f' for cell in row)
                counts['formula_rows'] += int(formula)
                agrees = all(a.value == b.value and (a.value is None or a.coordinate == b.coordinate)
                             for a, b in zip(row, other, strict=True))
                counts['cache_drift_rows'] += int(not agrees)
                if n == 4:
                    try:
                        roman = prato_sources._ROMAN[prato_sources._LISTED_SHEETS.index(sheet.title)]
                        prato_sources._section_activity(_clean(cells[0]), roman)
                    except ValueError:
                        counts['unconfirmed_section_sheets'] += 1
                if n == 5:
                    header_ok = tuple(map(_clean, cells[:7])) == prato_sources._LISTED_HEADER
                    counts['header_drift_sheets'] += int(not header_ok)
                if n <= 5:
                    groups['heading_slots'] += 1
                elif not any(_clean(v) for v in cells):
                    groups['empty'] += 1
                elif not header_ok or formula or not agrees or any(_clean(x) for x in cells[7:]):
                    groups['review_other'] += 1
                else:
                    groups['under_header'] += 1
                    _identity(cells[0], cells[1], cells[3], counts)
                    _dates(counts, 'listing', cells[4])
                    _dates(counts, 'expiry', cells[5])
                    counts['unrecognised_marker'] += int(_clean(cells[6]) not in ('', prato_sources._UPDATE_RENEWAL))
            per_sheet.append(total)
    finally:
        cached.close()
        book.close()
    if not per_sheet or sum(per_sheet) != sum(groups.values()):
        raise ValueError('Sheet accounting drift')
    return dict(unit='worksheet_row', sheets=len(per_sheet), worksheet_rows=sum(per_sheet),
                rows_per_sheet=per_sheet, structure=dict(groups), diagnostics=dict(counts))


def _document(raw):
    # DOC paragraphs and separator tokens are logical evidence, not coordinates.
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / 'source.doc'
        path.write_bytes(raw)
        paragraphs = prato_sources._antiword_paragraphs(path)
    anchors = [i for i, p in enumerate(paragraphs) if 'ragione sociale' in p.casefold()]
    counts = Counter(header_anchors=len(anchors))
    result = dict(unit='pipe_token', paragraphs=len(paragraphs), diagnostics=counts)
    if len(anchors) != 1:
        return result
    text = ' '.join(paragraphs[anchors[0]:])
    tokens = [_clean(x) for x in text[text.casefold().index('ragione sociale'):].split('|')]
    result['tokens'] = len(tokens)
    counts['header_drift'] = int(tuple(tokens[:7]) != prato_sources._APPLICANT_HEADER)
    if counts['header_drift']:
        return result
    cursor = 7
    while cursor < len(tokens):
        start = cursor
        while cursor < len(tokens) and not tokens[cursor]:
            cursor += 1
        counts['separators'] += cursor - start
        if cursor == len(tokens):
            break
        if cursor == start or cursor + 7 > len(tokens):
            break
        name, office, _, identifier, activity, application, outcome = tokens[cursor:cursor + 7]
        _identity(name, office, identifier, counts)
        _dates(counts, 'application', application)
        counts['missing_activity'] += int(not activity)
        counts['nonempty_outcome'] += int(bool(outcome))
        counts['seven_token_groups'] += 1
        cursor += 7
    counts['unassigned_tokens'] = len(tokens) - cursor
    if 7 + counts['seven_token_groups'] * 7 + counts['separators'] != cursor:
        raise ValueError('Token accounting drift')
    return result


def measure(source, raw):
    """Called only by the protected successor review, after authenticated readback."""
    pin = _require_binding(source, raw)
    key = source['source_key']
    try:
        if key == 'prato-listed':
            result = _workbook(raw)
        elif key == 'prato-applicants':
            result = _document(raw)
        else:
            result = _pdf(source, raw, pin)
    except Exception:
        # A library error may contain a private cell or part of the document.
        raise ValueError('Private geometry unavailable') from None
    result.update(source_sha256=pin.sha256, observed_on=pin.observed,
                  date_signal='margin_only' if key == 'foggia-applicants' else 'observation',
                  edition=source['last_source_update'], role=source['population_scope'],
                  qualified=False, distribution=False,
                  measurement_code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    result['diagnostic_sha256'] = digest(result)
    return result
