"""Private census of Milano's pinned combined HTML, independent of edition approval.

Physical rows include headings and blanks. Sector rows are nonempty data rows
after the two expected headings. Observations group readable rows using the
published parser's exact key. Only a reconciled census covers the entire file.
Event maxima are YYYYMMDD integers (zero if absent), never edition dates.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import re

from white_list_archive.parsers import milano_webapp as web

# milano-combined, https://whitelist.prefmi.it/elenco/elenco.php, robot-state aee077d
_PRIOR = (994496, '15538e78c56d9f79de96cc5eb76b3c9cd19b8b06a65cc69bc0b6dd9844c6a35e')
# Same combined register and URL, new body observed on 18 December.
_PIN = (991977, '07912e8129ebc47116d41a81610c8b327b48813fa1e888acc17ddbc9757c2c9a')
_FLAGS = ('identity_verified', 'read_ok', 'structure_verified', 'census_reconciled',
          'source_edition_approved', 'publication_approved', 'strict_decode_error',
          'strict_html_error', 'strict_closure_error', 'strict_census_error', 'recovery_read_ok',
          'localization_ok')
_COUNTS = ('tables', 'physical_rows', 'sector_rows', 'blank_rows', 'header_errors',
           'width_errors', 'identity_errors', 'status_date_errors', 'reversed_dates',
           'observations', 'listed', 'renewal_update_in_progress', 'pending',
           'distinct_identifiers', 'duplicate_sections', 'conflicting_identifiers',
           'sector_repetitions', 'nonblank_notes', 'latest_listing_yyyymmdd',
           'latest_application_yyyymmdd', 'caption_date_candidates',
           'undefined_cp1252_bytes', 'recovery_tables', 'recovery_titles',
           'recovery_headers', 'recovery_physical_rows', 'recovery_sector_rows',
           'recovery_html_errors')
_COLUMNS = ('name', 'office', 'identifier', 'status_or_start', 'expiry', 'note')
_INTACT = ('sector_rows', 'observations', 'width_errors', 'identity_errors',
           'status_date_errors', 'duplicate_sections', 'reversed_dates',
           'conflicting_identifiers', 'sector_repetitions')
_COUNTS += (tuple('affected_' + field for field in _COLUMNS)
            + ('quarantined_rows', 'unlocated_bytes')
            + tuple('intact_' + field for field in _INTACT))
FIELDS = _FLAGS + _COUNTS


class _Reader(web._TableParser):
    """Reuse the legacy geometry and keep visible non-row dates separate."""

    def __init__(self):
        super().__init__()
        self.captions = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden = True
        super().handle_starttag(tag, attrs)
        if self._colspan > 32:
            raise ValueError

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.hidden = False
        super().handle_endtag(tag)

    def handle_data(self, data):
        if self._row is None and not self.hidden:
            self.captions.append(data)
        super().handle_data(data)


def _census(reader, result):
    dates = re.findall(r'(?<!\d)\d{2}/\d{2}/\d{4}(?!\d)', ' '.join(reader.captions))
    result['caption_date_candidates'] = len({d for d in dates if web._source_date(d)})
    result['tables'] = len(reader.tables)
    sections = defaultdict(set)
    for index, table in enumerate(reader.tables):
        result['physical_rows'] += len(table)
        if (index >= len(web._EXPECTED_SECTION_PREFIXES) or len(table) < 3 or not table[0]
                or table[0][0] != web._EXPECTED_SECTION_PREFIXES[index]
                or tuple(table[1]) != web._HEADER or not any(any(row) for row in table[2:])):
            result['header_errors'] += 1
        for row in table[2:]:
            if not any(row):
                result['blank_rows'] += 1
                continue
            result['sector_rows'] += 1
            if len(row) != 6:
                result['width_errors'] += 1
                continue
            name, office, identifier, first, second, note = row
            if not name or not office or not web._STRICT_IDENTIFIER.fullmatch(identifier):
                result['identity_errors'] += 1
                continue
            try:
                status, application, listing, expiry = web._status_and_dates(first, second)
            except RuntimeError:
                result['status_date_errors'] += 1
                continue
            if listing and expiry < listing:
                result['reversed_dates'] += 1
            key = (web._normalise_text(name), identifier.upper(), web._normalise_address(office),
                   status, application, listing, expiry, web._normalise_text(note))
            if index in sections[key]:
                result['duplicate_sections'] += 1
            sections[key].add(index)

    identifiers = Counter()
    for (_, identifier, _, status, application, listing, _, note), indexes in sections.items():
        identifiers[identifier] += 1
        result[status] += 1
        result['nonblank_notes'] += int(bool(note))
        result['sector_repetitions'] += len(indexes) - 1
        for field, event in (('latest_listing_yyyymmdd', listing),
                             ('latest_application_yyyymmdd', application)):
            if event:
                result[field] = max(result[field], int(event.replace('-', '')))
    result['observations'] = len(sections)
    result['distinct_identifiers'] = len(identifiers)
    result['conflicting_identifiers'] = sum(n > 1 for n in identifiers.values())
    result['structure_verified'] = (len(reader.tables) == web._EXPECTED_TABLES
        and not result['header_errors'] and not result['width_errors'])
    result['census_reconciled'] = (result['structure_verified'] and bool(sections)
        and not result['conflicting_identifiers'] and not result['reversed_dates']
        and result['sector_rows'] == len(sections) + result['sector_repetitions'])
    result['read_ok'] = True


def _recover(raw):
    """Report only the geometry inferred by libxml2, never recovered observations."""
    from lxml import etree

    parser = etree.HTMLParser(encoding='UTF-8', no_network=True,
                              recover=True, huge_tree=False, remove_comments=True)
    # Undefined bytes are marked only in this geometry probe.
    tree = etree.fromstring(raw.decode('cp1252', errors='replace').encode('utf-8'), parser)
    tables = tree.findall('.//table')
    if len(tables) > 40:
        raise ValueError
    physical = sectors = titles = headers = 0
    for index, table in enumerate(tables):
        rows = [row for child in table for row in
                ([child] if child.tag == 'tr' else child.findall('tr')
                 if child.tag in ('thead', 'tbody', 'tfoot') else [])]
        physical += len(rows)
        if physical > 20000:
            raise ValueError
        if len(rows) < 2:
            continue
        title = web._clean(' '.join(rows[0].itertext()))
        header = tuple(web._clean(' '.join(cell.itertext())) for cell in rows[1]
                       if cell.tag in ('th', 'td'))
        title_matches = (index < len(web._EXPECTED_SECTION_PREFIXES)
                         and title == web._EXPECTED_SECTION_PREFIXES[index])
        titles += int(title_matches)
        headers += int(header == web._HEADER)
        if title_matches and header == web._HEADER:
            sectors += sum(any(t.strip() for t in row.itertext()) for row in rows[2:])
    return dict(recovery_read_ok=True, recovery_tables=len(tables), recovery_titles=titles,
                recovery_headers=headers, recovery_physical_rows=physical,
                recovery_sector_rows=sectors, recovery_html_errors=len(parser.error_log))


def _locate(raw, recovery):
    """Trace undecodable bytes without guessing text or accepting any records."""
    text = raw.decode('cp1252', errors='surrogateescape')
    if text.encode('cp1252', errors='surrogateescape') != raw:
        raise ValueError
    reader = _Reader()
    reader.feed(text)
    reader.close()
    if (any(v is not None for v in (reader._table, reader._row, reader._cell))
            or len(reader.tables) != web._EXPECTED_TABLES
            or recovery['recovery_tables'] != len(reader.tables)
            or recovery['recovery_titles'] != len(reader.tables)
            or recovery['recovery_headers'] != len(reader.tables)
            or recovery['recovery_physical_rows'] != sum(map(len, reader.tables))):
        raise ValueError
    hits = Counter()
    held = 0
    for index, table in enumerate(reader.tables):
        if (len(table) < 3 or not table[0] or table[0][0] != web._EXPECTED_SECTION_PREFIXES[index]
                or tuple(table[1]) != web._HEADER):
            raise ValueError
        intact = table[:2]
        for row in table[2:]:
            bad = [len(re.findall(r'[\udc80-\udcff]', cell)) for cell in row]
            if not any(bad):
                intact.append(row)
                continue
            held += 1
            if len(row) == len(_COLUMNS):
                hits.update(dict(zip(_COLUMNS, bad)))
        table[:] = intact
    counts = dict.fromkeys(FIELDS, 0)
    _census(reader, counts)
    if (counts['sector_rows'] + held != recovery['recovery_sector_rows']
            or sum(hits.values()) > recovery['undefined_cp1252_bytes']):
        raise ValueError
    return (dict(quarantined_rows=held, unlocated_bytes=recovery['undefined_cp1252_bytes']-sum(hits.values()))
            | {'affected_' + field: hits[field] for field in _COLUMNS}
            | {'intact_' + field: counts[field] for field in _INTACT})


def inspect(raw: bytes) -> dict[str, int | bool]:
    """Return only closed aggregate fields, including on malformed private input."""
    result = dict.fromkeys(_FLAGS, False) | dict.fromkeys(_COUNTS, 0)
    if type(raw) is not bytes or not any(
            len(raw) == size and sha256(raw).hexdigest() == digest for size, digest in (_PIN, _PRIOR)):
        return result
    result['identity_verified'] = True
    result['undefined_cp1252_bytes'] = sum(raw.count(b) for b in (129, 141, 143, 144, 157))
    result['unlocated_bytes'] = result['undefined_cp1252_bytes']
    stage = 'strict_decode_error'
    try:
        text = raw.decode('cp1252')
        stage = 'strict_html_error'
        reader = _Reader()
        reader.feed(text)
        reader.close()
        stage = 'strict_closure_error'
        if any(v is not None for v in (reader._table, reader._row, reader._cell)):
            raise ValueError
        stage = 'strict_census_error'
        counts = result.copy()
        _census(reader, counts)
        return counts
    except Exception:
        # Legacy exceptions may contain a private cell. Discard partial results.
        result[stage] = True
    try:
        result.update(_recover(raw))
        if result['strict_decode_error']:
            result.update(_locate(raw, result))
            result['localization_ok'] = True
    except Exception:
        pass
    return result
