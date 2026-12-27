from types import SimpleNamespace
import pytest
from white_list_archive.acquisition import first_edition as f, intake_evidence as i


def run(monkeypatch, fn, authority="vicenza"):
    monkeypatch.setattr(f, "import_module", lambda *args: SimpleNamespace(inspect_pair=fn))
    return f.inspect({"authority_key":authority},{},None,{},dict(listed=b"a",applicant=b"b"))


def test_restrict_columns(monkeypatch):
    item = dict(header_date="2026-12-01", pages=4, counts=dict(observed_rows=10, raw="private"),
                documents=["private"], publication_approved=True)
    row = run(monkeypatch, lambda _: dict(listed=item,applicant=item,secret="private"))
    assert row == dict(state="diagnostic_only", **{role:dict(header_date="2026-12-01",
        pages=4,counts=dict(observed_rows=10)) for role in f.ROLES})


@pytest.mark.parametrize("bad",["private",-1,10**11,3.8,[],None])
def test_bad_count_isolated(monkeypatch,bad):
    assert run(monkeypatch,lambda _:dict(listed=dict(observations=bad),
        applicant=dict(observations=5))) == {"state":"unverified"}


def test_never_return_a_trace_or_unknown_stage(monkeypatch):
    def fail(_):
        raise ValueError("private")
    assert run(monkeypatch,fail) == {"state":"unverified"}
    assert run(monkeypatch,lambda _:dict(status="unverified",stage="private")) == {"state":"unverified"}
    assert run(monkeypatch,fail,'elsewhere') == {"state":"no_reader"}


def test_both_receipts_for_each_body(monkeypatch):
    monkeypatch.setattr(i, 'indexed_pair',lambda *args:{k:(k,k) for k in f.ROLES})
    monkeypatch.setattr(f.rotation,'_verify',lambda store,key:(key.encode(),{}))
    def reader(bodies):
        assert bodies == dict(listed=b'listed', applicant=b'applicant')
        return dict(listed=dict(native=dict(candidate_rows=52),docbook_unresolved=True),
                    applicant=dict(docbook=dict(candidate_rows=0),native_unresolved=True))
    monkeypatch.setattr(f, "import_module",lambda *a:SimpleNamespace(inspect_pair=reader))
    args = (dict(authority_key='rovigo',capture_bindings=True),dict(population_mapping_reviewed=True),None,{})
    result = i.readback(*args,measure=True)
    assert result['physical']['state']=='partial' and len(args[3]) == 4
    monkeypatch.setattr(i, 'indexed_pair',lambda *args:dict(listed=('l','l'),applicant=('a','x')))
    assert i.readback(*args,measure=True)==dict(status='readback_unverified')


def test_oristano_current_role_pages_require_bound_bytes_and_notice(monkeypatch):
    from hashlib import sha256
    robot = dict(landing_pages=['https://prefettura.interno.gov.it/it/prefetture/oristano/'
        'white-list-elenco-imprese-'+suffix for suffix,_,_ in f.ORISTANO_PAGES.values()])
    original, changed = b"original", b"changed wrapper"
    def digest(raw):
        return sha256(raw).hexdigest()
    monkeypatch.setattr(f, "ORISTANO_PAGES", {
        role: (suffix, digest(original), len(original))
        for role, (suffix, _, _) in f.ORISTANO_PAGES.items()})
    bodies = {robot["landing_pages"][0]: original, robot["landing_pages"][1]: changed}
    def entry(report, url, role, start):
        raw = bodies[url]
        return dict(url=url, state=dict(sha256=digest(raw), byte_size=len(raw)))
    monkeypatch.setattr(f.rotation, "_entry", entry)
    monkeypatch.setattr(f.rotation, "_verify", lambda store,e:(
        bodies[e["url"]], dict(sha256=e["state"]["sha256"], private=True)))
    reader = SimpleNamespace(inspect_landing=lambda text,role:dict(
        exact_attachment_links=1, dec09_notice_and_anchor_agree=True, secret="private"))
    checked = "2026-12-15T00:00:00Z"
    report = dict(checked_at=checked, last_successful_check_at=checked, status="changed")
    proofs={}
    out=f._pages(reader,robot,report,None,proofs)
    assert out["listed"]["pinned_landing_matches"]
    assert not out["applicant"]["pinned_landing_matches"]
    assert all(row["dec09_notice_and_anchor_agree"] for row in out.values())
    assert set(proofs)=={"role_page_listed", "role_page_applicant"}
    assert "private" not in repr(out)
    reader.inspect_landing = lambda text,role:dict(
        exact_attachment_links=0, dec09_notice_and_anchor_agree=False)
    assert all(row["unverified"] for row in f._pages(reader,robot,report,None,{}).values())
    monkeypatch.setattr(f.rotation, "_verify", lambda *args:(b"wrong", {}))
    assert all(row == {"unverified": True} for row in f._pages(reader,robot,report,None,{}).values())
    report["status"] = "partial"
    assert all(row == {"unverified": True} for row in f._pages(reader,robot,report,None,{}).values())


