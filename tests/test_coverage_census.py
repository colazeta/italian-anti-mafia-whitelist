import json
import pytest
from test_reviewed_publication_isolation import script
from test_rotating_coverage import _fixture, RIGHT, LEFT, PAGE

c = script('coverage_census')


@pytest.mark.parametrize('split', [True,False])
def test_review_does_not_promote_a_pair_or_leak_data(tmp_path, monkeypatch, split):
    args, reads = _fixture(monkeypatch,second_page=split)
    proofs, result = c.census(*args,root=tmp_path)
    assert result['gaps'] == 1 and result['publications'] == result['approvals'] == 0
    assert result['results'][0]['status'] == 'distinct_labelled_pair'
    assert len(proofs['prova']) == len(reads) == 3+split
    assert not any(x in json.dumps(result) for x in [PAGE, LEFT, RIGHT, 'capture_id','private source row'])


@pytest.mark.parametrize('case',['incomplete','unbound','same','filename','unavailable'])
def test_unqualified_evidence_is_never_a_pair(tmp_path,monkeypatch,case):
    args, reads = _fixture(monkeypatch,applicant='richiedenti.pdf' if case=='filename' else 'Elenco richiedenti')
    report = args[0]['robots']['prova']
    if case=='incomplete':
        report['status']='partial'
    if case=='unbound':
        report['resources'][LEFT]['resolved_url']=RIGHT
    if case=='same':
        old=report['resources'][LEFT]
        new=report['resources'][RIGHT]
        new['sha256']=new['archived_sha256']=new['capture_history'][0]['sha256']=old['sha256']
    if case=='unavailable':
        monkeypatch.setattr(c.rotation,'_verify',lambda *a: (_ for _ in ()).throw(ValueError('secret')))
    _, result = c.census(*args,root=tmp_path)
    assert result['results'][0]['status']!='distinct_labelled_pair'
    assert 'secret' not in json.dumps(result)


@pytest.mark.parametrize('bad', ['none', 'orphan', 'reused', 'stale', 'missing', 'changed_page', 'store'])
def test_private_intake_requires_both_current_independent_receipts(tmp_path, monkeypatch, bad):
    from test_capture_bindings import case, run, store, bindings
    from white_list_archive.acquisition import intake_evidence

    catalog, pins, payload = case(tmp_path, 'html' if bad == 'changed_page' else 'pdf')
    if bad == 'changed_page':
        from hashlib import sha256
        for pin in pins:
            key = pin['url']
            payload[key] = payload[key].replace(b'<table>', b'<table><tr><td>test</td></tr>')
            pin.update(byte_size=len(payload[key]), sha256=sha256(payload[key]).hexdigest())
        (tmp_path / bindings.BINDINGS).write_text(json.dumps(dict(schema_version=1, bindings=pins)))
    robot = bindings.enrol(catalog, tmp_path)['robots'][0]
    evidence = store()
    old = run(tmp_path, evidence, robot, payload)
    url = pins[0]['url']
    if bad == 'changed_page':
        payload[url] = payload[url].replace(b'<table>', b'<!-- fresh token --><table>')
    report = run(tmp_path, evidence, robot, payload, old)
    res = report['resources'][url]
    if bad == 'orphan':
        res.pop('reviewed_capture_history')
    if bad == 'stale':
        res['reviewed_capture_history'][0]['checked_at'] = old['checked_at']
    if bad == 'reused':
        res['reviewed_capture_history'][0]['capture_id'] = res['capture_ids'][0]
    if bad == 'missing':
        res['capture_ids'] = []
    if bad == 'store':
        evidence = None
    private = {}
    out = intake_evidence.readback(robot, report, evidence, private)
    if bad == 'none':
        assert out == {'status': 'receipts_verified'}
        assert len({p['capture_id'] for p in private.values()}) == 4
    elif bad == 'changed_page':
        assert out['status'] == 'html_changed' and out['comparison']['listed']['tables_equal']
    else:
        assert out == {'status': 'readback_unverified'}
    assert not any(word in json.dumps(out) for word in ('capture_id','sha256','http','token','Imprese'))


