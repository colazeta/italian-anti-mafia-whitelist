"""Check the exact documentary totals and the absence of individual data."""
import csv
import io
import json
from pathlib import Path

import pytest

from white_list_archive.publishing import observations, presences, minimal_positions


EXPECTED = {
    'trieste': ('listed', '2026-12-26', 39,
              'a3dcb7c53d445acccdd5aea389f170d376be327257f16588de8a80b03f9ecfeb'),
    'verbano-cusio-ossola': ('applicant', '2026-12-26', 73,
                            'b4b778d73dc4c9fe785af68b48317b3a18397302b02020f0d52abe642a1890e5'),
    'verona': ('applicant', '2026-12-26', 214,
              '774a31905ccbd3b009020e7652e372be46af216f7dc77d6400d6a053d7db935c'),
    'siena': ('listed', '2026-12-26', 14,
              '219f281e59707e60301674589ded240346e462fd5b016a06b77288c07bbc6dc7'),
    'vercelli': ('listed', '2026-12-26', 85,
                 '33862dbee87e6855998f05520cfe268b46661dc1144e6971ae11872a23898e43'),
    'isernia': ('listed', '2026-12-26', 42,
                  '5f4272d304079c9cb81dce645aa8e0ff95e564f08c31a11fe476ccb8612dd57b'),
}


@pytest.mark.parametrize("key", EXPECTED)
def test_one_documentary_group_only_for_the_reviewed_authority(key, monkeypatch):
    folder = Path(__file__).resolve().parents[1] / "data/publication"
    role, day, n, digest = EXPECTED[key]
    output = presences.exports(folder)
    national = json.loads(output["presenze.json"])
    [row] = [s for s in national["series"] if s["authority_key"] == key]
    assert row["authority_name"] == observations.AUTHORITY_NAMES.get(key, "Prefettura di " + key.title())
    assert row["source_key"] == key + "-observed-" + day.replace("-", "")
    assert row["coverage"] == "documentary_only" and row["date_basis"] == "observation"
    assert (row["population_scope"], row["reference_date"], row["presences"],
            row["sha256"]) == (role, day, n, digest)
    [flat] = [r for r in csv.DictReader(io.StringIO(output["presenze.csv"].decode()))
              if r["authority_key"] == key]
    assert flat == {k: str(v) for k, v in row.items()}
    assert row["source_url"] == observations.OBSERVATIONS[key]["url"]
    # Reproduce just this series in the residual projection.
    only = dict(series=[row], total=n)
    monkeypatch.setattr(presences, "SELECTION", {})
    monkeypatch.setattr(presences, "exports", lambda *a: {"presenze.json": presences.encode(only)})
    def render():
        return json.loads(minimal_positions.render(folder, b'{"records":[]}', {"series": []}))
    status = "documented_listing" if role == "listed" else "documented_request"
    assert render() == dict(schema_version=1, minimal=n, corporate=0,
                            series={row["source_key"]: dict(date=day, cells={status: n})})
    with pytest.raises(ValueError, match="Replace the observation"):
        observations.append_observations(dict(series=[row], total=n, authorities=1, partial_authorities=1))
    with pytest.raises(ValueError, match="Unsafe documentary cohort"):
        minimal_positions.render(folder, b'{"records":[]}', {"series": [{"key": row["source_key"]}]})
    row["presences"] = 9
    with pytest.raises(ValueError, match="Unsafe documentary cohort"):
        render()


@pytest.mark.parametrize('change', [
    {'source_url': 'https://prefettura.interno.gov.it/it/prefetture/spezia/evidenza/white-list'},
    {'source_url': 'https://prefettura.interno.gov.it/sites/default/files/example.pdf'},
    {'source_url': 'https://prefettura.interno.gov.it/it/prefetture/spezia/elenco-ditte-iscritte-alla-white-list'},
    {'sha256': '0' * 64}, {'reference_date': '2026-12-21'}, {'population_scope': 'listed'},
    {'presences': 12}, {'date_basis': 'source_reference'}, {'digest_basis': 'semantic'},
    {'authority_key': 'latina'}, {'register_key': 'other'}, {'extra': 'unapproved'},
])
def test_documentary_html_does_not_open_a_generic_exception(change):
    folder = Path(__file__).resolve().parents[1] / 'data/publication'
    national = json.loads(presences.exports(folder)['presenze.json'])
    [row] = [s for s in national['series'] if s['source_key'] == 'la-spezia-observed-20261226']
    row.update(change)
    message = 'Unreviewed external observation'
    with pytest.raises(ValueError, match=message):
        presences._check_selection(national)


