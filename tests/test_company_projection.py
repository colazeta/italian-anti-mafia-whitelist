from copy import deepcopy
import json

import pytest

from test_archive_commit import pair
from white_list_archive.publishing import companies as c
from white_list_archive.publishing.publication_handoff import records_digest


def example(pair):
    req,_,reg,_=pair
    for i,r in enumerate(reg['records']):
        number=('12345678903','01234567897')[i]
        r.update(name='ENERGIA ITALIA S.R.L.',identifier_field_raw=number,identifiers=[number])
    for key,s in req['changes'].items():
        s['records_sha256']=records_digest([r for r in reg['records'] if r['source_key']==key])
    return reg,req['changes']


def test_company_filter_counts_only_and_no_hidden_values(pair):
    reg,changes=example(pair)
    baseline=deepcopy(reg)
    out=c.project(reg,changes)
    encoded=c.encode(out)
    assert c.summary(out)['corporate']==2 and c.summary(out)['names']==2
    assert b'ENERGIA ITALIA S.R.L.' in encoded
    for key in ('registered_office','source_fields','record_locator','raw','notes','outcome','ordinal'):
        assert key.encode() not in encoded
    assert reg==baseline
    assert 'ENERGIA' not in json.dumps(c.summary(out))
    assert c.project(reg)==out
    reg['records'][0]['name']='Changed'
    with pytest.raises(ValueError):
        c.project(reg,changes)


@pytest.mark.parametrize('name', ['ALFA S.N.C.', 'ESEMPIO SAS','ALFA S.A.P.A.', 'ESEMPIO',
    'S.R.L.','DITTA INDIVIDUALE ALFA SRL','A SNC B SRL','A SRL / B SPA','SOCIETA PER AZIONI',
    'A@EXAMPLE.TEST SRL','=ATTACCO SRL','A SRL - TEL 000000000','A SRL UNIPERSONALE'])
def test_unresolved_entity_not_published(name):
    assert not c.corporate_name(name)


@pytest.mark.parametrize('name,form', [('ALFA SRLS','SRLS'),('DELTA S.P.A.','SPA'),
    ('A.B.C. S.R.L.','SRL'),('ECO SOCIETÀ COOPERATIVA','COOP'),('ALFA S.C.A.R.L.','SCARL'),
    ('AURORA COSTRUZIONI S.R.L.','SRL')])
def test_legal_company_mark_does_not_disqualify_a_company(name,form):
    assert c.corporate_name(name)[:2]==(form,name)


@pytest.mark.parametrize('text',['ESEMPIO DI NOME COGNOME SRL','NOME COGNOME SRL','F.LLI ESEMPIO SRL'])
def test_uncertain_name_does_not_remove_other_corporate_fields(pair,text):
    reg,_=example(pair)
    for r in reg['records']:
        r['name']=text
    out=c.project(reg)
    assert c.summary(out)['corporate']==2 and not c.summary(out)['names']
    assert text.encode() not in c.encode(out)
    assert all(not r['name'] and r['identifier'] for s in out['series'] for r in s['rows'])


@pytest.mark.parametrize('change',[{'name':'SOCIETA'}, {'identifier_field_raw':'12345678904','identifiers':['12345678904']},
    {'identifier_field_raw':'12345678903 / 001'}, {'identifiers':['12345678903','12345678903']},
    {'registered_office':'em@example.test'}, {'identifier_field_raw':'RSSMRA85M01H501Z'},
    {'source_fields':{'notes':['RSSMRA85M01H501Z']}}])
def test_disagreement_and_contact_or_identifier_clues(pair,change):
    reg,_=example(pair)
    reg['records'][0].update(change)
    assert c.summary(c.project(reg))['corporate']==1


def test_conflicting_names_for_same_identifier_and_nonprojected_columns(pair):
    reg,_=example(pair)
    r=reg['records'][1]
    r.update(name='BETA SRL',identifiers=['12345678903'],identifier_field_raw='12345678903')
    assert c.summary(c.project(reg))['corporate']==0
    reg,_=example(pair)
    reg['records'][0].update(observed_expiry_date='2026-02-31',requested_activities=['raw unreviewed'])
    out=c.project(reg)
    assert b'2026-02-31' not in c.encode(out) and b'unreviewed' not in c.encode(out)
    for extra in ({'name':'NOME COGNOME S.R.L.'},{'raw':'bad'},{'identifier':'RSSMRA85M01H501Z'},
                  {'status':'unknown'},{'sections':['invalid']},{'listed':'12/09/2018'}):
        changed=deepcopy(out)
        changed['series'][0]['rows'][0].update(extra)
        with pytest.raises(ValueError):
            c.validate(changed)


def test_recheck_pins_the_request_without_unlocking_it(monkeypatch):
    from test_reviewed_publication_isolation import script
    from white_list_archive.publishing import companies
    from pathlib import Path
    name=b'docs/publication/societa/checks/taranto-2026-12-11.json'
    stage=script('stage_reviewed_national_candidate')
    monkeypatch.setattr(stage.subprocess,'check_output',lambda *a,**k:name+b'\x00')
    assert stage.corporate_rechecks('a'*40,'b'*40)==[Path('data/publication/archive_trials/taranto-2026-12-11.json')]
    with pytest.raises(ValueError):
        stage.corporate_rechecks('off','b'*40)


@pytest.mark.parametrize('prefix',['P.I. ', '* ', 'P.IVA', 'C.F./P.IVA ', 'C.F. '])
def test_single_number_with_documentary_label(pair,prefix):
    reg,_=example(pair)
    reg['records'][0]['identifier_field_raw']=prefix+'12345678903'
    assert c.summary(c.project(reg))['corporate']==2
