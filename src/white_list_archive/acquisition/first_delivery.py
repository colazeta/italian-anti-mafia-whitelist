"""Route unselected pairs without granting release authority or inventing a parser."""
from __future__ import annotations

import json
from pathlib import Path
import re

from . import first_edition
from ..publishing.frozen_release import configuration_sha256 as digest

# These are actions on the known pairs, never an exception to the release gates.
REVIEW = {
    'teramo': 'resolve_pdf_token_differences_and_confirm_edition',
    'treviso': 'review_grid_and_prove_each_population_date',
    'latina': 'reconcile_word_cells_and_document_dates',
    'reggio-calabria': 'hold_219_prove_applicant_edition',
    'rovigo': 'reconcile_native_and_converted_grids',
    'savona': 'resolve_authority_date_and_identifier_conflict',
    'venezia': 'reconcile_groups_and_activity_repeats',
    'vicenza': 'verify_workbook_fields_and_edition',
}
ROLES = first_edition.ROLES
TRIALS = Path('data/publication/archive_trials')

# Protected review 52043408849/job/160917228198, exact originals only:
# the applicant body is 42/42 concordant in native and Writer readers,
# but five nonempty identifier cells fail the existing eleven-digit rule.
# The separate broader listed geometry/role/date/reuse questions remain.
_ROVIGO_REVIEWED_PAIR = {
    'listed': ('35fe57e8f4da03f8d8cbcd9b1179054e53e791bed525f15c07acc7863eae289e', 490496),
    'applicant': ('0988720bb88b16929362a4ed10e317cf386b079e6d5206430dd374d97331d2aa', 97280),
}
_ROVIGO_PROOF = 'https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52043408849/job/160917228198'


def _rovigo_followup(row, pins, action):
    if (action != REVIEW['rovigo'] or row['authority'] != 'rovigo'
            or row.get('verified') is None or
            set(row['verified']) != set(_ROVIGO_REVIEWED_PAIR)):
        return False
    return all(
        (pins[role].get('sha256'), pins[role].get('byte_size')) == expected
        and row['verified'][role] == [expected[0]]
        for role, expected in _ROVIGO_REVIEWED_PAIR.items()
    )


def _route(row):
    intake = row['intake']
    if intake['status'] != 'receipts_verified':
        if intake['status'] == 'not_enrolled':
            return {
                'distinct_labelled_pair': 'review_scope_and_bind_both_sources',
                'partial_or_multiple': 'resolve_population_links',
                'html_table_review': 'check_table_headers_and_roles',
                'incomplete_check': 'recover_check',
                'incomplete_page_evidence': 'recover_landing_evidence',
                'archive_or_page_unverified': 'verify_archived_page',
            }.get(row['status'], 'review_documentary_roles')
        return {'html_changed': 'review_changed_page_and_rebind',
                'review_pins': 'review_changed_inputs'}.get(intake['status'], 'recover_receipts')
    key = row['authority']
    physical = intake['physical']
    if physical['state'] == 'unverified':
        return 'repeat_physical_verification'
    if physical['state'] == 'no_reader':
        return 'bind_reviewed_reader'
    if row['status'] != 'distinct_labelled_pair':
        return 'reconcile_landing_and_receipts'
    if key in REVIEW:
        return REVIEW[key]
    if physical['state'] != 'diagnostic_only':
        return 'resolve_partial_evidence'
    if key == 'oristano':
        if not all(physical.get('pages', {}).get(role, {}).get('dec09_notice_and_anchor_agree') is True
                   for role in ROLES):
            return 'verify_both_dated_notices'
        if not all(physical[role].get('trial_reconciled') is True for role in ROLES):
            return 'reconcile_ods_context_and_sections'
        return 'prepare_private_trial'
    return 'review_edition_and_parser'