EXPANDED = {
    'la-spezia-listed-observed-20261226': ('la-spezia', 'listed', '2026-12-26', 65,
        'raw', 'ba0726931dd0d5d1bb7ad8b0ebcca021bb08c01646aa93a7eea8158401143d98',
        'https://prefettura.interno.gov.it/it/prefetture/spezia/elenco-ditte-iscritte-alla-white-list'),
    'la-spezia-observed-20261226': ('la-spezia', 'applicant', '2026-12-26', 13,
        'raw', 'c1b8b81d88f283e74ddde34735a4753938aff464d9de40afb98472f1baa07bb7',
        'https://prefettura.interno.gov.it/it/prefetture/spezia/elenco-ditte-hanno-richiesto-iscrizione-alla-white-list'),
    'vibo-valentia-listed-observed-20261228': ('vibo-valentia', 'listed', '2026-12-28', 116,
        'raw', 'c67974a32b01912eec72d13b76e0cfa50f51ea6b9476848b91d105611f4017fc',
        'https://prefettura.interno.gov.it/sites/default/files/17/2026-12/aziende_iscritte_2026-12-14.pdf'),
    'vibo-valentia-observed-20261226': ('vibo-valentia', 'applicant', '2026-12-26', 218,
        'raw', 'b394df6b6bb28e6268cfa5678741605e3189b9b04010b1a9884fc2debfdb8361',
        'https://prefettura.interno.gov.it/sites/default/files/17/2026-12/aziende_che_hanno_fatto_richiesta_di_iscrizione_2026-12-14.pdf'),
    'monza-e-della-brianza-listed-observed-20261226': ('monza-e-della-brianza', 'listed', '2026-12-26', 116,
        'raw', '6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090',
        'https://prefettura.interno.gov.it/sites/default/files/105/2026-10/white-list-del-27.10.2026.pdf'),
    'monza-e-della-brianza-observed-20261226': ('monza-e-della-brianza', 'applicant', '2026-12-26', 49,
        'raw', '6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090',
        'https://prefettura.interno.gov.it/sites/default/files/105/2026-10/white-list-del-27.10.2026.pdf'),
    'latina-listed-observed-20261226': ('latina', 'listed', '2026-12-26', 41,
        'raw', 'd9adc0f12df6ae0426b59768548bba1d7a7c9be976472393dfe9d94eee957d64',
        'https://prefettura.interno.gov.it/sites/default/files/3/2026-12/el_gen_fornitori_rinnovi.doc'),
    'latina-observed-20261225': ('latina', 'applicant', '2026-12-25', 202,
        'raw', '46d88a802bac3664f30bcff6f714f02420cdd987523db03517a480561ca9f764',
        'https://prefettura.interno.gov.it/sites/default/files/3/2026-12/el_impr_richiedenti_prime-iscrizioni.doc'),
    'mantova-listed-observed-20261226': ('mantova', 'listed', '2026-12-26', 222,
        'raw', 'a4ec20ad71160805c705adaa8d7eeee849d90df83c58cc37cb365f7a7c555826',
        'https://prefettura.interno.gov.it/sites/default/files/53/2026-11/wl-mn_agg-30-ottobre-2026.xlsx'),
    'mantova-observed-20261226': ('mantova', 'applicant', '2026-12-26', 44,
        'raw', 'a4ec20ad71160805c705adaa8d7eeee849d90df83c58cc37cb365f7a7c555826',
        'https://prefettura.interno.gov.it/sites/default/files/53/2026-11/wl-mn_agg-30-ottobre-2026.xlsx'),
    'novara-listed-observed-20261226': ('novara', 'listed', '2026-12-26', 10,
        'raw', 'db8376d3a4fc4994e77f1f6261b482753eba7d2325b66513df6b04e0cd09c6e4',
        'https://prefettura.interno.gov.it/sites/default/files/0/2026-12/imprese-iscritte-white-list.xlsx'),
    'novara-observed-20261221': ('novara', 'applicant', '2026-12-21', 244,
        'raw', '7374d30bc6d5b7391bc19782b1c0890cfd9cd5a26176bda4739b335b04709edc',
        'https://prefettura.interno.gov.it/sites/default/files/0/2026-12/richiesta_di_iscrizione_white_list.xlsx'),
    'ragusa-listed-observed-20261226': ('ragusa', 'listed', '2026-12-26', 209,
        'bundle', '82dae9514e4315dc72e7fdf4e136ee1fda480fae55885d08acd88e65dff9089a',
        'https://prefettura.interno.gov.it/it/prefetture/ragusa/white-list-elenco-imprese-iscritte'),
    'ragusa-observed-20261221': ('ragusa', 'applicant', '2026-12-21', 42,
        'raw', 'f51cb53be28188402e66bb7c8e6a4a71679af32e2e4e70f83e1ef65057cfe8e5',
        'https://prefettura.interno.gov.it/sites/default/files/59/2026-12/elenco-imprese-richiedenti_0.pdf'),
    'rovigo-observed-20261226': ('rovigo', 'listed', '2026-12-26', 285,
        'raw', '35fe57e8f4da03f8d8cbcd9b1179054e53e791bed525f15c07acc7863eae289e',
        'https://prefettura.interno.gov.it/sites/default/files/0/2026-12/elenco-ditte-iscritte-wl_1.doc'),
    'rovigo-applicant-observed-20261226': ('rovigo', 'applicant', '2026-12-26', 42,
        'raw', '0988720bb88b16929362a4ed10e317cf386b079e6d5206430dd374d97331d2aa',
        'https://prefettura.interno.gov.it/sites/default/files/0/2026-12/elenco-ditte-richiedenti-iscrizione-wl_1.doc'),
    'salerno-listed-observed-20261226': ('salerno', 'listed', '2026-12-26', 696,
        'bundle', '72cc151ba02288a13a553fb4cc232da08d38c8fa8ba807dbd97d31fbd8c2389c',
        'https://prefettura.interno.gov.it/it/prefetture/salerno/evidenza/white-list'),
    'salerno-applicant-observed-20261226': ('salerno', 'applicant', '2026-12-26', 352,
        'bundle', 'ebffc7d8bffb3f05ba9f70dc494119d94ded535bf499a9287ffaa36d6f8b333e',
        'https://prefettura.interno.gov.it/it/prefetture/salerno/evidenza/white-list'),
    'sondrio-listed-observed-20261226': ('sondrio', 'listed', '2026-12-26', 132,
        'raw', '2536401fdb6a8991060dd62fa34988d616a9ed50f5fa4530fca61d35aaf25532',
        'https://prefettura.interno.gov.it/it/prefetture/sondrio/evidenza/white-list'),
    'sondrio-observed-20261226': ('sondrio', 'applicant', '2026-12-26', 27,
        'raw', 'ffe38a0973a4a2842a9cdd1d625d197cb76e65bbd74f7a23cb3afdb7784a9325',
        'https://prefettura.interno.gov.it/it/prefetture/sondrio/evidenza/white-list'),
    'varese-listed-observed-20261226': ('varese', 'listed', '2026-12-26', 199,
        'semantic', '887fc1b34da457f43db23409250e9e3c4e228e5e3065435eac119b572886a2b0',
        'https://prefettura.interno.gov.it/it/prefetture/varese/evidenza/white-list'),
    'vicenza-listed-observed-20261228': ('vicenza', 'listed', '2026-12-28', 265,
        'raw', 'f30cb448c69fcb78c083230584136c28cb135fe74404703da3925d88b6bdf0f5',
        'https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white_list-imprese_iscritte_4.xlsx'),
    'vicenza-observed-20261228': ('vicenza', 'applicant', '2026-12-28', 95,
        'raw', '20fa6c78c683dc39d89005c944e99e60cb7b579500cbb485cd7538c714c68327',
        'https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white-list-imprese-richiedenti_6.xlsx'),
}


