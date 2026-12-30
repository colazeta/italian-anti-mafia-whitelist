import pytest
from test_reviewed_publication_isolation import script

audit = script('verify_documentary_publication')


def shell():
    return {key: (audit.ROOT/'public-site'/key).read_bytes() for key in audit.SHELL}


def test_only_verified_documentary_edition_has_a_stable_identity():
    files = shell()
    seen = []
    def fetch(url, limit):
        assert url.startswith(audit.PAGES_URL)
        name = url.split('?')[0].split('/')[-1]
        seen.append(name)
        return b'old' if len(seen) == 1 else files[name]
    result = audit.confirm(audit.PAGES_URL, files, fetch=fetch, sleep=lambda n: None)
    assert seen == [audit.SHELL[0], *audit.SHELL]
    assert result['documentary_comparison_verified'] == audit.validate(files)
    assert result['registry_publications_attributed'] == 0 and result['privacy_note_verified'] and result['rights_contact_verified']


def test_stale_assets_and_unreviewed_fields_block_confirmation():
    files = shell()
    with pytest.raises(ValueError, match='origin'):
        audit.confirm('https://example.org/', files)
    with pytest.raises(ValueError, match='integrity'):
        audit.confirm(audit.PAGES_URL, files, fetch=lambda *a: b'stale', sleep=lambda n: None)
    for extra in [b'"unknown":1,', b'"listed":223,']:
        with pytest.raises(ValueError, match='comparison'):
            audit.validate({**files, 'robots.js': files['robots.js'].replace(b'"listed":223', extra+b'"listed":223')})
    with pytest.raises(ValueError, match='privacy'):
        audit.validate({**files, 'index.html': b''})

@pytest.mark.parametrize('before,after', [
    (b'mailto:' + audit.INBOX, b'mailto:invalid@example.test'),
    (b'>' + audit.INBOX + b'</a>', b'>invalid@example.test</a>'),
    (b'mailto:' + audit.INBOX, b'mailto:' + audit.INBOX + b'?body=record'),
    (b'id="privacy-controller"', b''),
    (b'id="privacy-objection"', b''),
    (audit.GUIDANCE, b'#'),
    (b'id="privacy-contact"', b'id="privacy-contact" id="privacy-contact"'),
])
def test_rights_notice_cannot_lose_contact_or_prefill_personal_details(before, after):
    files = shell()
    changed = files['index.html'].replace(before,after)
    with pytest.raises(ValueError,match='privacy'):
        audit.validate({**files,'index.html':changed})


def test_rights_links_do_not_carry_record_parameters():
    files = shell()
    for element in (b'detail-rights', b'registry-reuse'):
        before = b'id="' + element + b'" href="#privacy"'
        with pytest.raises(ValueError,match='privacy'):
            audit.validate({**files, 'app.js':files['app.js'].replace(before,b'href="#privacy?record=123"')})


def test_historical_assessments_link_to_current_contact_without_rewriting_proof():
    root = audit.ROOT / 'docs/publication'
    hub = (root / 'valutazione-riuso.md').read_text(encoding='utf-8')
    assert audit.PAGES_URL + '#privacy' in hub
    assert '(criteri-riuso.md)' in hub and (root / 'criteri-riuso.md').is_file()
    sheets = list((root / 'riuso').glob('*/scheda.md'))
    assert sheets
    for sheet in sheets:
        data = sheet.read_bytes()
        assert b'/docs/publication/valutazione-riuso.md)' in data
        assert audit.INBOX not in data


def test_status_counts_are_independent_from_registry_and_company_coverage():
    files = shell()
    result = audit.confirm(audit.PAGES_URL, files, fetch=lambda url,n: files[url.split('?')[0].split('/')[-1]])
    assert set(result['status_totals_verified']) == {'biella','brescia','brindisi','cagliari','como','lucca','potenza','taranto'}
    assert result['registry_publications_attributed'] == 0
    rows = audit.status_totals()
    assert [r['total'] for r in rows] == [248, 3174, 450, 837, 418, 463, 1068, 629]
    assert rows[2]['authority'] == 'brindisi' and rows[2]['day'] == '2026-12-23'
    assert [rows[2][k] for k in audit.CATEGORIES] == [328, 90, 32]
    assert rows[2]['proof'].endswith('/52338980422/job/161879960220')
    assert rows[1]['authority'] == 'brescia' and rows[1]['day'] == '2026-12-22'
    assert [rows[1][k] for k in audit.CATEGORIES] == [2048, 156, 970]
    assert rows[1]['proof'].endswith('/52704899044/job/163112888713')
    assert rows[-1]['day'] == '2026-12-23' and rows[-1]['basis'] == 'edizione'
    assert 'dates' not in rows[-1] and [rows[-1][k] for k in audit.CATEGORIES] == [229, 176, 224]
    assert rows[4]['day'] == '2026-12-24' and [rows[4][k] for k in audit.CATEGORIES] == [358, 41, 19]
    assert [r['authority'] for r in rows if r['basis']=='osservazione'] == ['potenza']
    assert all(r['total']==sum(r[k] for k in audit.CATEGORIES) for r in rows)
    # Biella's second document includes outcomes, not only pending applications.
    assert rows[0]['day'] == '2026-12-21' and [rows[0][k] for k in audit.CATEGORIES] == [206, 22, 20]
    for new in (b'"listed":205', b'"listed":206,"unexpected":1'):
        with pytest.raises(ValueError,match='aggregate'):
            audit.validate({**files,'app.js':files['app.js'].replace(b'"listed":206', new)})


