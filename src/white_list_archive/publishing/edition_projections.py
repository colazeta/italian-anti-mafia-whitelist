"""One edition per build. Candidate rows and identifier indexes stay in memory."""
import csv
import io
import json
from collections import Counter
from dataclasses import dataclass

from . import minimal_positions, presences


def read_exports(files):
    """Independently read back both encodings, including source provenance."""
    national = json.loads(files['presenze.json'])
    reader = csv.DictReader(io.StringIO(files['presenze.csv'].decode(), newline=''))
    fields = (*presences.FIELDS, 'coverage', 'date_basis', 'source_url', 'sha256', 'digest_basis')
    if reader.fieldnames != list(fields):
        raise ValueError('Unexpected presence columns')
    seen = set()
    for parsed, series in zip(reader, national['series'], strict=True):
        expected = {'coverage': 'national', **series}
        key = series['source_key']
        if key in seen or parsed != {k: str(expected.get(k, '')) for k in fields}:
            raise ValueError('Inconsistent presence exports')
        seen.add(key)
    if sum(s['presences'] for s in national['series']) != national['total']:
        raise ValueError('Inconsistent presence total')
    return national


def identifier_index(projection):
    """Index observation locations, preserving repeated identifiers across roles."""
    locations = {}
    seen = set()
    for group in projection['series']:
        key = group['key']
        if key in seen:
            raise ValueError('Duplicate company series')
        seen.add(key)
        for offset, row in enumerate(group['rows']):
            if row["identifier"]:
                locations.setdefault(row['identifier'], []).append((key, offset))
    return locations


@dataclass(repr=False)
class PrivateBuild:
    national: dict
    corporate: dict
    identifiers: dict
    residual: dict
    exports: dict


def candidate(pin, trial, registry, *, project):
    """Only for a verified private registry. Never read or move the live selector."""
    pin.verify(trial)
    changes = trial['changes']
    files = presences.preview(presences.encode(registry))
    national = read_exports(files)
    keys = {row['source_key'] for row in national['series']}
    if keys != set(changes):
        raise ValueError('Candidate source mismatch')
    statuses = {}
    for series in national['series']:
        key = series['source_key']
        change = changes[key]
        if (series['reference_date'] != change['reference_date']
                or series['presences'] != change['count']):
            raise ValueError('Candidate edition mismatch')
        statuses[key] = Counter(change['statuses'])
    observed = {k: Counter() for k in keys}
    for row in registry['records']:
        observed[row['source_key']][row['source_status']] += 1
    if observed != statuses:
        raise ValueError('Candidate status mismatch')
    # project also binds parser, source digest and ordered records to each change.
    corporate = project(registry, changes)
    identifiers = identifier_index(corporate)
    residual = json.loads(minimal_positions.partition(national, corporate, statuses))
    if sum(map(len, identifiers.values())) != residual['corporate']:
        raise ValueError('Candidate identifier balance')
    return PrivateBuild(national, corporate, identifiers, residual, files)
