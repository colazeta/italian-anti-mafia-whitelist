"""Public deployment of closed company editions without touching individual rows."""
from copy import deepcopy
from pathlib import Path
from urllib.error import HTTPError

import pytest

from test_archive_commit import pair
from test_company_projection import example
from test_reviewed_publication_isolation import script
from white_list_archive.publishing.companies import encode, project, summary

ci = script('company_index')


@pytest.fixture
def batch(pair):
    registry,changes = example(pair)
    return project(registry,changes)


def test_coherent_replacement_and_no_date_regression(batch):
    prior = deepcopy(batch)
    for s in prior['series']:
        s['date'] = '2000-01-01'
    assert ci.combine(prior,[batch]) == batch
    assert ci.combine(batch,[prior]) == batch
    prior['series'][0]['date'] = '2099-01-01'
    with pytest.raises(ValueError,match='Partial'):
        ci.combine(prior,[batch])
    with pytest.raises(ValueError,match='Repeated'):
        ci.combine(batch,[batch,batch])
    prior['series'][0]['authority'] = 'another'
    with pytest.raises(ValueError,match='scope'):
        ci.combine(batch,[prior])


def test_suppressed_name_stays_suppressed_and_conflicting_identity_excluded(batch):
    x,y = [s['rows'][0] for s in batch['series']]
    x['identifier'] = y['identifier']
    x['name'] = ''
    result = summary(ci.combine(batch,[]))
    assert result['corporate'] == 2 and result['names'] == 0 and result['identifiers'] == 1
    assert y['name']
    x['name'] = 'ECOLOGIA SRL'
    assert summary(ci.combine(batch,[]))['corporate'] == 0


def test_artifact_is_bound_to_trial_and_metadata(batch,pair,tmp_path):
    trial = pair[0]
    path = tmp_path/'trial.json'
    path.write_bytes(encode(trial))
    pin = dict(corporate_projection=summary(batch))
    assert ci.checked(encode(batch),path,pin) == batch
    with pytest.raises(ValueError):
        ci.checked(encode(batch)+b' ',path,pin)
    batch['series'][0]['population'] = 'operational_mixed'
    with pytest.raises(ValueError,match='source mismatch'):
        ci.checked(encode(batch),path,dict(corporate_projection=summary(batch)))


def test_review_changes_are_detected(monkeypatch, tmp_path):
    from shutil import copytree
    assert ci.reviews()
    copytree(ci.ROOT,tmp_path/'reviews')
    monkeypatch.setattr(ci,'ROOT',tmp_path/'reviews')
    path = next((ci.ROOT/'editions').glob('*.md'))
    path.write_bytes(path.read_bytes()+b'changed')
    with pytest.raises(ValueError,match='decision'):
        ci.reviews()


def test_reuse_public_release_before_opening_archive(monkeypatch,tmp_path):
    import sys
    from types import SimpleNamespace
    # The cache contract is independent of real checkout ancestry. The Pages
    # premerge job exercises the real verifier against the committed receipts.
    receipt = tmp_path/'review_receipts'/'case.json'
    receipt.parent.mkdir()
    receipt.write_text('{}')
    monkeypatch.setattr(ci,'ROOT',tmp_path)
    monkeypatch.setattr(ci,'reviews',lambda: {'digest': (Path('case.json'), {})})
    events = []
    verifier = SimpleNamespace(verify=lambda path: events.append(('verify',path)))
    monkeypatch.setitem(sys.modules,'verify_company_review_receipts',verifier)
    monkeypatch.setattr(ci,'fetch',lambda *args: events.append(('fetch',args[0])))
    ci.prepare(tmp_path/'new')
    assert events == [('verify',receipt),('fetch','digest')]
    assert not (tmp_path/'new').exists()

    def fail(*args):
        raise HTTPError('x',403,'forbidden',{},None)
    monkeypatch.setattr(ci,'fetch',fail)
    with pytest.raises(HTTPError):
        ci.prepare(tmp_path/'new')

    def invalid(path):
        raise ValueError('invalid worksheet')
    verifier.verify = invalid
    with pytest.raises(ValueError,match='invalid worksheet'):
        ci.prepare(tmp_path/'new')


def test_online_readback_checks_entire_download_and_interface(monkeypatch, batch):
    expected = ci.report(batch)
    base = ci.snapshot.PAGES_URL
    monkeypatch.setenv('PAGES_URL',base)
    seen = []
    def fetch(url, size):
        assert url.startswith(base)
        name = url[len(base):].split('?')[0]
        seen.append(name)
        if name in ('data/presenze.json', 'data/presenze.csv'):
            from white_list_archive.publishing.presences import exports
            return exports(ci.SELECTOR.parent)[Path(name).name]
        return encode(batch) if name.endswith('.json') else (ci.SITE/name).read_bytes()
    monkeypatch.setattr(ci.snapshot,'download',fetch)
    ci.confirm(expected,attempts=1)
    assert seen == ['data/companies.json','index.html','app.js','companies.js','styles.css','data/presenze.json','data/presenze.csv']
    with pytest.raises(ValueError):
        ci.confirm(dict(expected,names=999),attempts=1)
    monkeypatch.setattr(ci.snapshot, 'download',
                        lambda url, size: b'wrong' if 'presenze.csv?' in url else fetch(url, size))
    with pytest.raises(ValueError, match='Different live national selection'):
        ci.confirm(expected, attempts=1)
    monkeypatch.setattr(ci.snapshot,'download',lambda *a: b'{}')
    with pytest.raises(ValueError):
        ci.confirm(expected,attempts=1)
    monkeypatch.setenv('PAGES_URL','https://example.invalid/')
    with pytest.raises(ValueError):
        ci.confirm(expected,attempts=1)


