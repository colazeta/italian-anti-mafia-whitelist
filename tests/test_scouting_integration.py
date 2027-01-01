from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHA256 = re.compile(r"^[0-9a-f]{64}$")
INVENTORY_ONLY = {
    ("livorno", "WL-REGIME-L190-2012"),
    ("mantova", "WL-REGIME-L190-2012"),
    ("massa-carrara", "WL-REGIME-L190-2012"),
    ("monza-e-della-brianza", "WL-REGIME-L190-2012"),
    ("novara", "WL-REGIME-L190-2012"),
    ("parma", "WL-REGIME-L190-2012"),
    ("pavia", "WL-REGIME-L190-2012"),
    ("ragusa", "WL-REGIME-L190-2012"),
    ("reggio-emilia", "WL-REGIME-L190-2012"),
    ("reggio-emilia", "WL-REGIME-ER-SISMA-2012"),
    ("rieti", "WL-REGIME-L190-2012"),
    ("salerno", "WL-REGIME-L190-2012"),
    ("siena", "WL-REGIME-L190-2012"),
    ("sondrio", "WL-REGIME-L190-2012"),
    ("terni", "WL-REGIME-L190-2012"),
    ("trieste", "WL-REGIME-L190-2012"),
    ("varese", "WL-REGIME-L190-2012"),
    ("verbano-cusio-ossola", "WL-REGIME-L190-2012"),
    ("verona", "WL-REGIME-L190-2012"),
    ("vibo-valentia", "WL-REGIME-L190-2012"),
}


