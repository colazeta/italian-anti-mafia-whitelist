import json
import pytest
from white_list_archive.acquisition import reuse_evidence as e


def test_pinned_assessment_never_rewrites_the_trial(tmp_path, monkeypatch):
    file = e.REQUESTS/'taranto-2026-12-11.json'
    trial = e.pinned_trial(file)
    request, saved = json.loads(file.read_bytes()), trial.read_bytes()
    assert 'publication' not in json.loads(saved)
    monkeypatch.chdir(tmp_path)
    for folder in (e.TRIALS,e.REQUESTS):
        folder.mkdir(parents=True)
    trial.write_bytes(saved)
    for update in [{'schema_version':True},{'purpose':'other'},{'approved':True},{'trial_sha256':'0'*64}]:
        file.write_text(json.dumps({**request, **update}))
        with pytest.raises(ValueError):
            e.pinned_trial(file)
    assert trial.read_bytes() == saved


def test_multisection_counts_include_both_sides_of_the_threshold():
    counts = e.section_totals([{'requested_activities':['Sezione I']+['Sezione '+s for s,n
                               in [('II',9),('III',10),('IV',11),('V',12)] if i<n]} for i in range(21)])
    assert counts == {s: {'III':10, 'IV':11}.get(s) for s in e.SECTIONS}


@pytest.mark.parametrize('bad',[['Sezione I']*2,['unknown'],[],None])
def test_unrecognised_values_never_reach_the_summary(bad):
    with pytest.raises(ValueError,match='Unrecognised'):
        e.section_totals([{'requested_activities':bad}])
