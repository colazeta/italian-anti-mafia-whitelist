"""Research view for an authorised process with evidence-store access.

Run from repository root with scripts on sys.path. Never attach this module to
Pages. No HTTP handler, export, logs, new credentials or public job outputs.
"""
from contextlib import redirect_stderr, redirect_stdout
import json
import logging
import os

from white_list_archive.publishing import documentary_depth as depth, presences
from white_list_archive.publishing.official_names import FIELDS
from company_index import SELECTOR, checked, encode, public_positions, reviews, savona_supplement, snapshot
from replay_companies import _verified_pair


def _partial_pair(key):
    # The national artifact's identity grants no new per-series access.
    for pair in ((depth.ORISTANO_COUNTS, depth.oristano_source, depth.ORISTANO_INDEX_SHA),
                 (depth.VENEZIA_COUNTS, depth.venezia_source, depth.VENEZIA_INDEX_SHA)):
        if key in pair[0]:
            return pair
    raise ValueError('Original required for this partial observation')


def _original(row):
    """Undo only same-edition name completions on a copy for the original pair digest."""
    if 'source_name' in row:
        if (row['name'] != row['source_name'] or row['annotation']
                or row['abbreviation'] or row['single_member']):
            raise ValueError('Unsupported name metadata')
        return dict({k: v for k, v in row.items() if k not in FIELDS}, name='')
    if row.get('edition_literal') is True:
        return dict({k: v for k, v in row.items() if k != 'edition_literal'}, name='')
    return row


def _partial_rows(series):
    key = series['source_key']
    limits, source, digest = _partial_pair(key)
    pins = reviews()
    release = savona_supplement(pins)
    if release is None or digest not in pins:
        raise ValueError('Missing approved corporate release')
    # Reproduce the exact national selection bound to this derivative. Keep
    # documentary totals intact for the per-role checks in public_positions.
    documents = [s for s in release.selection()['series'] if s['source_key'] in limits]
    if (len(documents) != len(limits) or {s['source_key']: s for s in documents} != {k: source(k) for k in limits}
            or series != dict(source(key), coverage='corporate_only', presences=limits[key][3])):
        raise ValueError('Different documentary selection')
    body = snapshot.download(snapshot.PAGES_URL + 'data/companies.json', release.result['bytes'])
    snapshot.verify(body, release.result, 'approved corporate positions')
    index = json.loads(body)
    pair = dict(index, series=[g for g in index['series'] if g['key'] in limits])
    positions = public_positions({'series': documents}, pair)
    if set(positions) != set(limits) or any(len(positions[k]) != limits[k][3] for k in limits):
        raise ValueError('Incomplete corporate pair')
    original = [dict(g, rows=sorted(map(_original, g['rows']), key=encode)) for g in pair['series']]
    checked(encode(dict(pair, series=original)), *pins[digest])
    # Preserve the approved current name, order and multiplicity. Return
    # only the original row fields and the selected series metadata.
    return [dict(_original(row), name=row['name'], **series) for row in positions[key]]


def _read(source_key, historical):
    folder = SELECTOR.parent
    national = json.loads(presences.exports(folder)['presenze.json'])
    series = next(s for s in national['series'] if s['source_key'] == source_key)
    if series.get('coverage') in ('documentary_only', 'corporate_only'):
        # Already approved corporate subsets remain independently
        # available. The newly counted documentary residual has no row access.
        limits, source, _ = _partial_pair(source_key)
        if series != source(source_key):
            raise ValueError('Different documentary source')
        return _partial_rows(dict(series, coverage='corporate_only', presences=limits[source_key][3]))
    selected = {}
    for stem, pin in presences.SELECTION.items():
        trial = json.loads((folder/'archive_trials'/(stem+'.json')).read_bytes())
        if presences.fingerprint(trial) != pin:
            raise ValueError
        for key in trial['changes']:
            selected[key] = (stem, pin)
    if source_key in selected:
        stem, digest = selected[source_key]
        matches = [(p, pin) for p, pin in reviews().values()
                   if p.stem == stem and pin['trial_sha256'] == digest]
        (path, pin), = matches
        registry, _ = _verified_pair(path, pin)
    else:
        body = historical.read_bytes()
        manifest = json.loads(SELECTOR.read_bytes())
        snapshot.verify(body, manifest['files']['registry.json'], 'registry.json')
        registry = json.loads(body)
    rows = [r for r in registry['records'] if r['source_key'] == source_key]
    if len(rows) != series['presences'] or any(
            row[k] != series[k] for row in rows
            for k in ('authority_key','register_key','population_scope','reference_date')):
        raise ValueError
    return rows


def research_series(source_key, historical=None):
    """Return one selected series in memory. Use only in an isolated private process."""
    previous = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, 'w') as sink, redirect_stdout(sink), redirect_stderr(sink):
            return _read(source_key, historical)
    except (Exception, SystemExit):
        pass
    finally:
        logging.disable(previous)
    raise ValueError('Selected research edition unavailable')


def research_office_candidates(source_key, matcher, historical=None):
    """Pair each selected observation with an optional private Istat candidate.

    Pass a verified OfficeMatcher. Preserve the original records and their
    multiplicity. A minimised projection without an address remains blank.
    """
    rows = research_series(source_key, historical)
    return [
        (row, matcher.match(row.get("registered_office", ""), country_code=row.get("source_country_code", "")))
        for row in rows
    ]
