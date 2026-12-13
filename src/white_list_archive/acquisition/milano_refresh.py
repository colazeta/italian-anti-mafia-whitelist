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
_PIN = (994496, '15538e78c56d9f79de96cc5eb76b3c9cd19b8b06a65cc69bc0b6dd9844c6a35e')
_FLAGS = ('identity_verified', 'read_ok', 'structure_verified', 'census_reconciled',
          'source_edition_approved', 'publication_approved')
_COUNTS = ('tables', 'physical_rows', 'sector_rows', 'blank_rows', 'header_errors',
           'width_errors', 'identity_errors', 'status_date_errors', 'reversed_dates',
           'observations', 'listed', 'renewal_update_in_progress', 'pending',
           'distinct_identifiers', 'duplicate_sections', 'conflicting_identifiers',
           'sector_repetitions', 'nonblank_notes', 'latest_listing_yyyymmdd',
           'latest_application_yyyymmdd', 'caption_date_candidates')
FIELDS = _FLAGS + _COUNTS


class _Reader(web._TableParser):
    """Reuse the legacy geometry and keep visible non-row dates separate."""

    def __init__(self):
        super().__init__()
        self.captions = []

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if self._colspan > 32:
            raise ValueError

    def handle_data(self, data):
        if self._row is None and not self.cdata_elem:
            self.captions.append(data)
        super().handle_data(data)


def _read(raw, result):
    reader = _Reader()
    reader.feed(raw.decode('cp1252'))
    reader.close()
    if any(v is not None for v in (reader._table, reader._row, reader._cell)):
        raise ValueError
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


def inspect(raw: bytes) -> dict[str, int | bool]:
    """Return only closed aggregate fields, including on malformed private input."""
    result = dict.fromkeys(_FLAGS, False) | dict.fromkeys(_COUNTS, 0)
    if type(raw) is not bytes or len(raw) != _PIN[0] or sha256(raw).hexdigest() != _PIN[1]:
        return result
    result['identity_verified'] = True
    try:
        counts = result.copy()
        _read(raw, counts)
        return counts
    except Exception:
        # Legacy exceptions may contain a private cell. Discard partial results.
        return result
