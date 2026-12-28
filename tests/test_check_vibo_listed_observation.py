"""Private replay validates the pinned Vibo two-reader aggregate."""
import json
from hashlib import sha256
from pathlib import Path

import pytest


def test_vibo_listed_replay_fails_closed(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / 'scripts'))
    import check_vibo_listed_observation as check

    # Fixtures contain no actual names or identifiers. The proof binding itself
    # is tested against the actual checked-in proof by the directory tests.
    first, second = tmp_path/'landing.html', tmp_path/'listed.pdf'
    page, original = check.vibo.PINS['listed']
    landing = (f'<h1>{check.vibo.LISTED_H1}</h1><p>{check.vibo.LISTED_INTRO}</p>'
               f'<a href="{original[0]}">{original[0].rsplit("/", 1)[-1]}</a>').encode()
    pdf = b'synthetic'
    first.write_bytes(landing)
    second.write_bytes(pdf)
    proof = dict(landing_sha256=sha256(landing).hexdigest(),landing_bytes=len(landing),
                 source_sha256=sha256(pdf).hexdigest(),source_bytes=len(pdf),
                 document_date_clue='2026-12-14',physical_rows=37,header_rows=2,
                 exact_rows=30,held=23,blank=0)
    proof_path=tmp_path/'proof.json'; proof_path.write_text(json.dumps(proof))
    monkeypatch.setattr(check,'PROOF',proof_path)
    monkeypatch.setattr(check,'vibo_proof_counts',lambda x:12)
    review = dict(header_verified=True,threshold_met=True,non_linkable_floor_met=True,
                  candidate_keys=12,exact_candidate_rows=30,held_or_repeated_rows=23,blank_agreement_rows=0)
    report = dict(explicit_update_date_clue='2026-12-14',population_heading_agreement=True,
                  physical_rows=37,header_rows=2,listing_review=review)
    monkeypatch.setattr(check.vibo,'document_profile',lambda raw,role:report)
    assert check.verify(first,second)==12
    review['non_linkable_floor_met']=False
    with pytest.raises(ValueError,match='Aggregate verification failed'):
        check.verify(first,second)
    review['non_linkable_floor_met']=True
    second.write_bytes(pdf+b'!')
    with pytest.raises(ValueError,match='Unbound original'):
        check.verify(first,second)
