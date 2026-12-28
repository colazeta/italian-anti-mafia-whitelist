from hashlib import sha256
from pathlib import Path
import pytest


@pytest.fixture
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import teramo_current_pair
    return teramo_current_pair


def test_exact_current_and_first_archived_roles(module):
    all_pins = [module.LANDING] + [p for role in module.PATHS for p in module.pins(role)]
    assert len({p[1] for p in all_pins}) == 5
    for role in module.PATHS:
        first, current = module.pins(role)
        assert first[0] == current[0] and first[2:4] == current[2:4]
        assert first[4].startswith("2026-12-22") and current[4].startswith("2026-12-28")
        assert first[0].endswith("_2.pdf") and first[5] == current[5] == "application/pdf"
        with pytest.raises(ValueError):
            module.checked(b"wrong original", current)


def html(module, *, hidden=False, swapped=False, duplicate=False):
    a,b = (module.pins(r)[0][0] for r in ("listed","applicant"))
    if swapped: a,b = b,a
    listed = f'<a href="{a}" {"hidden" if hidden else ""}>Elenco dei fornitori</a>'
    app = f'<a href="{b}">Elenco delle imprese richiedenti l’iscrizione nelle White List</a>'
    return ("<html><body>"+listed+app+(listed if duplicate else "")+"</body></html>").encode()


def test_link_roles_independently_agree(module):
    assert module.role_links(html(module)) == {"listed":True,"applicant":True}
    for change in ({"hidden":True},{"duplicate":True},{"swapped":True}):
        evidence = {}
        assert not all(module.role_links(html(module,**change), evidence).values())
        assert evidence["independent_html"] == "parsed"
        assert set(evidence["role_checks"]) == {"listed","applicant"}
        assert all(type(count) is int for m in evidence["role_checks"].values() for count in m.values())


def test_all_receipts_before_reading_any_document(module, monkeypatch):
    raw = {"listed":b"%PDF-listed", "applicant":b"%PDF-applicant"}
    marker = b"landing"
    def pin(role):
        blob = raw[role]
        fields=(f"https://example.test/{role}", role+"-first", sha256(blob).hexdigest(),
                len(blob), "2026-12-22T00:00:00+00:00", "application/pdf")
        return fields,(fields[0],role+"-current",*fields[2:4],"2026-12-28T00:00:00+00:00",fields[5])
    landing=("https://example.test", "hub", sha256(marker).hexdigest(),len(marker),
             "2026-12-28T00:00:00+00:00","text/html")
    monkeypatch.setattr(module,"LANDING",landing)
    monkeypatch.setattr(module,"pins",pin)
    def agreed_role_links(raw, progress):
        progress["independent_html"] = "parsed"
        return {"listed":True,"applicant":True}
    monkeypatch.setattr(module,"role_links",agreed_role_links)
    seen=[]
    def load(p):
        seen.append(p[1]); return (marker if p==landing else raw[p[1].split("-")[0]],"receipt")
    def physical(blob, authority, role):
        assert len(seen)==5
        return {"counts":{"pages":2}}
    monkeypatch.setattr(module,"scan_pdf",physical)
    monkeypatch.setattr(module,"document_clues",lambda *a:{"conflicting_heading_role":False})
    monkeypatch.setattr(module,"profile_teramo_current",lambda *a:{"status":"diagnostic_only","threshold_met":True,"candidate_keys":12})
    monkeypatch.setattr(module,"margin_dates",lambda *a:{"agreed_labelled_date_clues":[],"labelled_dates_disagree":False})
    out=module.run(load)
    assert out["both_current_roles_verified"] and out["publications"]==0 and not out["edition_approved"]
    assert out["roles"]["listed"]["independent_full_cell_screen"]["candidate_keys"]==12
    def recovered_role_links(raw, progress):
        progress["independent_html"] = "recovered_diagnostic_only"
        return {"listed":True,"applicant":True}
    monkeypatch.setattr(module,"role_links",recovered_role_links)
    seen.clear()
    recovered = module.run(load)
    assert recovered["both_current_role_links_agree"] and not recovered["both_current_roles_verified"]
    assert recovered["publications"] == 0 and not recovered["edition_approved"]
    assert recovered["landing_role_evidence"]["independent_html"] == "recovered_diagnostic_only"
    monkeypatch.setattr(module,"role_links",lambda *_:{"listed":True,"applicant":False})
    seen.clear()
    progress = {}
    with pytest.raises(ValueError):
        module.run(load, progress)
    assert seen==["hub"]
    assert progress == {"stage": "role_links"}


def test_larger_page_bound_only_for_exact_listed_pin(monkeypatch):
    from white_list_archive.acquisition import single_pdf_intake as s
    digest,size,first=s.TERAMO_CURRENT["listed"]
    calls=[]
    def screen(*args,**kwargs):
        calls.append((args,kwargs)); return {"status":"diagnostic_only"}
    original=s.profile_pinned
    monkeypatch.setattr(s,"profile_pinned",screen)
    s.profile_teramo_current("listed",b"fake",digest,size,first)
    assert calls[-1][1]=={"strict_headers":True,"_max_pages":120}
    with pytest.raises(ValueError):
        s.profile_teramo_current("applicant",b"fake",digest,size,first)
    with pytest.raises(ValueError,match="Unbound PDF page limit"):
        original("listed",b"unbound","0"*64,7,first,strict_headers=True,_max_pages=120)
    with pytest.raises(ValueError,match="Unbound PDF page limit"):
        original("listed",b"unbound",digest,size,first,strict_headers=True,_max_pages=120,research=[])

def test_malformed_landing_is_only_a_diagnostic(module):
    raw = html(module).replace(b"</body>", b"</aside></body>")
    evidence = {}
    assert module.role_links(raw, evidence) == {"listed":True,"applicant":True}
    assert evidence["independent_html"] == "recovered_diagnostic_only"
    assert evidence["strict_html_error_types"]
    for change in ({"hidden":True}, {"duplicate":True}, {"swapped":True}):
        malformed = html(module, **change).replace(b"</body>", b"</aside></body>")
        assert not all(module.role_links(malformed).values())
    with pytest.raises(ValueError):
        module.role_links(raw.replace(b"<body>", b'<body><base href="https://invalid.test/">'))
    with pytest.raises(UnicodeDecodeError):
        module.role_links(raw+b"\xff")


def test_hidden_descendant_cannot_supply_label(module):
    raw = html(module).replace(b"Elenco dei fornitori", b'<span hidden>Elenco dei fornitori</span>')
    assert not module.role_links(raw)["listed"]
    assert not module.role_links(raw.replace(b"</body>", b"</aside></body>"))["listed"]