def _csv(path: str) -> list[dict[str, str]]:
    with (ROOT / path).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_scouting_packages_keep_hashes_and_do_not_commit_originals():
    for path in (
        "data/monitoring/scouting/cycle-01/sources_cycle_01.csv",
        "data/monitoring/scouting/cycle-02/sources_cycle_02.csv",
        "data/monitoring/scouting/cycle-02/sources_cumulative.csv",
        "data/monitoring/scouting/cycle-03/sources_cycle_03.csv",
        "data/monitoring/scouting/cycle-03/sources_cumulative.csv",
        "data/monitoring/scouting/cycle-03/historical_editions_cycle_03.csv",
        "data/monitoring/scouting/cycle-04/sources_cycle_04.csv",
        "data/monitoring/scouting/cycle-04/sources_cumulative.csv",
        "data/monitoring/scouting/cycle-04/historical_editions_cycle_04.csv",
        "data/monitoring/scouting/cycle-05/sources_cycle_05.csv",
        "data/monitoring/scouting/cycle-05/sources_cumulative.csv",
        "data/monitoring/scouting/cycle-06/sources_cycle_06.csv",
        "data/monitoring/scouting/cycle-06/sources_cumulative.csv",
        "data/monitoring/scouting/cycle-06/historical_editions_cycle_06.csv",
        "data/monitoring/scouting/cycle-07/sources_cycle_07.csv",
        "data/monitoring/scouting/cycle-07/sources_cumulative.csv",
        "data/monitoring/scouting/cycle-07/historical_editions_cycle_07.csv",
        "data/monitoring/scouting/cycle-08/sources_cycle_08.csv",
        "data/monitoring/scouting/cycle-08/sources_cumulative.csv",
        "data/monitoring/scouting/cycle-08/historical_editions_cycle_08.csv",
        "data/monitoring/scouting/cycle-09/sources_cumulative.csv",
        "data/monitoring/scouting/cycle-09/historical_editions_cycle_09.csv",
        "data/monitoring/scouting/cycle-10/sources_cumulative.csv",
        "data/monitoring/scouting/cycle-10/historical_editions_cycle_10.csv",
        "data/source_registry/verified_current_documents.csv",
        "data/source_registry/scouting_historical_editions.csv",
    ):
        rows = _csv(path)
        assert rows
        assert all(SHA256.fullmatch(row["sha256"]) for row in rows)
        assert all(int(row["size_bytes"]) > 0 for row in rows)
    originals = list((ROOT / "data/monitoring/scouting").rglob("*.pdf"))
    originals += list((ROOT / "data/monitoring/scouting").rglob("*.xlsx"))
    originals += list((ROOT / "data/monitoring/scouting").rglob("*.doc"))
    originals += list((ROOT / "data/monitoring/scouting").rglob("*.docx"))
    originals += list((ROOT / "data/monitoring/scouting").rglob("*.html"))
    originals += list((ROOT / "data/monitoring/scouting").rglob("*.zip"))
    originals += list((ROOT / "data/monitoring/scouting").rglob("*.json"))
    originals += [
        path for path in (ROOT / "data/monitoring/scouting").rglob("*.py")
        if path.parent.name not in {"cycle-09", "cycle-10"}
    ]
    assert originals == []
    cycle9_scripts = sorted(path.name for path in (ROOT / "data/monitoring/scouting/cycle-09").glob("cycle9_*.py"))
    assert cycle9_scripts == [
        "cycle9_assemble.py",
        "cycle9_cdx.py",
        "cycle9_cdx_cremona.py",
        "cycle9_finalize.py",
        "cycle9_fresh.py",
        "cycle9_wbdl.py",
        "cycle9_wbdl3.py",
    ]
    cycle10_scripts = sorted(path.name for path in (ROOT / "data/monitoring/scouting/cycle-10").glob("cycle10_*.py"))
    assert cycle10_scripts == [
        "cycle10_assemble.py",
        "cycle10_files0.py",
        "cycle10_files0_append.py",
        "cycle10_files0_attr.py",
        "cycle10_finalize.py",
        "cycle10_run.py",
    ]
    assert not (ROOT / "data/monitoring/scouting/cycle-06/raw").exists()
    assert not (ROOT / "data/monitoring/scouting/cycle-07/cycle7_inspect.py").exists()
    assert not (ROOT / "data/monitoring/scouting/cycle-08/stats.json").exists()
    assert not (ROOT / "data/monitoring/scouting/cycle-08/cycle8_compile.py").exists()
    cumulative = _csv("data/monitoring/scouting/cycle-04/sources_cumulative.csv")
    assert len(cumulative) == 231
    assert len({row["authority_key"] for row in cumulative}) == 72
    cycle5 = _csv("data/monitoring/scouting/cycle-05/sources_cycle_05.csv")
    cumulative5 = _csv("data/monitoring/scouting/cycle-05/sources_cumulative.csv")
    assert len(cycle5) == 12
    assert len(cumulative5) == 243
    assert len({row["authority_key"] for row in cumulative5}) == 73
    assert {row["authority_key"] for row in cycle5} == {"brescia", "pordenone"}
    ancona5 = [row for row in cumulative5 if row["authority_key"] == "ancona"]
    assert len(ancona5) == 1
    assert ancona5[0]["population_scope"] == "listed_and_applicant"
    cycle6 = _csv("data/monitoring/scouting/cycle-06/sources_cycle_06.csv")
    cumulative6 = _csv("data/monitoring/scouting/cycle-06/sources_cumulative.csv")
    historical6 = _csv("data/monitoring/scouting/cycle-06/historical_editions_cycle_06.csv")
    assert len(cycle6) == 62
    assert len({row["authority_key"] for row in cycle6}) == 33
    assert len(cumulative6) == 305
    assert len({row["authority_key"] for row in cumulative6}) == 106
    assert len(historical6) == 58
    cycle7 = _csv("data/monitoring/scouting/cycle-07/sources_cycle_07.csv")
    cumulative7 = _csv("data/monitoring/scouting/cycle-07/sources_cumulative.csv")
    historical7 = _csv("data/monitoring/scouting/cycle-07/historical_editions_cycle_07.csv")
    corrections7 = _csv("data/monitoring/scouting/cycle-07/qa_population_corrections_cycle_07.csv")
    negatives7 = _csv("data/monitoring/scouting/cycle-07/negative_results_cycle_07.csv")
    assert len(cycle7) == 4
    assert len(cumulative7) == 305
    assert len({row["authority_key"] for row in cumulative7}) == 106
    assert len(historical7) == 1
    assert historical7[0]["sha256"] == "7d1121c17e94fc24d4c8b62ab7d268b6ec4d9c8ea5b886b5de5a70d629e9fdd1"
    assert len(corrections7) == 4
    assert all(SHA256.fullmatch(row["sha256"]) for row in corrections7)
    assert len(negatives7) == 4
    assert {row["authority_key"] for row in negatives7} == {"isernia", "nuoro", "rimini", "vercelli"}
    corrected = {
        (row["authority_key"], row["sha256"], row["population_scope"], row["classification"])
        for row in cycle7
    }
    assert corrected == {
        ("belluno", "c377de2164716b182438a03719d4653c65c4cb3d640cd3ddf9c69576fafe6e0f", "listed_and_applicant", "A+B"),
        ("pesaro-e-urbino", "b0b97bed977e072eec8277f4b9b14f7603164642b11f8c8e57b76878fe08a991", "listed_and_applicant", "A+B"),
        ("sassari", "ea1bf55b69f5ebe34dd54613ae0131df20294c5d5dc164177503c32600394151", "listed_and_applicant", "A+B"),
        ("udine", "54f1ea1d160e859dafe76da13859ed7a1bd0e082233178585f0a2995b165f037", "applicant", "B"),
    }
    cycle3 = {
        row["sha256"]: row["population_scope"]
        for row in _csv("data/monitoring/scouting/cycle-03/sources_cycle_03.csv")
        if row["sha256"] in {item[1] for item in corrected}
    }
    assert set(cycle3.values()) == {"listed"}
    cycle8 = _csv("data/monitoring/scouting/cycle-08/sources_cycle_08.csv")
    cumulative8 = _csv("data/monitoring/scouting/cycle-08/sources_cumulative.csv")
    historical8 = _csv("data/monitoring/scouting/cycle-08/historical_editions_cycle_08.csv")
    negatives8 = _csv("data/monitoring/scouting/cycle-08/negative_results_cycle_08.csv")
    assert len(cycle8) == 4
    assert {(row["authority_key"], row["population_scope"], row["sha256"]) for row in cycle8} == {
        ("campobasso", "listed", "529548e84911715e2ab8e83a5dcf64f18066389afca8c9bc9c87769e42525630"),
        ("campobasso", "applicant", "3fbfba730ad1dfa44362cae2f19793de26ea2abb666e308f5a96234477f952db"),
        ("frosinone", "listed", "aad166b49393055a197b9b1fef4eba82d0a70453a90d84209f967180d2855d71"),
        ("frosinone", "applicant", "9906d55864f4c1dc8e027efa2b44fa2c6463c512fb34241a32aa9b21a5ba6db8"),
    }
    assert len(cumulative8) == 306
    assert len({row["authority_key"] for row in cumulative8}) == 106
    assert len(historical8) == 341
    assert len({row["sha256"] for row in historical8}) == 338
    assert {row["authority_key"] for row in historical8} == {"campobasso", "frosinone", "cosenza"}
    assert sum(1 for row in historical8 if row["authority_key"] == "campobasso") == 84
    assert sum(1 for row in historical8 if row["authority_key"] == "frosinone") == 37
    assert sum(1 for row in historical8 if row["authority_key"] == "cosenza") == 220
    assert len(negatives8) == 3
    piacenza8 = [row for row in cumulative8 if row["authority_key"] == "piacenza"]
    assert piacenza8
    assert all(row["declared_update_date"] == "2023-12-26" for row in piacenza8)
    cycle9_sources = list(csv.DictReader((ROOT / "data/monitoring/scouting/cycle-09/sources_cycle_09.csv").open(encoding="utf-8", newline="")))
    cumulative9 = _csv("data/monitoring/scouting/cycle-09/sources_cumulative.csv")
    historical9 = _csv("data/monitoring/scouting/cycle-09/historical_editions_cycle_09.csv")
    negatives9 = _csv("data/monitoring/scouting/cycle-09/negative_results_cycle_09.csv")
    assert cycle9_sources == []
    assert cumulative9 == cumulative8
    assert len(historical9) == 77
    assert len({row["authority_key"] for row in historical9}) == 21
    assert sum(1 for row in historical9 if row["population_scope"] == "listed") == 43
    assert sum(1 for row in historical9 if row["population_scope"] == "applicant") == 34
    assert sum(1 for row in historical9 if row["document_date"]) == 15
    assert all(row["declared_update_date"] == "" for row in historical9)
    assert all(row["source_origin"] == "public_web_archive" for row in historical9)
    assert all(row["capture_date_utc"] for row in historical9)
    assert len(negatives9) == 15
    assert not (ROOT / "data/monitoring/scouting/cycle-09/freshness_check.json").exists()
    assert not (ROOT / "data/monitoring/scouting/cycle-09/wb_downloads.json").exists()
    cycle10_sources = list(csv.DictReader((ROOT / "data/monitoring/scouting/cycle-10/sources_cycle_10.csv").open(encoding="utf-8", newline="")))
    cumulative10 = _csv("data/monitoring/scouting/cycle-10/sources_cumulative.csv")
    historical10 = _csv("data/monitoring/scouting/cycle-10/historical_editions_cycle_10.csv")
    negatives10 = _csv("data/monitoring/scouting/cycle-10/negative_results_cycle_10.csv")
    assert cycle10_sources == []
    assert cumulative10 == cumulative9
    assert len(historical10) == 126
    assert len({row["authority_key"] for row in historical10}) == 40
    assert sum(1 for row in historical10 if row["population_scope"] == "listed") == 73
    assert sum(1 for row in historical10 if row["population_scope"] == "applicant") == 51
    assert sum(1 for row in historical10 if row["population_scope"] == "listed_and_applicant") == 2
    assert sum(1 for row in historical10 if row["document_date"]) == 25
    assert all(row["declared_update_date"] == "" for row in historical10)
    assert all(row["source_origin"] == "public_web_archive" for row in historical10)
    assert all(row["capture_date_utc"] for row in historical10)
    assert len(negatives10) == 35
    assert not (ROOT / "data/monitoring/scouting/cycle-10/cdx.json").exists()
    assert not (ROOT / "data/monitoring/scouting/cycle-10/wb_downloads.json").exists()
    assert not (ROOT / "data/monitoring/scouting/cycle-10/files0_results.json").exists()
    assert not (ROOT / "data/monitoring/scouting/cycle-10/hist_stats.json").exists()
    ferrara_applicants = [
        row for row in cumulative
        if row["authority_key"] == "ferrara" and row["population_scope"] == "applicant"
    ]
    assert len(ferrara_applicants) == 1
    assert ferrara_applicants[0]["document_date"] == ""
    non_list = _csv("data/monitoring/scouting/cycle-04/non_list_documents_cycle_04.csv")
    assert len(non_list) == 35
    assert all(SHA256.fullmatch(row["sha256"]) for row in non_list)


