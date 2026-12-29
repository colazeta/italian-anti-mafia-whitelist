"""Synthetic documents, independent expected physical positions and no network."""
from contextlib import nullcontext
import csv
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_biella_parser_semantics import _source_html
from white_list_archive.semantic import archived_positions as ap
from white_list_archive.semantic.locator_replay import replay_module


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_archived_positions
    return fiscal_archived_positions


def fixture(monkeypatch, path, key, count):
    pin = ap.EDITIONS[key]._replace(count=count, sha=sha256(path.read_bytes()).hexdigest())
    monkeypatch.setitem(ap.EDITIONS, key, pin)
    cfg = dict(source_key=key, authority_key=pin.authority, register_key=pin.register,
               population_scope=pin.role, parser=pin.parser, reference_date=pin.day,
               expected_source_rows=count, sha256=pin.sha, resource_url="https://example.test/a",
               source_page_url="https://example.test", authority_name="Test", register_name="Test")
    records = ap.registry._parse_source(path, cfg).records
    if key == "lodi-applicants":
        records = [dict(r, parser_version="1") for r in records]
    cfg["semantic_sha256"] = ap.registry._semantic_digest(records)
    return cfg, records


def test_catalogue_and_ordinary_census_are_distinct():
    assert len(ap.EDITIONS) == 10
    assert len({p.sha for p in ap.EDITIONS.values()}) == 9
    assert sum(p.count for p in ap.EDITIONS.values()) == 1827
    for cfg in json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]:
        pin = ap.EDITIONS.get(cfg["source_key"])
        if pin and cfg["sha256"] == pin.sha:
            assert pin.matches(cfg)
            assert replay_module(cfg) is None


def _tr(cells):
    return "<tr>" + "".join(f"<td>{value}</td>" for value in cells) + "</tr>"


def taranto(tmp_path, monkeypatch, applicant=True):
    path = tmp_path / "synthetic.html"
    header = ap.taranto_html._APPLICANT_HEADER if applicant else ap.taranto_html._LISTED_HEADER
    tail = ["I", "01/01/2026"] if applicant else ["01/01/2026", "01/01/2027", "I", ""]
    path.write_text("<table><tr><td>Layout<table>" + _tr(header) + _tr([""]) +
                    _tr(["Test", "Seat", "001", *tail]) + _tr(["Test", "Seat", "002", *tail])
                    + "</table></td></tr></table>")
    key = "taranto-applicants" if applicant else "taranto-listed"
    return path, *fixture(monkeypatch, path, key, 2)


@pytest.mark.parametrize("applicant", [True, False])
def test_taranto_nested_table_and_empty_row(applicant, tmp_path, monkeypatch):
    path, cfg, rows = taranto(tmp_path, monkeypatch, applicant)
    proof = ap.positions(path, cfg, rows[::-1])
    first = proof[rows[0]["record_locator"]]
    assert first["positions"] == ["t2:r3"]
    assert first["cells"] == {"name": "t2:r3:c1", "identifier_field_raw": "t2:r3:c3"}
    assert proof[rows[1]["record_locator"]]["positions"] == ["t2:r4"]
    for field in ("name", "identifier_field_raw", "parser_name", "parser_version", "resource_url",
                  "registered_office", "application_date", "source_status", "record_locator",
                  "capture_sha256", "authority_key", "population_scope", "reference_date"):
        with pytest.raises(ValueError):
            ap.positions(path, cfg, [dict(rows[0], **{field: "different"}), rows[1]])
    with pytest.raises(ValueError):
        ap.positions(path, cfg, rows[:1] * 2)
    with pytest.raises(ValueError):
        ap.positions(path, dict(cfg, semantic_sha256="b"*64), rows)
    path.write_bytes(b"other document")
    with pytest.raises(ValueError):
        ap.positions(path, cfg, rows)


