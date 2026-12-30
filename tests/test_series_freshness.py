"""Public metadata only. All robot events and job clocks are synthetic."""
from collections import Counter
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import sys
from uuid import UUID

import pytest

sys.path.insert(0, str(Path("research").resolve()))
import national_readback as readback
import series_freshness as stage

DAY = "2026-12-29"
NOW = datetime.fromisoformat(DAY+"T00:56:52+00:00")
CURRENT = NOW.isoformat()
OLD = "2026-12-18T12:04:30+00:00"
NEW = "2026-12-24T11:00:00+00:00"
FIRST, OTHER = "a"*64, "b"*64
TAG = "public-data-51875676598-1"
RUN = stage.quality.REPO+"/actions/runs/"


@pytest.fixture
def population():
    root = Path("data/publication")
    body = stage.presences.exports(root)["presenze.json"]
    manifest = json.loads((root/"public_snapshot.json").read_bytes())
    totals = Counter()
    rows = []
    for s in json.loads(body)["series"]:
        totals[s["authority_key"]] += 1
        day = s["reference_date"]
        rows.append(dict(id=s["authority_key"], serie=s["source_key"], ruolo=s["population_scope"],
                         registro=s["register_key"], fonte=s["source_url"], impronta=s["sha256"],
                         presenze=s["presences"], base_impronta=s["digest_basis"], percorso="unmatched",
                         data_fonte=day if s["date_basis"] == "source_reference" else None,
                         data_osservazione=day if s["date_basis"] == "observation" else None))
    files = {k: v["sha256"] for k, v in manifest["files"].items()}
    files.update({"presenze.json": sha256(body).hexdigest(), "presenze.csv": FIRST,
                  "companies.json": FIRST, "minime.json": FIRST})
    metrics = dict(checked_at=CURRENT, revision="a"*40, origine="ciclo robot", files=files, run="10-1",
                   ciclo_robot=dict(checked_at=CURRENT), selector=manifest["release_tag"],
                   totals=dict(authorities=len(totals), series=len(rows)), limiti=[], indicatori={}, tempi={}, confronto=None)
    return metrics, [dict(id=k, serie=n) for k, n in totals.items()], rows


def job(url, step=stage.TRIAL):
    run, number = url.split("/runs/")[-1].split("/job/")
    end = "2026-12-28T15:00:00+00:00" if step == stage.TRIAL else "2026-12-28T15:12:00+00:00"
    return dict(id=int(number), run_id=int(run), run_attempt=1, head_sha="a"*40, conclusion="success",
                started_at=NEW, completed_at=end,
                steps=[dict(name=step, conclusion="success", started_at=NEW, completed_at=end)])


def clocks():
    jobs = {}
    for d in stage.editions.load_progress():
        jobs[d["trial_job"]] = job(d["trial_job"])
        url = d["products"]["aggregates"]["live_job"]
        jobs[url] = job(url, stage.LIVE)
    return list(jobs.values())