def test_inventory_only_series_record_direct_documents_without_changing_landings_or_approval():
    inventory = _csv("data/source_registry/source_series_inventory.csv")
    documents = _csv("data/source_registry/verified_current_documents.csv")
    ledger = {
        (row["authority_key"], row["regime_code"]): row["evidence_status"]
        for row in _csv("data/monitoring/source_population_evidence.csv")
    }
    assert {scope for scope, status in ledger.items() if status == "INVENTORY_ONLY"} == INVENTORY_ONLY
    by_series = {}
    for row in documents:
        if row["source_series_key"]:
            by_series.setdefault(row["source_series_key"], []).append(row)
    updated = [
        row for row in inventory
        if (row["authority_key"], row["regime_code"]) in INVENTORY_ONLY
    ]
    assert len(updated) == 34
    for row in updated:
        assert row["series_url"].startswith("https://")
        assert row["verified_date"] == "2027-01-01"
        assert row["resource_resolution_status"] in {
            "direct_series_page_resolved",
            "linked_application_resolved",
        }
        assert by_series[row["source_series_key"]]
        assert "without approval" in row["notes"]
        assert ledger[(row["authority_key"], row["regime_code"])] == "INVENTORY_ONLY"


def test_verified_documents_match_exact_inventoried_series():
    inventory = {
        row["source_series_key"]: row
        for row in _csv("data/source_registry/source_series_inventory.csv")
    }
    documents = _csv("data/source_registry/verified_current_documents.csv")
    shared = {
        ("ferrara", "ferrara-provincial-applicants"),
        ("ferrara", "ferrara-reconstruction-applicants"),
        ("reggio-emilia", "reggio-emilia-provincial-listed"),
        ("reggio-emilia", "reggio-emilia-post-sisma-listed"),
        ("reggio-emilia", "reggio-emilia-provincial-applicants"),
        ("reggio-emilia", "reggio-emilia-post-sisma-applicants"),
        ("biella", "biella-listed"),
        ("biella", "biella-applicants"),
    }
    for row in documents:
        key = row["source_series_key"]
        if not key:
            assert row["authority_key"] in {"isernia", "nuoro", "rimini", "vercelli"}
            continue
        series = inventory[key]
        assert series["authority_key"] == row["authority_key"]
        if (row["authority_key"], key) not in shared:
            assert series["regime_code"] == row["regime_code"]
    ascoli = [row for row in documents if row["authority_key"] == "ascoli-piceno"]
    assert {
        row["source_series_key"]
        for row in ascoli
        if "-sez-" in row["direct_url"]
    } == {"ascoli-piceno-listed-by-sector"}
    assert {
        row["source_series_key"]
        for row in ascoli
        if row["direct_url"].endswith("elenco-degli-iscritti_0.pdf")
    } == {"ascoli-piceno-listed-comprehensive"}
    bologna = {
        (row["regime_code"], row["source_series_key"], row["direct_url"].rsplit("/", 1)[-1])
        for row in documents
        if row["authority_key"] == "bologna"
    }
    assert ("WL-REGIME-ER-SISMA-2012", "bologna-provincial-applicants", "ricpost-2026-12-24.pdf") not in bologna
    assert ("WL-REGIME-L190-2012", "bologna-post-sisma-applicants", "ricprov-2026-12-24.pdf") not in bologna
    ferrara_listed = [
        row for row in documents
        if row["source_series_key"] == "ferrara-reconstruction-listed"
    ]
    assert len(ferrara_listed) == 7
    assert any(row["direct_url"].endswith("h-bis-a-fornitura-moduli-prefabbricati-e-dei-relativi-arredi_is.pdf") for row in ferrara_listed)
    reggio_cycle4 = [
        row for row in documents
        if row["authority_key"] == "reggio-emilia" and row["regime_code"] == "WL-REGIME-L190-2012"
        and row["direct_url"].rsplit("/", 1)[-1] in {
            "c.pdf", "d.pdf", "e_0.pdf", "f.pdf", "g.pdf", "h.pdf", "i.pdf",
            "i-bis.pdf", "i-ter.pdf", "i-quater.pdf",
            "c_0.pdf", "d_0.pdf", "e_1.pdf", "f_0.pdf", "g_0.pdf", "h_0.pdf",
            "i_0.pdf", "i-bis_0.pdf", "i-ter_0.pdf", "i-quarter.pdf",
        }
    ]
    assert {row["source_series_key"] for row in reggio_cycle4} <= {
        "reggio-emilia-provincial-applicants",
        "reggio-emilia-provincial-listed",
    }
    assert all(row["source_series_key"] != "reggio-emilia-post-sisma-applicants" for row in reggio_cycle4)
    assert all(row["source_series_key"] != "reggio-emilia-post-sisma-listed" for row in reggio_cycle4)
    pordenone_listed = [
        row for row in documents
        if row["authority_key"] == "pordenone" and row["population_scope"] == "listed"
    ]
    assert len(pordenone_listed) == 10
    assert {row["source_series_key"] for row in pordenone_listed} == {"pordenone-provincial-listed"}
    brescia = [row for row in documents if row["authority_key"] == "brescia"]
    assert {(row["population_scope"], row["source_series_key"], row["sha256"], row["document_date"]) for row in brescia} == {
        ("listed", "brescia-listed", "77e3f9df6c455caf06aee43555124efc2ddb8c75ebfabdf282446c2f2c73f8ad", ""),
        ("applicant", "brescia-applicants", "5fd71c724e4714e417a8901d3af8c5f3b70f73b16bfbfb7baadba3b2c52c3663", ""),
    }
    assert {row["declared_update_date"] for row in brescia} == {"2026-12-22"}
    torino = [row for row in documents if row["authority_key"] == "torino"]
    assert torino
    assert all(row["declared_update_date"] == "" and row["document_date"] == "" for row in torino)
    ancona = [row for row in documents if row["authority_key"] == "ancona"]
    assert len(ancona) == 1
    assert ancona[0]["source_series_key"] == "ancona-combined"
    assert ancona[0]["population_scope"] == "listed_and_applicant"
    biella = [row for row in documents if row["authority_key"] == "biella"]
    assert {row["source_series_key"] for row in biella} == {"biella-listed", "biella-applicants"}
    assert len({row["sha256"] for row in biella}) == 1
    modena = {
        (row["regime_code"], row["population_scope"], row["source_series_key"])
        for row in documents
        if row["authority_key"] == "modena"
    }
    assert modena == {
        ("WL-REGIME-L190-2012", "listed", "modena-provincial-listed"),
        ("WL-REGIME-L190-2012", "applicant", "modena-provincial-applicants"),
        ("WL-REGIME-ER-SISMA-2012", "listed", "modena-post-sisma-listed"),
        ("WL-REGIME-ER-SISMA-2012", "applicant", "modena-post-sisma-applicants"),
    }
    potenza = [row for row in documents if row["authority_key"] == "potenza"]
    assert len(potenza) == 1
    assert potenza[0]["source_series_key"] == "potenza-combined"
    assert potenza[0]["sha256"] == "a743a7ef679a0b83f31573ee849a1b1b3a6c61a749ca3735a48d177767024c5f"
    piacenza = [row for row in documents if row["authority_key"] == "piacenza"]
    assert len(piacenza) == 2
    assert all(row["declared_update_date"] == "" for row in piacenza)
    assert all(row["document_date"] == "" for row in piacenza)
    cycle7_verified = {
        (row["authority_key"], row["sha256"], row["population_scope"], row["classification"], row["source_series_key"])
        for row in documents
        if row["authority_key"] in {"belluno", "pesaro-e-urbino", "sassari", "udine"}
    }
    assert cycle7_verified == {
        ("belluno", "c377de2164716b182438a03719d4653c65c4cb3d640cd3ddf9c69576fafe6e0f", "listed_and_applicant", "A+B", "belluno-combined"),
        ("pesaro-e-urbino", "b0b97bed977e072eec8277f4b9b14f7603164642b11f8c8e57b76878fe08a991", "listed_and_applicant", "A+B", "pesaro-urbino-combined"),
        ("sassari", "ea1bf55b69f5ebe34dd54613ae0131df20294c5d5dc164177503c32600394151", "listed_and_applicant", "A+B", "sassari-combined"),
        ("udine", "54f1ea1d160e859dafe76da13859ed7a1bd0e082233178585f0a2995b165f037", "applicant", "B", "udine-applicants"),
        ("udine", "d152d7537dcf63750272ffc20ac8c2dd610b44dde66a98b1fdf46cf5fdf5ab6e", "listed", "A", "udine-listed"),
    }
    cycle8_verified = {
        (row["authority_key"], row["population_scope"], row["source_series_key"], row["sha256"])
        for row in documents
        if row["authority_key"] in {"campobasso", "frosinone"}
    }
    assert cycle8_verified == {
        ("campobasso", "listed", "campobasso-listed", "529548e84911715e2ab8e83a5dcf64f18066389afca8c9bc9c87769e42525630"),
        ("campobasso", "applicant", "campobasso-applicants", "3fbfba730ad1dfa44362cae2f19793de26ea2abb666e308f5a96234477f952db"),
        ("frosinone", "listed", "frosinone-listed", "aad166b49393055a197b9b1fef4eba82d0a70453a90d84209f967180d2855d71"),
        ("frosinone", "applicant", "frosinone-applicants", "9906d55864f4c1dc8e027efa2b44fa2c6463c512fb34241a32aa9b21a5ba6db8"),
    }