@pytest.mark.parametrize('case', ['unbound','unknown','small','missing','date','role','inconsistent'])
def test_unqualified_evidence_cannot_enter_aggregate_comparison(case):
    import json
    stem = 'como-2026-12-24'
    trial = json.loads((audit.ROOT/'data/publication/archive_trials'/(stem+'.json')).read_bytes())
    proof = audit.STATUS_TRIALS[stem]
    applicants = trial['changes']['como-applicants']
    if case == 'unbound':
        trial['robot_revision'] = '0'*40
    if case == 'unknown':
        applicants['statuses'] = {'unknown': 19}
    if case == 'small':
        applicants.update(count=9, statuses={'pending': 9})
        trial['config']['sources'][1]['expected_source_rows'] = 9
    if case == 'missing':
        trial['config']['sources'].pop()
    if case == 'date':
        applicants['reference_date'] = '2026-12-02'
    if case == 'role':
        trial['config']['sources'][1]['population_scope'] = 'listed'
    if case == 'inconsistent':
        applicants['statuses']['pending'] = 15
    if case != 'unbound':
        proof = (audit.digest(audit.canonical(trial)), *proof[1:])
    with pytest.raises(ValueError):
        audit.status_row(stem, trial, proof)


def test_document_counts_reject_changed_observations():
    files = shell()
    altered = files['app.js'].replace(b'"listed":438', b'"listed":437')
    with pytest.raises(ValueError, match='document occurrences'):
        audit.validate({**files, 'app.js': altered})


def test_savona_selected_pair_has_its_own_exact_proof_without_status_detail():
    import json
    from copy import deepcopy
    stem = 'savona-2026-12-23.json'
    trial = json.loads((audit.ROOT/'data/publication/archive_trials'/stem).read_bytes())
    decision = json.loads((audit.ROOT/'docs/publication/societa/editions'/stem).read_bytes())
    _, latest, historic = audit.document_counts()['rows']
    assert latest == audit.savona_document_count(trial, decision)
    assert (latest['day'], latest['listed'], latest['applicant']) == ('2026-12-23',437,29)
    assert not latest['historical'] and latest['groups'] == [] and latest['basis'] is None
    assert latest['source_shas'] == {src['population_scope']:src['sha256'] for src in trial['config']['sources']}
    assert latest['proof'] != historic['proof']
    assert historic['historical'] and historic['day'] == '2026-12-18'
    assert sum(n for _, n in historic['groups']) == 438
    broken = deepcopy(trial)
    broken['changes']['savona-listed']['count'] = 436
    with pytest.raises(ValueError, match='Unverified Savona'):
        audit.savona_document_count(broken, decision)
    broken = deepcopy(decision)
    broken['decision'] = 'full_registry'
    with pytest.raises(ValueError, match='Unverified Savona'):
        audit.savona_document_count(trial, broken)
    files = shell()
    from_rejected_state = files['app.js'].replace(b'"groups":[]', b'"groups":[["Scaduto",437]]',1)
    assert from_rejected_state != files['app.js']
    with pytest.raises(ValueError, match='document occurrences'):
        audit.validate({**files, 'app.js': from_rejected_state})


def test_document_group_totals_must_reconcile(monkeypatch):
    monkeypatch.setitem(audit.DOCUMENT_COUNTS['rows'][0], 'groups', [['Sezione I', 73]])
    with pytest.raises(ValueError, match='Inconsistent document groups'):
        audit.validate(shell())


def test_mixed_dates_cannot_be_flattened_or_inferred_from_the_last_update():
    import json
    stem = 'taranto-2026-12-18-rcb6684e66ff7aa35'
    trial = json.loads((audit.ROOT/'data/publication/archive_trials'/(stem+'.json')).read_bytes())
    proof = audit.PREVIOUS_STATUS_TRIALS[stem]
    previous = audit.status_row(stem, trial, proof)
    assert previous['day'] is None and previous['dates'] == {'listed': '2026-12-16', 'applicant': '2026-12-18'}
    with pytest.raises(ValueError):
        audit.status_row(stem, trial, (*proof[:3], 'edizione'))
    trial['changes']['taranto-listed']['reference_date'] = '2026-12-18'
    trial['config']['sources'][0]['reference_date'] = '2026-12-18'
    with pytest.raises(ValueError):
        audit.status_row(stem, trial, (audit.digest(audit.canonical(trial)), *proof[1:]))