def test_main_only_replay_and_privilege_separation():
    text = Path('.github/workflows/public-pages.yml').read_text()
    locate, rest = text.split('  prepare-companies:\n')
    prepare,rest = rest.split('  retain-companies:\n')
    retain,public = rest.split('  build:\n')
    for section in (prepare,retain):
        assert "github.ref == 'refs/heads/main'" in section and "github.event_name != 'pull_request'" in section
    assert 'contents: write' not in prepare and 'GH_TOKEN' not in prepare
    assert 'EVIDENCE_SECRET_ACCESS_KEY' in prepare and 'EVIDENCE_' not in locate+retain+public
    assert 'approved-companies/*.json' in prepare and 'DATABASE_URL' not in text
    assert 'contents: write' in retain and 'artifact-ids:' in retain
    assert 'company_index.py verify' in public and text.count('actions/deploy-pages@') == 1


def test_per_authority_live_receipt_includes_zero_yield_and_rejects_drift(batch,monkeypatch):
    first,second = batch['series']
    second['rows'] = []
    before = ci.report(batch)
    editions = before['editions']
    assert editions[first['authority']][first['key']] == [
        first['date'],first['total'],len(first['rows']),sum(bool(r['name']) for r in first['rows'])]
    assert editions[second['authority']][second['key']] == [second['date'],second['total'],0,0]
    assert not any(row['identifier'].encode() in encode(editions) for row in first['rows'])
    monkeypatch.setenv('PAGES_URL',ci.snapshot.PAGES_URL)
    monkeypatch.setattr(ci.snapshot,'download',lambda *args: encode(batch))
    for pos,value in enumerate(['2001-01-01',9385,18,4]):
        wrong=deepcopy(before)
        wrong['editions'][second['authority']][second['key']][pos] = value
        with pytest.raises(ValueError,match='Unexpected corporate metrics'):
            ci.confirm(wrong,attempts=1)


def test_two_independent_batches_must_work_in_either_order(batch):
    prior=deepcopy(batch)
    other=deepcopy(batch)
    for s in prior['series']:
        s['date']='2000-01-01'
    for s in other['series']:
        for k in ('authority','register','key'):
            s[k]='next-'+s[k]
    result=ci.combine(prior,[batch,other])
    assert result==ci.combine(prior,[other,batch])
    assert len(ci.report(result)['editions']) == 2
    assert len(result['series']) == 4


def test_consultation_requires_same_edition_and_scope(batch):
    s = batch['series'][0]
    entry = dict(source_key=s['key'], register_key=s['register'], authority_key=s['authority'],
                 population_scope=s['population'], reference_date=s['date'], presences=s['total'])
    national = dict(series=[entry])
    assert ci.public_positions(national, batch) == {s['key']: s['rows']}
    for field in entry:
        changed = dict(series=[dict(entry, **{field: None})])
        assert ci.public_positions(changed, batch) == {}


def test_pending_release_has_no_preview_identifiers():
    from white_list_archive.publishing.presences import SELECTION
    for stem, sha in SELECTION.items():
        path = ci.TRIALS/(stem+'.json')
        batch = ci.pending_preview(path, {'trial_sha256': sha})
        assert batch['series'] and all(not row['rows'] for row in batch['series'])
        with pytest.raises(ValueError):
            ci.pending_preview(path, {'trial_sha256': '0'*64})


def test_qualified_name_round_trip_and_field_holds(batch):
    from white_list_archive.publishing import public_artifact as current_index
    assert current_index.qualified_stem("ALFA SRL A SOCIO UNICO") == "ALFA SRL"
    assert not current_index.qualified_stem("ALFA DI X SRL UNIPERSONALE")
    assert not current_index.qualified_stem("ALFA SRL UNIPERSONALE DI X")
    item = next(row for group in batch["series"] for row in group["rows"])
    item.update(name="ALFA SRL UNIPERSONALE", form="SRL")
    assert ci.report(batch)["sha256"] == ci.digest(encode(batch))
    assert item["name"] == "ALFA SRL UNIPERSONALE"
    item["form"] = "SPA"
    with pytest.raises(ValueError):
        current_index.validate_index(batch)


