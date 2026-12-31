"""Private comparison of December observations. Return only aggregate diagnostics."""
from collections import Counter
from datetime import datetime
import hashlib
import io
import re
import subprocess
import xml.etree.ElementTree as ET

import pdfplumber
from white_list_archive.parsers import bergamo_positioned as bergamo, padova_tables as padova
from white_list_archive.parsers.multi_prefecture_tables import _clean


# Physical page counts from the protected job 162039992886. No historical
# exceptions, row counts, dates or status decisions carry into these observations.
PINS = {
    'bergamo-listed': ('7e62637e02e33d30ebffb029d13a495dc8ab56161a636d6018a420548eef8eea', 139),
    'bergamo-applicants': ('9932c1cb195fabcd1b8559468468869935e00616645948e61c7f061e0bb64992', 58),
    'padova-listed': ('77511dd02cc977ad2c31648412bf3cbf1fac9a7eca1252536009e2f15c188e52', 116),
    'padova-applicants': ('9ccdd054a5ba32fe1292ccfc9de5baadf38953f3aac11dcedb2fa3137482d357', 8),
}


def _poppler(raw):
    result = subprocess.run(['pdftotext', '-bbox', '-enc', 'UTF-8', '-', '-'],
                            input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            timeout=60, check=True)
    yield from ET.fromstring(result.stdout).findall('.//{*}page')


def _words(page):
    return [dict(text=w.text or '', x0=float(w.get('xMin')), x1=float(w.get('xMax')),
                 top=float(w.get('yMin')), bottom=float(w.get('yMax')))
            for w in page.findall('.//{*}word')]


def _same(left, right):
    return ''.join(left.split()) == ''.join(right.split())


def _date(value):
    try:
        return datetime.strptime(value, '%d/%m/%Y').strftime('%d/%m/%Y') == value
    except ValueError:
        return False


def _bands(words, role, number, height):
    # Test the former lattice without assuming the last page is full.
    targets = bergamo._targets(role, number, 11)
    for y in targets:
        if y >= height - 15:
            break
        yield {key: bergamo._text_band(words, left, right, y-4, min(y+38.5, height-15))
               for key, (left, right) in bergamo._BANDS[role].items()}


def _edge_check(words, box):
    """Compare full word rectangles with the centre/top assignment privately."""
    left, right, top, bottom = box
    inside = []
    crosses = False
    for word in words:
        x0, x1 = word['x0'], word['x1']
        y0, y1 = word['top'], word['bottom']
        if x1 <= left or x0 >= right or y1 <= top or y0 >= bottom:
            continue
        if left <= x0 and x1 <= right and top <= y0 and y1 <= bottom:
            inside.append(word)
        else:
            crosses = True
    return crosses, bergamo._text_band(inside, *box)


def _disagreement(primary, independent, role, top, bottom, keys):
    # One outcome per occupied band. Equal interiors may both be empty.
    crosses = False
    same_interior = True
    for key in keys:
        box = (*bergamo._BANDS[role][key], top, bottom)
        a, left = _edge_check(primary, box)
        b, right = _edge_check(independent, box)
        crosses |= a or b
        same_interior &= _same(left, right)
    if not crosses:
        return 'disagree_no_crossing'
    return 'disagree_equal_interiors' if same_interior else 'disagree_distinct_interiors'


def _glyph_margin(chars, role, top, bottom, keys):
    """One secondary outcome per disputed band, without reconstructing text."""
    visible = False
    for key in keys:
        left, right = bergamo._BANDS[role][key]
        for char in chars:
            if not char['text'].strip():
                continue
            x0, x1 = char['x0'], char['x1']
            y0, y1 = char['top'], char['bottom']
            if max(left, x0) >= min(right, x1) or max(top, y0) >= min(bottom, y1):
                continue
            visible = True
            if x0 < left or x1 > right or y0 < top or y1 > bottom:
                return 'glyph_crossing'
    return 'glyph_inside_only' if visible else 'glyph_no_overlap'


