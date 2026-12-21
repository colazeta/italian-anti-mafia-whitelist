"""Aggregate-only accounting. Never issue an approval or a company record."""
from datetime import date

LOCAL = {'unclassified_data', 'unclassified_text', 'unclassified_page'}


def dates(*, edition=None, publication=None, first_observed=None, last_verified=None):
    values = dict(edition_date=edition, publication_date=publication,
                  first_observed_at=first_observed, last_verified_at=last_verified)
    for value in values.values():
        if value is not None and date.fromisoformat(value).isoformat() != value:
            raise ValueError('Invalid day')
    if first_observed and last_verified and first_observed > last_verified:
        raise ValueError('Observation order')
    return values


def reconcile(*, slots, parsed, excluded, exceptions, flags, pages, chronology):
    """Count physical grid slots once. Tableless pages have a separate denominator."""
    if any(type(n) is not int or n < 0 for n in (slots, parsed, excluded, pages, *flags.values())):
        raise ValueError('Invalid count')
    if not pages or not slots or not parsed or not flags or set(flags) - LOCAL:
        raise ValueError('Structural hold')
    positions = set()
    seen = {key: 0 for key in flags}
    for page, row, reason in exceptions:
        if (type(page) is not int or type(row) is not int or not 1 <= page <= pages
                or not 0 <= row <= slots or (page, row) in positions
                or reason not in seen or (row == 0) != (reason == 'unclassified_page')):
            raise ValueError('Unbound exception')
        positions.add((page, row))
        seen[reason] += 1
    pending = sum(row > 0 for _, row in positions)
    if not positions or seen != dict(flags) or slots != parsed + excluded + pending:
        raise ValueError('Incomplete accounting')
    return dict(unit='physical_grid_row', slots=slots, parsed=parsed,
                non_record_slots=excluded, quarantined_rows=pending,
                quarantined_pages=len(positions)-pending, reasons=seen,
                chronology=dates(**chronology), aggregate='partial_review',
                companies='hold', register='hold', distribution=False)


def document_only(results, expected):
    """Only summarise one complete, verified partition set. No population inference."""
    if (not expected or len(results) != len(expected)
            or {(r['section'], r['attachment_sha256']) for r in results} != set(expected)
            or len(set(expected)) != len(expected)):
        raise ValueError('Partition mismatch')
    totals = dict(pages=0, pages_with_tables=0, physical_table_row_slots=0)
    for record in results:
        profile = record.get('geometry', {})
        if (profile.get('state') != 'geometry_only'
                or any(type(profile.get(k)) is not int or profile[k] < 0 for k in totals)
                or not 0 < profile['pages_with_tables'] <= profile['pages']
                or profile['physical_table_row_slots'] < profile['pages_with_tables']):
            raise ValueError('Incomplete geometry')
        for key in totals:
            totals[key] += profile[key]
    return dict(**totals, documents=len(results), chronology=dates(),
                aggregate='document_only', companies='hold', register='hold',
                distribution=False)