@pytest.mark.parametrize('key',f.READERS)
def test_all_readers_reject_changed_bytes(key):
    assert f.inspect(dict(authority_key=key),{},None,{},dict(listed=b'x',applicant=b'y')) == dict(state='unverified', **({'at':'originals'} if key == 'savona' else {}))


@pytest.mark.parametrize('available,matched,state',[
    (False,0,'partial'), (True,1,'partial'), (True,2,'diagnostic_only')])
def test_savona_parallel_extraction_must_agree(monkeypatch,available,matched,state):
    item=dict(observations=2,pdfium=dict(available=True,literal_authority=True),
              pdfium_comparison=dict(available=available,rows=2,all_cells_match=matched,
                                     identifier_matches=2,secret='private'))
    row=run(monkeypatch,lambda _:dict(listed=item,applicant=item),'savona')
    assert row['state']==state
    assert row['listed']['pdfium_comparison']==dict(
        available=available,rows=2,all_cells_match=matched,identifier_matches=2)


def test_diagnostics_keep_disagreements_separate_from_private_values():
    item = f._population(dict(
        counts=dict(inherited_reconciled_rows=100,failed_dates=7,failed_identifier=1),
        pdfium_comparison=dict(identifier_text_difference=1,identifier_text="private"),
        native=dict(residual_single=3,header_footer_dates=1,header_footer_text="private"),
        worksheet_review=dict(peer_same_name=4,peer_name="private"),
        applicant_review=dict(no_identifier_column=1,unknown_columns_with_values=2,unknown="private"),
        row_partition=dict(application_without_identifier_candidate=90)))
    assert item["counts"]["inherited_reconciled_rows"] == 100
    assert item["pdfium_comparison"] == dict(identifier_text_difference=1)
    assert item["native"]["header_footer_dates"] == 1
    assert item["worksheet_review"] == dict(peer_same_name=4)
    assert item["applicant_review"]["no_identifier_column"] == 1
    assert item["row_partition"]["application_without_identifier_candidate"] == 90
    assert "private" not in repr(item)


def test_rovigo_readable_but_disagreeing_tables_are_partial(monkeypatch):
    native = dict(physical_rows=52, candidate_rows=46, unresolved_rows=5)
    item = dict(native=native,docbook=native.copy(),exact_rows_same_position=52,same_geometry=True)
    read = lambda _:dict(listed=item,applicant=item)
    assert run(monkeypatch, read, 'rovigo')['state']=='diagnostic_only'
    item['docbook']['candidate_rows']=0
    assert run(monkeypatch, read, 'rovigo')['state']=='partial'
    item.update(docbook=native, same_geometry=False)
    assert run(monkeypatch, read, 'rovigo')['state']=='partial'