def _ink_at_edges(image, page, chars, role, top, bottom, keys, *, counts=None):
    """Look for adjacent dark pixels straddling a disputed glyph boundary."""
    from math import ceil, floor

    if tuple(page.bbox[:2]) != (0, 0) or page.bbox != page.mediabox:
        raise ValueError('Unaligned page bounds')
    sx, sy = image.width / page.width, image.height / page.height
    if abs(sx - 4) > .01 or abs(sy - 4) > .01:
        raise ValueError('Unexpected raster scale')
    pixels = image.load()

    patterns = set()

    def bridge(edge, lo, hi, vertical):
        scale, along = (sx, sy) if vertical else (sy, sx)
        i = round(edge * scale)
        start, stop = floor(lo * along), ceil(hi * along)
        width, height = image.size if vertical else image.size[::-1]
        if not (0 < i < width and 0 <= start < stop <= height):
            raise ValueError('Unobservable margin')
        def dark(j):
            a, b = ((i-1, j), (i, j)) if vertical else ((j, i-1), (j, i))
            return pixels[a] < 128 and pixels[b] < 128

        if not any(map(dark, range(start, stop))):
            return False
        # Extend by two PDF points along the edge on each side at 288 dpi.
        if start < 8 or stop + 8 > height:
            patterns.add('unobservable')
        elif all(map(dark, range(start - 8, stop + 8))):
            patterns.add('continuous')
        else:
            patterns.add('interrupted')
        return True

    seen = False
    for key in keys:
        left, right = bergamo._BANDS[role][key]
        for char in chars:
            if not char['text'].strip():
                continue
            x0, x1 = char['x0'], char['x1']
            y0, y1 = char['top'], char['bottom']
            x, xx = max(x0, left), min(x1, right)
            y, yy = max(y0, top), min(y1, bottom)
            if x >= xx or y >= yy:
                continue
            for edge in (left, right):
                if x0 < edge < x1:
                    seen |= bridge(edge, y, yy, True)
            for edge in (top, bottom):
                if y0 < edge < y1:
                    seen |= bridge(edge, x, xx, False)
    if seen and counts is not None:
        pattern = next(iter(patterns)) if len(patterns) == 1 else 'mixed'
        counts['bridge_' + pattern] += 1
    return 'raster_bridge' if seen else 'raster_no_bridge'


def _positioned(page, independent, role, number, counts, *, render=False):
    image = None
    primary = page.extract_words(x_tolerance=1, y_tolerance=2, keep_blank_chars=False,
                                 use_text_flow=False)
    occupied = 0
    gap = False
    targets = bergamo._targets(role, number, 11)
    for index, (row, other) in enumerate(zip(
            _bands(primary, role, number, page.height),
            _bands(independent, role, number, page.height), strict=True)):
        if not any(row.values()) and not any(other.values()):
            gap = True
            continue
        occupied += 1
        counts['one_reader_only'] += int(any(row.values()) != any(other.values()))
        counts['after_gap'] += int(gap)
        different = [k for k, v in row.items() if not _same(v, other[k])]
        counts['agree_all_cells'] += int(not different)
        if different:
            y = targets[index]
            outcome = _disagreement(primary, independent, role, y-4,
                                    min(y+38.5, page.height-15), different)
            counts[outcome] += 1
            bottom = min(y+38.5, page.height-15)
            margin = _glyph_margin(page.chars, role, y-4, bottom, different)
            counts[margin] += 1
            if render and margin == 'glyph_crossing':
                if image is None:
                    image = page.to_image(resolution=288, force_mediabox=True).original.convert('L')
                counts[_ink_at_edges(image, page, page.chars, role, y-4, bottom, different, counts=counts)] += 1
        counts['missing_name_or_city'] += int(not row['name'] or not row['municipality'])
        counts['identifier_unresolved'] += int(len(bergamo._strict_identifiers(row['identifier'])) != 1)
        counts['activity_unlabelled'] += int(not bergamo._ROMAN.match(row['activity']))
        for key in ('listing','expiry','update') if role == 'listed' else ('application',):
            counts[key + '_blank'] += int(not row[key])
            counts[key + '_invalid'] += int(bool(row[key]) and not _date(row[key]))
    return occupied