def test_literal_name_requires_unanimity():
    source = dict(identifiers=["12345678903"], identifier_field_raw="12345678903",
                  name="ALFA SRL UNIPERSONALE")
    item = dict(identifier="12345678903", name="")
    extra = {"a": [(("SRL", "ALFA"), item)]}
    assert ci.restore_names({"records": [source]}, extra) == 1
    assert item["name"] == source["name"]
    item["name"] = ""
    assert ci.restore_names({"records": [source, dict(source, name="ALFA SRL")]}, extra) == 0
    assert not item["name"]


def test_replacement_integrity_and_retirement():
    from white_list_archive.publishing.presences import SELECTION
    import json
    from white_list_archive.publishing.companies import encode
    key = "biella-listed"
    day = json.loads((ci.TRIALS/"biella-2026-12-14.json").read_bytes())["changes"][key]["reference_date"]
    source = dict(key=key, authority="biella", label="Biella", register="white", date=day,
                  url="https://prefettura.interno.gov.it/it", population="listed", total=2, rows=[])
    original = dict(schema_version=1, series=[source])
    item = dict(identifier="12345678903", name="", form="SRL", status="listed",
                listed="", expiry="", application="", sections=[])
    extra = [[key, day, item]]
    with pytest.raises(ValueError):
        ci.checked_extra(encode(extra))
    if SELECTION.get("biella-2026-12-14") == ci.EXTRA_TRIALS["biella-2026-12-14"]:
        data, count = ci.add_extra(original, extra)
        assert count == 1 and not source["rows"]
        assert ci.add_extra(data, extra)[1] == 0
        assert ci.add_extra(original, extra + [[key, day, dict(item, form="SPA")]])[1] == 0
    source["date"] = "2099-01-01"
    assert ci.add_extra(original, extra)[1] == 0


def test_live_index_verification_uses_only_standard_library():
    import os
    import subprocess
    import sys
    subprocess.run([sys.executable, "-S", "-c",
                    "from white_list_archive.publishing.public_artifact import index_summary"],
                   env=dict(os.environ, PYTHONPATH="src"), check=True)


def test_activity_dictionary_does_not_override_personal_signals():
    from white_list_archive.publishing.public_artifact import qualified_stem
    assert qualified_stem("ALFA CATERING SRL UNIPERSONALE") == "ALFA CATERING SRL"
    assert not qualified_stem("CATERING DI ALFA SRL UNIPERSONALE")
    assert not qualified_stem("ALFA BETA CATERING SRL UNIPERSONALE")
    assert not qualified_stem("A ALFA CATERING SRL UNIPERSONALE")


def test_punctuation_variants_preserve_source_spelling():
    raw = dict(identifiers=["12345678903"], identifier_field_raw="12345678903")
    names = ["ALFA SRL UNIPERSONALE", "Alfa SRL Unipersonale"]
    rows = [dict(raw, source_key=k, name=n) for k, n in zip("ab", names)]
    extra = {k: [(("SRL", "ALFA"), dict(identifier="12345678903", name=""))] for k in "ab"}
    assert ci.restore_names({"records": rows}, extra, expanded=True) == 2
    assert [extra[k][0][1]["name"] for k in "ab"] == names


def test_prefix_is_preserved_in_public_bytes(batch):
    from white_list_archive.publishing.public_artifact import prefix_stem
    assert prefix_stem("S.R.L. ALFA SCAVI") == "ALFA SCAVI S R L"
    assert not prefix_stem("SRL DI ALFA")
    assert not prefix_stem("SRL ALFA SPA")
    item = next(row for group in batch["series"] for row in group["rows"])
    item.update(name="S.R.L. ALFA SCAVI", form="SRL")
    assert ci.report(batch)["sha256"] == ci.digest(encode(batch))
    assert item["name"] == "S.R.L. ALFA SCAVI"


def test_benefit_is_a_qualifier_only_when_terminal():
    from white_list_archive.publishing.public_artifact import benefit_stem
    assert benefit_stem("ALFA SRL SOCIETÀ BENEFIT") == "ALFA SRL"
    assert benefit_stem("ALFA S.P.A. Societa' Benefit") == "ALFA S.P.A."
    for value in ("ALFA SRL SOCIETA BENEFIT IN BREVE ALFA SPA",
                  "ALFA SAS SOCIETA BENEFIT", "ALFA SOCIETA BENEFIT",
                  "ALFA SPA SRL SOCIETA BENEFIT", "ALFA SRL IN LIQUIDAZIONE SOCIETA BENEFIT"):
        assert not benefit_stem(value)


