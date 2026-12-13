"""Finite directory selection must never promote any company observations."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from white_list_archive.publishing import publication_handoff as handoff


def example():
    row = dict(authority_key='old', official_white_list_urls=['https://example.test/landing'],
               published=False, mapped=False, mapping_status='discovered', series_count=0,
               last_source_update='', publication_models=[], last_project_check='', verified_primary_page='')
    page = dict(authority_key='new', landing_url=row['official_white_list_urls'][0],
                verification_status='verified', verification_date='2026-12-11')
    sources = [dict(source_series_key=role, authority_key='new', regime_code='ordinary',
                    population_scope=role, publication_model='periodic_attachment',
                    series_url=page['landing_url'], resource_resolution_status='landing_page_resolved',
                    verified_date='2026-12-11') for role in ['listed', 'applicant']]
    before = dict(meta=dict(authority_count=1, published_count=0, mapped_count=0,
                            generated_at='2026-11-17T19:00:00Z', status_counts={'discovered': 1}),
                  prefectures=[row])
    after = deepcopy(before)
    after['meta'].update(generated_at='2026-12-13T08:00:00Z', mapped_count=1, status_counts={'source_mapped': 1})
    after['prefectures'][0].update(authority_key='new', mapped=True, mapping_status='source_mapped',
                                    series_count=2, publication_models=['periodic_attachment'],
                                    last_project_check=page['verification_date'], verified_primary_page=page['landing_url'])
    return before, after, {'old': 'new'}, [page], sources


def test_two_roles_and_canonical_alias_or_exact_repeat():
    old, new, aliases, pages, sources = example()
    assert handoff.directory_delta(old, new, aliases, pages, sources) == ['new']
    assert handoff.directory_delta(new, new, aliases, pages, sources) == []


@pytest.mark.parametrize('bad', ['single', 'different_regime', 'wrong_landing', 'unverified', 'false_edition',
                                 'new_rows', 'identity', 'totals', 'unlisted_field', 'duplicate', 'missing'])
def test_undocumented_mapping_fails(bad):
    old, new, aliases, pages, sources = example()
    row = new['prefectures'][0]
    if bad == 'single':
        sources.pop()
    elif bad == 'different_regime':
        sources[0]['regime_code'] = 'another'
    elif bad == 'wrong_landing':
        pages[0]['landing_url'] += '/changed'
    elif bad == 'unverified':
        pages[0]['verification_status'] = 'pending'
    elif bad == 'false_edition':
        row['last_source_update'] = '2026-12-11'
    elif bad == 'new_rows':
        row['published'] = True
    elif bad == 'identity':
        aliases.clear()
    elif bad == 'totals':
        new['meta']['published_count'] = 1
    elif bad == 'unlisted_field':
        row['extra'] = 'unreviewed'
    elif bad == 'duplicate':
        new['prefectures'].append(row)
    else:
        new['prefectures'].clear()
    with pytest.raises(ValueError):
        handoff.directory_delta(old, new, aliases, pages, sources)


def test_directory_intent_is_finite_and_never_grants_row_changes(tmp_path):
    intent = tmp_path / 'data/publication/directory_release_intent.json'
    intent.parent.mkdir(parents=True)
    intent.write_text(json.dumps({'baseline_manifest_sha256': 'x'}))
    receipt = {'state': 'no_release_delta', 'selected_manifest_sha256': 'x'}
    manifest = {'files': {name: 0 for name in handoff.FILES}}
    for field in ('history.json', 'registry.csv', 'registry.json'):
        modified = deepcopy(manifest)
        modified['files'][field] = 1
        with pytest.raises(ValueError, match='registry or history'):
            handoff._directory_proposal(tmp_path, receipt, manifest, modified, None, None, None, None)
    receipt['selected_manifest_sha256'] = 'new'
    assert handoff._directory_proposal(tmp_path, receipt, manifest, manifest, None, None, None, None) is None


def test_preserver_never_creates_a_missing_proposal_on_resume(monkeypatch):
    monkeypatch.setattr(handoff, '_git', lambda *args: '')
    with pytest.raises(ValueError, match='disappeared'):
        handoff.write_proposal_branch(dict.fromkeys(handoff.PROPOSAL_PATHS, ''),
                                      dict(state='selector_proposal_ready', branch='release/select-validated-'+'b'*24),
                                      'c'*40, resume_only=True)
