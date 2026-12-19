from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import zipfile

import pytest

from test_reviewed_publication_isolation import script
from white_list_archive.publishing.companies import encode
from white_list_archive.resolution import company_panel as panel

KEY = b"test" * 8
A, B = "01234567897", "12345678903"
D1, D2, D3 = "2026-01-03", "2026-01-07", "2026-01-11"


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return script("build_company_panel")


def row(number=A, status="listed", name="ENERGIA ITALIA SRL", form="SRL"):
    return dict(identifier=number, name=name, form=form, status=status,
                listed="", expiry="", application="", sections=["X", "II"])


def series(day, *rows, scope="listed", **overrides):
    data = dict(key=f"example-{scope}", authority="example", label="Example",
                register="normal", population=scope, date=day, total=4,
                url="https://prefettura.interno.gov.it/it/example", rows=list(rows))
    return {**data, **overrides}


def batch(source, *items):
    return source, dict(schema_version=1, series=list(items))


def test_order_independence_stability_and_multiplicity():
    first = batch("one", series(D1, row(), row(A, "renewal_requested"), row(B)))
    second = batch("two", series(D2, row(name="")))
    initial = panel.build_panel([first], KEY)[0]
    tables, counts = panel.build_panel([second, first], KEY)
    assert panel.build_panel([first, second], KEY) == (tables, counts)
    assert initial["presenze"] == tables["presenze"][:2]
    assert initial["presenze"] != panel.build_panel([first], b"n" * 32)[0]["presenze"]
    assert counts["id_distinti"] == 2 and counts["id_ripetuti_stessa_serie"] == 1
    assert counts["righe_incluse"] == 4 and counts["presenze"] == 3
    assert any(p["righe"] == 2 and p["stati"] == "listed|renewal_requested"
               and p["sezioni"] == "II|X" for p in tables["presenze"])
    assert tables["confronti"][0]["stati_diversi"] == 1
    for value in (A, B, "ENERGIA", "identifier", "expiry", "name"):
        assert value.encode() not in encode(tables)


def test_same_day_is_not_time_and_intersection_keeps_multiplicity():
    first = batch("first", series(D1, row(), row(B), row()))
    clone = batch("clone", series(D1, row(), row(), row(B)))
    other = batch("other", series(D1, row(), row()))
    end = batch("end", series(D2, row()))
    x = panel.build_panel([first, clone, other, end], KEY)
    assert x == panel.build_panel([other, first, end, clone], KEY)
    data, counts = x
    assert counts["edizioni"] == 2 and counts["versioni_multiple"] == 1
    assert len(data["provenienza"]) == 4
    assert data["edizioni"][0]["versioni"] == data["edizioni"][0]["comuni"] == 2
    assert data["confronti"][0]["esito"] == "varianti"
    assert data["confronti"][0]["entrambe"] is None


@pytest.mark.parametrize("change", [row(name="IMPRESA SRL"), row(name="", form="SPA")])
def test_conflicts_held_everywhere(change):
    data, counts = panel.build_panel([batch("a", series(D1, row(), row(B))),
                                      batch("b", series(D2, change))], KEY)
    assert counts["codici_incompatibili"] == counts["presenze"] == 1
    assert data["confronti"][0]["esito"] == "nessun_id"


def test_changes_use_only_unambiguous_states_and_matched_populations():
    first = batch("first", series(D1, row(B)), series(D1, row(A, "pending"),
                  row(B, "pending"), scope="applicant"))
    second = batch("second", series(D2, row()), series(D2, row(B), scope="applicant"))
    final = batch("final", series(D3, row(B)))
    t, _ = panel.build_panel([first, second, final], KEY)
    a, b = t["stati_registro"]
    assert a["solo_pending"] == a["poi_solo_listed"] == 1
    assert b["esito"] == "copertura" and b["poi_solo_listed"] is None
    incomplete, _ = panel.build_panel([first, final, batch("mid", series(D2, row()))], KEY)
    assert all(r["esito"] for r in incomplete["stati_registro"])