def test_complete_offline_readback_preserves_the_prior_series_and_distinct_clocks(population, tmp_path):
    metrics, owners, rows = population
    old = deepcopy(rows)
    stage.attach(metrics, owners, rows, {}, jobs=clocks())
    assert len(owners) == 106 and len(rows) == 188
    assert all({k: v for k, v in row.items() if not k.startswith("ciclo_")} == old[i] for i, row in enumerate(rows))
    assert len({tuple(row) for row in rows}) == len({tuple(owner) for owner in owners}) == 1
    on_branch = sha256(Path("data/history/public_history.json").read_bytes()).hexdigest()
    assert metrics["ciclo_documenti_storico_verificato"] == (on_branch == metrics["files"]["history.json"])
    if on_branch == metrics["files"]["history.json"]:
        assert sum(bool(r["ciclo_verifiche_documento"]) for r in rows) == 125
        assert sum(r["ciclo_verifiche_documento"] or 0 for r in rows) == 3464
        assert sum(bool(r["ciclo_ultima_verifica_documento"]) for r in owners) == 65
    else:
        assert all(r["ciclo_verifiche_documento"] is None for r in rows)
        assert all(r["ciclo_ultima_verifica_documento"] is None for r in owners)
    assert sum(bool(r["ciclo_data_documento"]) for r in rows) == 23
    assert metrics["ciclo_basi_data"]["solo_nome_file"] == 5
    assert sum(bool(r["data_fonte"]) for r in rows) == 128
    assert sum(r["ciclo_tipo_data"] == "osservazione" for r in rows) == 60
    assert metrics["indicatori"]["ciclo_aggiornamento_distinto"]["numeratore"] == 19
    assert metrics["indicatori"]["ciclo_aggiornamento_distinto"]["denominatore"] == 146
    assert metrics["indicatori"]["ciclo_coppie_senza_prova"]["numeratore"] == 42
    assert sum(bool(r["ciclo_prova_selezione"]) for r in rows) == 8
    assert sum(bool(r["ciclo_riferimento_alternativo"]) for r in rows) == 10
    assert sum(bool(r["ciclo_osservazione_alternativa"]) for r in rows) == 1
    assert all(r[k] is None for r in rows for k in (
        "ciclo_ultima_estrazione", "ciclo_ultima_validazione", "ciclo_fine_deploy",
        "ciclo_validabile_dal", "ciclo_prima_pubblicazione"))
    intervals = metrics["ciclo_intervalli_prova_riscontro_aggregati"]
    assert intervals["selezionate"] == dict(measured=8, total=8, excluded=0, median_hours=.2, p95_hours=.2)
    assert intervals["alternative"]["measured"] == 11
    selected = {r["serie"]: r for r in rows}
    assert selected["pordenone-provincial-listed"]["presenze"] == 399
    assert bool(selected["pordenone-provincial-listed"]["ciclo_verifiche_documento"]) == (
        on_branch == metrics["files"]["history.json"])
    for key in ("brescia-listed", "brescia-applicants"):
        row = selected[key]
        assert row["data_fonte"] == "2026-12-15"
        assert row["ciclo_riferimento_alternativo"] == "2026-12-22"
        assert row["ciclo_prova_selezione"] != row["ciclo_prova_alternativa"]
        assert row["ciclo_osservazione_alternativa"] is None
    assert selected["potenza-combined"]["ciclo_osservazione_alternativa"] == "2026-12-25"
    assert selected["potenza-combined"]["ciclo_riferimento_alternativo"] is None
    assert selected["taranto-listed"]["ciclo_tipo_alternativa"] == "pagina"
    assert selected["brindisi-listed"]["ciclo_tipo_alternativa"] == "documento"
    assert selected["brindisi-listed"]["ciclo_prova_selezione"] != selected["brindisi-listed"]["ciclo_prova_alternativa"]
    assert selected["la-spezia-observed-20261226"]["ciclo_indizio_pagina"] == "2026-12-21"
    assert selected["vibo-valentia-listed-observed-20261228"]["ciclo_indizio_documento"] == "2026-12-14"
    assert selected["messina-listed"]["ciclo_aggiornamento_catalogo"] != selected["messina-listed"]["data_fonte"]
    assert selected["sassari-combined"]["ciclo_data_documento"] is None
    assert selected["messina-listed"]["ciclo_data_documento"] == "2026-09-10"
    assert selected["messina-listed"]["data_fonte"] == "2026-09-11"
    assert selected["catanzaro-applicants"]["ciclo_data_documento"] is None
    assert selected["catanzaro-listed"]["ciclo_data_documento"] == "2026-09-10"
    assert selected["catanzaro-listed"]["ciclo_indizio_pagina"] == "2026-09-11"
    assert selected["catania-listed"]["ciclo_tipo_data"] == "avviso"
    out = tmp_path / "readback"
    readback.render(out, metrics, owners, rows, [{"run": "10-1"}])
    assert len(readback.rows(out/"serie.csv")) == 188
    with pytest.raises(ValueError):
        stage.attach(metrics, owners, rows, {})


def test_no_stale_ledger_or_job_credit_and_no_clock_from_a_check(population):
    m, owners, rows = population
    m["files"]["history.json"] = OTHER
    stage.attach(m, owners, rows, {})
    assert m["indicatori"]["ciclo_verifica_documento"]["numeratore"] is None
    assert not m["ciclo_documenti_storico_verificato"]
    assert all(not r["ciclo_verifiche_documento"] for r in rows)
    assert m["ciclo_intervalli_prova_riscontro_aggregati"]["selezionate"] == readback.describe([], 8)
    assert sum(bool(r["ciclo_prova_selezione"]) for r in rows) == 8
    assert all(not r["ciclo_fine_prova"] and not r["ciclo_fine_riscontro_aggregati"] for r in rows)