def _grid(page, independent, role, counts):
    tables = page.find_tables()
    if len(tables) != 1:
        counts['ambiguous_table_pages'] += 1
    occupied = headers = 0
    for table in tables:
        for raw, geometry in zip(table.extract(), table.rows, strict=True):
            cells = [_clean(x) for x in raw]
            if not any(cells):
                counts['empty'] += 1
                continue
            if len(cells) != 17 or len(geometry.cells) != 17:
                counts['wrong_width'] += 1
                continue
            if cells[0] == 'Ragione Sociale':
                headers += 1
                continue
            occupied += 1
            counts['missing_name'] += int(not cells[0])
            counts['identifier_unresolved'] += int(len(padova._strict_identifiers(cells[3])) != 1)
            counts['invalid_primary_date'] += int(not _date(cells[14]))
            if role == 'listed':
                counts['invalid_expiry'] += int(not _date(cells[15]))
            else:
                counts['invalid_protocol'] += int(not padova._PROTOCOL.fullmatch(cells[15]))
            try:
                padova._sections(cells, ordinal=occupied, population=role)
            except RuntimeError:
                counts['invalid_sections'] += 1
            if any(box is None for box in geometry.cells):
                counts['missing_geometry'] += 1
                continue
            extracted = [bergamo._text_band(independent, x0, x1, y0, y1)
                         for x0,y0,x1,y1 in geometry.cells]
            counts['agree_all_cells'] += int(all(_same(a,b) for a,b in zip(cells, extracted, strict=True)))
    counts['headers'] += headers
    counts['header_anomaly_pages'] += int(headers != 1)
    return occupied


def measure(source, raw):
    from edition_pipeline import OBSERVATION_BASIS
    key = source['source_key']
    sha, pages = PINS[key]
    owner, suffix = key.split('-')
    role = 'listed' if suffix == 'listed' else 'applicant'
    parser = ('bergamo_positioned_' if owner == 'bergamo' else 'padova_') + suffix
    if (source['authority_key'] != owner or source['register_key'] != owner+'-ordinary'
            or source['population_scope'] != role or source['parser'] != parser
            or source['sha256'] != sha or hashlib.sha256(raw).hexdigest() != sha
            or source['reference_date'] != '2026-12-11' or source['last_source_update'] is not None
            or source['last_source_update_basis'] != OBSERVATION_BASIS):
        raise ValueError('Unbound observation')
    counts, per_page = Counter(), []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        if len(pdf.pages) != pages:
            raise ValueError('Page count drift')
        for n, (page, second) in enumerate(zip(pdf.pages, _poppler(raw), strict=True), 1):
            words = _words(second)
            counts['second_textless_pages'] += int(not words)
            if owner == 'bergamo':
                per_page.append(_positioned(page, words, role, n, counts, render=True))
            else:
                per_page.append(_grid(page, words, role, counts))
            page.close()
    return dict(observed_on=source['reference_date'], edition=None, qualified=False,
                source_sha256=sha, pages=pages, occupied_by_page=per_page,
                occupied=sum(per_page), diagnostics=dict(counts))


# Job 163930083274. Only the table census, no inherited page-break decisions.
LUCCA = {
    'lucca-listed': ('2026-12-29', 542694,
        '0d7503038cd01ecfd2a98af3dcbe2aadff4153fde44251a4307709ead955aefc',
        [6,14,12,11,13,13,13,13,13,14,13,14,15,14,14,14,14,16,13,13,14,13,13,12,13,12,0]),
    'lucca-applicants': ('2026-12-18', 204794,
        '89d23b2c721b2967c688f6f0e47d0d4a143d37f94a87c3957937936b8a93d08f',
        [2,16,18,15,15,17,19,1]),
}


def _lucca_opening(rows, cells, prior):
    """Join only when the complete resulting row occurs once in the old PDF."""
    if not any(cells):
        return 'blank'
    if all(cells[:5]):
        rows.append(tuple(cells))
        return 'complete'
    # A primary date, even in isolation, could belong to another observation.
    if rows and not cells[4] and not prior[rows[-1]]:
        joined = tuple(_clean(a+' '+b) for a,b in zip(rows[-1], cells, strict=True))
        if prior[joined] == 1:
            rows[-1] = joined
            return 'corroborated_fragment'
    return 'held_fragment'


