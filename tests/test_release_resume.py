from pathlib import Path
import pytest


def test_resume_verified_asset(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/"scripts"))
    import company_index as ci
    raw = b"[]"
    sha = ci.digest(raw)
    monkeypatch.setattr(ci,"NAMES_SHA",sha)
    monkeypatch.setattr(ci,"NAMES_SIZE",2)
    monkeypatch.setattr(ci,"reviews",lambda:{})
    monkeypatch.setattr(ci.subprocess,"run",lambda *a,**kw:pytest.fail("duplicate release"))
    (tmp_path/(sha+".json")).write_bytes(raw)
    urls = []
    monkeypatch.setattr(ci.snapshot,"download",lambda url,size:urls.append(url) or raw)
    ci.retain(tmp_path)
    ci.retain(tmp_path)
    assert len(set(urls)) == 2 and all("?readback=" in u for u in urls)
    monkeypatch.setattr(ci.snapshot,"download",lambda url,size:b"{}")
    with pytest.raises(ValueError):
        ci.retain(tmp_path)
