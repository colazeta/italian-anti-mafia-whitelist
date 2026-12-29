"""Read-only comparison of four long PDF series in 52418353699-1.

Only the original, successful role assignment from that frozen census is
replayed. No parser, date, delivery or binding follows from this report.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys


CODE = '54a71d990c16b906820cd45e1543377e48ea77cc'
STATE = '2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a'
# Existing reviewed cohort file and whole-pair edition key. Keep the companion
# role bound even where only the listed PDF needs a longer comparison.
PAIRS = {
    'viterbo': ('2026-12-21', '682f7232c56ecafb43bc0fe2fc2a0b5dc3741461c198175e0ce2e8f54e2c3b53'),
    'perugia': ('2026-12-22', 'efafc52875696dcabb8e50d4d3a09d9bc22b4a8396e25d2f9550d37e64af83c1'),
    'barletta-andria-trani': ('2026-12-25', 'b43900a2d4d45156babe82c65a08ead71db94e96b6091a1376c6b32e80ca370b'),
}
# Prior parser page count, prior/candidate sizes and content digests.
PINS = {
    'viterbo-listed': (237, 684901, 736229,
        'ee6bdb1f9020689ae4e24d91397cdf07e7bf17999a85f4f2620eb127541f2e78',
        '8656155fd3c1b0ca25cea44fe211a776518ee7f6473f29dd19fabbfe5e1f3fbb'),
    'perugia-listed': (225, 2291838, 2213800,
        'd8dd83ac23e8fd1fa3b3913423d0b08ff5b1bc12a964738d4ff1a8499fa274f8',
        'd0a8b71f5684d1123f9e04a80abed46d112ca17e5b53c8a91a08436ea92b66ad'),
    'perugia-applicants': (187, 1925053, 1878756,
        'c049e8ec3d94f3a87ec7e6749cdd5f88b769c318156d38a51bba07b777762e77',
        '3c7e9ef9e52ffbeffdc0fc6585cd5b6779a491477fa6ad0fcc221d768e1a3584'),
    'barletta-andria-trani-listed': (211, 1949183, 2008878,
        'd3c0e61942cbdefd03cfa7d99f71b2abbfc430f25ff86b8693d44ef14de07e13',
        '29d75851500456d61d32a6714402161b1c450df240eb010814e02ff1cb1cf5d4'),
}
MAX_PAGES = 300
SAFE_ENV = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C.UTF-8'}


def _inputs(owner, pair, snapshot, batch):
    from edition_pipeline import edition_key
    from white_list_archive.acquisition import archive_selection, population_scope, rotating_coverage as rotation
    from white_list_archive.acquisition.capture_bindings import _official

    _, version = PAIRS[owner]
    row, = [v for v in batch['editions'] if v['authority'] == owner
            and edition_key(owner, v['register'], v['originals']) == version]
    when = rotation.transform._capture_timestamp_utc(snapshot['checked_at'])
    if (row['register'] != owner + '-ordinary' or population_scope.needs_review(row['originals'])
            or len(pair) != 2 or {s['population_scope'] for s in pair} != {'listed', 'applicant'}
            or snapshot['authority_key'] != owner or snapshot['population_mapping_reviewed'] is not True
            or not when or snapshot['last_successful_check_at'] != snapshot['checked_at']
            or snapshot['status'] not in {'changed', 'unchanged', 'baseline'}
            or snapshot['mode'] != 'capture' or snapshot['errors'] or snapshot['pending_urls'] or snapshot['pending_queue']):
        raise ValueError('Incomplete frozen pair')
    ids, inputs = set(), {}
    for source in pair:
        role, key = source['population_scope'], source['source_key']
        sha = row['originals'][role]
        old = source['resource_url']
        new, = [u for u in snapshot['discovered_documents'] if u in snapshot['captured_urls']
                and snapshot['resources'][u]['sha256'] == sha]
        page = rotation._entry(snapshot, source['source_page_url'], 'landing', when)
        previous = archive_selection._indexed_capture(snapshot, key, source, source['reference_date'])
        candidate = rotation._entry(snapshot, new, 'candidate', when)
        prior = snapshot['resources'][old]
        if (not page or not candidate or source['authority_key'] != owner or source.get('resources')
                or not all(_official(url) for url in (old, new, source['source_page_url']))
                or source['register_key'] != row['register']
                or key != owner + ('-listed' if role == 'listed' else '-applicants')
                or old == new or prior['role'] != 'source' or prior['source_keys'] != [key]
                or prior['resolved_url'] != old or prior['last_checked_at'] != snapshot['checked_at']
                or prior['sha256'] != source['sha256'] or prior['archived_sha256'] != source['sha256']
                or prior['byte_size'] != previous['byte_size']
                or old not in snapshot['captured_urls'] or prior['capture_ids'] != [previous['capture_id']]
                or not when <= rotation.transform._capture_timestamp_utc(previous['captured_at']) <= when + rotation.BUDGET
                or snapshot['resources'][new]['resolved_url'] != new or snapshot['resources'][new]['source_keys']
                or any(s['reference_date'] is not None or s['content_type'].split(';')[0] != 'application/pdf'
                       for s in (previous, candidate['state']))):
            raise ValueError('Unbound input')
        ids.update((previous['capture_id'], candidate['state']['capture_id']))
        if key in PINS:
            if PINS[key][1:] != (previous['byte_size'], candidate['state']['byte_size'], previous['sha256'], sha):
                raise ValueError('Unexpected originals')
            inputs[key] = (dict(url=old, state=previous), candidate)
    if len(ids) != 4 or set(inputs) != {k for k in PINS if k.rsplit('-', 1)[0] == owner}:
        raise ValueError('Ambiguous pair')
    return inputs


def frozen_inputs():
    from review_quarantines_914 import read
    pilot = read(CODE, 'data/publication/multi_prefecture_pilot.json')
    state = read(STATE, 'state.json')
    if state['schema_version'] != 1:
        raise ValueError('Invalid frozen index')
    choices = {}
    for owner, (day, _) in PAIRS.items():
        try:
            batch = read(CODE, 'docs/operations/edition-cohorts/' + day + '.json')
            pair = [s for s in pilot['sources'] if s['authority_key'] == owner]
            choices.update(_inputs(owner, pair, state['robots'][owner], batch))
        except (ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
            continue  # The missing pair remains explicitly unverified in run().
    return choices


def _check_bytes(key, old, new):
    pages, a, b, left, right = PINS[key]
    if (not 180 < pages <= MAX_PAGES or not old.startswith(b'%PDF-') or not new.startswith(b'%PDF-')
            or max(a, b) > 2_500_000 or (len(old), len(new)) != (a, b)
            or hashlib.sha256(old).hexdigest() != left or hashlib.sha256(new).hexdigest() != right):
        raise ValueError('Unreviewed comparison')


def _poppler(raw):
    process = subprocess.run(['pdftotext', '-layout', '-enc', 'UTF-8', '-', '-'], input=raw,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=SAFE_ENV, timeout=12, check=True)
    if len(process.stdout) > 20_000_000 or not process.stdout.endswith(b'\f'):
        raise ValueError('Incomplete PDF read')
    return [s.splitlines() for s in process.stdout[:-1].decode('utf-8').split('\f')]


def _scan(raw):
    from white_list_archive.acquisition import replacement_evidence as reader
    primary = list(reader._pages(raw, 'pdf', max_pages=MAX_PAGES))
    left = reader._scan(primary)
    other = _poppler(raw)
    if len(primary) != len(other) or not 1 <= len(primary) <= MAX_PAGES:
        raise ValueError('Page count mismatch')
    right = reader._scan(other)
    # Agreement on a changed token count alone is insufficient. Verify the
    # full multiset per page, including repetitions, without returning tokens.
    def tokens(lines):
        return Counter(token for line in lines for token in reader.TOKEN.findall(line))
    held = sum(not any(s.strip() for s in a) or not any(s.strip() for s in b) or tokens(a) != tokens(b)
               for a, b in zip(primary, other, strict=True))
    return left, right, len(primary), held


def _measure(key, old, new):
    from white_list_archive.acquisition import replacement_evidence as reader
    _check_bytes(key, old, new)
    a, b, prior_pages, prior_held = _scan(old)
    if prior_pages != PINS[key][0]:
        raise ValueError('Selected layout changed')
    x, y, pages, held = _scan(new)
    left, right = reader._compare(a, x), reader._compare(b, y)
    comparison = left['comparison']
    if held or prior_held or comparison != right['comparison']:
        comparison = 'unverified'
    # A margin clue still needs the exact official link label and a date review.
    # No date, record or excerpt leaves the worker.
    return dict(prior_pages=prior_pages, candidate_pages=pages, prior_held_pages=prior_held,
                candidate_held_pages=held, comparison=comparison,
                margin_review=left['margin'] is not None or right['margin'] is not None)


def _child(key):
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (24, 24))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    _, a, b, _, _ = PINS[key]
    data = sys.stdin.buffer.read(a + b + 1)
    print(json.dumps(_measure(key, data[:a], data[a:])))


def compare(key, old, new):
    from white_list_archive.acquisition import replacement_evidence as reader
    _check_bytes(key, old, new)
    done = subprocess.run([sys.executable, '-I', str(Path(__file__).resolve()), key], input=old + new,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=SAFE_ENV, timeout=48, check=True)
    out = json.loads(done.stdout)
    fields = {'prior_pages', 'candidate_pages', 'prior_held_pages', 'candidate_held_pages'}
    if (not isinstance(out, dict) or set(out) != fields | {'comparison', 'margin_review'}
            or any(type(out[k]) is not int for k in fields) or out['prior_pages'] != PINS[key][0]
            or type(out['margin_review']) is not bool or out['comparison'] not in reader.COMPARISONS
            or any(not 0 <= out[side + '_held_pages'] <= out[side + '_pages'] <= MAX_PAGES
                   or out[side + '_pages'] == 0 for side in ('prior', 'candidate'))
            or (out['prior_held_pages'] + out['candidate_held_pages'] and out['comparison'] != 'unverified')):
        raise ValueError('Invalid aggregate')
    return out


def run(store):
    """Call only from an archive job on trusted main. No credentials in the child."""
    from white_list_archive.acquisition.paired_discovery import _verify
    inputs = frozen_inputs()
    results = {}
    for key in PINS:
        stage = 'index_unverified'
        try:
            prior, candidate = inputs[key]
            stage = 'prior_unverified'
            old, _ = _verify(store, prior)
            stage = 'candidate_unverified'
            new, _ = _verify(store, candidate)
            stage = 'comparison_unverified'
            summary = compare(key, old, new)
            results[key] = dict(state=('reader_disagreement' if summary['comparison'] == 'unverified'
                                       else 'review_required'), **summary)
        except Exception:
            results[key] = dict(state=stage)
    return dict(scope='paired_edition_alignment', state_revision=STATE, results=results,
                completed_reads=sum('comparison' in r for r in results.values()),
                approvals=0, publications=0)


if __name__ == '__main__':
    try:
        _child(sys.argv[1])
    except Exception:
        raise SystemExit(1) from None