def _lucca_delta(prior, rows, listed):
    """Account for residual observations, without resolving entities or events.

    Require a unique, identical nonempty name/office/identifier/activity tuple
    in both full populations. Removing exact matches first could hide duplicates.
    The expiry marker is literal evidence only, never a status assignment.
    """
    from white_list_archive.parsers import lucca_tables as reader

    current = Counter(rows)
    width = 6 if listed else 5
    if any(len(row) != width for group in (prior, current) for row in group):
        raise ValueError('Invalid comparison width')
    old_keys = Counter(row[:4] for row in prior.elements())
    new_keys = Counter(row[:4] for row in rows)
    before, after = prior - current, current - prior
    candidates = {r[:4]: r for r in before if all(r[:4]) and old_keys[r[:4]] == 1}
    changes = Counter()
    for row in after:
        old = candidates.get(row[:4])
        if old is None or new_keys[row[:4]] != 1:
            continue
        changes['paired'] += 1
        changes['primary_cell_changed'] += old[4] != row[4]
        if listed and old[5] != row[5]:
            changes['expiry_cell_changed'] += 1
            dates = [reader._first_source_date(r[5])[0] for r in (old, row)]
            if all(dates):
                changes['first_expiry_date_changed'] += dates[0] != dates[1]
            else:
                changes['expiry_date_incomparable'] += 1
            markers = [bool(reader._IN_AGG.search(r[5])) for r in (old, row)]
            changes['update_marker_changed'] += markers[0] != markers[1]
    return dict(changes, prior_unpaired=before.total() - changes['paired'],
                current_unpaired=after.total() - changes['paired'], paired=changes['paired'])


def lucca_rows(source, raw, previous, old_raw):
    """Private physical comparison. Keep all original fields, no date repairs."""
    from white_list_archive.parsers import december_pairs as dec, lucca_tables as reader
    from white_list_archive.semantic.fiscal_audit import measure as fiscal

    key = source['source_key']
    day, size, sha, expected = LUCCA[key]
    listed = key == 'lucca-listed'
    if (previous['source_key'] != key or source['reference_date'] != day or len(raw) != size
            or source['sha256'] != sha or hashlib.sha256(raw).hexdigest() != sha
            or any(source[k] != previous[k] for k in ('register_key','authority_key','parser','population_scope'))):
        raise ValueError('Unbound Lucca pair')
    pages, _ = dec.require_binding(previous, old_raw)
    prior = Counter(tuple(cells) for _, _, cells in dec.grid_rows(io.BytesIO(old_raw), key, pages))
    if prior.total() != previous['expected_source_rows']:
        raise ValueError('Prior population drift')
    rows, openings, signals = [], Counter(), []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for i, (page, n, independent) in enumerate(zip(pdf.pages, expected, _poppler(raw), strict=True), 1):
            tables = page.find_tables()
            grid = [[_clean(v) for v in row] for t in tables for row in t.extract()]
            if len(grid) != n or len(tables) != int(n > 0):
                raise ValueError('Unexpected Lucca grid')
            first = len(rows)
            if i == 1:
                if not grid.pop(0)[0].casefold().startswith('ragione sociale'):
                    raise ValueError('Missing Lucca heading')
            else:
                cells = dec.opening(page, i, listed, tables)
                openings[_lucca_opening(rows, cells, prior)] += 1
            if any(len(r) != (6 if listed else 5) or not all(r[:4]) for r in grid):
                raise ValueError('Incomplete Lucca grid')
            rows.extend(map(tuple, grid))
            left, right = (574,666) if listed else ((678,798) if i % 2 == 0 else (651,771))
            top = (335 if listed else 429) if i == 1 else 0
            dates = [w['text'] for w in _words(independent) if left <= (w['x0']+w['x1'])/2 < right
                     and w['top'] >= top and re.fullmatch(r'\d{1,2}[./]\d{1,2}[./]?\d{2,4}', w['text'])]
            signals.append(Counter(dates) == Counter(r[4] for r in rows[first:]))
            page.close()
    if len(rows) != sum(expected)-1+openings['complete'] or openings.total() != len(expected)-1:
        raise ValueError('Incomplete page accounting')
    # No identifiers, row positions or dates are emitted. Compare multiplicities,
    # never join editions by company name or assign a type to mixed numbers.
    balance = fiscal([dict(identifier_field_raw=row[2]) for row in rows])
    return dict(delta=_lucca_delta(prior, rows, listed),
                grid_data=sum(expected)-1, openings=dict(openings), physical_candidates=len(rows),
                same_complete_cells=(Counter(rows) & prior).total(), previous_rows=prior.total(),
                formal_identifier_rows=balance['valid_rows'],
                unparsed_primary_dates=sum(not reader._source_date(r[4]) for r in rows),
                independent_date_pages=sum(signals), pages=len(signals), qualified=False)
