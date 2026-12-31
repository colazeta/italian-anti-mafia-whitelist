"""Private comparison of December observations. Return only aggregate diagnostics."""
from collections import Counter
from datetime import datetime
import hashlib
import io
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