def test_benefit_withdrawal_and_duplicate_id(monkeypatch):
    record = dict(identifiers=["12345678903"], identifier_field_raw="12345678903", source_status="listed",
                  source_key="a", name="ALFA SRL SOCIETÀ BENEFIT")
    series = dict(key="a", date="2026-01-01", rows=[])
    base = dict(series=[series])
    item = dict(identifier="12345678903", name=record["name"], form="SRL", status="listed",
                listed="", expiry="", application="", sections=[])
    proof = ci.digest(encode([["a", series["date"], item]]))
    monkeypatch.setattr(ci, "BENEFIT_SHA", proof)
    current = deepcopy(base)
    ci.benefit_rows([record], base, current, set())
    assert current == base
    ci.benefit_rows([record], base, current, {"a"})
    ci.benefit_rows([record], base, current, {"a"})
    assert current["series"][0]["rows"] == [item]
    with pytest.raises(ValueError):
        ci.benefit_rows([record, dict(record, name="BETA SRL")], base, current, {"a"})


def test_benefit_held_name_is_rejected_in_actual_payload(batch):
    from white_list_archive.publishing.public_artifact import benefit_stem, validate_index
    value = "ALFA DI MARIO ROSSI SRL SOCIETÀ BENEFIT"
    assert benefit_stem(value, recognition_only=True) == "ALFA DI MARIO ROSSI SRL"
    assert benefit_stem(value) is None
    item = next(row for group in batch["series"] for row in group["rows"])
    item.update(name=value, form="SRL")
    with pytest.raises(ValueError):
        validate_index(batch)
    item["name"] = ""
    validate_index(batch)


def test_official_names_are_matched_by_observation_and_validated():
    from white_list_archive.publishing import companies, public_artifact
    from white_list_archive.publishing.official_names import parse
    item = dict(identifier="12345678903", name="", form="SRL", status="listed",
                listed="", expiry="", application="", sections=[])
    series = dict(key="a", authority="roma", label="Roma", register="white", date="2026-01-01",
                  url="https://prefettura.interno.gov.it/it", population="listed", total=2, rows=[item])
    data = dict(schema_version=1, series=[series])
    name = parse("Mario Rossi SRL unipersonale", companies.FORMS)
    partnership = parse("Alfa SNC di Mario Rossi in breve Alfa in liquidazione", companies.FORMS)
    records = [["a", series["date"], dict(item, **name)],
               ["a", series["date"], dict(item, **partnership, identifier="01234567897")]]
    # Use a check-digit-valid synthetic number.
    assert companies.valid_number(records[1][2]["identifier"])
    active = {"a": series["date"]}
    from copy import deepcopy
    partial = deepcopy(data)
    scoped = ci.apply_official(partial, records, active, existing_only={"a"})
    assert scoped["restored"] == 1 and not scoped["added"]
    assert len(partial["series"][0]["rows"]) == 1
    assert partial["series"][0]["rows"][0]["name"] == name["name"]
    report = ci.apply_official(data, records, active)
    assert report["added"] == report["restored"] == 1
    assert report["annotation"] == report["abbreviation"] == report["single_member"] == 1
    assert public_artifact.index_summary(data)["names"] == 2
    assert ci.apply_official(data, records, active)["added"] == 0
    series["rows"][0]["annotation"] = "invented"
    with pytest.raises(ValueError):
        public_artifact.validate_index(data)


def test_liquidation_is_an_observation_not_a_duplicate():
    from white_list_archive.publishing import companies
    from white_list_archive.publishing.official_names import parse
    item = dict(identifier="12345678903", name="Alfa SRL", form="SRL", status="listed",
                listed="", expiry="", application="", sections=[])
    series = dict(key="a", authority="roma", label="Roma", register="white", date="2026-01-01",
                  url="https://prefettura.interno.gov.it/it", population="listed", total=2, rows=[item])
    data = dict(schema_version=1, series=[series])
    records = [["a", series["date"], dict(item, **parse(name, companies.FORMS))]
               for name in ("Alfa SRL in liquidazione", "Alfa SRL")]
    for expected in [1, 0]:
        report = ci.apply_official(data, records, {"a": series["date"]})
        assert report["added"] == expected
        assert sorted(row["annotation"] for row in series["rows"]) == ["", "in liquidazione"]


def test_edition_matching_never_borrows_a_name():
    item = dict(identifier="12345678903", name="", form="SRL", status="listed",
                listed="", expiry="", application="", sections=[])
    series = dict(key="a", authority="roma", label="Roma", register="white", date="2026-01-01",
                  url="https://prefettura.interno.gov.it/it", population="listed", total=2, rows=[item])
    data = dict(schema_version=1, series=[series])
    row = dict(source_key="a", reference_date=series["date"], identifiers=[item["identifier"]],
               identifier_field_raw=item["identifier"], name="Mario Rossi SRL", source_status="listed")
    other = dict(row, source_key="b", name="Rossi Mario SRL")
    for rows in [[other], [dict(row, reference_date="2025-01-01")], [row, row],
                 [dict(row, source_status="pending")], [dict(row, name="Alfa SRL PEC x@example.it")]]:
        assert not ci.restore_edition_names(data, rows, {"a"})["restored"]
        assert not item["name"]
    assert ci.restore_edition_names(data, [row, other], {"a"})["restored"] == 1
    assert item["name"] == row["name"] and len(series["rows"]) == 1