def test_reviewed_capture_bindings_remain_frozen_while_deltas_are_recorded():
    bindings = json.loads(
        (ROOT / "data/source_registry/reviewed_capture_bindings.json").read_text(encoding="utf-8")
    )["bindings"]
    deltas = _csv("data/monitoring/scouting/edition_deltas_vs_reviewed_bindings.csv")
    by_key = {row["source_key"]: row for row in bindings}
    assert {row["source_key"] for row in deltas} <= set(by_key)
    for row in deltas:
        binding = by_key[row["source_key"]]
        assert row["reviewed_sha256"] == binding["sha256"]
        assert row["reviewed_url"] == binding["url"]
        assert SHA256.fullmatch(row["observed_sha256"])
        assert row["delta_status"] in {
            "unchanged",
            "new_edition_detected",
            "same_url_new_bytes",
            "same_bytes_new_url",
        }
        assert "Do not approve or publish" in row["proposal"]
    unchanged = {row["source_key"] for row in deltas if row["delta_status"] == "unchanged"}
    assert {"oristano-listed", "oristano-applicants", "latina-listed", "savona-listed"} <= unchanged
    changed = {row["source_key"] for row in deltas if row["delta_status"] != "unchanged"}
    assert {"catania-listed", "catania-applicants"}.isdisjoint(changed)
    assert "reggio-calabria-listed" in changed
    assert "venezia-applicants" in changed
    assert "venezia-listed" in unchanged