def test_trial_and_alternative_require_both_roles_in_the_correct_register(population):
    m, _, rows = population
    index, _, _ = stage._local(m, rows, stage.ROOT)
    index["brindisi-applicants"]["register_key"] = "other"
    selected, alternatives = stage._trials(index, stage.ROOT, stage.editions.load_progress(), clocks(), NOW)
    assert not ({"brindisi-applicants", "brindisi-listed"} & (selected.keys() | alternatives.keys()))
    assert "lucca-listed" in selected


@pytest.mark.parametrize("key", ["serie", "ruolo", "registro", "fonte", "impronta", "presenze",
                                 "id", "data_osservazione", "base_impronta", "ciclo_ultima_estrazione"])
def test_a_moved_series_or_repeated_field_blocks_all_writes(population, key):
    m, owners, rows = population
    rows[0][key] = "unverified"
    before = deepcopy(population)
    with pytest.raises(ValueError):
        stage.attach(m, owners, rows, {})
    assert before == population


def test_history_requires_one_matching_public_edition_with_exact_scope_kind_and_population():
    source = dict(authority_key="a", source_key="a-listed", register_key="register", population_scope="listed",
                  reference_date=DAY, source_url="https://example.test", sha256=FIRST, digest_basis="raw", presences=78)
    edition = dict(source, source_page_url=source["source_url"], total=78, evidence=["approved-public-registry"],
                   data_fingerprint=OTHER, document_sha256=FIRST, id="one")
    check = dict(edition_id="one", checked_at=OLD, kind="approved_document_verification")

    def result(records, events=(check,), item=source):
        ledger = dict(editions=records, checks=events)
        return stage._document_checks({"a-listed": item}, ledger, NOW)["a-listed"]

    assert result([edition])["ciclo_ultima_verifica_documento"] == OLD
    for changes in (dict(total=77), dict(register_key="b"), dict(population_scope="applicant"),
                    dict(authority_key="other"), dict(document_sha256=OTHER), dict(data_fingerprint=None),
                    dict(reference_date="2026-12-28"), dict(evidence=[]), dict(source_page_url="other")):
        assert result([dict(edition, **changes)])["ciclo_verifiche_documento"] is None
    assert result([edition, dict(edition, id="two")])["ciclo_verifiche_documento"] is None
    assert result([edition], item=dict(source, digest_basis="semantic"))["ciclo_verifiche_documento"] is None
    assert result([edition], [dict(check, kind="historical_capture")])["ciclo_verifiche_documento"] is None
    with pytest.raises(ValueError):
        result([edition], [dict(check, checked_at="2026-12-30T00:00:00Z")])


def resource(url, digest=FIRST, when=NEW, role="source"):
    event = dict(source_key="a-robot-discovery", captured_at=when, capture_id="NEVER_COPY",
                 http_status=200, byte_size=55, sha256=digest)
    return dict(role=role, sha256=digest, resolved_url=url, byte_size=55, last_checked_at=CURRENT,
                archived_sha256=digest, capture_ids=["NEVER_COPY"], capture_history=[event])


def robot():
    return dict(authority_key="a", checked_at=CURRENT, last_successful_check_at=CURRENT,
                status="unchanged", captured_urls=["first", "other"], discovered_documents=["first", "other"],
                resources={"first": resource("first", FIRST, OLD), "other": resource("other", OTHER),
                           "page": resource("page", "d"*64, CURRENT, "landing")})


def test_check_recapture_and_new_body_are_three_different_facts():
    data = robot()
    active = data["resources"]["first"]
    active.update(sha256="c"*64, archived_sha256="c"*64)
    active["capture_history"].extend(resource("first", "c"*64)["capture_history"])
    latest, page, index = stage._captures(data, NOW)
    assert latest == datetime.fromisoformat(NEW) and page == NOW
    checked, stamp, current = stage._route(data, index, FIRST, NOW)
    assert checked == NOW and latest == stamp and current
    active["last_checked_at"] = OLD
    assert not stage._route(data, index, FIRST, NOW)[2]
    data["checked_at"] = OLD
    assert not stage._route(data, index, FIRST, NOW)[2]
    data["resources"]["alias"] = resource("alias")
    assert stage._route(data, stage._captures(data, NOW)[2], FIRST, NOW) == (None, None, False)