def _oristano_trial(row, pins, revision, selector, national):
    """Only this version of this pair is qualified for private comparison."""
    from ..parsers import oristano_ods as parser

    sources, changes = [], {}
    for role in ROLES:
        cfg = parser.config(role)
        spec, pin = row['intake']['physical'][role], pins[role]
        count, unknown = spec['trial_records'], spec['trial_unknown_status']
        fp = spec['trial_records_sha256']
        if (cfg['authority_key'] != row['authority'] or cfg['population_scope'] != role
                or cfg['source_key'] != pin['source_key'] or cfg['sha256'] != pin['sha256']
                or cfg['resource_url'] != pin['url'] or row['verified'][role] != [cfg['sha256']]
                or type(count) is not int or count != cfg['expected_source_rows'] or count <= 0
                or type(unknown) is not int or not 0 <= unknown <= count
                or spec['nonempty_accounted'] is not True or spec['trial_context_unresolved'] != 0
                or not re.fullmatch('[0-9a-f]{64}', fp)):
            raise ValueError('Unbound physical comparison')
        known = 'listed' if role == 'listed' else 'pending'
        statuses = {known: count - unknown, 'other_or_unknown': unknown}
        changes[cfg['source_key']] = dict(count=count, records_sha256=fp,
            statuses={k:v for k,v in statuses.items() if v},
            **{k:cfg[k] for k in ('reference_date','parser','sha256')})
        sources.append(cfg)
    if any(s['authority_key'] == row['authority'] or s['source_key'] in changes for s in national['sources']):
        raise ValueError('Already published or colliding series')
    target = dict(national, sources=national['sources'] + sources)
    return dict(config=dict(national, sources=sources), changes=changes, robot_revision=revision,
                parser_versions={k: parser.PARSER_VERSION for k in changes},
                trial=dict(schema_version=1, baseline_manifest_sha256=digest(selector),
                           source_config_sha256=digest(target), expansion_authorities=[row['authority']],
                           review_document='docs/sources/oristano-private-trial-2026-12-09.md'))


def selective_trial(key, review, revision, selector, national, day=None):
    from ..parsers import selective
    sources = [selective.config(key, role, day) for role in ROLES]
    changes = {}
    for cfg in sources:
        spec = review[cfg["population_scope"]]
        count, statuses = spec["total"], spec["statuses"]
        if (count != cfg["expected_source_rows"] or sum(statuses.values()) != count
                or spec["held"] + spec["corporate"] != count
                or sum(spec["partition"].values()) != count
                or not re.fullmatch("[a-f0-9]{64}", spec["records_sha256"])
                or not set(statuses) <= {"listed","pending","renewal_update_in_progress","other_or_unknown"}
                or any(type(n) is not int or n < 0 for n in
                       [*statuses.values(), *spec["partition"].values(), spec["held"], spec["corporate"]])):
            raise ValueError("Invalid partition")
        changes[cfg["source_key"]] = dict(count=count, statuses=statuses,
            records_sha256=spec["records_sha256"], **{k:cfg[k] for k in ("reference_date","parser","sha256")})
    if any(s["authority_key"] == key or s["source_key"] in changes for s in national["sources"]):
        raise ValueError("Already selected")
    target = dict(national, sources=national["sources"] + sources)
    return dict(config=dict(national, sources=sources), changes=changes, robot_revision=revision,
                parser_versions={s["source_key"]: selective.version(s) for s in sources},
                trial=dict(schema_version=1, baseline_manifest_sha256=digest(selector),
                           source_config_sha256=digest(target), expansion_authorities=[key],
                           review_document="docs/sources/selective-private-trial.md"))