def test_html_equality_is_separate_from_a_physical_review():
    from white_list_archive.acquisition.intake_evidence import _table_review
    from white_list_archive.acquisition.la_spezia_archive_preflight import _HEADER_CONTRACTS
    head = ''.join(f'<td>{x}</td>' for x in _HEADER_CONTRACTS['applicant'])
    body = ('<html>Ultimo aggiornamento 3 dicembre 2026<table><tr>' +head+
            '</tr><tr><td>private text</td><td>address</td><td></td><td>00000000000</td>'
            '<td>Sez. 1</td><td>08/11/2026</td><td>unknown</td></tr></table></html>').encode()
    report = _table_review(body, 'applicant', '2026-12-13T00:00:00Z', 2)
    assert report['page_update_marker'] == '2026-12-03' and not report['edition_approved']
    assert report['attributable'] == report['outcomes'] == 1
    assert 'private' not in str(report) and 'unknown' not in str(report)
    assert _table_review(body, 'applicant', '2026-12-13T00:00:00Z', 3) == {'status': 'inconsistent_row_count'}

@pytest.mark.parametrize('authority,label,expected', [
    ('treviso', 'elenco delle imprese in attesa di iscrizione nella white list', 'applicant'),
    ('latina', 'elenco generale dei fornitori', 'listed'),
    ('treviso', 'elenco generale dei fornitori', None),
    ('latina', 'elenco delle imprese in attesa di iscrizione nella white list', None),
    (None, 'elenco generale dei fornitori', None),
    (None, 'elenco delle imprese in attesa di iscrizione nella white list', None),
    ('treviso', 'elenco delle imprese in attesa di iscrizione nella white list.pdf', None),
    ('treviso', 'modello per imprese in attesa di iscrizione nella white list', None),
    ('latina', 'elenco generale dei fornitori.pdf', None),
])
def test_exact_authority_attachment_label_aliases(authority, label, expected):
    assert c.classify(label, authority) == expected