def test_repeat_matching_preserves_counts_and_checks_each_field():
    item = dict(identifier="12345678903", name="", form="SRL", status="listed",
                listed="", expiry="", application="", sections=[])
    series = dict(key="a", authority="roma", label="Roma", register="white", date="2026-01-01",
                  url="https://prefettura.interno.gov.it/it", population="listed", total=2,
                  rows=[item, dict(item, status="pending")])
    data = dict(schema_version=1, series=[series])
    row = dict(source_key="a", reference_date=series["date"], identifiers=[item["identifier"]],
               identifier_field_raw=item["identifier"], name="Mario Rossi SRL", source_status="listed")
    pending = dict(row, source_status="pending")
    for rows in [[row], [row, row], [row, dict(pending, name="Rossi Mario SRL")]]:
        ci.restore_edition_names(data, rows, {"a"}, allow_repeated=True)
        assert all(not r["name"] for r in series["rows"])
    stats = ci.restore_edition_names(data, [pending, row], {"a"}, allow_repeated=True)
    assert stats["repeated"] == 2
    assert len(series["rows"]) == 2 and all(r["name"] == row["name"] for r in series["rows"])


def test_structured_annotations_and_address_boundary():
    from white_list_archive.publishing import companies
    from white_list_archive.publishing.official_names import structured

    def read(name):
        return structured(name, companies.FORMS)

    assert read("Edil Via Roma SRL")["name"] == "Edil Via Roma SRL"
    assert read("Rossi SRL già Bianchi SPA")["previous_name"] == "Bianchi SPA"
    assert read("Rossi SRL in liquidazione dal 2024")["annotation_date"] == "2024"
    assert read("Rossi SRL in liquidazione dal 1/5/2024")["annotation_date"] == "2024-05-01"
    rep = read("Rossi SRL legale rappresentante Mario Rossi")
    assert rep["name"] == "Rossi SRL" and rep["annotation"] == "legale rappresentante Mario Rossi"
    for bad in ["Rossi SRL Via Roma", "Via Roma 23 SRL", "Rossi SRL già",
                "Alfa SRL legale rappresentante Mario Rossi CF XXXXXX",
                "Rossi SRL in liquidazione dal 31/02/2024"]:
        assert not read(bad)


def test_public_annotation_fields_are_bound_to_source():
    from white_list_archive.publishing import companies, public_artifact
    from white_list_archive.publishing.official_names import structured
    row = dict(identifier="12345678903", status="listed", listed="", expiry="", application="", sections=[],
               **structured("Rossi SRL già Bianchi SPA", companies.FORMS))
    group = dict(key="a", authority="roma", label="Roma", register="white", date="2026-01-01",
                 url="https://prefettura.interno.gov.it/it", population="listed", total=1, rows=[row])
    data = dict(schema_version=1, series=[group])
    public_artifact.validate_index(data)
    for field in ("annotation_type", "previous_name", "annotation_date", "annotation"):
        original = row[field]
        row[field] = "alterato"
        with pytest.raises(ValueError):
            public_artifact.validate_index(data)
        row[field] = original


def test_source_positions_keep_observations_distinct():
    from white_list_archive.publishing import companies
    from white_list_archive.publishing.source_positions import literal
    batch = script("residual_review").batch
    group = dict(key="a", date="2026-01-01", total=4, rows=[])
    row = dict(source_key="a", reference_date=group["date"], name="Mario Rossi", source_status="pending",
               identifiers=[], identifier_field_raw="")
    pair = dict(row, identifiers=["12345678903","01234567897"], identifier_field_raw="12345678903 / 01234567897")
    invalid = dict(row, name="Trasporti di Mario Rossi", identifiers=["12345678904"], identifier_field_raw="12345678904")
    personal = dict(row, identifiers=["XXXXXX00X00X000X"], identifier_field_raw="XXXXXX00X00X000X")
    items, counts = batch([row, pair, invalid, personal], [group], {"a"})
    assert len({r["position"] for _, _, r in items}) == counts["visible"] == 4
    assert all(not r["identifier"] for _, _, r in items)
    assert counts["invalid"] == counts["multiple"] == counts["personal"] == 1
    assert b"XXXXXX00X00X000X" not in encode(items)
    assert literal("Rossi CF XXXXXX00X00X000X", companies) is None
    assert literal("Mario Rossi Via Roma 23", companies) is None
    remaining, stats = batch([row, pair, invalid, personal], [group], {"a"}, {("a", 1)})
    assert len(remaining) == 3 and stats["already_proposed"] == 1
    group["rows"] = [r for _, _, r in items]
    assert not batch([row, pair, invalid, personal], [group], {"a"})[0]