def route(row, robot, revision, selector, national):
    """Public closed action plus private work order. Never return source metadata in the action."""
    key = row['authority']
    if robot['authority_key'] != key or not re.fullmatch('[a-f0-9]{40}', revision):
        raise ValueError('Unbound routing identity')
    action = _route(row)
    result = dict(next_action=action)
    if row['intake']['status'] != 'receipts_verified':
        return result, None
    # enrol() has already established the ordinary L190 scope and unique mappings.
    bindings = robot['capture_bindings']
    pins = {p['population_scope']:p for p in bindings}
    if (len(bindings) != 2 or set(pins) != set(ROLES) or any(p['authority_key'] != key for p in bindings)
            or len({p['source_key'] for p in bindings}) != 2 or len({p['sha256'] for p in bindings}) != 2):
        raise ValueError('Inconsistent population scope')
    packet = dict(schema_version=1, authority=key, regime='WL-REGIME-L190-2012',
                  robot_revision=revision, baseline_manifest_sha256=digest(selector),
                  inputs=pins, physical_reader=first_edition.READERS.get(key), next_action=action,
                  publication_approved=False)
    if _rovigo_followup(row, pins, action):
        result['next_action'] = packet['next_action'] = 'review_listing_residual_and_applicant_identifier_holds'
        packet['prior_applicant_grid_review'] = _ROVIGO_PROOF
    if key == 'savona' and row.get('verified') and row.get('pages'):
        from .savona_intake import documentary_date
        day = documentary_date(row, pins)
        if day:
            result['linked_pdf_update'] = packet['linked_pdf_update'] = day
            result['next_action'] = packet['next_action'] = 'reconcile_identifier_and_review_statuses'
    if key == 'venezia':
        from ..parsers.venezia_selective import documentary_date
        day = documentary_date(row, pins)
        if day:
            result['linked_pdf_update'] = packet['linked_pdf_update'] = day
    review = row['intake']['physical'].get('selective')
    if (review and not review.get('blocked') and national and
            ((key in ('savona', 'venezia') and result.get('linked_pdf_update')) or
             (key == 'oristano' and action == 'reconcile_ods_context_and_sections'))):
        trial = selective_trial(key, review, revision, selector, national, result.get("linked_pdf_update"))
        for cfg in trial['config']['sources']:
            role = cfg['population_scope']
            pin = pins[role]
            if (row['verified'][role] != [cfg['sha256']] or pin['sha256'] != cfg['sha256']
                    or pin['url'] != cfg['resource_url'] or pin['source_key'] != cfg['source_key']):
                raise ValueError('Unbound partition')
        packet['request'] = trial
        result['trial_sha256'] = digest(trial)
        result['next_action'] = packet['next_action'] = 'review_selective_trial'
    if action == 'prepare_private_trial':
        trial = _oristano_trial(row, pins, revision, selector, national)
        packet['request'] = trial
        result['trial_sha256'] = digest(trial)
    result['packet_sha256'] = digest(packet)
    return result, packet


def trial_path(request):
    source = request['config']['sources'][0]
    name = source['authority_key'] + '-' + source['reference_date']
    if not re.fullmatch('[a-z0-9-]+-[0-9]{4}-[0-9]{2}-[0-9]{2}', name):
        raise ValueError('Invalid private trial name')
    return TRIALS / (name + '.json')


def _same_partial_edition(path, prior, request):
    """Recognise an existing company-only decision, never rebase its receipt."""
    from ..publishing.presences import PARTIAL, exports

    if path.stem not in PARTIAL or digest(prior) != PARTIAL[path.stem][0]:
        return False
    folder = path.parent.parent
    selector = json.loads((folder / 'public_snapshot.json').read_bytes())
    config = json.loads((folder / 'multi_prefecture_pilot.json').read_bytes())
    target = dict(config, sources=config['sources'] + prior['config']['sources'])
    if digest(target) != prior['trial']['source_config_sha256']:
        return False
    expected = dict(prior, robot_revision=request['robot_revision'],
                    trial=dict(prior['trial'], baseline_manifest_sha256=digest(selector)))
    if not re.fullmatch('[a-f0-9]{40}', request['robot_revision']) or digest(expected) != digest(request):
        return False
    # Rebuild the current projection, including the decision and partition checks.
    exports(folder)
    return True


def rehearse(request, runner):
    """One provisional trial only. A durable distribution decision still needs a tracked replay."""
    path = trial_path(request)
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError('Unexpected trial path')
    if path.exists():
        prior = json.loads(path.read_bytes())
        if all(prior.get(k) == request[k] for k in ('trial', 'config', 'changes', 'parser_versions')):
            return 'check_tracked_receipt'
        if _same_partial_edition(path, prior, request):
            return 'review_remaining_partition'
        return 'review_trial_conflict'
    # Never overwrite a tracked trial. Keep the existing protected stage and its
    # exact path contract. Only metadata is transiently on disk outside the stage.
    with path.open('x', encoding='utf-8') as stream:
        try:
            json.dump(request, stream, sort_keys=True, ensure_ascii=False, allow_nan=False)
            stream.flush()
            return 'national_replay_blocked' if runner([path]) else 'review_trial_for_tracking'
        finally:
            path.unlink()