def test_combined_and_empty_dates():
    def combined(day, *rows):
        return batch(day, series(day, *rows, scope="listed_and_applicant", authority="potenza"))
    t, c = panel.build_panel([combined(D1, row(status="pending")),
                              combined(D2), combined(D3, row())], KEY)
    assert all(r["esito"] == "nessun_id" for r in t["stati_registro"])
    assert c["intervalli_confrontabili"] == 0 and c["id_ripetuti_stessa_serie"] == 1
    assert all(r["data_osservazione"] for r in t["edizioni"])
    t, _ = panel.build_panel([combined(D1, row(status="pending")),
                              combined(D3, row(status="renewal_requested"))], KEY)
    assert t["stati_registro"][0]["poi_altri_stati"] == 1
    assert t["stati_registro"][0]["poi_solo_listed"] == 0


@pytest.mark.parametrize("extra", [(), (row(B),)])
def test_corrected_source_totals_preserve_versions_without_an_artificial_interval(extra):
    initial = batch("initial", series(D1, row(), total=227))
    revised = batch("revision", series(D1, row(), *extra, total=228))
    later = batch("later", series(D2, row(), total=220))
    tables, counts = panel.build_panel([initial, revised, later], KEY)
    assert (tables, counts) == panel.build_panel([later, revised, initial], KEY)
    assert [o["righe_fonte"] for o in tables["provenienza"]] == [227, 220, 228]
    e, _ = tables["edizioni"]
    assert (e["versioni"], e["min_righe_fonte"], e["righe_fonte"]) == (2, 227, 228)
    assert (counts["min_righe_fonte"], counts["righe_fonte"]) == (447, 448)
    assert e["comuni"] == e["incluse"] == counts["id_distinti"] == 1
    assert len(tables["confronti"]) == 1 and tables["confronti"][0]["esito"] == "varianti"
    assert counts["intervalli_confrontabili"] == 0


def test_rejects_bad_inputs_and_collisions(monkeypatch):
    one = batch("s1", series(D1, row(), row(B)))
    for bad in (series(D1, row(), label="Changed"), series(D2, row(), register="other"),
                series(D2, row(number="00000000000")), series(D2, {**row(), "note": "x"})):
        with pytest.raises(ValueError):
            panel.build_panel([one, batch("s2", bad)], KEY)
    with pytest.raises(ValueError):
        panel.build_panel([one], b"x")
    monkeypatch.setattr(panel, "_token", lambda *args: "duplicate")
    with pytest.raises(ValueError, match="collision"):
        panel.build_panel([one], KEY)


def test_private_key_cache_proofs_and_zip(cli, tmp_path):
    with pytest.raises(ValueError):
        cli.private(Path("public-site/output.zip"))
    path = tmp_path / "secret"
    key = cli.study_key(path, True)
    assert key == cli.study_key(path, False) and len(key) == 32
    with pytest.raises(FileExistsError):
        cli.study_key(path, True)
    path.chmod(0o644)
    with pytest.raises(ValueError):
        cli.study_key(path, False)
    sha, entry, _ = next(iter(cli.supplements()))
    bad = deepcopy(entry[1])
    with pytest.raises(ValueError):
        cli.ci.checked(b"{}", entry[0], bad)
    with pytest.raises(ValueError):
        cli.read_bound(tmp_path, "missing", "", 4)
    t, counts = panel.build_panel([batch("one", series(D1, row(), row(B, "pending"))),
                                   batch("two", series(D2, row(), row(B, "pending")))], key)
    checks = list(cli.screening(t["presenze"]))
    assert checks[0]["id_unici"] == 0 and checks[-1]["id_unici"] == 2
    out = tmp_path / "result.zip"
    meta = dict(schema=1, studio=cli.study_id(key), storico=counts,
                ultimo_registro_nazionale=dict(righe=8, societarie=4, indicatore_16=0))
    cli.package(t, meta, out)
    cli.verify_previous(out, key)
    with pytest.raises(ValueError, match="Different study"):
        cli.verify_previous(out, b"y" * 32)
    assert out.stat().st_mode & 0o077 == 0
    with pytest.raises(FileExistsError):
        cli.package(t, meta, out)
    with zipfile.ZipFile(out) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        html = archive.read("White_List_longitudinale.html")
        assert b"WL1_" not in html and b"__AGGREGATES__" not in html
        for name, digest in manifest["sha256"].items():
            data = archive.read(name)
            assert cli.ci.digest(data) == digest
            assert key not in data and A.encode() not in data and B.encode() not in data
        db = sqlite3.connect(":memory:")
        db.deserialize(archive.read("panel.sqlite"))
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT COUNT(*) FROM presenze").fetchone() == (4,)
        assert db.execute("SELECT COUNT(*) FROM attivita").fetchone() == (2,)
        db.close()