def test_source_fields_bound_to_edition():
    from white_list_archive.publishing import public_artifact
    item = dict(identifier="", position="a/2026-01-01/1", name="Mario Rossi", form="",
                status="other_or_unknown", status_text="in verifica", listed="", expiry="",
                application="", sections=[], source_codes=[dict(kind="CF", value="12345678904", valid=False)])
    group = dict(key="a", authority="roma", label="Roma", register="white", date="2026-01-01",
                 url="https://prefettura.interno.gov.it/it", population="listed", total=2, rows=[item])
    data = dict(schema_version=1, series=[group])
    public_artifact.validate_index(data)
    for change in (dict(position="b/2026-01-01/1"), dict(identifier="12345678904"),
                   dict(status_text="Mario Rossi"), dict(form="SRL"), dict(name="Alfa PEC x@example.it"),
                   dict(source_codes=[dict(kind="CF", value="XXXXXX00X00X000X", valid=False)])):
        group["rows"] = [dict(item, **change)]
        with pytest.raises(ValueError):
            public_artifact.validate_index(data)
    group["rows"] = [item, item]
    with pytest.raises(ValueError):
        public_artifact.validate_index(data)


def test_salerno_verified_documentary_overlay():
    from white_list_archive.publishing import public_artifact
    from white_list_archive.publishing.documentary_depth import groups, source_cells
    applicant = next(s for s in groups("salerno") if s["population_scope"] == "applicant")
    key = applicant["source_key"]
    item = dict(identifier="12345678903", position=key+"/2026-12-26/2119", name="Alfa SRL", form="SRL",
                status="documented_request", status_text="documented_request", listed="", expiry="",
                application="2026-06-15", sections=["I"], source_codes=[dict(kind="fonte", value="12345678903", valid=True)])
    group = dict(key=key, authority="salerno", label=applicant["authority_name"], register=applicant["register_key"],
                 date="2026-12-26", url=applicant["source_url"], population="applicant", total=352, rows=[item])
    public_artifact.validate_index(dict(schema_version=1, series=[group]))
    assert source_cells(applicant, None) == {"documented_request": 352}
    with pytest.raises(ValueError):
        source_cells(applicant, group)
    group["rows"] = [dict(item, position=key+"/2026-12-26/"+str(i)) for i in range(1,352)]
    with pytest.raises(ValueError):
        source_cells(applicant, group)
    group["rows"].append(item)
    assert source_cells(applicant, group) == {}
    for change in (dict(total=351), dict(date="2026-12-27"), dict(population="listed")):
        with pytest.raises(ValueError):
            source_cells(applicant, dict(group, **change))
    item["status"] = "pending"
    with pytest.raises(ValueError):
        public_artifact.validate_index(dict(schema_version=1, series=[dict(group, rows=[item])]))
    with pytest.raises(ValueError):
        ci.salerno_series(b"[]")


@pytest.mark.parametrize("scenario", ["present", "race", "mismatch", "missing", "denied"])
def test_retention_requires_verified_payload_even_after_concurrent_create(tmp_path, monkeypatch, scenario):
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setattr(ci, "reviews", lambda: {})
    monkeypatch.setattr(ci, "checked_extra", lambda data: None)
    (tmp_path / (ci.EXTRA_SHA + ".json")).write_bytes(b"{}")
    created = []
    def create(*args, **kwargs):
        created.append(True)
        raise ci.subprocess.CalledProcessError(1, ["gh"])
    def read():
        if scenario == "denied":
            raise HTTPError("fixture", 403, "denied", {}, None)
        if scenario == "present" or (created and scenario == "race"):
            return
        if created and scenario == "mismatch":
            raise ValueError("invalid payload")
        raise HTTPError("fixture", 404, "absent", {}, None)
    monkeypatch.setattr(ci, "fetch_extra", read)
    monkeypatch.setattr(ci.subprocess, "run", create)
    monkeypatch.setattr(ci.time, "sleep", lambda _: None)
    if scenario in ("missing", "denied", "mismatch"):
        with pytest.raises(ValueError if scenario == "mismatch" else HTTPError):
            ci.retain(tmp_path)
    else:
        ci.retain(tmp_path)
    assert len(created) == int(scenario not in ("present", "denied"))


