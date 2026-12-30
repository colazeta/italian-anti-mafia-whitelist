"""Audit only the checked public selection. No network, private storage or new parser runs."""
from collections import Counter
import copy
from hashlib import sha256
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def reader():
    with pytest.MonkeyPatch.context() as monkeypatch:
        for folder in ("scripts", "research"):
            monkeypatch.syspath_prepend(str(Path(folder).resolve()))
        import series_readers
        yield series_readers


@pytest.fixture(scope="module")
def pinned(reader):
    return reader.plan()


def sample(reader, pinned):
    selected, plans = pinned
    metrics = dict(indicatori={}, limiti=[], files={"presenze.json": reader.frozen.SELECTION})
    series = []
    owners = {}
    for key, row in selected.items():
        area = row["authority_key"]
        owner = owners.setdefault(area, dict(id=area, presenze=0, serie=0))
        owner["serie"] += 1
        owner["presenze"] += row["presences"]
        date = row["reference_date"]
        observed = row["date_basis"] == "observation"
        series.append(dict(serie=key, id=area, presenze=row["presences"], impronta=row["sha256"],
                           base_impronta=row["digest_basis"], registro=row["register_key"], fonte=row["source_url"],
                           ruolo=row["population_scope"], data_fonte=None if observed else date,
                           data_osservazione=date if observed else None, lettore_configurato=None))
    return metrics, list(owners.values()), series


def test_bind_the_actual_selection(reader, pinned):
    selected, plans = pinned
    assert len(plans) == len(selected) == 188
    assert Counter(entry["metodo_lettore"] for entry in plans.values()) == {
        "pilota": 127, "sostituzione": 15, "parziale": 6, "osservazione": 17, "gruppo": 23}
    changed = {}
    for key, entry in plans.items():
        module = Path(entry["modulo_lettore"])
        assert not module.is_absolute()
        assert sha256(module.read_bytes()).hexdigest() == entry["sha256_modulo_lettore"]
        assert entry["funzione_lettore"].isidentifier()
        if entry["scarto_documentato"]:
            changed[key] = entry["righe_attese_configurazione"] - selected[key]["presences"]
    assert changed == {"pordenone-provincial-listed": 2, "oristano-listed": 70,
                       "venezia-listed": 116, "venezia-applicants": 56}
    assert plans["vicenza-listed-observed-20261228"]["prova_lettore"] == "vicenza-28"
    assert plans["vibo-valentia-listed-observed-20261228"]["modulo_lettore"].endswith("listed_observation.py")
    assert plans["salerno-listed-observed-20261226"]["lettore_selezione"] == "depth_replay.replay"
    assert plans["savona-listed"]["lettore_selezione"] == "selective_savona_listed"


def test_reconciliation_is_separate_from_pilot_and_execution(reader, pinned, monkeypatch):
    monkeypatch.setattr(reader, "plan", lambda: pinned)
    metrics, owners, series = sample(reader, pinned)
    series.reverse()
    owners.reverse()
    reader.attach(metrics, owners, series)
    assert all(r["lettore_configurato"] is None for r in series)
    assert all(r["serie"] == r["serie_con_lettore"] for r in owners)
    assert all("estrazione_completa" not in o for o in owners)
    assert sum(x["presenze"] for x in metrics["lettori_per_metodo"].values()) == 85088
    assert metrics["indicatori"]["lettori_selezione"]["numeratore"] == 188
    assert metrics["indicatori"]["lettori_autorita"]["numeratore"] == 106
    with pytest.raises(ValueError):
        reader.attach(metrics, owners, series)


@pytest.mark.parametrize("drift", ["impronta", "fonte", "base_impronta", "id", "ruolo", "registro",
                                    "data_fonte", "data_osservazione", "presenze", "lettore_configurato",
                                    "lettore_selezione", "configuration", "duplicate", "owner",
                                    "authority_total", "owner_total", "file"])
def test_reject_cross_edition_or_mixed_scope_before_changing_inputs(reader, pinned, monkeypatch, drift):
    metrics, owners, series = sample(reader, pinned)
    monkeypatch.setattr(reader, "plan", lambda: pinned)
    if drift == "file":
        metrics["files"]["presenze.json"] = "0" * 64
    elif drift == "duplicate":
        series[-1] = dict(series[0])
    elif drift == "owner":
        owners[0] = dict(owners[1])
    elif drift == "authority_total":
        owners[-1]["serie"] += 1
    elif drift == "owner_total":
        owners[-1]["presenze"] += 1
    elif drift == "configuration":
        series[-1]["presenze"] = float(series[-1]["presenze"])
    else:
        series[-1][drift] = "changed"
    before = copy.deepcopy((metrics, owners, series))
    with pytest.raises(ValueError):
        reader.attach(metrics, owners, series)
    assert before == (metrics, owners, series)


@pytest.mark.parametrize("field", ["reference_date", "source_key", "authority_key", "register_key",
                                    "population_scope", "expected_source_rows", "source_page_url", "parser"])
def test_never_transfer_the_reader_from_another_document(reader, pinned, field):
    row = pinned[0]["oristano-listed"]
    cfg, kind, stem = reader._settings()[row["source_key"]]
    other = dict(cfg)
    other[field] = 352 if field == "expected_source_rows" else "unexpected"
    with pytest.raises(ValueError):
        reader._configured(row, other, kind, stem)


@pytest.mark.parametrize("field", ["sha256", "reference_date", "source_key", "population_scope",
                                    "presences", "date_basis", "register_key", "source_url", "digest_basis"])
@pytest.mark.parametrize("key", ["treviso-observed-20261221", "vicenza-observed-20261228",
                                 "varese-listed-observed-20261226", "ragusa-listed-observed-20261226"])
def test_documentary_tie_requires_the_exact_observation(reader, pinned, key, field):
    with pytest.raises(ValueError):
        reader._observation(dict(pinned[0][key], **{field: "changed"}))


def test_duplicate_parser_names_are_not_dispatched(reader, monkeypatch):
    from white_list_archive.publishing import public_national_registry as registry
    monkeypatch.setitem(registry.PARSERS, "selective_savona_listed", lambda: None)
    with pytest.raises(ValueError):
        reader._parser("selective_savona_listed")