@pytest.mark.parametrize("applicant", [True, False])
def test_como_blank_identifier_and_count_label(applicant, tmp_path, monkeypatch):
    source = ap.como_html
    path = tmp_path / "fixture.html"
    if applicant:
        title, header = source._APPLICANT_TITLE, source._APPLICANT_HEADER
        count, key = "NUMERO AZIENDE IN FASE ISCRIZIONE:", "como-applicants"
        cells = ["Test", "Seat", "001", "", "", "I", "", "set-26"]
    else:
        title, header = source._LISTED_TITLE, source._LISTED_HEADER
        count, key = "NUMERO AZIENDE ISCRITTE:", "como-listed"
        cells = ["Test", "Seat", "", "1/1/2026", "1/1/2027", "I", "", ""]
    path.write_text("<table></table><table>" + _tr([title]) + _tr([count, "1"] + [""]*6)
                    + _tr(header) + _tr(cells) + "</table>")
    cfg, rows = fixture(monkeypatch, path, key, 1)
    item, = ap.positions(path, cfg, rows).values()
    assert item["positions"] == ["t2:r4"]
    assert ("identifier_field_raw" in item["cells"]) == applicant


@pytest.mark.parametrize("applicant", [True, False])
def test_aosta_second_page_and_table(applicant, tmp_path, monkeypatch):
    path = tmp_path / "fixture.pdf"
    path.write_bytes(b"pdf placeholder")
    if applicant:
        cells = ["Test", "Office", "", "", "", "001", "I", "", "", "1.1.2026", "", "", "pending"]
        key, column = "aosta-applicants", 6
    else:
        cells = ["Test", "Office", "", "001", "I", "01/01/2026", "1.1.2027", ""]
        key, column = "aosta-listed", 4
    first = SimpleNamespace(extract_tables=lambda: [])
    second = SimpleNamespace(extract_tables=lambda: [[["empty"]], [["header"], cells]])
    monkeypatch.setattr(ap.pdf.pdfplumber, "open", lambda _: nullcontext(SimpleNamespace(pages=[first, second])))
    cfg, rows = fixture(monkeypatch, path, key, 1)
    item, = ap.positions(path, cfg, rows).values()
    assert item["positions"] == ["p2:t2:r2"]
    assert item["cells"]["identifier_field_raw"] == f"p2:t2:r2:c{column}"
    monkeypatch.setattr(ap, "_tables", lambda _: iter([("p2:t2:r2", cells), ("p2:t2:r3", cells)]))
    with pytest.raises(ValueError, match="Ambiguous"):
        ap.positions(path, cfg, rows)


def test_biella_two_roles_one_document_multiple_memberships(tmp_path, monkeypatch, audit):
    path = tmp_path / "source.html"
    path.write_text(_source_html(), encoding="utf-8")
    cfg, rows = fixture(monkeypatch, path, "biella-listed", 9)
    applicants, other = fixture(monkeypatch, path, "biella-applicants", 3)
    proof = ap.positions(path, cfg, rows)
    first, second, *_ = proof.values()
    assert first["positions"] == ["t2:r5", "t2:r9"]
    assert second["positions"] == ["t2:r13"]
    assert sum(len(v["positions"]) for v in proof.values()) == 10
    configs = [cfg, applicants]
    selected = {"biella-listed": rows, "biella-applicants": other}
    monkeypatch.setattr(audit, "EDITIONS", {k: ap.EDITIONS[k] for k in selected})
    monkeypatch.setattr(audit, "_selection", lambda _: (configs, configs, selected))
    store = Mock()
    store.read_digest_verified.return_value = path.read_bytes()
    result = audit.run(store, None)
    store.read_digest_verified.assert_called_once_with(cfg["sha256"])
    assert result["objects_verified"] == 1 and not result["failed"]
    assert result["totals"]["replayed_row"] == 12 and result["totals"]["source_rows"] == 13
    assert result["totals"]["identifier_cells"] == result["totals"]["name_cells"] == 12
    assert "Same SRL" not in json.dumps(result) and "t2:r" not in json.dumps(result)
    store.reset_mock()
    store.read_digest_verified.side_effect = PermissionError("secret blocked object")
    result = audit.run(store, None)
    assert result["totals"]["held"] == 12 and len(result["failed"]) == 2
    store.read_digest_verified.assert_called_once_with(cfg["sha256"])
    assert "secret" not in json.dumps(result)


