"""Private archive replay, deliberately independent of the analytics database."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

from .archive_selection import select_archive_inputs
from .archive_commit import commit_archive_review, read_archive_commit
from .recover_reviewed_manifest import retain_manifest
from white_list_archive.publishing.frozen_release import configuration_sha256
from white_list_archive.publishing.frozen_release_select import _head_revision, select_verified_release, write_new_release
from white_list_archive.publishing.public_national_build import _build_registry_from_selected_inputs


TRIAL = re.compile(r'data/publication/archive_trials/[a-z0-9][a-z0-9_-]{0,100}\.json')
BASE_FIELDS = {'changes', 'config', 'parser_versions'}


def _revision(value, ref):
    if not isinstance(value, str) or not re.fullmatch('[a-f0-9]{40}', value):
        raise ValueError('Missing immutable Git revision')
    subprocess.run(['git', 'merge-base', '--is-ancestor', value, ref], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return value


def frozen_state(revision):
    """The trusted robot branch is only a locator. Private receipts remain mandatory."""
    _revision(revision, 'refs/remotes/origin/robot-state')
    return json.loads(subprocess.check_output(['git', 'show', revision+':state.json'], stderr=subprocess.DEVNULL))


def reviewed_trial(request):
    """A later reviewed request may refer only to a successful exact trial."""
    delivery = request['archive_delivery']
    required = {'schema_version', 'robot_revision', 'trial_revision', 'trial_file', 'review_sha256'}
    if (set(delivery) not in (required, required | {'reuse_profile'})
            or type(delivery['schema_version']) is not int or delivery['schema_version'] != 1
            or not TRIAL.fullmatch(delivery['trial_file'])):
        raise ValueError('Invalid trial reference')
    revision = _revision(delivery['trial_revision'], 'HEAD')
    path = Path(delivery['trial_file'])
    frozen = subprocess.check_output(['git', 'show', revision+':'+str(path)], stderr=subprocess.DEVNULL)
    trial = json.loads(frozen)
    if (frozen != path.read_bytes() or set(trial) != BASE_FIELDS | {'trial', 'robot_revision'}
            or trial['robot_revision'] != delivery['robot_revision']
            or any(configuration_sha256(trial[k]) != configuration_sha256(request[k]) for k in BASE_FIELDS)):
        raise ValueError('Reviewed request differs from the private trial')
    validate_distribution(request, trial)
    return trial


def validate_distribution(request, trial):
    revision = request['archive_delivery']['trial_revision']
    # The reviewed document, unlike a successful build, records the decision.
    doc = request['publication']['review_document']
    if (not re.fullmatch(r'docs/sources/[A-Za-z0-9_-]+\.md', doc)
            or doc == trial['trial']['review_document']):
        raise ValueError('Separate finite distribution assessment required')
    raw = Path(doc).read_bytes()
    if hashlib.sha256(raw).hexdigest() != request['archive_delivery']['review_sha256']:
        raise ValueError('Changed distribution decision')
    approval = raw.decode('utf-8')
    marker = request['archive_delivery']
    if ('reuse_profile' in marker or doc.startswith('docs/sources/auto-reuse-')
            or any(line.strip().startswith('auto.review_') for line in approval.splitlines())):
        from .reuse_sheet import recheck
        if 'reuse_profile' not in marker or not doc.startswith('docs/sources/auto-reuse-'):
            raise ValueError('Missing automatic reuse binding')
        recheck(trial, marker, raw)
    # A general privacy statement cannot affirm an assessment of this release.
    reviews = ('purpose', 'legal_basis', 'identifier_necessity', 'retention',
               'transparency_and_rights', 'distribution_approved')
    decisions = [line.strip() for line in approval.splitlines() if line.strip().lower().startswith('review.')]
    if sorted(decisions) != sorted('review.' + field + '=yes' for field in reviews):
        raise ValueError('Document each distribution decision before staging rows')
    if not all(pin in approval for pin in (configuration_sha256(trial), revision,
            *(row['records_sha256'] for row in request['changes'].values()))):
        raise ValueError('Missing reviewed trial and exact record pins')


def check_active_review(intent):
    # A cached bundle is only a transport. Recheck the current decision before
    # consuming it, including on shallow checkouts without archive credentials.
    matched = 0
    for path in Path('data/publication/archive_replay_requests').glob('*.json'):
        request = json.loads(path.read_bytes())
        if 'archive_delivery' not in request or request['changes'] != intent['changes']:
            continue
        matched += 1
        if request['publication']['review_document'] != intent['review_document']:
            raise ValueError('Distribution review not bound to this intent')
        file = request['archive_delivery']['trial_file']
        if not TRIAL.fullmatch(file):
            raise ValueError('Invalid private rehearsal file')
        trial = json.loads(Path(file).read_bytes())
        if any(configuration_sha256(trial[k]) != configuration_sha256(request[k]) for k in BASE_FIELDS):
            raise ValueError('Changed trial')
        validate_distribution(request, trial)
    if matched > 1 or (intent['review_document'].startswith('docs/sources/auto-reuse-') and not matched):
        raise ValueError('Missing or ambiguous active review')


def _check_trial_receipt(request, trial, manifest, store):
    marker = request['archive_delivery']
    earlier = dict(manifest, release_id=Path(marker['trial_file']).stem,
                   code_revision=marker['trial_revision'])
    proof = read_archive_commit(trial, earlier, store)
    expected = _completion(trial, earlier, proof)
    if _read(store, expected) != expected:
        raise ValueError('Missing complete national rehearsal')
    return proof


def _completion(request, manifest, proof):
    return dict(schema_version=1, trial_sha256=configuration_sha256(request),
                commit_sha256=configuration_sha256(proof), code_revision=manifest['code_revision'],
                robot_revision=request['robot_revision'], publication_approved=False, hosted_database_used=False)


def _key(completion):
    return 'operations/v1/reviewed-replay/trials/'+configuration_sha256(completion)+'.json'


def _read(store, expected):
    stream = store.client.get_object(Bucket=store.config.bucket, Key=_key(expected))['Body']
    try:
        body = stream.read(4097)
    finally:
        stream.close()
    if len(body) > 4096 or hashlib.sha256(body).hexdigest() != configuration_sha256(expected):
        raise ValueError('Private rehearsal failed readback')
    return json.loads(body)


def complete_trial(store, completion):
    """Record a full comparison only after national checks. No derivatives leave the runner."""
    body = json.dumps(completion, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    try:
        store.client.put_object(Bucket=store.config.bucket, Key=_key(completion), Body=body,
                                ContentType='application/json', IfNoneMatch='*')
    except Exception as exc:
        if str(getattr(exc, 'response', {}).get('Error', {}).get('Code')) not in {
                'PreconditionFailed', '412', 'ObjectLockedByBucketPolicy', '10069'}:
            raise
    if _read(store, completion) != completion:
        raise ValueError('Private rehearsal mismatch')


def recover_archive(request_path, directory, store, *, trial_only=False):
    """Rebuild, validate, commit and re-open each approved or trial snapshot privately."""
    request = json.loads(request_path.read_bytes())
    if trial_only:
        if not TRIAL.fullmatch(str(request_path)) or set(request) != BASE_FIELDS | {'trial', 'robot_revision'}:
            raise ValueError('Private trial only')
        trial = request
    else:
        if set(request) != BASE_FIELDS | {'publication', 'archive_delivery'}:
            raise ValueError('Missing independent review or archive binding')
        trial = reviewed_trial(request)
    state = frozen_state(trial['robot_revision'])
    bindings = select_archive_inputs(request, state, store)
    revision = _head_revision()
    manifest = select_verified_release(
        request['config'], dict(schema_version=2, release_id=request_path.stem, sources=bindings),
        store, code_revision=revision, created_at=datetime.now(timezone.utc).isoformat())
    if not trial_only:
        _check_trial_receipt(request, trial, manifest, store)
    path = directory/'manifest.json'
    write_new_release(path, manifest)
    registry = _build_registry_from_selected_inputs(
        request['config'], directory, path, runtime_code_revision=revision, require_archived_changes=True)
    if not trial_only and 'reuse_profile' in request['archive_delivery']:
        from .reuse_sheet import recheck
        recheck(trial, request['archive_delivery'], Path(request['publication']['review_document']).read_bytes(),
                registry=registry)
    evidence = {}
    if any(s['authority_key'] == 'taranto' and s['reference_date'] == '2026-12-11'
           for s in request['config']['sources']):
        from .taranto_private_check import check_pair
        evidence = check_pair(request, manifest, registry, store)
        if not evidence['private_comparison_verified']:
            raise ValueError('Private comparison incomplete')
    # Every execution performs the current checks, even on a prior receipt hit.
    retain_manifest(store, manifest)
    digest = commit_archive_review(request, manifest, registry, store)
    proof = read_archive_commit(request, manifest, store)
    if digest != configuration_sha256(proof):
        raise ValueError('Committed private proof is inconsistent')
    result = dict(private_manifest_sha256=proof['manifest_sha256'], code_revision=revision,
                  evidence=evidence, sources_verified=len(bindings), records_verified=len(registry['records']))
    if trial_only:
        result['completion'] = _completion(request, manifest, proof)
    return result
