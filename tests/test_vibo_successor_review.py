from hashlib import sha256
from uuid import uuid4

import pytest

from test_reviewed_publication_isolation import script

vibo = script("vibo_successor_review")


def html(role, *, label=None, hidden='', other='', duplicate=False):
    page, original = vibo.PINS[role]
    h={'listed':'Aziende iscritte','applicant':'Elenco aziende richiedenti l’iscrizione','combined_check_only':'Stampa generica'}[role]
    target=original[0]
    label=label or ('Aziende che hanno fatto richiesta di iscrizione' if role=='applicant' else h)
    a=f'<a href="{target}" {hidden}>{label}</a>'
    return (f'<html><h1>{h}</h1>{a}{a if duplicate else ""}{other}</html>').encode()


def pdf(role, *, footer='aggiornata al 14/12/2026', extra_unresolved=False, heading=None):
    w,h=840,600
    body=[]
    def write(x,y,txt,size=12):
        if txt:
            txt=txt.replace("\\","\\\\").replace("(","\\(").replace(")","\\)")
            body.append(f"BT /F1 {size} Tf {x} {y} Td ({txt}) Tj ET")
    write(40,h-35,'Prefettura di Vibo Valentia')
    write(40,h-55,heading or {'listed':'AZIENDE ISCRITTE','applicant':'AZIENDE CHE HANNO FATTO RICHIESTA DI ISCRIZIONE','combined_check_only':'STAMPA GENERICA'}[role])
    headers=['RAGIONE SOCIALE','SEDE LEGALE','SEDE SECONDARIA','CFIS-PIVA','SEZIONE','DATA RICHIESTA']+(['DATA ISCRIZIONE','DATA SCADENZA'] if role=='listed' else [])+['STATO','NUN TRIB','DATA PROVV']
    values=['SYNTHETIC PRIVATE','Comune','','00000000001','01','01/01/2026']+(['01/02/2026','01/02/2027'] if role=='listed' else [])+['ISCRITTA' if role=='listed' else 'ISTRUTTORIA','','']
    if role!='combined_check_only':
        rows=[headers,values]+([[None]*len(headers)] if extra_unresolved else [])
        for i,row in enumerate(rows):
            for j,text in enumerate(row):
                body.append(f"{25+j*70} {430-i*30} 70 30 re S")
                write(28+j*70,440-i*30,text,6)
    write(40,40,footer,10)
    stream=("\n".join(body)+"\n").encode()
    objects=(b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
             f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w} {h}] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>".encode(),
             b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
             f"<< /Length {len(stream)} >>\nstream\n".encode()+stream+b"endstream")
    raw=bytearray(b"%PDF-1.4\n")
    offsets=[]
    for i, obj in enumerate(objects,1):
        offsets.append(len(raw));raw+=f"{i} 0 obj\n".encode()+obj+b"\nendobj\n"
    xref=len(raw);raw+=b"xref\n0 6\n0000000000 65535 f \n"
    for off in offsets: raw+=f"{off:010d} 00000 n \n".encode()
    raw+=f"trailer << /Root 1 0 R /Size 6 >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(raw)


@pytest.mark.parametrize('role',vibo.PINS)
def test_visible_hub_role_is_exact(role):
    page, doc=vibo.PINS[role]
    x=vibo.landing_clues(html(role),vibo.HOST+page[0],vibo.HOST+doc[0],role)
    assert x['role_association']
    hidden=vibo.landing_clues(html(role,hidden='aria-hidden="true"'),vibo.HOST+page[0],vibo.HOST+doc[0],role)
    assert not hidden['role_association']
    dup=vibo.landing_clues(html(role,duplicate=True),vibo.HOST+page[0],vibo.HOST+doc[0],role)
    assert not dup['role_association']


def test_ambiguous_label_and_competing_document_refused():
    role='applicant'; page, doc=vibo.PINS[role]
    for kw in [dict(label='Aziende iscritte'),dict(other='<a href="/sites/default/files/17/2026-12/historical.pdf">Aziende che hanno fatto richiesta di iscrizione</a>')]:
        assert not vibo.landing_clues(html(role,**kw),vibo.HOST+page[0],vibo.HOST+doc[0],role)['role_association']
    raw=f'<h1>White List</h1><a href="{doc[0]}">aziende_richiesta.pdf</a>'.encode()
    assert not vibo.landing_clues(raw,vibo.HOST+page[0],vibo.HOST+doc[0],role)['role_association']


