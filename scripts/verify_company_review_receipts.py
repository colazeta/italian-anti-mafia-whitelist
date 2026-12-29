"""Reproduce the factual corporate worksheet before a reviewed asset is distributed."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import subprocess

from company_review import digest, worksheet

ROOT = Path('docs/publication/societa')
FIELDS = {'code_revision', 'trial_sha256', 'reuse_sha256', 'private_trial_verified',
          'private_readback', 'approved', 'publications', 'hosted_database_used',
          'records', 'sources', 'corporate_projection', 'reuse_evidence'}


def verify_decision(stem, result, document, decision):
    # The coordinator authenticates the protected run and the controller's scope.
    # This gate reproduces the exact existing generator, including Git ancestry
    # and both blob checks. It does not grant authority for distribution.
    draft, pin = worksheet(stem, result, decision['verification_url'])
    factual = draft.encode()
    if not document.startswith(factual) or not document[len(factual):].strip():
        raise ValueError('Missing or changed factual company worksheet')
    expected = dict(pin, decision='company_index_only', review_sha256=digest(document))
    if decision != expected:
        raise ValueError('Company decision differs from verified worksheet')


def verify(path):
    path = Path(path)
    if (path.parent != ROOT/'review_receipts' or path.suffix != '.json'
            or not re.fullmatch('[a-z0-9][a-z0-9_-]{0,100}', path.stem)
            or path.is_symlink() or path.parent.is_symlink()):
        raise ValueError('Untrusted company review receipt')
    result = json.loads(path.read_bytes())
    if type(result) is not dict or set(result) != FIELDS:
        raise ValueError('Unexpected receipt fields')
    edition = ROOT/'editions'/path.name
    if edition.is_symlink() or edition.with_suffix('.md').is_symlink():
        raise ValueError('Untrusted company decision')
    verify_decision(path.stem, result, edition.with_suffix('.md').read_bytes(),
                    json.loads(edition.read_bytes()))
    if path.stem == "savona-2026-12-23":
        from company_index import reviews, savona_supplement
        from company_review import at_revision
        supplement = savona_supplement(reviews())
        if supplement:
            at_revision(Path("scripts/savona_national_review.py"), supplement.revision)


def affected_receipts(previous_revision):
    """Include decision-only changes; never remove a retained aggregate receipt."""
    if not re.fullmatch('[a-f0-9]{40}', previous_revision):
        raise ValueError('Untrusted comparison revision')
    subprocess.run(['git', 'cat-file', '-e', previous_revision+'^{commit}'], check=True)
    raw = subprocess.check_output(['git', 'diff', '--name-only', '--no-renames', '-z',
                                   previous_revision, 'HEAD', '--',
                                   str(ROOT/'review_receipts'), str(ROOT/'editions'), str(ROOT/'supplements')])
    changed = {Path(p) for p in raw.decode().split('\0') if p}
    stems = set()
    for path in changed:
        if (path.parent not in (ROOT/'editions', ROOT/'review_receipts', ROOT/'supplements')
                or (path.parent == ROOT/'supplements' and path.stem != "savona-2026-12-23")
                or path.suffix not in ('.md', '.json')
                or (path.parent == ROOT/'review_receipts' and path.suffix != '.json')
                or not re.fullmatch('[a-z0-9][a-z0-9_-]{0,100}', path.stem)):
            raise ValueError('Unexpected company review path')
        stems.add(path.stem)
    receipts = []
    for stem in sorted(stems):
        path = ROOT/'review_receipts'/(stem+'.json')
        prior = subprocess.run(['git', 'cat-file', '-e', previous_revision+':'+str(path)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        present = path.exists() or path.is_symlink()
        if prior and not present:
            raise ValueError('Retain the aggregate review receipt')
        if not present:
            continue
        if not path.is_file() or path.is_symlink():
            raise ValueError('Untrusted company review receipt')
        edition = ROOT/'editions'/path.name
        active = (edition.exists() or edition.is_symlink()
                  or edition.with_suffix('.md').exists() or edition.with_suffix('.md').is_symlink())
        if active:
            receipts.append(path)
        elif path in changed:
            raise ValueError('Do not change a historical company review receipt')
    return receipts


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--affected':
        for item in affected_receipts(sys.argv[2]):
            print(item)
        raise SystemExit(0)
    if len(sys.argv) < 2:
        raise SystemExit('Specify changed aggregate review receipts')
    for item in sys.argv[1:]:
        verify(Path(item))
    print('Exact company worksheets verified:', len(sys.argv)-1)