@pytest.mark.parametrize("scenario", ["delayed", "missing", "denied", "mismatch"])
def test_corporate_release_readback_avoids_negative_cache_and_stays_bounded(tmp_path, monkeypatch, batch, pair, scenario):
    body = encode(batch)
    pin = dict(corporate_projection=summary(batch))
    sha = pin["corporate_projection"]["sha256"]
    trial = tmp_path / "trial.json"
    trial.write_bytes(encode(pair[0]))
    directory = tmp_path / "assets"
    directory.mkdir()
    (directory / (sha + ".json")).write_bytes(body)
    monkeypatch.setattr(ci, "reviews", lambda: {sha: (trial, pin)})
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    reads, creates, sleeps = [], [], []
    url = f"{ci.REPO}/releases/download/companies-{sha}/{sha}.json"

    def download(actual, limit):
        assert actual.startswith(url + "?readback=")
        assert limit == len(body)
        assert actual not in reads  # no cached negative response reused
        reads.append(actual)
        if scenario == "denied":
            raise HTTPError(actual, 403, "denied", {}, None)
        if creates and scenario == "mismatch":
            return body[:-1] + b" "  # same size, wrong digest
        if creates and scenario == "delayed" and len(reads) == 7:
            return body
        raise HTTPError(actual, 404, "not propagated", {}, None)

    def create(args, **kwargs):
        assert args[:4] == ["gh", "release", "create", "companies-" + sha]
        creates.append(args)

    monkeypatch.setattr(ci.snapshot, "download", download)
    monkeypatch.setattr(ci.subprocess, "run", create)
    monkeypatch.setattr(ci.time, "sleep", sleeps.append)
    if scenario == "delayed":
        ci.retain(directory)
        assert len(reads) == 7 and len(creates) == 1 and sleeps == [3, 6, 9, 12, 15]
    else:
        with pytest.raises(ValueError if scenario == "mismatch" else HTTPError):
            ci.retain(directory)
        expected = {"missing": (10, 1, 8), "denied": (1, 0, 0), "mismatch": (2, 1, 0)}[scenario]
        assert (len(reads), len(creates), len(sleeps)) == expected


def test_extra_company_release_uses_fresh_readback(monkeypatch):
    urls = []
    monkeypatch.setattr(ci.snapshot, "download", lambda url, size: urls.append(url) or b"fixture")
    monkeypatch.setattr(ci, "checked_extra", lambda body: body)
    assert ci.fetch_extra() == ci.fetch_extra() == b"fixture"
    assert len(set(urls)) == 2 and all("?readback=" in u for u in urls)


def test_reviewed_trade_cells_bound_to_exact_position():
    from white_list_archive.publishing.public_artifact import validate_position
    from white_list_archive.publishing.reviewed_initials import CELLS
    from white_list_archive.publishing.field_boundaries import trade_form
    for (key, day, ordinal), name in CELLS.items():
        group = dict(key=key, date=day, total=ordinal)
        row = dict(position=f"{key}/{day}/{ordinal}", form=trade_form(name, ci.companies),
                   name=name, status="listed", status_text="listed", identifier="", source_codes=[],
                   listed="", expiry="", application="", sections=[])
        validate_position(group, row, set())
        with pytest.raises(ValueError):
            validate_position(group, dict(row, name=name+" TEL 12345678"), set())
        if key == "benevento-listed":
            with pytest.raises(ValueError):
                validate_position(group, dict(row, position=f"{key}/{day}/1"), set())


def test_field_boundaries():
    from white_list_archive.publishing.field_boundaries import display_name, trade_form
    for role in ("LEGALE RAPPRESENTANTE", "Amministratore", "Legale amministratore"):
        assert display_name("pescara-listed", "TEST SRL – "+role+" X") == "TEST SRL"
    assert display_name("modena-provincial-listed", "(cid:9)TEST SRL") == "TEST SRL"
    assert display_name("other", "(cid:9)TEST SRL") == "(cid:9)TEST SRL"
    assert trade_form("+ TEST SRL", ci.companies) is None


def test_reviewed_residue_binds_each_field(monkeypatch):
    from white_list_archive.publishing.public_artifact import validate_position
    from white_list_archive.publishing.small_positions import APPROVED
    group = dict(key="sample-listed", date="2026-09-11", total=2)
    item = dict(position="sample-listed/2026-09-11/1", form="SRL", name="TEST.IT SRL",
                status="listed", status_text="listed", identifier="", source_codes=[],
                listed="", expiry="", application="", sections=[])
    monkeypatch.setitem(APPROVED, ("sample-listed",group["date"],1),
                        ("SRL",ci.digest(ci.encode(item))))
    validate_position(group, item, set())
    for change in (dict(name="OTHER.IT SRL"),dict(expiry="2027-01-01"),
                   dict(position="sample-listed/2026-09-11/2"),dict(identifier="12345678901")):
        with pytest.raises(ValueError):
            validate_position(group,dict(item,**change),set())


def test_mixed_application_requires_own_date_and_code():
    from white_list_archive.publishing.small_positions import recover_name
    from types import SimpleNamespace
    parser = SimpleNamespace(_identifier=lambda row: "123", _date=lambda day:day)
    row = dict(name="Monsummano ETRURIA TRASPORTI Terme (PT), • autotrasporti per in 123 11.05.2026 s.r.l.s. Viale X",
               application_date="2026-05-11",source_key="pistoia-applicants")
    assert recover_name([row]*13,13,parser)=="ETRURIA TRASPORTI s.r.l.s."
    with pytest.raises(ValueError):
        recover_name([dict(row,application_date="2026-05-12")]*13,13,parser)


