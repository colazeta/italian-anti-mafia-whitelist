"""Research view for an authorised process with evidence-store access.

Run from repository root with scripts on sys.path. Never attach this module to
Pages. No HTTP handler, export, logs, new credentials or public job outputs.
"""
from contextlib import redirect_stderr, redirect_stdout
import json
import logging
import os

from white_list_archive.publishing import presences
from company_index import SELECTOR, reviews, snapshot
from replay_companies import _verified_pair


# Exact post-conflict public projection verified by Pages job 157125126269.
# Renew this pin after corporate releases. Never fall back to quarantined data.
ADMITTED = {'bytes': 7704566, 'sha256': '3462438304358dff10489e98e68e977efa603167a095c299d1f10c5f79921cd3'}


def _partial_rows(series):
    from company_index import public_positions
    body = snapshot.download(snapshot.PAGES_URL+'data/companies.json', ADMITTED['bytes'])
    snapshot.verify(body, ADMITTED, 'approved corporate positions')
    positions = public_positions({'series': [series]}, json.loads(body))
    rows = positions[series['source_key']]
    if len(rows) != series['presences']:
        raise ValueError
    return [dict(row, **series) for row in rows]


def _read(source_key, historical):
    folder = SELECTOR.parent
    national = json.loads(presences.exports(folder)['presenze.json'])
    series = next(s for s in national['series'] if s['source_key'] == source_key)
    if series.get('coverage') == 'documentary_only':
        # Already approved corporate subsets remain independently
        # available. The newly counted documentary residual has no row access.
        from white_list_archive.publishing.documentary_depth import ORISTANO_COUNTS, oristano_source
        if source_key in ORISTANO_COUNTS and series == oristano_source(source_key):
            return _partial_rows(dict(series, coverage='corporate_only', presences=ORISTANO_COUNTS[source_key][3]))
        from white_list_archive.publishing.documentary_depth import VENEZIA_COUNTS, venezia_source
        if source_key in VENEZIA_COUNTS and series == venezia_source(source_key):
            return _partial_rows(dict(series, coverage='corporate_only', presences=VENEZIA_COUNTS[source_key][3]))
        raise ValueError('Original required for this partial observation')
    if series.get('coverage') == 'corporate_only':
        return _partial_rows(series)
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