def test_approved_robot_pins_remain_frozen_while_cycle_03_deltas_are_recorded():
    robots = {
        source["source_key"] + "|" + source["url"]: source
        for robot in json.loads(
            (ROOT / "data/source_registry/prefecture_robots.json").read_text(encoding="utf-8")
        )["robots"]
        for source in robot.get("sources") or []
    }
    deltas = _csv("data/monitoring/scouting/edition_deltas_vs_approved_robots.csv")
    assert len(deltas) == 59
    for row in deltas:
        source = robots[row["source_key"] + "|" + row["approved_url"]]
        assert row["approved_sha256"] == source["approved_sha256"]
        assert row["delta_status"] in {
            "unchanged",
            "new_edition_detected",
            "same_url_new_bytes",
            "same_bytes_new_url",
            "current_document_not_observed",
        }
        assert "Do not approve or publish" in row["proposal"]
        if row["observed_sha256"]:
            assert SHA256.fullmatch(row["observed_sha256"])
    by_key = {(row["source_key"], row["approved_url"]): row for row in deltas}
    lodi_listed = next(row for row in deltas if row["source_key"] == "lodi-listed")
    lodi_applicants = next(row for row in deltas if row["source_key"] == "lodi-applicants")
    milano = next(row for row in deltas if row["source_key"] == "milano-combined")
    macerata_listed = next(row for row in deltas if row["source_key"] == "macerata-listed")
    assert lodi_listed["delta_status"] == "same_url_new_bytes"
    assert lodi_applicants["delta_status"] == "same_url_new_bytes"
    assert milano["delta_status"] == "same_url_new_bytes"
    assert milano["observed_url"] == "https://whitelist.prefmi.it/elenco/elenco.php"
    assert macerata_listed["delta_status"] == "new_edition_detected"
    assert macerata_listed["observed_url"].endswith("iscrizioni-30.12.2026.pdf")
    assert all(
        row["delta_status"] == "current_document_not_observed"
        for row in deltas
        if row["source_key"] == "pordenone-provincial-listed"
    )
    assert by_key


