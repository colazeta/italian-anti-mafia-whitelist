"""Check the exact documentary totals and the absence of individual data."""
import csv
import io
import json
from pathlib import Path

import pytest

from white_list_archive.publishing import observations, presences, minimal_positions


EXPECTED = {
    'salerno': ('listed', '2026-12-26', 215,
                 '000b4155ad1c636c997e870a0e9c339f41964ffc1c47468467db16eabef695b1'),
    'sondrio': ('applicant', '2026-12-26', 27,
                 'ffe38a0973a4a2842a9cdd1d625d197cb76e65bbd74f7a23cb3afdb7784a9325'),
    'varese': ('listed', '2026-12-26', 79,
                 '48de2eebe40eaf0611e12b24b549fbd49d1751e3c0e91ee07092273b9559bf6a'),
    'trieste': ('listed', '2026-12-26', 39,
              'a3dcb7c53d445acccdd5aea389f170d376be327257f16588de8a80b03f9ecfeb'),
    'verbano-cusio-ossola': ('applicant', '2026-12-26', 73,
                            'b4b778d73dc4c9fe785af68b48317b3a18397302b02020f0d52abe642a1890e5'),
    'verona': ('applicant', '2026-12-26', 214,
              '774a31905ccbd3b009020e7652e372be46af216f7dc77d6400d6a053d7db935c'),
    'siena': ('listed', '2026-12-26', 14,
              '219f281e59707e60301674589ded240346e462fd5b016a06b77288c07bbc6dc7'),
    'monza-e-della-brianza': ('applicant', '2026-12-26', 49,
                             '6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090'),
    'mantova': ('applicant', '2026-12-26', 44,
                'a4ec20ad71160805c705adaa8d7eeee849d90df83c58cc37cb365f7a7c555826'),
    'vercelli': ('listed', '2026-12-26', 85,
                 '33862dbee87e6855998f05520cfe268b46661dc1144e6971ae11872a23898e43'),
    'isernia': ('listed', '2026-12-26', 42,
                  '5f4272d304079c9cb81dce645aa8e0ff95e564f08c31a11fe476ccb8612dd57b'),
    'rovigo': ('listed', '2026-12-26', 285,
                  '35fe57e8f4da03f8d8cbcd9b1179054e53e791bed525f15c07acc7863eae289e'),
    'la-spezia': ('applicant', '2026-12-26', 13,
                  'c1b8b81d88f283e74ddde34735a4753938aff464d9de40afb98472f1baa07bb7'),
    'vibo-valentia': ('applicant', '2026-12-26', 218,
                      'b394df6b6bb28e6268cfa5678741605e3189b9b04010b1a9884fc2debfdb8361'),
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
    [row] = [s for s in national['series'] if s['authority_key'] == 'la-spezia']
    row.update(change)
    with pytest.raises(ValueError, match='Unreviewed La Spezia HTML observation|Unexpected public source URL'):
        presences._check_selection(national)


@pytest.mark.parametrize('key', ['varese', 'sondrio', 'salerno'])
@pytest.mark.parametrize('field', ['authority_name', 'reference_date', 'source_url', 'source_key',
                                   'population_scope', 'date_basis', 'digest_basis', 'sha256', 'presences'])
def test_exact_linked_group(key, field):
    folder = Path(__file__).resolve().parents[1] / 'data/publication'
    data = json.loads(presences.exports(folder)['presenze.json'])
    row, = [s for s in data['series'] if s['authority_key'] == key]
    row[field] = {'sha256': '0'*64, 'presences': row['presences'] + 10,
                  'reference_date': '2026-12-25'}.get(field, 'other')
    with pytest.raises(ValueError, match='Unreviewed external observation'):
        presences._check_selection(data)
