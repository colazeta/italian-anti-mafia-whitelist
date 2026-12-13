"""Generate only bounded aggregate evidence from a complete national rehearsal."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
import subprocess

from white_list_archive.publishing.frozen_release import configuration_sha256
from .reuse_profile import profile_reuse, validate_profile

PURPOSE = 'historical_research_and_civic_monitoring'
REQUESTS = Path('data/publication/reuse_requests')
TRIALS = Path('data/publication/archive_trials')
SECTIONS = tuple('I II III IV V VI VII VIII IX X'.split())
PAIR = {'taranto-listed', 'taranto-applicants'}
MIN_GROUP = 10


def requested_rechecks(previous, head):
    """Allow a new assessment of an existing trial without rewriting its historical pins."""
    if not all(re.fullmatch('[a-f0-9]{40}', ref) for ref in (previous, head)):
        raise ValueError('Missing revision for assessment')
    out = subprocess.check_output(['git', 'diff', '--name-only', '--no-renames',
                                   '--diff-filter=AM', '-z', previous, head, '--', str(REQUESTS)+'/'])
    return [pinned_trial(Path(name.decode())) for name in out.split(b'\x00') if name]


def pinned_trial(request):
    if (request.parent != REQUESTS or request.is_symlink()
            or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,100}\.json', request.name)):
        raise ValueError('Invalid assessment path')
    path = TRIALS/request.name
    if not path.is_file() or path.is_symlink():
        raise ValueError('Missing tracked trial')
    expected = dict(schema_version=1, trial_sha256=configuration_sha256(json.loads(path.read_bytes())),
                    purpose=PURPOSE)
    if configuration_sha256(json.loads(request.read_bytes())) != configuration_sha256(expected):
        raise ValueError('Assessment does not match the reviewed edition and purpose')
    return path


def section_totals(rows):
    """One marginal across both pages. No combinations, dates, locators or identifiers."""
    counts = Counter()
    for row in rows:
        values = row['requested_activities']
        if (type(values) is not list or not values or len(set(values)) != len(values)
                or not all(v in {'Sezione '+s for s in SECTIONS} for v in values)):
            raise ValueError('Unrecognised section projection')
        counts.update(values)
    size = len(rows)
    # Omit exact counts for small groups AND small complements. A single
    # non-additive marginal still needs a review before public reuse.
    return {s: n if MIN_GROUP <= n <= size-MIN_GROUP else None
            for s in SECTIONS for n in [counts['Sezione '+s]]}


def build_evidence(registry, request):
    changes = request['changes']
    profile = profile_reuse(registry, changes)
    validate_profile(profile, changes)
    result = dict(schema_version=1, purpose=PURPOSE, profile=profile, sections=None)
    if set(changes) == PAIR and all(s['reference_date'] == '2026-12-11' for s in changes.values()):
        rows = [r for r in registry['records'] if r['source_key'] in PAIR]
        if len(rows) != profile['rows']:
            raise ValueError('Incomplete section denominator')
        result['sections'] = section_totals(rows)
    return result


def validate_evidence(result, changes):
    if (set(result) != {'schema_version','purpose','profile','sections'}
            or type(result['schema_version']) is not int or result['schema_version'] != 1
            or result['purpose'] != PURPOSE):
        raise ValueError('Invalid aggregate assessment')
    validate_profile(result['profile'], changes)
    sections = result['sections']
    if set(changes) == PAIR and all(s['reference_date'] == '2026-12-11' for s in changes.values()):
        if (type(sections) is not dict or set(sections) != set(SECTIONS)
                or any(n is not None and (type(n) is not int or not MIN_GROUP <= n <= result['profile']['rows']-MIN_GROUP)
                       for n in sections.values())):
            raise ValueError('Invalid aggregate section disclosure')
    elif sections is not None:
        raise ValueError('Unreviewed section definition')
