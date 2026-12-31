from copy import deepcopy
import json
from pathlib import Path

import pytest

from test_archive_commit import pair
from test_reuse_decision import case, DAY, REV
from white_list_archive.acquisition import archive_delivery as delivery
from white_list_archive.acquisition import reuse_sheet as sheets
from white_list_archive.acquisition.reuse_evidence import PURPOSE


def make_summary(trial, profile):
    evidence = dict(schema_version=1,purpose=PURPOSE,profile=profile,sections=None)
    return dict(private_trial_verified=True,private_readback=True,approved=False,hosted_database_used=False,
                publications=0,trial_sha256=sheets.digest(trial),code_revision=REV,
                records=profile['rows'], sources=profile['series'], reuse_evidence=evidence,
                reuse_sha256=sheets.digest(evidence), private_test_value='sample@example.test')


def test_only_facts_without_prior_decision(case, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    trial, profile, _ = case
    receipt = sheets.receipt(trial, make_summary(trial,profile), sheets.RUN+'123/job/456')
    doc, template = sheets.draft(trial, receipt)
    assert 'sample@example.test' not in doc+json.dumps(receipt)
    assert 'review.' not in doc and 'monitoraggio civico' in doc
    assert template['decision']=='pending' and not any(template['evidence_sha256'].values())
    assert sheets.proposal('sample',trial,receipt,today=DAY) is None


@pytest.mark.parametrize('bad', ['private_readback','code_revision','records','publications','trial_sha256',
                                 'reuse_sha256','approved','private_trial_verified','url','unexpected','profile'])
def test_forged_and_expanded_proof(case,bad):
    trial, profile, _ = case
    s = make_summary(trial,profile)
    url = sheets.RUN+'123/job/456'
    if bad == 'url':
        url='https://invalid.example'
    if bad in ('unexpected','profile'):
        s['reuse_evidence']['unexpected'] = 1
        if bad=='profile':
            del s['reuse_evidence']['unexpected']
            s['reuse_evidence']['profile']['publication_approved']=True
        s['reuse_sha256']=sheets.digest(s['reuse_evidence'])
    elif bad in s:
        s[bad] = {'records':986,'publications':1,'approved':True}.get(bad,False)
    with pytest.raises(ValueError):
        sheets.draft(trial,sheets.receipt(trial,s,url))


def test_recompute_before_export_and_revoke(case,pair,monkeypatch,tmp_path):
    trial, profile, policy = case
    monkeypatch.chdir(tmp_path)
    proof = sheets.receipt(trial,make_summary(trial,profile),sheets.RUN+'123/job/456')
    sheets.POLICIES.mkdir(parents=True)
    file = sheets.POLICIES/(policy['source_scope_sha256']+'.json')
    file.write_text(sheets.encoded(policy))
    doc,req = sheets.proposal('sample',trial,proof,today=DAY)
    raw = doc.encode()
    marker = req['archive_delivery']
    sheets.recheck(trial,marker,raw,registry=pair[2],today=DAY)
    path=Path(req['publication']['review_document'])
    path.parent.mkdir(parents=True)
    path.write_bytes(raw)
    mock = deepcopy(pair[2])
    mock['records'][0]['name']='Changed'
    with pytest.raises(ValueError):
        sheets.recheck(trial,marker,raw,registry=mock,today=DAY)
    with pytest.raises(ValueError):
        sheets.recheck(trial,marker,raw+b' ',today=DAY)
    with pytest.raises(ValueError):
        sheets.recheck(trial,marker,raw,today='2026-10-01')
    with pytest.raises(ValueError,match='Missing or ambiguous'):
        delivery.check_active_review({**req['publication'],'changes':trial['changes']})
    file.unlink()
    with pytest.raises(ValueError):
        sheets.recheck(trial,marker,raw,today=DAY)


@pytest.mark.parametrize("stem", [
    "biella-2026-12-04", "como-2026-12-01", "potenza-2026-12-13",
    "biella-2026-12-14", "como-2026-12-15", "potenza-2026-12-16", "taranto-2026-12-18",
    "biella-2026-12-14-baseline-ed46578a", "lucca-2026-12-15",
    "lucca-2026-12-15-baseline-fffb4094",
    "como-2026-12-15-baseline-ed46578a",
    "taranto-2026-12-18-rcb6684e66ff7aa35",
])
def test_tracked_assessment_matches_verified_trial(stem, monkeypatch, tmp_path):
    # The committed products must be byte-identical to the actual renderer.
    trial = json.loads(sheets.trial_path(stem).read_bytes())
    folder = Path("docs/publication/riuso") / stem
    proof = json.loads((folder / "verifica.json").read_bytes())
    document, template = sheets.draft(trial, proof)
    assert (folder / "scheda.md").read_bytes() == document.encode()
    assert "| Serie | Data di riferimento |" in document
    assert "da sola non attesta la data di un’edizione" in document
    assert (folder / "proposta.json").read_bytes() == sheets.encoded(template).encode()
    assert template["decision"] == "pending"
    assert not any(template["evidence_sha256"].values())
    # Exercise an absent policy without preventing a future valid controller decision.
    monkeypatch.setattr(sheets, "POLICIES", tmp_path)
    assert sheets.proposal(stem, trial, proof, today="2026-12-13") is None


def test_lucca_directory_replay_keeps_every_documentary_and_record_pin():
    from white_list_archive.acquisition import reuse_queue

    base = "lucca-2026-12-15"
    moved = base + "-baseline-fffb4094"
    source, replay = (json.loads(sheets.trial_path(s).read_bytes()) for s in (base, moved))
    assert sheets.digest(source) == "b5ab85243db42cfaa91d15c4935d2f05e6840fd1524df9b0fde1746d3f180a9e"
    assert sheets.digest(replay) == "3a622e9b666a3ff34a6b54aaa49f1e7929f79399282a0b2fd93a660598e1781c"
    assert "publication" not in replay
    reviewed = json.loads((Path("docs/publication/riuso") / base / "verifica.json").read_bytes())
    summary = json.loads((Path("docs/publication/societa/review_receipts") / (base+".json")).read_bytes())
    assert sheets.receipt(source, summary, sheets.RUN+"50874622713/job/157030133744") == reviewed
    assert reviewed["reuse_sha256"] == "568274847f7a26d2412b5c32e0c73f50abba8395df81f4dd9e1487f7358d4dbe"
    assert summary["records"] == 463 and summary["sources"] == 2
    with pytest.raises(ValueError, match="Assessment no longer matches"):
        sheets.draft(replay, reviewed)
    current = json.loads((Path("docs/publication/riuso") / moved / "verifica.json").read_bytes())
    assert current["verification_url"] == sheets.RUN+"52929213492/job/163867643424"
    assert current["code_revision"] == "0eae1e9d9a22e405d72ecbed3b65a404342679b2"
    assert current["reuse_evidence"] == reviewed["reuse_evidence"]
    assert current["reuse_sha256"] == reviewed["reuse_sha256"]
    with pytest.raises(ValueError, match="Assessment no longer matches"):
        sheets.draft(source, current)
    group, = reuse_queue._replay_groups([(sheets.trial_path(s), tr, {})
                                         for s, tr in ((base, source), (moved, replay))])
    assert len(group) == 2
    assert replay["trial"].pop("baseline_manifest_sha256") != source["trial"].pop("baseline_manifest_sha256")
    assert replay == source
