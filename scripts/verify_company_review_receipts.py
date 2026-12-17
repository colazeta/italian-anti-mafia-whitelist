"""Reproduce the factual corporate worksheet before a reviewed asset is distributed."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys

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


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit('Specify changed aggregate review receipts')
    for item in sys.argv[1:]:
        verify(Path(item))
    print('Exact company worksheets verified:', len(sys.argv)-1)
