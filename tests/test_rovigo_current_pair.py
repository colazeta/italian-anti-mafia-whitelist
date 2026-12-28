from hashlib import sha256
from pathlib import Path
import pytest


@pytest.fixture
def mod(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / 'scripts'))
    import rovigo_current_pair
    return rovigo_current_pair


def test_exact_current_and_historical_not_interchangeable(mod):
    assert len({p[1] for p in (mod.LANDING,*mod.PINS.values())})==3
    assert mod.day("28/12/2026") and not mod.day("29/12/2026")
    assert not mod.day("29/02/2026")
    assert not mod.legacy._day("28/12/2026")
    with pytest.raises(ValueError):
        mod.checked(b"wrong",mod.PINS["listed"])


def test_current_application_full_context_requires_all_rows(mod):
    from test_depth_rovigo import _grid, _set
    grid=_grid()
    result=mod.application_review(grid,grid,[])
    assert result["agreed_rows"]==42 and result["documentary_candidate_positions"]==42
    # Dates after the old observation are allowed only as literal current
    # documentary observation, never beyond the new observed date.
    _set(grid,0,5,"28/12/2026")
    assert mod.application_review(grid,grid,[])["documentary_candidate_positions"]==42
    _set(grid,0,5,"29/12/2026")
    assert mod.application_review(grid,grid,[])["documentary_candidate_positions"]==0
    assert mod.application_review(_grid(),grid,[])["agreed_rows"]==41


def test_no_repair_or_overlap_for_documentary_group(mod):
    from test_depth_rovigo import _grid, _set, _key
    grid=_grid()
    _set(grid,0,3,"short literal")
    assert mod.application_review(grid,grid,[])["documentary_candidate_positions"]==42
    _set(grid,0,3,"prefix "+_key(1))
    assert mod.application_review(grid,grid,[])["documentary_candidate_positions"]==0
    assert mod.application_review(_grid(),_grid(),[mod.legacy._token("Ditta sintetica 003")])["documentary_candidate_positions"]==0


def test_parent_read_all_receipts_then_isolate_child(mod,monkeypatch):
    data={"landing":b"landing","listed":b"listed","applicant":b"applicant","old-listed":b"old-listed","old-applicant":b"old-applicant"}
    def pin(name):
        raw=data[name]
        return ("https://example.test",name,sha256(raw).hexdigest(),len(raw),"2026-12-28T13:00:00+00:00","x")
    monkeypatch.setattr(mod,"LANDING",pin("landing"))
    monkeypatch.setattr(mod,"PINS",{r:pin(r) for r in ("listed","applicant")})
    monkeypatch.setattr(mod,"PREVIOUS",{r:pin("old-"+r) for r in ("listed","applicant")})
    seen=[]
    def load(p):
        seen.append(p[1]);return data[p[1]],"receipt"
    def child(argv, **kwargs):
        assert len(seen)==5 and kwargs["env"]=={"PYTHONUTF8":"1"}
        assert kwargs["timeout"]==300 and kwargs["capture_output"]
        class R:stdout=b"{}";returncode=0
        for k,v in data.items(): assert (Path(argv[-1])/(k+".bin")).read_bytes()==v
        return R()
    monkeypatch.setattr(mod.subprocess,"run",child)
    monkeypatch.setattr(mod,"validate",lambda x:x)
    result=mod.run(load)
    assert set(result["receipts"])==set(data)


def test_child_validation_rejects_private_or_unexpected_output(mod):
    with pytest.raises(ValueError):
        mod.validate({"authority":"rovigo","private":"should never be emitted"})


def test_current_role_links_must_be_visible(mod):
    listed,app=mod.PINS["listed"][0],mod.PINS["applicant"][0]
    raw=f'<html><body><a href="{listed}">Elenco ditte iscritte</a><a href="{app}">Elenco ditte richiedenti</a></body></html>'.encode()
    assert mod.role_evidence(raw)=={"listed":True,"applicant":True}
    assert not mod.role_evidence(raw.replace(b"<a href",b"<a hidden href",1))["listed"]


def test_continuity_counts_full_rows_not_substrings(mod):
    from test_depth_rovigo import _grid, _set
    old,current=_grid(),_grid()
    assert mod.continuity(old,current,"applicant") == dict(previous_rows=42,current_rows=42,shared_exact_rows=42,identical=True)
    _set(current,1,5,"28/12/2026")
    assert mod.continuity(old,current,"applicant") == dict(previous_rows=42,current_rows=42,shared_exact_rows=41,identical=False)