def test_never_double_count_or_read_changed_pin(tmp_path, monkeypatch, audit):
    path, cfg, rows = taranto(tmp_path, monkeypatch)
    key = cfg["source_key"]
    monkeypatch.setattr(audit, "EDITIONS", {key: ap.EDITIONS[key]})
    store = Mock()
    store.read_digest_verified.return_value = path.read_bytes()
    def check(c):
        return audit._audit(store, [c], [c], {key: rows})["totals"]
    assert check(dict(cfg, sha256="d"*64))["held"] == 2
    store.read_digest_verified.assert_not_called()
    rows[0]["source_fields"]["physical_locator"] = "t2:r3"
    result = check(cfg)
    assert result["already_covered"] == result["replayed_row"] == 1
    store.reset_mock()
    monkeypatch.setattr(audit, "replay_module", lambda _: "other_reader")
    result = check(cfg)
    assert result["delegated"] == 1 and result["replayed_row"] == 0
    store.read_digest_verified.assert_not_called()


def test_refuse_different_data_before_parsing(tmp_path, monkeypatch, audit):
    path, cfg, rows = taranto(tmp_path, monkeypatch)
    key = cfg["source_key"]
    monkeypatch.setattr(audit, "EDITIONS", {key: ap.EDITIONS[key]})
    mock = Mock()
    monkeypatch.setattr(audit, "positions", mock)
    store = Mock()
    store.read_digest_verified.return_value = b"wrong object"
    result = audit._audit(store, [cfg], [cfg], {key: rows})
    mock.assert_not_called()
    assert result["failed"] == [key] and result["totals"]["held"] == 2
    assert not result["objects_verified"]


def test_lodi_applications_keep_both_parser_versions(tmp_path, monkeypatch):
    path = tmp_path / "fixture.csv"
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        for label in ["Title", "Scope", ""]:
            writer.writerow([label]+[""]*6)
        writer.writerow(["Ragione sociale", "", "", "", "", "", "Esito"])
        for n in range(6):
            status = ("In istruttoria" if n < 4 else
                      "CHIUSA CON PROVV. INTERDITTIVO DI DINIEGO DELL'ISCRIZIONE IN WHITE LIST IL 17/06/2021")
            writer.writerow(["Test", "Office", "", f"{n:011}", "I", "11/01/2021", status])
    monkeypatch.setattr(ap.lodi_sheets, "_APPLICANT_SHA256", sha256(path.read_bytes()).hexdigest())
    cfg, rows = fixture(monkeypatch, path, "lodi-applicants", 6)
    first, *_, last = ap.positions(path, cfg, rows[::-1]).values()
    assert first["version"] == "6" and first["selected_version"] == "1"
    assert first["positions"] == ["r5"] and last["positions"] == ["r10"]
    with pytest.raises(ValueError):
        ap.positions(path, cfg, [dict(rows[0], parser_version="6"), *rows[1:]])


def test_lodi_checks_each_physical_membership(tmp_path, monkeypatch):
    path = tmp_path / "fixture.csv"
    cells = ["Test", "Seat", "", "001", "01/01/2026", "01/01/2027", ""]
    with path.open("w", newline="") as stream:
        csv.writer(stream).writerows([["Title"]+[""]*6, cells, [""]*7, cells])
    names = ("name_raw", "registered_office_raw", "secondary_office_raw", "identifier_raw",
             "listing_date_raw", "expiry_date_raw", "update_raw")
    members = [dict(zip(names, cells), source_row=n) for n in (2, 4)]
    batch = SimpleNamespace(records=[dict(source_fields=dict(source_memberships=members))],
                            diagnostics=dict(physical_rows=4))
    group, = ap._lodi(path, False, batch)
    assert [r.position for r in group] == ["r2", "r4"]
    members[1]["source_row"] = 3
    with pytest.raises(ValueError, match="membership"):
        ap._lodi(path, False, batch)