def test_quality_anomalies_and_negative_results_remain_unresolved():
    anomalies = {row["anomaly_code"] for row in _csv("data/monitoring/scouting/quality_anomalies_2027-01-01.csv")}
    assert anomalies == {
        "applicant_file_contains_listed_rows",
        "path_year_filename_date_mismatch",
        "binary_doc_applicant_source",
        "binary_doc_listed_source",
        "document_date_after_acquisition",
        "applicant_view_reports_zero_companies",
        "http_external_portal_empty_table",
        "applicant_file_classified_as_listed",
        "combined_file_classified_as_applicant",
        "applicant_filename_changed",
        "first_application_date_recorded_as_document_date",
        "historical_applicant_list_current_page_forbidden",
        "unknown_stato_richiesta_values",
        "unsupported_declared_update_date",
        "combined_file_classified_as_listed",
        "link_year_path_year_mismatch",
        "duplicate_hash_distinct_provenance",
        "identical_section_across_editions",
        "filename_date_not_declared",
        "applicant_update_debt",
        "wayback_requested_capture_differs_from_resolved_snapshot",
        "non_list_document_in_historical_handoff",
    }
    negatives = _csv("data/source_registry/scouting_negative_results.csv")
    missing = {(row["authority_key"], row["population_missing"]) for row in negatives}
    assert ("isernia", "applicant (corrente)") in missing
    assert ("ferrara", "applicant ricostruzione (WL-REGIME-ER-SISMA-2012)") in missing
    assert ("pordenone", "listed (sezioni I-X)") not in missing
    assert ("ferrara", "historical 2024-09-13 (legacy)") in missing
    assert ("taranto", "historical_original_2026-09-07 (#204/#217)") in missing
    assert ("lodi", "listed_and_applicant_live_url (#267)") not in missing
    assert ("macerata", "listed_and_applicant_live_url") not in missing
    pending = {row["authority_key"] for row in _csv("data/source_registry/pending_source_reviews.csv")}
    assert pending == {"isernia", "nuoro", "rimini", "vercelli"}
    integrated_negatives = {
        (row["authority_key"], row["population_missing"], row["scouting_cycle"], row["next_alternative"])
        for row in negatives
        if row["authority_key"] in pending
    }
    assert integrated_negatives == {
        (
            "isernia",
            "applicant (corrente)",
            "cycle-07",
            "Keep as an unresolved search. Do not classify as not published. Owner decides any later classification. Absence is not non-publication.",
        ),
        (
            "nuoro",
            "applicant",
            "cycle-07",
            "Keep as an unresolved search. Do not classify as not published. Owner decides any later classification. Absence is not non-publication.",
        ),
        (
            "rimini",
            "applicant",
            "cycle-07",
            "Keep as an unresolved search. Do not classify as not published. Owner decides any later classification. Absence is not non-publication.",
        ),
        (
            "vercelli",
            "applicant",
            "cycle-07",
            "Keep as an unresolved search. Do not classify as not published. Owner decides any later classification. Absence is not non-publication.",
        ),
    }
    assert all("non pubblicato" not in row["next_alternative"].lower() for row in negatives if row["authority_key"] in pending)
    historical = _csv("data/source_registry/scouting_historical_editions.csv")
    taranto = [row for row in historical if row["authority_key"] == "taranto"]
    assert {row["capture_date_utc"][:10] for row in taranto} == {"2025-12-22"}
    isernia = [row for row in historical if row["authority_key"] == "isernia"]
    isernia_applicant = [row for row in isernia if row["sha256"] == "24cbb8e24429cb83d0790a89936ab6dc78e4e6a822bc84616cd6ae79599081b4"]
    assert len(isernia_applicant) == 1
    assert isernia_applicant[0]["declared_update_date"] == "2024-07-17"
    isernia_listed_cycle10 = [
        row for row in isernia
        if row["scouting_cycle"] == "cycle-10" and row["population_scope"] == "listed"
    ]
    assert len(isernia_listed_cycle10) == 1
    assert isernia_listed_cycle10[0]["sha256"].startswith("c70141e3")
    assert len(historical) == 683
    assert sum(1 for row in historical if row["scouting_cycle"] == "cycle-06") == 58
    assert sum(1 for row in historical if row["scouting_cycle"] == "cycle-08") == 344
    assert sum(1 for row in historical if row["scouting_cycle"] == "cycle-09") == 77
    assert sum(1 for row in historical if row["scouting_cycle"] == "cycle-10") == 123
    cycle10_hist = [row for row in historical if row["scouting_cycle"] == "cycle-10"]
    assert sum(1 for row in cycle10_hist if row["population_scope"] == "listed") == 72
    assert sum(1 for row in cycle10_hist if row["population_scope"] == "applicant") == 46
    assert sum(1 for row in cycle10_hist if row["population_scope"] == "listed_and_applicant") == 5
    belluno10 = {
        row["sha256"]: row["population_scope"]
        for row in cycle10_hist
        if row["authority_key"] == "belluno"
    }
    assert belluno10 == {
        "dbd97a31ab21243451290ab2dcdc71175463d3cfe9c62aadce67fea70c0cadfb": "listed_and_applicant",
        "15a16d8924cf8a54b081ab59641c0ee710ebc2f8d7f7a51280e2ce885630a4cd": "listed_and_applicant",
        "b759aa563e993b37ab54e24b31a5367fb500ef4c6a2b00cd33d8b7e0417bb24c": "listed_and_applicant",
    }
    handoff_belluno = {
        row["sha256"]: row["population_scope"]
        for row in _csv("data/monitoring/scouting/cycle-10/historical_editions_cycle_10.csv")
        if row["authority_key"] == "belluno"
    }
    assert set(handoff_belluno.values()) == {"applicant"}
    padova10 = next(row for row in cycle10_hist if row["sha256"].startswith("9dd554f1"))
    assert padova10["archive_capture_timestamp"] == "20260117193648"
    assert padova10["capture_date_utc"] == "2026-01-17T19:36:48Z"
    assert "20260117193648" in padova10["archive_capture_url"]
    handoff_padova = next(
        row for row in _csv("data/monitoring/scouting/cycle-10/historical_editions_cycle_10.csv")
        if row["sha256"].startswith("9dd554f1")
    )
    assert handoff_padova["archive_capture_timestamp"] == "20250418123809"
    non_list = {
        "0889e7191707bd7193e0291a69d245447aa8b27bc59e480d8e4b043b503c472d",
        "80d62099ec028c95f1092e4d53d9ad1796c0722453f626d81ae3a44c2072ff8c",
        "d5175a63bc718299c2b6cafa76c14c7580293d0cded21e3e541950f0f8e8b94e",
    }
    assert non_list <= {row["sha256"] for row in _csv("data/monitoring/scouting/cycle-10/historical_editions_cycle_10.csv")}
    assert non_list.isdisjoint({row["sha256"] for row in historical})
    assert {
        row["regime_code"]
        for row in cycle10_hist
        if row["authority_key"] == "modena" and "SISMA" in row["regime_code"]
    } == {"WL-REGIME-ER-SISMA-2012"}
    resolved = {
        row["edition_key"]: (row["archive_capture_timestamp"], row["capture_date_utc"], row["archive_capture_url"])
        for row in historical
        if row["edition_key"] in {"alessandria-2024-09-26-2f8d29fd", "agrigento-nodate-a9cc1203"}
    }
    assert resolved["alessandria-2024-09-26-2f8d29fd"][0] == "20250803023537"
    assert resolved["alessandria-2024-09-26-2f8d29fd"][1] == "2025-08-03T02:35:37Z"
    assert "20250803023537" in resolved["alessandria-2024-09-26-2f8d29fd"][2]
    assert resolved["agrigento-nodate-a9cc1203"][0] == "20250803130214"
    assert resolved["agrigento-nodate-a9cc1203"][1] == "2025-08-03T13:02:14Z"
    assert "20250803130214" in resolved["agrigento-nodate-a9cc1203"][2]
    handoff = {
        row["edition_key"]: row["archive_capture_timestamp"]
        for row in _csv("data/monitoring/scouting/cycle-09/historical_editions_cycle_09.csv")
        if row["edition_key"] in resolved
    }
    assert handoff == {
        "alessandria-2024-09-26-2f8d29fd": "20241107131522",
        "agrigento-nodate-a9cc1203": "20241107140223",
    }
    superseded = {
        row["sha256"]
        for row in historical
        if row["edition_key"].startswith(("campobasso-superseded-", "frosinone-superseded-"))
    }
    assert superseded == {
        "e79a44d5cac2123011cfc00b5f258e3166260862e12a5f874bdc752b8762119d",
        "58984e483a220df66f3ead88430b3d51792548b6c2882ff62cd476a0d8d7ed3e",
        "717287e3836316745c3e4cb8d66de9d19955a73c1abf111d60e154757454e268",
    }
    campobasso_nodate = [
        row for row in historical
        if row["edition_key"] == "campobasso-nodate-8f07bd5a"
    ]
    assert len(campobasso_nodate) == 1
    assert campobasso_nodate[0]["declared_update_date"] == ""
    assert campobasso_nodate[0]["document_date"] == ""
    frosinone_dup = [row for row in historical if row["sha256"].startswith("3ab839f3")]
    assert len(frosinone_dup) == 2
    assert len({row["direct_url"] for row in frosinone_dup}) == 2
    cosenza_dup = [row for row in historical if row["sha256"].startswith("4679e30e")]
    assert len(cosenza_dup) == 2
    assert len({row["direct_url"] for row in cosenza_dup}) == 2
    vercelli_2018 = [row for row in historical if row["edition_key"] == "vercelli-listed-2018-08-7d1121c1"]
    assert len(vercelli_2018) == 1
    assert vercelli_2018[0]["scouting_cycle"] == "cycle-07"
    assert vercelli_2018[0]["sha256"] == "7d1121c17e94fc24d4c8b62ab7d268b6ec4d9c8ea5b886b5de5a70d629e9fdd1"
    assert vercelli_2018[0]["declared_update_date"] == "2018-08-20"
    modena_hist = {
        row["sha256"]: row["regime_code"]
        for row in historical
        if row["authority_key"] == "modena"
    }
    assert modena_hist["658e24f8342c04dc8c16dba8d4e3660c16fbff89722507a30dfba1d9a43274d0"] == "WL-REGIME-ER-SISMA-2012"
    assert modena_hist["e21f47c956dd355fc2400ef110916349632ad6f31eb7878c99a3d05834eb5bf1"] == "WL-REGIME-ER-SISMA-2012"
    assert modena_hist["84f7ffa41f8e14b7cb1b3f5817d46e20c721b43a1a77280955999be331f2380a"] == "WL-REGIME-L190-2012"
    assert modena_hist["323c1dace295b50f4baff85545879be920dc05ef9072f34b4d98449acf11f79f"] == "WL-REGIME-L190-2012"
    ferrara_deltas = _csv("data/monitoring/scouting/edition_deltas_vs_approved_robots_cycle_04.csv")
    assert len(ferrara_deltas) == 9
    assert all(row["delta_status"] == "new_edition_detected" for row in ferrara_deltas)
    assert all("Do not approve or publish" in row["proposal"] for row in ferrara_deltas)
    robots = {
        source["source_key"] + "|" + source["url"]: source
        for robot in json.loads(
            (ROOT / "data/source_registry/prefecture_robots.json").read_text(encoding="utf-8")
        )["robots"]
        for source in robot.get("sources") or []
    }
    for row in ferrara_deltas:
        source = robots[row["source_key"] + "|" + row["approved_url"]]
        assert row["approved_sha256"] == source["approved_sha256"]
    cycle5_robots = _csv("data/monitoring/scouting/edition_deltas_vs_approved_robots_cycle_05.csv")
    assert len(cycle5_robots) == 12
    assert {row["authority_key"] for row in cycle5_robots} == {"brescia", "pordenone"}
    assert all(row["delta_status"] == "new_edition_detected" for row in cycle5_robots)
    assert all("Do not approve or publish" in row["proposal"] for row in cycle5_robots)
    for row in cycle5_robots:
        source = robots[row["source_key"] + "|" + row["approved_url"]]
        assert row["approved_sha256"] == source["approved_sha256"]
    cycle5_bindings = _csv("data/monitoring/scouting/edition_deltas_vs_reviewed_bindings_cycle_05.csv")
    bindings = {
        row["source_key"]: row
        for row in json.loads(
            (ROOT / "data/source_registry/reviewed_capture_bindings.json").read_text(encoding="utf-8")
        )["bindings"]
    }
    assert len(cycle5_bindings) == 2
    assert all(row["delta_status"] == "unchanged" for row in cycle5_bindings)
    for row in cycle5_bindings:
        binding = bindings[row["source_key"]]
        assert row["reviewed_sha256"] == binding["sha256"]
        assert row["reviewed_url"] == binding["url"]
        assert row["observed_sha256"] == binding["sha256"]
        assert "Codex Brescia review remains reserved" in row["proposal"]
    cycle6_robots = _csv("data/monitoring/scouting/edition_deltas_vs_approved_robots_cycle_06.csv")
    assert len(cycle6_robots) == 63
    assert len({row["authority_key"] for row in cycle6_robots}) == 33
    assert all(row["delta_status"] in {"new_edition_detected", "same_url_new_bytes"} for row in cycle6_robots)
    assert all("Do not approve or publish" in row["proposal"] for row in cycle6_robots)
    for row in cycle6_robots:
        source = robots[row["source_key"] + "|" + row["approved_url"]]
        assert row["approved_sha256"] == source["approved_sha256"]
    cycle8_robots = _csv("data/monitoring/scouting/edition_deltas_vs_approved_robots_cycle_08.csv")
    assert len(cycle8_robots) == 4
    assert {row["source_key"] for row in cycle8_robots if row["delta_status"] == "unchanged"} == {
        "frosinone-listed",
        "frosinone-applicants",
    }
    assert {row["source_key"] for row in cycle8_robots if row["delta_status"] == "new_edition_detected"} == {
        "campobasso-listed",
        "campobasso-applicants",
    }
    for row in cycle8_robots:
        source = robots[row["source_key"] + "|" + row["approved_url"]]
        assert row["approved_sha256"] == source["approved_sha256"]
        assert "Do not approve or publish" in row["proposal"]
    cycle6_bindings = _csv("data/monitoring/scouting/edition_deltas_vs_reviewed_bindings_cycle_06.csv")
    assert len(cycle6_bindings) == 12
    assert {row["source_key"] for row in cycle6_bindings if row["delta_status"] != "unchanged"} == {
        "cagliari-listed",
        "cagliari-applicants",
        "prato-listed",
    }
    for row in cycle6_bindings:
        binding = bindings[row["source_key"]]
        assert row["reviewed_sha256"] == binding["sha256"]
        assert row["reviewed_url"] == binding["url"]
        assert "Do not approve or publish" in row["proposal"]
    documents = _csv("data/source_registry/verified_current_documents.csv")
    assert len(documents) == 312
    assert all(row["declared_update_date"] == "" for row in documents if row["authority_key"] == "piacenza")
    assert {
        row["regime_code"]
        for row in historical
        if row["sha256"] in {
            "658e24f8342c04dc8c16dba8d4e3660c16fbff89722507a30dfba1d9a43274d0",
            "e21f47c956dd355fc2400ef110916349632ad6f31eb7878c99a3d05834eb5bf1",
        }
    } == {"WL-REGIME-ER-SISMA-2012"}
    potenza_anomaly = [
        row for row in _csv("data/monitoring/scouting/quality_anomalies_2027-01-01.csv")
        if row["anomaly_code"] == "unknown_stato_richiesta_values"
    ]
    assert len(potenza_anomaly) == 1
    assert potenza_anomaly[0]["authority_key"] == "potenza"
    combined_listed = {
        row["authority_key"]
        for row in _csv("data/monitoring/scouting/quality_anomalies_2027-01-01.csv")
        if row["anomaly_code"] == "combined_file_classified_as_listed"
    }
    assert combined_listed == {"belluno", "pesaro-e-urbino", "sassari"}