def test_complete_replacement_with_no_double_count():
    folder = Path(__file__).resolve().parents[1] / 'data/publication'
    exports = presences.exports(folder)
    data = json.loads(exports['presenze.json'])
    keys = {v[0] for v in EXPANDED.values()}
    rows = {s['source_key']: s for s in data['series'] if s['authority_key'] in keys}
    assert set(rows) == set(EXPANDED)
    flat = {r['source_key']: r for r in csv.DictReader(io.StringIO(exports['presenze.csv'].decode()))
            if r['authority_key'] in keys}
    assert flat == {k: {col: str(v) for col, v in r.items()} for k, r in rows.items()}
    for key, r in rows.items():
        assert r['coverage'] == 'documentary_only' and r['date_basis'] == 'observation'
        assert (r['authority_key'], r['population_scope'], r['reference_date'], r['presences'],
                r['digest_basis'], r['sha256'], r['source_url']) == EXPANDED[key]
    assert len({(s['authority_key'], s['population_scope']) for s in rows.values()}) == len(EXPANDED)
    assert data['authorities'] == 106 and data['partial_authorities'] == 32
    monza = [r for r in rows.values() if r['authority_key'] == 'monza-e-della-brianza']
    assert sum(r['presences'] for r in monza) == 165
    assert all(r['authority_name'] == observations.AUTHORITY_NAMES['monza-e-della-brianza'] for r in monza)
    assert {r['source_key'] for r in monza} == {'monza-e-della-brianza-listed-observed-20261226',
                                               'monza-e-della-brianza-observed-20261226'}
    # Dropping one role must fail even if adjusted totals still reconcile.
    row = rows['salerno-listed-observed-20261226']
    data['series'].remove(row)
    data['total'] -= row['presences']
    with pytest.raises(ValueError, match='Incomplete documentary selection'):
        presences._check_selection(data)