def test_small_supplement_bound_to_edition_and_position(monkeypatch):
    from white_list_archive.publishing.small_positions import matched_form
    key, day = "brindisi-listed", "2026-12-18"
    name = "SER…VIZI PER L'AMBIENTE SRL"
    assert matched_form(key,day,name) == "SRL"
    assert matched_form(key,"2026-12-19",name) is None
    assert matched_form(key,day,name+" TEL 123456") is None
    row = dict(position=f"{key}/{day}/1",name=name,form="SRL",identifier="",source_codes=[],
               listed="",expiry="",application="",sections=[],status="listed",status_text="listed")
    body = ci.encode([[key,day,row]])
    for field,value in (("SMALL_COUNT",1),("SMALL_SIZE",len(body)),("SMALL_SHA",ci.digest(body))):
        monkeypatch.setattr(ci,field,value)
    data = dict(series=[dict(key=key,date=day,total=2,rows=[])])
    entries = ci.checked_small(body)
    ci.add_small(data,entries)
    assert data["series"][0]["rows"] == [row]
    with pytest.raises(ValueError):
        ci.add_small(data,entries)
    with pytest.raises(ValueError):
        ci.checked_small(body+b" ")


def test_pordenone_application_needs_same_office_and_unique_match():
    from white_list_archive.publishing.small_positions import recover_name
    from types import SimpleNamespace
    parser = SimpleNamespace(_identifier=lambda r: r["code"])
    base = dict(source_key="pordenone-provincial-applicants", name="", code="sample",
                registered_office="Example",reference_date="2026-09-01")
    other = dict(base,source_key="pordenone-provincial-listed",name="ALFA SRL")
    for peers in ([other,other],[dict(other,registered_office="Elsewhere")],[dict(other,code="other")]):
        with pytest.raises(ValueError):
            recover_name([base]*27,27,parser,{other["source_key"]:peers})
    assert recover_name([base]*27,27,parser,{other["source_key"]:[other]}) == "ALFA SRL"


def test_cagliari_blank_is_never_an_edition_wide_exception(monkeypatch):
    from white_list_archive.publishing.small_positions import confirmed_cagliari
    key, day = "cagliari-listed", "2026-12-13"
    row = dict(position=f"{key}/{day}/1",name="",form="",identifier="",source_codes=[],
               listed="",expiry="",application="",sections=[],status="listed",status_text="listed")
    assert not confirmed_cagliari(key, day, row, ci.companies)
    body = ci.encode([[key,day,row]])
    for field,value in (("SMALL_COUNT",1),("SMALL_SIZE",len(body)),("SMALL_SHA",ci.digest(body))):
        monkeypatch.setattr(ci,field,value)
    with pytest.raises(ValueError):
        ci.checked_small(body)


def test_same_edition_reconciliation_preserves_ambiguity():
    from types import SimpleNamespace
    from white_list_archive.publishing.small_positions import repeated_name
    parser = SimpleNamespace(_identifier=lambda r: r["code"])
    base = dict(reference_date="2026-08-21", registered_office="Example", code="sample",
                observed_listing_date="2025-01-02", observed_expiry_date="2026-01-02")
    one = dict(base, name="ALFA")
    two = dict(base, name="BETA")
    assert repeated_name(base, [one,two], parser) == ""
    assert repeated_name(base, [one,dict(two,observed_expiry_date="2026-01-03")], parser) == "ALFA"
    assert repeated_name(base, [one,one], parser, application=True) == ""
    for key in ("code", "reference_date", "registered_office"):
        assert not repeated_name(base, [dict(one, **{key:"other"})], parser)


def test_ordinary_names_keep_typography_and_strip_fields():
    from white_list_archive.publishing.small_positions import ordinary_name
    def clean(key, value):
        return ordinary_name([dict(source_key=key,name=value)],1,None,{})
    assert clean("roma-listed","+ ALFA SRL 00100")=="+ ALFA SRL"
    assert clean("napoli-listed","ECO.IT SRL già ALFA")=="ECO.IT SRL"
    assert clean("imperia-applicants","ALFA – CANCELLATA")=="ALFA"
    assert clean("bari-listed","ALFA - 12345678901 - SEDE")=="ALFA"
    assert clean("pescara-listed","ALFA – legale rappresentante X")=="ALFA"
    with pytest.raises(ValueError,match="composite"):
        ordinary_name([dict(source_key="avellino-listed",name="A B",identifiers=["x","y"])],1,None,{})


def test_avellino_aligned_requires_pinned_pdf_and_exact_tokens(monkeypatch):
    from white_list_archive.publishing import small_positions as small
    from hashlib import sha256
    monkeypatch.setitem(small.AVELLINO_ALIGNED,19,(1,2,2,sha256(b"ALFA SRL").hexdigest()))
    row = dict(name="before ALFA SRL after", identifiers=["a","b"], source_row_ordinal=19,
               capture_sha256="9ada9195d72ba3b773448df0f0f46bab5efdd72ad7da35236bad389ad860eaf0")
    assert small.aligned_name(row,19)=="ALFA SRL"
    assert not small.aligned_observation("avellino-listed","2026-09-02",19)
    for field in ("name","identifiers","source_row_ordinal","capture_sha256"):
        with pytest.raises(ValueError):
            small.aligned_name(dict(row, **{field:"changed"}),19)