@pytest.mark.parametrize("problem", [
    None, "page", "unlinked", "missing", "extra", "stale", "redirect", "mimetype",
    "oversize", "duplicate", "not_captured", "not_discovered", "receipt", "geometry", "labelled_receipt",
])
def test_current_workbooks_require_live_links_and_independent_archive_proof(tmp_path, monkeypatch, problem):
    from io import BytesIO
    from hashlib import sha256
    from openpyxl import Workbook

    args, _ = _fixture(monkeypatch)
    report = args[0]["robots"]["prova"]
    resources = report["resources"]
    files = {}
    for i, url in enumerate([LEFT, RIGHT]):
        path = url.replace(".pdf", ".xlsx")
        w = Workbook()
        w.active.append(["Denominazione", "Codice fiscale", "Data iscrizione"])
        w.active.append(["private row", str(i), None])
        buf = BytesIO()
        w.save(buf)
        files[path] = buf.getvalue()
        r = resources[path] = resources.pop(url)
        body = files[path]
        sha = sha256(body).hexdigest()
        r.update(resolved_url=path, archived_sha256=sha)
        for part in (r, r["capture_history"][0]):
            part.update(sha256=sha, byte_size=len(body),
                        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    one, two = files
    monkeypatch.setitem(c.worksheet_titles.ORIGINALS, "prova",
                        {resources[one]["sha256"]: len(files[one]), "a"*64: 234})
    links = list(files)
    report.update(discovered_documents=list(files), captured_urls=list(resources))
    last = resources[two]
    if problem == "page":
        resources[PAGE]["resolved_url"] = PAGE + "/other"
    if problem == "unlinked":
        links.remove(two)
    if problem == "missing":
        del resources[two]
    if problem == "extra":
        links.append(two.replace("2.xlsx", "3.xlsx"))
    if problem == "stale":
        last["last_checked_at"] = "2026-01-01T10:00:00Z"
    if problem == "redirect":
        last["resolved_url"] = one
    if problem == "mimetype":
        last["capture_history"][0]["content_type"] = "application/pdf"
    if problem == "oversize":
        last["byte_size"] = last["capture_history"][0]["byte_size"] = 100001
    if problem == "duplicate":
        last["sha256"] = last["archived_sha256"] = last["capture_history"][0]["sha256"] = resources[one]["sha256"]
    if problem == "not_captured":
        report["captured_urls"].remove(two)
    if problem == "not_discovered":
        report["discovered_documents"].remove(two)
    if problem == "geometry":
        from white_list_archive.acquisition import new_authority_archive_probe
        def fail(*a):
            raise ValueError("private geometry")
        monkeypatch.setattr(new_authority_archive_probe, "workbook_structure", fail)

    def verify(store, entry):
        url = entry["url"]
        if url == PAGE:
            if problem == "labelled_receipt":
                return (f'<a href="{one}">White List.xlsx</a><a href="{two}">Elenco richiedenti</a>'
                        .encode(), {"sha256":"1"*64})
            return "".join(f'<a href="{u}">White List.xlsx</a>' for u in links).encode(), {"sha256":"1"*64}
        if problem in ("receipt", "labelled_receipt") and url == two:
            raise ValueError("private value")
        return files[url], {"sha256": resources[url]["sha256"]}

    monkeypatch.setattr(c.rotation, "_verify", verify)
    proofs, result = c.census(*args, root=tmp_path)
    row = result["results"][0]
    review = row["workbooks"]
    expected = {"page": "recover_landing_evidence", "labelled_receipt": "verify_archived_page"}.get(
        problem, "review_documentary_roles")
    assert row["delivery"]["next_action"] == expected
    assert result["approvals"] == result["publications"] == 0
    assert result["workbook_checks"] == 1
    assert all(v not in json.dumps(result) for v in ("private row", "sample1.xlsx", "Denominazione"))
    assert "private" not in json.dumps(review)
    if problem is None:
        assert review["status"] == "diagnostic_only"
        assert review["changed_since_reference"] == 1
        assert len(review["originals"]) == 2 and len(proofs["prova"]) == 3
        for output in review["originals"].values():
            assert output["grid"][0]["physical_rows"] == 2
            assert output["grid"][0]["recognised_header_role_counts"] == {
                "name": 1, "identifier": 1, "listing_date": 1}
    else:
        assert review["status"] == "unverified"
        if problem in ("receipt", "labelled_receipt"):
            assert review["originals"][resources[two]["sha256"]] == {"unverified": "receipt"}
            assert "grid" in review["originals"][resources[one]["sha256"]]
        elif problem == "geometry":
            assert all(x["grid_unverified"] for x in review["originals"].values())
        else:
            assert "originals" not in review


@pytest.mark.parametrize("problem", [None, "different", "stale", "further", "missing", "same_receipt", "budget"])
def test_vercelli_needs_a_direct_current_independent_landing(tmp_path, problem):
    from test_archive_first_replay import store

    prefix = "https://prefettura.interno.gov.it/it/prefetture/vercelli/evidenza/"
    page = prefix + "white-list"
    target = prefix + "aggiornamento-wl-15-dicembre-2026"
    evidence = store()
    robot = dict(authority_key="vercelli", landing_pages=[page], allowed_hosts=["prefettura.interno.gov.it"],
                 max_depth=2, max_requests=1 if problem == "budget" else 3, time_budget_seconds=60,
                 population_mapping_reviewed=False, sources=[])
    requests = []

    def fetch(url, *args, **kwargs):
        requests.append(url)
        body = b"<h1>White List</h1>"
        if problem == "different" and url == target:
            body += b"<!-- changed -->"
        resolved = target + "-other" if problem == "further" and url == target else target
        return dict(status=200, body=body, resolved_url=resolved, content_type="text/html")

    report = c.rotation.robots.run_robot(robot, fetch=fetch, store=evidence, work_dir=tmp_path, pause=0)
    assert requests == ([page] if problem == "budget" else [page, target])
    resources = report["resources"]
    if problem == "stale":
        resources[target]["last_checked_at"] = "2026-01-01"
    if problem == "missing":
        del resources[target]
    if problem == "same_receipt":
        resources[page]["capture_ids"] = resources[target]["capture_ids"]
    proofs = {}
    item = c.inspect(report, robot, evidence, proofs)
    assert resources[page]["resolved_url"] == target
    assert item["pages"] == (1 if not problem else 0)
    if problem:
        assert not proofs and "direct_landing_verified" not in item
    else:
        assert item["status"] == "layout_review" and item["direct_landing_verified"]
        assert proofs["page_0"]["capture_id"] == resources[target]["capture_ids"][0]
        assert target not in json.dumps(item)