@pytest.mark.parametrize("change", ["redirect", "digest", "size", "not_archived", "unknown", "future", "request", "naive"])
def test_unverified_routes_cannot_earn_a_current_capture(change):
    data = robot()
    r = data["resources"]["first"]
    event = r["capture_history"][0]
    if change == "redirect":
        r["resolved_url"] = "elsewhere"
    elif change == "digest":
        r["archived_sha256"] = OTHER
    elif change == "size":
        r["byte_size"] = 56
    elif change == "not_archived":
        r["capture_ids"] = []
    elif change == "unknown":
        event["capture_id"] = None
    elif change == "future":
        event["captured_at"] = "2027-01-01T00:00:00Z"
    elif change == "request":
        event["http_status"] = 403
    elif change == "naive":
        event["captured_at"] = DAY
    _, _, index = stage._captures(data, NOW)
    _, when, active = stage._route(data, index, FIRST, NOW)
    assert when is None and not active


@pytest.fixture
def enrolled():
    data = robot()
    data.update(mode="capture", population_mapping_reviewed=True)
    series, pins = {}, []
    checked = "2026-12-29T00:55:52+00:00"
    data.update(checked_at=checked, last_successful_check_at=checked)
    for i, (url, role) in enumerate((("first", "listed"), ("other", "applicant"))):
        key = "a-" + role
        uid, second = str(UUID(int=2*i+1)), str(UUID(int=2*i+2))
        item = data["resources"][url]
        item.update(role="candidate", source_keys=[], capture_ids=[uid], last_checked_at=checked,
                    content_type="application/pdf")
        hit = item["capture_history"][0]
        hit.update(captured_at=checked, capture_id=uid, content_type="application/pdf")
        item["reviewed_capture_history"] = [dict(hit, capture_id=second, population_scope=role,
            checked_at=checked, captured_at=CURRENT, source_key=key, reference_date=None)]
        pins.append(dict(source_key=key, population_scope=role, authority_key="a", url=url, landing_url="page",
                         byte_size=55, sha256=item["sha256"], replaces_sha256="c"*64))
        series[key] = dict(source_key=key, population_scope=role, authority_key="a", digest_basis="raw",
                           register_key="a-ordinary", source_url="page", sha256="c"*64)
    return series, {"robots": [{"authority_key": "a", "capture_bindings": pins}]}, {"a": data}, NOW


def test_matching_source_pair_and_selected_predecessor_are_independent_of_enrolment(enrolled):
    series, *_ = enrolled
    linked, owners = stage._bindings(*enrolled)
    assert owners["a"] == dict(ciclo_ruoli_configurati=2, ciclo_ruoli_riscontrati=2,
                               ciclo_ultima_acquisizione_vincolata=CURRENT)
    assert len(linked) == 2 and all(r["ciclo_vincolo_ruolo"] == "candidata" for r in linked.values())
    assert str(UUID(int=2)) not in repr((linked, owners))
    series["a-listed"]["sha256"] = FIRST
    assert stage._bindings(*enrolled) == ({}, owners)
    series["a-applicant"]["sha256"] = OTHER
    assert all(r["ciclo_vincolo_ruolo"] == "selezione" for r in stage._bindings(*enrolled)[0].values())
    for wrong in ("sha256", "authority_key", "population_scope", "digest_basis", "register_key", "source_url"):
        changed = deepcopy(enrolled)
        changed[0]["a-listed"][wrong] = "invalid"
        assert stage._bindings(*changed) == ({}, owners)


@pytest.mark.parametrize("change", ["shared", "discovery", "duplicate", "role", "unmapped", "stale", "partial",
                                     "future", "content", "version", "dropped"])
def test_current_receipt_requires_distinct_role_capture_and_discovery(enrolled, change):
    data = enrolled[2]["a"]
    source = data["resources"]["first"]
    hits = source["reviewed_capture_history"]
    if change == "shared":
        hits[0]["capture_id"] = str(UUID(int=4))
    elif change == "discovery":
        hits[0]["capture_id"] = str(UUID(int=1))
    elif change == "duplicate":
        hits.append(hits[0].copy())
    elif change == "role":
        hits[0]["population_scope"] = "applicant"
    elif change == "unmapped":
        data["population_mapping_reviewed"] = 1
    elif change == "stale":
        hits[0]["checked_at"] = OLD
    elif change == "partial":
        data["status"] = "partial"
    elif change == "future":
        hits[0]["captured_at"] = "2026-12-29T00:56:53+00:00"
    elif change == "content":
        hits[0]["content_type"] = "text/html"
    elif change == "version":
        hits[0]["sha256"] = OTHER
    elif change == "dropped":
        data["discovered_documents"].remove("first")
    linked, owners = stage._bindings(*enrolled)
    assert linked["a-listed"]["ciclo_acquisizione_vincolata"] is None
    expected = 0 if change in {"shared", "unmapped", "partial"} else 1
    assert owners["a"]["ciclo_ruoli_riscontrati"] == expected


