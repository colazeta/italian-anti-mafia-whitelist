"""Independent, paired comparison of the two undated regional PDFs. No release."""
from collections import Counter
from datetime import date
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from . import paired_discovery
from .archive_selection import _indexed_capture
from .auto_transform import _capture_timestamp_utc, _parser_revision

# Two distinct observations per original. Neither timestamp dates an edition.
PINS = {
    'aosta-listed': ('listed', 'aosta_listed', 'https://www.regione.vda.it/allegato.aspx?pk=84307',
                     '62856ecdccaf629c98090689361beb9992efa4e89a7337b990c190f883ef16ca', 558224,
                     '2026-12-17T11:04:09.550888+00:00', '2026-12-18T10:41:08.195276+00:00'),
    'aosta-applicants': ('applicant', 'aosta_applicants', 'https://www.regione.vda.it/allegato.aspx?pk=84309',
                         'f67e2d142cca4f0eb433d4543239c53c294f6b8dfd1507e760db4bd94165409c', 338320,
                         '2026-12-17T11:04:04.983855+00:00', '2026-12-18T10:41:05.140746+00:00'),
}


def _grid(pages, role):
    """Include blank and rejected rows outside the production parser's date filter."""
    from .verona_archive_preflight import row_shape_clues
    width, pos, dates = {'listed': (8, 3, (5, 6)), 'applicant': (13, 5, (9,))}[role]
    counts = Counter(pages=len(pages))
    if not 0 < len(pages) <= 200:
        raise ValueError('Page bounds')
    for page in pages:
        if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError('Geometry bounds')
        tables = page.find_tables()
        counts['tableless_pages'] += not tables
        for table in tables:
            counts['tables'] += 1
            for row in table.extract() or []:
                counts['physical_rows'] += 1
                counts['physical_cells'] += len(row)
                if counts['physical_rows'] > 12000 or counts['physical_cells'] > 140000:
                    raise ValueError('Grid bounds')
                shape = row_shape_clues(row)
                cells = [' '.join(str(v or '').split()) for v in row]
                if shape['empty_table_rows']:
                    counts['blank_rows'] += 1
                elif shape['header_like_rows'] and not any(re.search(r'\d', cell) for cell in cells):
                    counts['header_rows'] += 1
                elif len(row) != width:
                    counts['unexpected_width'] += 1
                elif not (cells[0] and cells[pos]):
                    counts['incomplete_identity'] += 1
                else:
                    try:
                        stamps = []
                        for i in dates:
                            d, m, y = re.fullmatch(r'(\d{1,2})[./](\d{1,2})[./](\d{4})', cells[i]).groups()
                            stamps.append(date(int(y), int(m), int(d)))
                    except (AttributeError, ValueError):
                        counts['invalid_calendar'] += 1
                        continue
                    counts['reversed_dates'] += stamps[-1] < stamps[0]
                    counts['dated_rows'] += 1
        page.close()
    return counts


def _profile(raw, source):
    import pdfplumber
    from ..publishing import public_national_registry as registry
    from ..publishing.public_contract import public_record
    from ..publishing.publication_handoff import records_digest
    with pdfplumber.open(BytesIO(raw)) as pdf:
        counts = _grid(pdf.pages, source['population_scope'])
    with TemporaryDirectory(prefix='regional-check-') as tmp:
        path = Path(tmp)/'attachment.pdf'
        path.write_bytes(raw)
        batch = registry._parse_source(path, source)
    rows = [public_record(r) for r in batch.records]
    n = len(rows)
    statuses = Counter(r['source_status'] for r in rows)
    rev = _parser_revision(batch, source['parser'])
    if (not n or rev != source['parser'] + '@1'
            or set(statuses) - {'listed', 'pending', 'renewal_update_in_progress', 'other_or_unknown',
                                'rejected_or_denied', 'cancellation_related'}
            or len({r['record_locator'] for r in rows}) != n
            or any(r['source_key'] != source['source_key'] or r['capture_sha256'] != source['sha256']
                   or r['reference_date'] != source['reference_date'] or not r['name'] for r in rows)):
        raise ValueError('Unexpected parser output')
    reconciled = (n == counts['dated_rows'] == batch.diagnostics['date_rows']
                  and counts['physical_rows'] == n + counts['header_rows'] + counts['blank_rows']
                  and not counts['tableless_pages'] and not counts['reversed_dates']
                  and batch.diagnostics['dropped_date_rows'] == 0)
    # Leave exceptional statuses and small categories out of the public job summary.
    suppress = bool(set(statuses) - {'listed', 'pending', 'renewal_update_in_progress'}
                    or min(statuses.values()) < 10)
    return dict(observed_on=source['reference_date'], source_sha256=source['sha256'],
                parser_revision=rev, physical=dict(counts), records=n,
                statuses={} if suppress else dict(statuses), status_review_required=suppress,
                reconciled=reconciled, semantic_sha256=registry._semantic_digest(batch.records),
                public_records_sha256=records_digest(rows))


def inspect(sources, robot, store):
    """Keep receipts private. Never credit one role if the other original failed."""
    private, profiles, ids = {}, {}, set()
    if set(sources) != set(PINS) or robot['authority_key'] != 'aosta':
        raise ValueError('Incomplete pair')
    for key, (role, parser, url, digest, size, prior, current) in PINS.items():
        src = sources[key]
        if (src['authority_key'] != 'aosta' or src['register_key'] != 'aosta-ordinary'
                or src['population_scope'] != role or src['source_key'] != key
                or src['parser'] != parser or src['resource_url'] != url):
            raise ValueError('Unbound source')
        day = _capture_timestamp_utc(current).date().isoformat()
        resource = robot['resources'][url]
        latest = _indexed_capture(robot, key, dict(src, sha256=digest), day)
        if (latest['captured_at'] != current or resource['sha256'] != digest
                or resource['resolved_url'] != url or day <= src['reference_date']):
            raise ValueError('Different current observation')
        private[key] = []
        previous = None
        for stamp in (prior, current):
            event, = [e for e in resource['capture_history'] if e['source_key'] == key and e['captured_at'] == stamp]
            if (event['capture_id'] in ids or event['sha256'] != digest or event['byte_size'] != size
                    or event['reference_date'] is not None or event['http_status'] != 200
                    or event['content_type'].split(';')[0].strip().lower() != 'application/pdf'):
                raise ValueError('Unexpected evidence')
            body, proof = paired_discovery._verify(store, dict(url=url, state=event))
            if (not body.startswith(b'%PDF-') or len(body) != size or sha256(body).hexdigest() != digest
                    or proof['sha256'] != digest or proof['byte_size'] != size
                    or proof['capture_id'] != event['capture_id'] or (previous is not None and previous != body)):
                raise ValueError('Original mismatch')
            ids.add(event['capture_id'])
            private[key].append(proof)
            previous = body
        profiles[key] = _profile(previous, dict(src, reference_date=day, sha256=digest))
    return private, dict(state='physical_review' if all(x['reconciled'] for x in profiles.values()) else 'hold',
                         receipts=len(ids), sources=profiles, official_edition_verified=False,
                         publication_approved=False)