def test_offline_archive_pins_are_bounded_by_exact_registry_and_index(audit, monkeypatch):
    cfg = dict(source_key="test-a", sha256="d"*64, parser="p", reference_date="2026-10-10",
               authority_key="test", population_scope="listed", register_key="test",
               resource_url="https://example.test/t")
    entry = dict(byte_size=40, resolved_url=cfg["resource_url"], sha256=cfg["sha256"],
                 archived_sha256=cfg["sha256"])

    def raw(**changes):
        robot = dict(authority_key="test", resources={cfg["resource_url"]: dict(entry, **changes)})
        index = json.dumps(dict(robots=dict(test=robot))).encode()
        monkeypatch.setattr(audit, "INDEX_SHA", sha256(index).hexdigest())
        return index

    monkeypatch.setattr(audit, "replay_module", lambda c: "reader")
    meta = dict(cfg)
    assert audit._originals([cfg], [meta], raw()) == {cfg["sha256"]: 40}
    second = dict(cfg, source_key="test-b")
    assert audit._originals([cfg, second], [meta, second], raw()) == {cfg["sha256"]: 40}
    for key, v in (("authority_key", "z"), ("parser", "t"), ("reference_date", "stale"),
                   ("population_scope", "other"), ("sha256", "e"*64)):
        with pytest.raises(ValueError):
            audit._originals([cfg], [dict(meta, **{key: v})], raw())
    for bad in (dict(byte_size=True), dict(byte_size=8_000_001), dict(byte_size=0),
                dict(archived_sha256="b"*64), dict(resolved_url="https://elsewhere.test/")):
        with pytest.raises(ValueError):
            audit._originals([cfg], [meta], raw(**bad))
    with pytest.raises(ValueError):
        audit._originals([cfg], [meta], raw()+b" ")
    with pytest.raises(ValueError):
        audit._originals([cfg], [meta, meta], raw())
    monkeypatch.setattr(audit, "replay_module", lambda c: None)
    with pytest.raises(ValueError):
        audit._originals([cfg], [meta], raw())


def test_stage_verifies_bytes_without_retries_or_unverified_files(tmp_path, audit):
    store = Mock()
    store.read_verified.side_effect = [OSError("private"), b"no", b"y", b"ok"]
    sizes = dict.fromkeys(["a"*64, "b"*64, "c"*64, sha256(b"ok").hexdigest()], 2)
    profile = audit._stage(store, sizes, tmp_path)
    assert profile == dict(objects_requested=4, objects_verified=1, bytes_verified=2)
    assert store.read_verified.call_count == len(sizes)
    file, = tmp_path.iterdir()
    assert file.read_bytes() == b"ok"
    assert file.name == sha256(b"ok").hexdigest()
    store.client.list_objects.assert_not_called()


def test_offline_replay_isolated_cli_and_no_protected_output(audit, tmp_path, monkeypatch, capsys):
    import subprocess

    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic-private")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", "synthetic-path")
    result = SimpleNamespace(returncode=0, stdout=(
        b"synthetic-private\nCombined position coverage {\"observed\": 4}\n"
        b"Position backlog by scope []\n"))
    child = Mock(return_value=result)
    monkeypatch.setattr(subprocess, "run", child)
    assert audit._offline_report("registry.json", tmp_path) == ({"observed": 4}, [])
    args, kwargs = child.call_args
    assert args[0][-2:] == ["--originals", str(tmp_path)]
    assert set(kwargs["env"]) == {"PATH", "PYTHONPATH", "TMPDIR", "HOME", "LANG"}
    assert kwargs["capture_output"]
    for result.returncode, result.stdout in ((1, b"synthetic-private"), (0, b""), (0, result.stdout*2)):
        with pytest.raises(ValueError):
            audit._offline_report("registry.json", tmp_path)
    assert not any(capsys.readouterr())


def test_offline_summary_checks_every_scope_and_temporary_cleanup(audit, monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(".").resolve()))
    cfg = dict(authority_key="test", register_key="test", population_scope="listed")
    entry = dict(**cfg, source_key="test-listed", expected_source_rows=2)
    monkeypatch.setattr(audit, "_selection", lambda _: ([entry], [entry], {}))
    monkeypatch.setattr(audit, "_originals", lambda *_: {"a"*64: 20})
    folders = []

    def stage(store, sizes, folder):
        folders.append(folder)
        (folder/"proof").write_text("private")
        return {"objects_verified": 1}

    monkeypatch.setattr(audit, "_stage", stage)
    combined = dict(observed=0, derived=0, replayed_row=2, replayed_page=0, unavailable=0)
    scope = dict(**cfg, **combined, series=1, denominator=2, unavailable_by_reason={})
    monkeypatch.setattr(audit, "_offline_report", lambda *args: (combined, [scope]))
    _, verified, rows = audit.offline(None, "local", b"")
    assert verified == combined and rows == [scope]
    scope["unreviewed"] = 1
    with pytest.raises(ValueError):
        audit.offline(None, "local", b"")
    del scope["unreviewed"]
    scope["replayed_row"] = 1
    with pytest.raises(ValueError):
        audit.offline(None, "local", b"")
    assert all(not d.exists() for d in folders)