@pytest.mark.parametrize('role',['listed','applicant'])
def test_pdf_explicit_update_and_physical_rows(role):
    x=vibo.document_profile(pdf(role),role)
    assert x['explicit_update_date_clue']=='2026-12-14'
    assert x['population_heading_agreement']
    assert x['candidate_rows']==1 and x['physical_partition_reviewable']
    assert 'SYNTHETIC PRIVATE' not in str(x) and '00000000001' not in str(x)
    assert not vibo.document_profile(pdf(role,extra_unresolved=True),role)['physical_partition_reviewable']
    assert vibo.document_profile(pdf(role,footer='14/12/2026'),role)['explicit_update_date_clue'] is None
    assert not vibo.document_profile(pdf(role,heading='STAMPA GENERICA'),role)['population_heading_agreement']


def test_combined_is_never_an_extra_population():
    x=vibo.document_profile(pdf('combined_check_only'),'combined_check_only')
    assert x['candidate_rows']==0 and not x['physical_partition_reviewable']


def test_bound_sweep_reads_all_six_then_marks_only_private_review(monkeypatch):
    # Simulate the protected archive I/O only; every actual receipt/byte gate
    # below is still exercised with six distinct locally generated originals.
    raw={};pins={};resources={};when=vibo.CHECKED
    for role,original in vibo.PINS.items():
        pairs=[]
        for idx,b in enumerate((html(role),pdf(role))):
            path=original[idx][0];url=vibo.HOST+path;digest=sha256(b).hexdigest();cid=str(uuid4());mime='text/html' if idx==0 else 'application/pdf'
            payload={'capture_id':cid,'source_key':vibo.KEY+'-robot-discovery','sha256':digest,'byte_size':len(b),'content_type':mime,'captured_at':when,'reference_date':None,'http_status':200}
            resources[url]={'role':'landing' if idx==0 else 'candidate','last_checked_at':when,'resolved_url':url,'sha256':digest,'archived_sha256':digest,'byte_size':len(b),'capture_history':[payload],'capture_ids':[cid],'content_type':mime}
            pairs.append((path,digest,len(b)));raw[url]=b
        pins[role]=tuple(pairs)
    monkeypatch.setattr(vibo,'PINS',pins)
    monkeypatch.setattr(vibo.rotation,'_verify',lambda store,e:(raw[e['url']],{k:e['state'][k] for k in ('capture_id','sha256','byte_size')}))
    report={'authority_key':vibo.KEY,'checked_at':when,'last_successful_check_at':when,'status':'changed','resources':resources,'captured_urls':list(resources)}
    proofs, result=vibo.inspect(report,None)
    assert len(proofs)==6 and result['state']=='paired_physical_review_only'
    assert result['same_explicit_update_clue'] and not result['publication_approved'] and not result['distribution']
    assert 'SYNTHETIC PRIVATE' not in str(result) and 'capture_id' not in str(result)
    for u in list(resources):
        prior=resources[u]['sha256'];resources[u]['sha256']='f'*64
        assert vibo.inspect(report,None)[1]['state']=='incomplete_review'
        resources[u]['sha256']=prior
    report['checked_at']='2026-12-23T11:56:07.235154+00:00'
    assert vibo.inspect(report,None)[1]['state']=='not_current'
    later=report['checked_at'];report['last_successful_check_at']=later
    for u,x in resources.items():
        x['last_checked_at']=later;x['capture_history'][0]['captured_at']=later
    wrapper=vibo.HOST+pins['listed'][0][0]
    raw[wrapper]+=b'<!-- new wrapper -->'
    x=resources[wrapper];digest=sha256(raw[wrapper]).hexdigest()
    x.update(sha256=digest,archived_sha256=digest,byte_size=len(raw[wrapper]))
    x['capture_history'][0].update(sha256=digest,byte_size=len(raw[wrapper]))
    result=vibo.inspect(report,None)[1]
    assert result['state']=='paired_physical_review_only'
    assert not result['roles']['listed']['pinned_landing_matches']
    changed=vibo.HOST+pins['applicant'][1][0]
    raw[changed]+=b'new original not enrolled'
    x=resources[changed];digest=sha256(raw[changed]).hexdigest()
    x.update(sha256=digest,archived_sha256=digest,byte_size=len(raw[changed]))
    x['capture_history'][0].update(sha256=digest,byte_size=len(raw[changed]))
    assert vibo.inspect(report,None)[1]['state']=='incomplete_review'