@pytest.mark.parametrize('key', EXPANDED)
@pytest.mark.parametrize('field', ['authority_name', 'reference_date', 'source_url', 'source_key',
                                   'population_scope', 'date_basis', 'digest_basis', 'sha256', 'presences'])
def test_exact_linked_group(key, field):
    folder = Path(__file__).resolve().parents[1] / 'data/publication'
    data = json.loads(presences.exports(folder)['presenze.json'])
    row, = [s for s in data['series'] if s['source_key'] == key]
    row[field] = {'sha256': '0'*64, 'presences': row['presences'] + 10,
                  'reference_date': '2026-12-01'}.get(field, 'other')
    with pytest.raises(ValueError, match='Unreviewed external observation'):
        presences._check_selection(data)

def test_vibo_two_roles_are_aggregate_only(monkeypatch):
    folder = Path(__file__).resolve().parents[1] / 'data/publication'
    national = json.loads(presences.exports(folder)['presenze.json'])
    rows = [r for r in national['series'] if r['authority_key'] == 'vibo-valentia']
    assert len(rows) == 2 and sum(r['presences'] for r in rows) == 334
    assert {r['population_scope'] for r in rows} == {'listed', 'applicant'}
    monkeypatch.setattr(presences,'SELECTION',{})
    monkeypatch.setattr(presences,'exports',lambda *a: {'presenze.json':presences.encode(dict(series=rows,total=334))})
    minimal = json.loads(minimal_positions.render(folder,b'{"records":[]}',{'series':[]}))
    assert minimal['minimal']==334 and minimal['corporate']==0
    assert minimal['series']=={
        'vibo-valentia-listed-observed-20261228':dict(date='2026-12-28',cells={'documented_listing':116}),
        'vibo-valentia-observed-20261226':dict(date='2026-12-26',cells={'documented_request':218}),
    }


def test_vicenza_pair_replaces_both_old_observations_without_individuals(monkeypatch):
    from white_list_archive.publishing import documentary_depth
    folder = Path(__file__).resolve().parents[1] / 'data/publication'
    national = json.loads(presences.exports(folder)['presenze.json'])
    rows = [r for r in national['series'] if r['authority_key'] == 'vicenza']
    assert len(rows) == 2 and sum(r['presences'] for r in rows) == 360
    assert {r['population_scope'] for r in rows} == {'listed', 'applicant'}
    previous = documentary_depth.VICENZA_PREVIOUS
    assert sum(v[2] for v in previous.values()) == 357
    assert not {v[0] for v in previous.values()} & {r['source_key'] for r in rows}
    assert observations.OBSERVATIONS['vicenza']['sha256'] == previous['applicant'][4]
    monkeypatch.setattr(presences,'SELECTION',{})
    monkeypatch.setattr(presences,'exports',lambda *a: {'presenze.json':presences.encode(dict(series=rows,total=360))})
    minimal = json.loads(minimal_positions.render(folder,b'{"records":[]}',{'series':[]}))
    assert minimal['minimal']==360 and minimal['corporate']==0
    assert minimal['series']=={
        'vicenza-listed-observed-20261228':dict(date='2026-12-28',cells={'documented_listing':265}),
        'vicenza-observed-20261228':dict(date='2026-12-28',cells={'documented_request':95}),
    }

def test_la_spezia_two_roles_are_aggregate_only(monkeypatch):
    folder = Path(__file__).resolve().parents[1] / 'data/publication'
    national = json.loads(presences.exports(folder)['presenze.json'])
    rows = [r for r in national['series'] if r['authority_key'] == 'la-spezia']
    assert len(rows) == 2 and sum(r['presences'] for r in rows) == 78
    monkeypatch.setattr(presences,'SELECTION',{})
    monkeypatch.setattr(presences,'exports',lambda *a: {'presenze.json':presences.encode(dict(series=rows,total=78))})
    minimal = json.loads(minimal_positions.render(folder,b'{"records":[]}',{'series':[]}))
    assert minimal['minimal']==78 and minimal['corporate']==0
    assert minimal['series']=={
        'la-spezia-listed-observed-20261226':dict(date='2026-12-26',cells={'documented_listing':65}),
        'la-spezia-observed-20261226':dict(date='2026-12-26',cells={'documented_request':13}),
    }