def test_same_reference_pair_requires_role_clock_and_current_success(tmp_path):
    folder = tmp_path/"docs/operations"
    folder.mkdir(parents=True)
    originals = dict(listed=FIRST, applicant=OTHER)
    version = stage.editions.edition_key("a", "register", originals)
    pair = dict(authority="a", register="register", version=version, acquired_pair_at=NEW)
    cohort = dict(authority="a", register="register", originals=originals, version=version)
    reference = dict(revision="d"*40, as_of=CURRENT, release_tag=TAG, review_url=RUN+"11/job/22", pairs=[pair])
    (folder/"edition-queue-reference.json").write_text(json.dumps(reference))
    sources = {r: dict(authority_key="a", source_key=r, register_key="register", population_scope=r,
                       sha256=FIRST, digest_basis="raw") for r in originals}
    data = robot()

    def compare():
        result, _ = stage._reference(sources, tmp_path, dict(selector=TAG), NOW,
                                     {"a": data}, {"a": stage._captures(data, NOW)[2]}, [cohort])
        assert "NEVER_COPY" not in repr(result)
        return {k: v["ciclo_confronto_coppia"] for k, v in result.items()}

    assert compare() == {"listed": "stessi_byte", "applicant": "byte_diversi"}
    sources["applicant"]["digest_basis"] = "semantic"
    assert compare()["applicant"] == "non_confrontabile"
    data["resources"]["first"]["capture_ids"] = []
    assert compare()["listed"] == "riscontro_sospeso"
    data["status"] = "partial"
    assert set(compare().values()) == {"controllo_incompleto"}
    data["resources"]["other"]["capture_history"][0]["captured_at"] = OLD
    assert compare() == {}
    pair["acquired_pair_at"] = OLD
    reference["pairs"].append(pair)
    (folder/"edition-queue-reference.json").write_text(json.dumps(reference))
    with pytest.raises(ValueError):
        compare()


@pytest.mark.parametrize("change", ["duplicate", "attempt", "conclusion", "step", "missing_step", "after",
                                    "early", "wrong_step", "revision"])
def test_proof_job_must_be_unambiguous_and_temporally_consistent(population, change):
    m, owners, rows = population
    jobs = clocks()
    first = jobs[0]
    if change == "duplicate":
        jobs.append(first)
    elif change == "attempt":
        first["run_attempt"] = True
    elif change == "conclusion":
        first["conclusion"] = "cancelled"
    elif change == "step":
        first["steps"][0]["conclusion"] = "skipped"
    elif change == "missing_step":
        first["steps"].clear()
    elif change == "after":
        first["steps"][0]["completed_at"] = CURRENT
    elif change == "early":
        first["steps"][0]["started_at"] = OLD
    elif change == "wrong_step":
        first["steps"][0]["name"] = "Verify metadata"
    elif change == "revision":
        first["head_sha"] = "f"*39
    before = deepcopy(population)
    with pytest.raises(ValueError):
        stage.attach(m, owners, rows, {}, jobs=jobs)
    assert before == population


def test_only_a_matching_deployment_plus_pages_receipt_identifies_the_job_time(population):
    m = population[0]
    receipt = dict(id=33, run_id=10, run_attempt=1, head_sha=m["revision"], name="deploy",
                   head_branch="main", repository="colazeta/italian-anti-mafia-whitelist",
                   workflow_path=".github/workflows/public-pages.yml", conclusion="success",
                   files=m["files"], site=stage.public_snapshot.PAGES_URL, completed_at=NEW)
    with pytest.raises(ValueError):
        stage._deploy(m, receipt, NOW)
    m["origine"] = "riscontro Pages"
    assert stage._deploy(m, receipt, NOW) == NEW
    for changes in (dict(files={}), dict(site="https://example.test/"), dict(head_branch="other"),
                    dict(name="build"), dict(run_attempt=2), dict(workflow_path="other"), dict(head_sha="1"*40),
                    dict(conclusion="failure"), dict(completed_at="2027-12-29T00:00:00Z")):
        with pytest.raises(ValueError):
            stage._deploy(m, dict(receipt, **changes), NOW)
