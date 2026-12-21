"""Reproduce an independently approved corporate derivative in the protected job.

The caller authenticates the separate distribution decision. A trial alone never
grants that authority. Nothing from the original registry is staged for upload.
"""
from contextlib import redirect_stderr, redirect_stdout
import json
import logging
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from white_list_archive.acquisition import archive_delivery as delivery
from white_list_archive.acquisition.recover_reviewed_manifest import read_private
from white_list_archive.publishing import companies
from white_list_archive.publishing.frozen_release import configuration_sha256
from white_list_archive.publishing.public_national_build import _build_registry_from_selected_inputs
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

FILTER = Path('src/white_list_archive/publishing/companies.py')


def _tracked(path, revision):
    if path.is_symlink() or path.resolve() != Path.cwd() / path:
        raise ValueError('Invalid tracked path')
    raw = path.read_bytes()
    for ref in (revision, 'HEAD'):
        tracked = subprocess.check_output(['git', 'cat-file', 'blob', f'{ref}:{path}'],
                                          stderr=subprocess.DEVNULL)
        if raw != tracked:
            raise ValueError('Changed input')
    return raw


def _verified_pair(path, pin):
    if not delivery.TRIAL.fullmatch(str(path)):
        raise ValueError('Invalid trial path')
    revision = delivery._revision(pin['trial_revision'], 'HEAD')
    trial = json.loads(_tracked(path, revision))
    if (configuration_sha256(trial) != pin['trial_sha256']
            or companies.digest(_tracked(FILTER, revision)) != pin['filter_sha256']
            or type(pin['corporate_projection']) is not dict):
        raise ValueError('Unbound corporate decision')

    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config), config)
    with TemporaryDirectory(prefix='private-company-replay-') as temporary:
        root = Path(temporary)
        private = root / 'private'
        private.mkdir()
        receipt = delivery.recover_archive(path, private, store, trial_only=True)
        digest = receipt['private_manifest_sha256']
        if not re.fullmatch('[a-f0-9]{64}', digest):
            raise ValueError('Invalid private manifest identity')
        # On retries the immutable pointer can refer to an earlier clock time.
        # Consume the exact retained manifest rather than the local working copy.
        raw = read_private(store, f'operations/v1/reviewed-replay/manifests/{digest}.json', 2_000_000)
        if companies.digest(raw) != digest or receipt['completion']['trial_sha256'] != pin['trial_sha256']:
            raise ValueError('Private readback mismatch')
        marker = {'archive_delivery': {'trial_file': str(path), 'trial_revision': revision}}
        delivery._check_trial_receipt(marker, trial, json.loads(raw), store)
        manifest = root / 'verified.json'
        manifest.write_bytes(raw)
        work = root / 'work'
        work.mkdir()
        registry = _build_registry_from_selected_inputs(
            trial['config'], work, manifest, runtime_code_revision=receipt['code_revision'],
            require_archived_changes=True)
        projected = companies.project(registry, trial['changes'])
        # Canonical bytes also distinguish JSON true from 1, and 1.0 from 1.
        if companies.encode(companies.summary(projected)) != companies.encode(pin['corporate_projection']):
            raise ValueError('Corporate projection drift')
        return registry, projected


def _replay(path, pin):
    return companies.encode(_verified_pair(path, pin)[1])


def replay(path: Path, pin: dict) -> bytes:
    """Return only the checked public bytes. Suppress private parser/provider diagnostics."""
    previous = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, 'w') as sink, redirect_stdout(sink), redirect_stderr(sink):
            return _replay(path, pin)
    except (Exception, SystemExit):
        # Raise outside the handler so a caller cannot accidentally log the
        # underlying exception chain (which may contain an original row).
        pass
    finally:
        logging.disable(previous)
    raise ValueError('Protected corporate replay failed')