def test_existing_protected_successor_worker_routes_only_uncovered_vibo(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    import successor_review as current
    import vibo_successor_review as actual
    monkeypatch.setattr(current,'PINS',{})
    called=[]
    def inspect(report,store):
        called.append(report)
        return {'proof':'private'}, {'authority':'vibo-valentia','state':'paired_physical_review_only','distribution':False}
    monkeypatch.setattr(actual,'inspect',inspect)
    state={'robots':{'vibo-valentia':{'authority_key':'vibo-valentia'}}}
    rows={'prefectures':[{'authority_key':'vibo-valentia','selected_public_sources':[]}]}
    private,summary=current.inspect(rows,state,None)
    assert len(called)==1 and private['vibo-valentia']=={'proof':'private'}
    assert summary['approvals']==summary['publications']==0 and 'private' not in str(summary)
    rows['prefectures'][0]['selected_public_sources']=[{'sha256':'a'*64}]
    assert not current.inspect(rows,state,None)[1]['results'] and len(called)==1


def test_applicant_cell_review_checks_complete_rows_in_their_own_boxes(monkeypatch):
    x = vibo.document_profile(pdf("applicant", extra_unresolved=True), "applicant")
    assert x["application_review"] == dict(header_verified=True, exact_candidate_rows=1,
                                           blank_agreement_rows=1, threshold_met=False)
    assert x["unresolved_rows"] == 1 and not x["physical_partition_reviewable"]
    assert "application_review" not in vibo.document_profile(pdf("listed"), "listed")
    assert "application_review" not in vibo.document_profile(pdf("applicant", footer=""), "applicant")
    def failed(*args):
        raise ValueError("unverified")
    monkeypatch.setattr(vibo, "_applicant_cells", failed)
    x = vibo.document_profile(pdf("applicant"), "applicant")
    assert "application_review" not in x and x["candidate_rows"] == 1


def test_application_quarantine_and_deduplication_across_pages():
    header = list(map(str, range(9)))
    def pair(i, day="14/12/2026"):
        row = ["example", "town", "", f"{i:011}", "I", day, "status", "", ""]
        return row, list(row)
    first = [(header, header), *(pair(i) for i in range(11))]
    second = [(header, header), pair(10), pair(11), pair(12, "15/12/2026"),
              pair(13, "31/02/2026"), pair(14, "31/12/2011")]
    second[2][1][-1] = "change to a non-key cell"
    def review():
        return vibo._applicant_review([first, second], header, vibo.date(2026, 12, 14))
    assert review() == dict(header_verified=True, exact_candidate_rows=15, blank_agreement_rows=0,
                            threshold_met=True, candidate_keys=10, held_or_repeated_rows=6)
    # A conflict in just one reader excludes the key, even on a different page.
    second[2][1][3] = first[1][0][3]
    assert not review()["threshold_met"] and "candidate_keys" not in review()
    second[0] = (header, header[::-1])
    assert review() == {"header_verified": False}


def test_merged_cells_are_held_individually_and_bad_coordinates_refuse_page():
    from types import SimpleNamespace
    page = SimpleNamespace(rotation=0, width=9, height=2, bbox=(0, 0, 9, 2))
    other = SimpleNamespace(get_size=lambda: (9, 2), get_rotation=lambda: 0)
    reader = SimpleNamespace(get_text_bounded=lambda *a, **k: str(a[0]))
    header = list(map(str, range(9)))
    boxes = [(i, 0, i+1, 1) for i in range(9)]
    table = SimpleNamespace(rows=[SimpleNamespace(cells=boxes), SimpleNamespace(cells=[None, *boxes[1:]])])
    pairs = vibo._applicant_cells(page, other, reader, table, [header, header])
    assert pairs[0][0] == pairs[0][1] and pairs[1][0] != pairs[1][1]
    page.rotation = 90
    with pytest.raises(ValueError):
        vibo._applicant_cells(page, other, reader, table, [header, header])


def test_exact_listed_hub_introduction_binds_general_pdf_not_sector_or_other_edition():
    page, original = vibo.PINS['listed']
    h = '<h1>Consultazione iscrizione per sezione - White List</h1>'
    intro = '<p>In questa pagina sono allegati gli elenchi delle aziende iscritte alle White List ordinati per sezione di appartenenza.</p>'
    link = f'<a href="{original[0]}">{original[0].rsplit("/",1)[-1]}</a>'
    sector = '<a href="/sites/default/files/17/2026-12/aziende_iscritte_nella_sezione-i-2026-12-14.pdf">aziende_iscritte_nella_sezione-i-2026-12-14.pdf</a>'
    prefix = vibo.HOST
    def check(fragment, p=page[0], candidate=original[0]):
        return vibo.landing_clues(fragment.encode(),prefix+p,prefix+candidate,'listed')
    assert check(h+intro+link+sector)['role_association']
    assert check(h+intro+link+sector)['listed_introduction']
    assert not check(h+link+sector)['role_association']
    assert not check(h+intro.replace('<p>', '<p hidden>')+link)['role_association']
    assert not check(h+intro+intro+link)['role_association']
    assert not check(h+intro+'<p>Elenco aziende richiedenti l’iscrizione</p>'+link)['role_association']
    assert not check(h+intro+link+link)['role_association']
    assert not check(h+intro+link.replace('aziende_iscritte_2026-12-14.pdf</a>','Scarica allegato</a>'))['role_association']
    assert not check(h+intro+link, p='/it/prefetture/vibo-valentia/other')['role_association']
    assert not check(h+intro+sector, candidate='/sites/default/files/17/2026-12/aziende_iscritte_nella_sezione-i-2026-12-14.pdf')['role_association']
    other = '<a href="/sites/default/files/17/2026-12/aziende_iscritte_2026-12-01.pdf">aziende_iscritte_2026-12-01.pdf</a>'
    assert not check(h+intro+link+other)['role_association']


def test_listed_cell_profile_has_independent_header_and_holds_blank_row():
    result = vibo.document_profile(pdf('listed',extra_unresolved=True),'listed')
    assert result['listing_review'] == dict(header_verified=True, exact_candidate_rows=1,
                                           blank_agreement_rows=1, threshold_met=False)
    assert result['unresolved_rows'] == 1 and not result['physical_partition_reviewable']
    assert 'listing_review' not in vibo.document_profile(pdf('applicant'),'applicant')
    assert 'listing_review' not in vibo.document_profile(pdf('listed',footer='14/12/2026'),'listed')


def test_listed_review_exact_cells_dated_unique_and_no_status_inference():
    header = list(map(str,range(11)))
    def pair(i, day='01/01/2026', expiry='01/01/2027'):
        # Synthetic rows only; a nonempty status is not interpreted as legal validity.
        row = ['fictional','town','',f'{i:011}','I','01/12/2025',day,expiry,'recorded','','']
        return row,list(row)
    first = [(header,header), *(pair(i) for i in range(12))]
    second = [(header,header),pair(11),pair(12,day='15/12/2026'),pair(13,day='31/02/2026'),
              pair(14,expiry='01/01/2025'),pair(15,expiry='unreadable'),
              pair(16),pair(17),pair(18),pair(19),pair(20),pair(21),pair(22)]
    for i in range(6,13):
        second[i][1][-1] = 'different non-key cell'
    result=vibo._listed_review([first,second],header,vibo.date(2026,12,14))
    assert result == dict(header_verified=True,exact_candidate_rows=17,blank_agreement_rows=0,
                          threshold_met=True,candidate_keys=11,held_or_repeated_rows=13,
                          non_linkable_floor_met=True)
    assert 'fictional' not in repr(result) and '00000000001' not in repr(result)
    # A conflict in just one reader vetoes the key throughout the pair.
    second[6][1][3]=first[1][0][3]
    assert vibo._listed_review([first,second],header,vibo.date(2026,12,14))['candidate_keys']==10
    second[7][1][3]=first[2][0][3]
    assert not vibo._listed_review([first,second],header,vibo.date(2026,12,14))['threshold_met']
    second[0]=(header,header[::-1])
    assert vibo._listed_review([first,second],header,vibo.date(2026,12,14))=={'header_verified':False}
