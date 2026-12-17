"""A factual draft must be complete, safe for review and ineligible for distribution."""
from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

from test_reviewed_publication_isolation import script

review = script('company_review')
stem = 'taranto-2026-12-11'
proof_path = Path('docs/publication/riuso')/stem/'verifica.json'
# A later replacement of the active edition should not break a historic fixture.
decision = dict(trial_revision='c6a34353fd30301f5e5a9298537e8367911cc759',
                verification_url=review.reuse_sheet.RUN+'49107401756',
                corporate_projection=dict(authorities=1,bytes=79575,corporate=465,identifiers=464,
                    names=325,observations=621,schema_version=1,series=2,
                    sha256='1129c51ac96460894f05541d0abf6ec8c0eedace38bccfb6962c925adb395a9d'))


@pytest.fixture
def receipt(monkeypatch):
    earlier = json.loads(proof_path.read_bytes())
    # CI test checkouts can be shallow. The production command verifies both blobs.
    monkeypatch.setattr(review,'at_revision',lambda path,revision:path.read_bytes())
    return dict(earlier, code_revision=decision['trial_revision'], sources=2, records=621,
                private_trial_verified=True,private_readback=True,approved=False,publications=0,
                hosted_database_used=False,corporate_projection=deepcopy(decision['corporate_projection']))


def test_only_aggregate_fields_are_rendered_and_decision_is_inactive(receipt):
    receipt['untrusted']='never echo this'
    doc, pin = review.worksheet(stem,receipt,decision['verification_url'])
    assert 'never echo this' not in doc+json.dumps(pin)
    assert '325, omesse 140' in doc and 'escluse 156' in doc
    assert pin['decision']=='pending_company_review'
    assert pin['review_sha256']==review.digest(doc.encode())
    for k in decision:
        assert decision[k]==pin[k]


@pytest.mark.parametrize('bad',[{'names':True},{'names':466},{'sha256':'bad'},{'observations':620},
                                 {'text':'unexpected'},{'corporate':0},{'identifiers':466}])
def test_untrusted_or_empty_projection_fails_before_output(receipt,bad):
    receipt['corporate_projection'].update(bad)
    with pytest.raises(ValueError):
        review.worksheet(stem,receipt,decision['verification_url'])


def test_failed_trial_cannot_produce_a_sheet(receipt):
    receipt['private_readback']=False
    with pytest.raises(ValueError):
        review.worksheet(stem,receipt,decision['verification_url'])


def test_old_or_unrelated_programme_is_rejected(monkeypatch):
    monkeypatch.setattr(review.subprocess,'run',lambda *a,**kw:None)
    monkeypatch.setattr(review.subprocess,'check_output',lambda *a,**kw:b'old')
    with pytest.raises(ValueError,match='changed'):
        review.at_revision(review.FILTER,decision['trial_revision'])


def test_never_overwrite_an_assessment_or_target_the_publisher(receipt,tmp_path,monkeypatch):
    source = tmp_path/'proof.json'
    source.write_text(json.dumps(receipt))
    output = tmp_path/'draft'
    args = ['company_review',stem,'--summary',str(source),'--run-url',decision['verification_url'],'--output']
    monkeypatch.setattr(sys,'argv',args+[str(output)])
    review.main()
    assert len(list(output.iterdir()))==2
    with pytest.raises(FileExistsError):
        review.main()
    monkeypatch.setattr(sys,'argv',args+['docs/publication/societa/editions/unsafe'])
    with pytest.raises(ValueError,match='staging'):
        review.main()

def test_exact_receipt_verification_keeps_approval_separate(receipt, monkeypatch):
    monkeypatch.syspath_prepend(str(Path('scripts').resolve()))
    check = script('verify_company_review_receipts')
    monkeypatch.setattr(check, 'worksheet', review.worksheet)
    doc, pin = review.worksheet(stem, receipt, decision['verification_url'])
    reviewed = doc.encode() + b'\nSeparate reviewed distribution decision.\n'
    accepted = dict(pin, decision='company_index_only', review_sha256=review.digest(reviewed))
    check.verify_decision(stem, receipt, reviewed, accepted)
    with pytest.raises(ValueError, match='factual'):
        check.verify_decision(stem, receipt, reviewed.replace(b'325, omesse', b'326, omesse'), accepted)
    with pytest.raises(ValueError, match='differs'):
        check.verify_decision(stem, receipt, reviewed, dict(accepted, decision='pending_company_review'))
    with pytest.raises(ValueError, match='factual'):
        check.verify_decision(stem, receipt, doc.encode(), pin)