def test_potenza_history_rejects_stale_counts():
    files = shell()
    old, middle, previous, current = audit.potenza_history()
    assert middle['day'] == '2026-12-16' and previous['day'] == '2026-12-20'
    assert previous['total'] == 1063 and current['day'] == '2026-12-25' and current['total'] == 1068
    assert old['total'] == 1058 and current['day'] > old['day']
    files['app.js'] = files['app.js'].replace(audit.canonical(old), audit.canonical(dict(old, total=999)))
    with pytest.raises(ValueError):
        audit.validate(files)


def test_preceding_status_decisions_stay_reproducible():
    import json
    current = {row['authority']: row for row in audit.status_totals()}
    assert len(audit.PREVIOUS_STATUS_TRIALS) == 6
    for stem, pin in audit.PREVIOUS_STATUS_TRIALS.items():
        trial = json.loads((audit.ROOT/'data/publication/archive_trials'/(stem+'.json')).read_bytes())
        prior = audit.status_row(stem, trial, pin)
        row = current[prior['authority']]
        assert row['day'] > (prior['day'] or max(prior['dates'].values()))
        assert row['proof'] != prior['proof']
        if stem == 'brescia-2026-12-15':
            assert [prior[k] for k in audit.CATEGORIES] == [2011, 180, 996]
            assert prior['total'] == 3187
        if stem == 'brindisi-2026-12-18':
            assert [prior[k] for k in audit.CATEGORIES] == [333, 85, 30]
            assert prior['total'] == 448


def venezia_inputs():
    import json
    folder = audit.ROOT / 'data/publication'
    return [json.loads(p.read_bytes()) for p in (folder/'documentary/venezia-marker-2026-12-18.json',
        folder/'documentary/venezia-2026-12-18.json', folder/'archive_trials/venezia-2026-12-18.json',
        audit.ROOT/'docs/publication/societa/editions/venezia-2026-12-18.json')]


def test_venezia_marker_is_bound_and_non_linkable():
    proof, census, trial, pin = venezia_inputs()
    row = audit.venezia_marker_row(proof, census, trial, pin)
    assert row == audit.venezia_marker()
    assert row['observed_update_marker'] == 479 and row['other_or_unclassified'] == 319
    assert row['eligible_cohort'] == 798 and row['selected_presences'] == 1499
    assert row['day'] == '2026-12-18'
    assert set(row) == {'authority','source_key','day','source_sha256','selected_presences',
        'eligible_cohort','observed_update_marker','other_or_unclassified','proof','official_policy'}
    files = shell()
    confirmed = audit.confirm(audit.PAGES_URL, files, fetch=lambda u,n: files[u.split('?')[0].split('/')[-1]])
    assert confirmed['venezia_marker_verified'] == audit.digest(audit.canonical(row))
    assert confirmed['registry_publications_attributed'] == 0
    for altered in (b'"observed_update_marker":478', b'"observed_update_marker":479,"raw_note":1'):
        changed = files['app.js'].replace(b'"observed_update_marker":479', altered)
        with pytest.raises(ValueError, match='Venezia marker'):
            audit.validate({**files,'app.js':changed})


@pytest.mark.parametrize('mutation', [
    {'observed_update_marker':478}, {'eligible_cohort':797}, {'day':'2026-12-19'},
    {'raw_sha256':'0'*64}, {'records_sha256':'0'*64}, {'packet_sha256':'0'*64},
    {'observed_update_marker':797,'other_or_unclassified':1}, {'other_or_unclassified':319,'raw_note':'x'},
    {'decision':'row_level_release'}, {'selected_presences':1615},
])
def test_even_repinned_marker_receipt_must_obey_the_aggregate_gate(monkeypatch, mutation):
    proof, census, trial, pin = venezia_inputs()
    proof.update(mutation)
    with pytest.raises(ValueError, match='Unverified Venezia marker'):
        audit.venezia_marker_row(proof, census, trial, pin)
    # A new finite pin is still subject to the source, accounting and privacy gates.
    monkeypatch.setattr(audit, 'VENEZIA_MARKER_PIN', audit.digest(audit.canonical(proof)))
    with pytest.raises(ValueError, match='Inconsistent Venezia marker'):
        audit.venezia_marker_row(proof, census, trial, pin)


def test_vicenza_history_preserves_the_gap_and_rejects_changed_totals():
    rows = audit.vicenza_history()
    assert [r["day"] for r in rows] == ["2026-12-"+d for d in ("04", "10", "14", "21", "28")]
    files = shell()
    changed = [dict(rows[0], applicant=87), *rows[1:]]
    files["app.js"] = files["app.js"].replace(audit.canonical(rows), audit.canonical(changed))
    with pytest.raises(ValueError, match="Vicenza"):
        audit.validate(files)
