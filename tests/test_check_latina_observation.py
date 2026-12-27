"""Private replay must fail silently with respect to paths and document contents."""
import runpy
from pathlib import Path
from hashlib import sha256

from white_list_archive.acquisition import paired_intake as paired
from white_list_archive.acquisition import rovigo_intake as word


def test_replay_outputs_only_the_checked_total_and_holds_on_changes(monkeypatch, tmp_path, capsys):
    main = runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "check_latina_observation.py"))["main"]
    docs = {"listed": b"synthetic A", "applicant": b"synthetic B"}
    pins = {k: (sha256(v).hexdigest(), len(v)) for k, v in docs.items()}
    monkeypatch.setitem(paired.PAIRS, "latina", pins)
    monkeypatch.setattr(paired, "_LATINA_REVIEW_PAIR", pins.copy())
    paths = [tmp_path / "private-A.doc", tmp_path / "private-B.doc"]
    for path, data in zip(paths, docs.values(), strict=True):
        path.write_bytes(data)
    header = ("Denominazione", "Codice fiscale", "Data presentazione istanza", "", "", "", "")
    rows = [header, *(("TEST", f"{i:011}", "01/01/2020", "", "", "", "") for i in range(10))]
    monkeypatch.setattr(word, "_native", lambda raw: (rows, ["richiedenti"]))
    monkeypatch.setattr(word, "_docbook", lambda raw: (rows, ["richiedenti"]))
    assert main(paths + ["10"]) == 0
    assert capsys.readouterr().out == "latina applicant candidate_keys 10\n"
    for args in [paths + ["11"], paths[::-1], [paths[0], tmp_path / "private-missing.doc"]]:
        assert main(args) == 1
        output = capsys.readouterr()
        assert not output.out and output.err == "Latina application review unavailable or mismatched\n"
    rows.pop()
    assert main(paths) == 1
    assert not capsys.readouterr().out


def test_latina_retains_verified_applications_separately_from_new_listings():
    import json
    from white_list_archive.publishing.observations import OBSERVATIONS, append_observations
    from white_list_archive.publishing.presences import exports

    root = Path(__file__).resolve().parents[1]
    national = json.loads(exports(root / 'data/publication')['presenze.json'])
    partial = [row for row in national['series'] if row.get('coverage') == 'documentary_only']
    local = [row for row in partial if row['authority_key'] == 'latina']
    assert len(local) == 2
    [latina] = [row for row in local if row['population_scope'] == 'applicant']
    [listed] = [row for row in local if row['population_scope'] == 'listed']
    assert (listed['reference_date'], listed['date_basis'], listed['presences']) == (
        '2026-12-26', 'observation', 41)
    assert listed['sha256'] == paired._LATINA_REVIEW_PAIR['listed'][0]
    assert set(listed) == set(latina)
    assert (latina['reference_date'], latina['date_basis'], latina['population_scope'],
            latina['presences']) == ('2026-12-25', 'observation', 'applicant', 202)
    assert (latina['sha256'], OBSERVATIONS['latina']['byte_size']) == paired._LATINA_REVIEW_PAIR['applicant']
    assert set(latina) == {'authority_key', 'authority_name', 'register_key', 'source_key',
                           'reference_date', 'date_basis', 'coverage', 'sha256', 'digest_basis',
                           'presences', 'source_url', 'population_scope'}
    bindings = json.loads((root / 'data/source_registry/reviewed_capture_bindings.json').read_bytes())['bindings']
    [pin] = [row for row in bindings if row['source_key'] == 'latina-applicants']
    assert (pin['url'], pin['sha256']) == (latina['source_url'], latina['sha256'])
    [other] = [row for row in bindings if row['source_key'] == 'latina-listed']
    assert (other['url'], other['sha256']) == (listed['source_url'], listed['sha256'])
    assert national['latest'] == max(r['reference_date'] for r in national['series']
                                     if r['date_basis'] == 'source_reference')
    import pytest
    with pytest.raises(ValueError, match='Replace the observation'):
        append_observations(dict(series=[latina], total=202, authorities=1, partial_authorities=1))
