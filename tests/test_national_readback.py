"""Public aggregate boundaries, comparable cohorts and no double credit for recovered rows."""
from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path("research").resolve()))
import national_evidence as proof
import national_readback as report
from test_national_quality import inputs, SHA, STAMP

PINS = {"registry.json": SHA, "presenze.json": "1"*64}


def ref(kind):
    return dict(job=1, revision="a"*40, checked_at=STAMP, conclusion="success",
                run=2, attempt=1, kind=kind, files=PINS if kind == "fiscal" else {"registry.json": SHA})


def test_history_balance_and_comparable_populations(tmp_path):
    old = report.quality.build(*inputs())
    old.update(files={"presenze.json": SHA, "minime.json": SHA}, robot_sha256=SHA,
               run="5-1", revision="4"*40, selector="tag")
    new = deepcopy(old)
    new["totals"].update(missing_names=1, names=0)
    assert report.difference(old, new)["changes"]["names"]["same_selection_delta"] == -1
    new["files"]["minime.json"] = "b"*64
    delta = report.difference(old, new)["changes"]["names"]
    assert delta["volume_delta"] == -1 and delta["same_selection_delta"] is None
    base = tmp_path / "out"
    report.quality.save(base, old)
    file = base / "indicatori.csv"
    header, row = [(base / k).read_text() for k in ("header", "row")]
    file.write_text(header + row)
    assert len(report.history(base)) == 1
    for extra in ("", row + row, row.replace("5-1", "@test"), row.replace("5-1", "5-٠"),
                  row.replace("a"*64, "x"*64), row + row.replace("5-1", "6-1").replace("2026-", "2024-")):
        file.write_text(header + extra)
        with pytest.raises(ValueError):
            report.history(base)
    values = row.split(",")
    for field in ("cards", "with_presences", "names", "minimal", "national_minimal", "unmatched",
                  "complete_checks", "links_timed", "within_24h", "dated"):
        bad = values.copy()
        bad[header.strip().split(",").index(field)] = "400"
        file.write_text(header + ",".join(bad))
        with pytest.raises(ValueError):
            report.history(base)


def test_second_reader_requires_same_source_edition_role_and_digest():
    args = inputs()
    built = report.quality.build(*args)
    built.update(run="1-1")
    report.quality.attach_readback(built, None)
    observed = built["authorities"][0]["series"][0]
    robot = args[5]["a"]
    cfg = dict(args[0]["series"][0], parser="test", resource_url="https://example.org/doc.pdf")
    history = report.quality.evidence(robot, args[-1], {SHA})[0]

    def project(source, item):
        return report.series_row(item, source, robot, history, args[-1])
    assert project(cfg, observed)["lettore_configurato"] is None
    dated = dict(observed, edition=cfg["reference_date"], observation=None)
    row = project(cfg, dated)
    assert row["lettore_configurato"] == "test" and row["estensione_url"] == ".pdf"
    assert "NEVER_COPY" not in repr(row)
    for k in ("source_key", "population_scope", "register_key", "sha256", "reference_date"):
        assert project(dict(cfg, **{k: "changed"}), dated)["risorsa_configurata"] is None
    for k in ("route", "original", "timing"):
        with pytest.raises(ValueError):
            project(cfg, dict(dated, **{k: "changed"}))


def test_durations_include_exclusions_and_nearest_rank():
    assert report.describe([], 2)["median_hours"] is None
    assert report.describe([5, 1, 3, 4], 5) == dict(measured=4, total=5, excluded=1, median_hours=3.5, p95_hours=5)
    assert report.describe(list(range(20)), 20)["p95_hours"] == 18
    for values in ([True], [-1], [float("nan")], [float("inf")], [1, 1]):
        with pytest.raises(ValueError):
            report.describe(values, 1)


@pytest.mark.parametrize("value", ["//example.com", "https://a:b@host.it", "https://a.it:80",
                                   "https://a.it/\r", "https://a.it\\@b.it", "http://a.it",
                                   "https://a b.it", "javascript:alert(1)", " https://a.it"])
def test_source_links(value):
    with pytest.raises(ValueError):
        report.checked_url(value)


def test_offline_render_never_evaluates_a_label_or_overwrites_a_checkpoint(tmp_path):
    text = "</script><script>window.injected=true"
    note = "  =1+1"
    metrics = dict(origine="riscontro Pages", checked_at=STAMP, revision="b"*40,
                   indicatori={}, confronto=None, tempi={}, limiti=[])
    folder = tmp_path / "out"
    report.render(folder, metrics, [{"id": text}], [{"id": note}], [{"run": "2-1"}])
    html = (folder/"cruscotto.html").read_text()
    assert text not in html and "innerHTML" not in html and "<!--PAYLOAD-->" not in html
    assert text in json.loads(html.split('id="payload">')[1].split('</script>')[0])["owners"][0]["id"]
    assert "Riscontro Pages" in (folder / "riepilogo.md").read_text()
    assert report.rows(folder/"serie.csv")[0]["id"] == "'" + note
    with pytest.raises(FileExistsError):
        report.render(folder, metrics, [{"id":"a"}], [{"id":"b"}], [{"run":"2-2"}])


def locations():
    source = dict(authority_key="a", register_key="a-ordinary", population_scope="listed")
    cfg = dict(source, source_key="a-listed", sha256="2"*64, expected_source_rows=5)
    combined = dict(observed=0, derived=0, replayed_row=0, replayed_page=0, unavailable=5)
    row = dict(source, denominator=5, series=1, **combined, unavailable_by_reason={"not_routed":5})
    summary = dict(**ref("semantic"), scopes=[row], combined=combined)
    totals = dict(records=5, already_covered=0, delegated=0, held=0, replayed_page=0,
                  replayed_row=5, source_rows=6, name_cells=5, identifier_cells=2, pdf_rows=0)
    result = dict(failed=[], approvals=0, publications=0, objects_verified=1, objects_requested=1,
                  series={"a-listed": dict(authority="a", role="listed", stage="verified", **totals)},
                  totals=totals)
    return [cfg], summary, dict(**ref("archive"), result=result)


def test_disjoint_location_proofs():
    cfg, summary, archive = locations()
    owners = [{"id":"a"}, {"id":"b"}]
    metrics = dict(indicatori={}, limiti=[], files=PINS)
    proof.attach(metrics, owners, cfg, dict(semantic=summary))
    assert metrics["indicatori"]["localizzate"]["numeratore"] == 0
    metrics = dict(indicatori={}, limiti=[], files=PINS)
    proof.attach(metrics, owners, cfg, dict(semantic=summary, archive=archive))
    assert owners[0]["storico_archive_row"] == 5 and not owners[0]["storico_unavailable"]
    assert owners[1]["storico_denominator"] is None
    assert metrics["indicatori"]["localizzate"]["numeratore"] == 5
    with pytest.raises(ValueError):
        proof.attach(metrics, owners, cfg, dict(archive=archive))
    original = summary["scopes"][0]
    with pytest.raises(ValueError):
        proof.positions(cfg, dict(summary, scopes=[original, original]))
    for key, value in (("register_key","other"), ("denominator",6), ("series",2), ("unavailable",4),
                       ("unavailable_by_reason",{"missing_original":5}), ("replayed_row",False)):
        with pytest.raises(ValueError):
            proof.positions(cfg, dict(summary, scopes=[dict(original, **{key:value})]), archive)


@pytest.mark.parametrize("field,bad", [("stage","held"), ("already_covered",1), ("delegated",1),
                                       ("authority","other"), ("role","applicant"), ("replayed_row",4),
                                       ("name_cells",6), ("source_rows",4)])
def test_archive_gate(field, bad):
    cfg, summary, archive = locations()
    archive["result"]["series"]["a-listed"][field] = bad
    with pytest.raises(ValueError):
        proof.positions(cfg, summary, archive)


def test_fiscal_cohort_without_private_output():
    area = dict.fromkeys(proof.FISCAL, 0)
    area.update(presences=3, rows=2, with_token=1, valid_rows=1, unresolved=1, receipt_rows=1, private="HIDDEN")
    audit = dict(**ref("fiscal"), areas={"a": area}, selected=area.copy())
    owners = [dict(id="a", presenze=3)]
    metrics = dict(files=PINS, indicatori={}, limiti=[])
    proof.attach(metrics, owners, [], dict(fiscal=audit))
    assert owners[0]["fisco_valid_rows"] == 1 and "HIDDEN" not in repr([owners,metrics])
    assert metrics["indicatori"]["fisco_unresolved"]["denominatore"] == 2
    for field, value in [("cf_valid",2), ("rows",3), ("unresolved",True), ("pending",1), ("multiple",4)]:
        with pytest.raises(ValueError):
            proof.fiscal(owners, dict(audit, areas={"a":dict(area, **{field:value})}))
    with pytest.raises(ValueError):
        proof.fiscal([dict(id="a", presenze=4)], audit)
    with pytest.raises(ValueError):
        proof.fiscal(owners, dict(audit, selected=dict(area, unresolved=0)))


@pytest.mark.parametrize("field,bad", [("run",0), ("job",True), ("attempt",-1), ("kind","invalid"),
                                       ("checked_at","2026-01-02"), ("conclusion","pending"), ("revision","HEAD"),
                                       ("files",{"registry.json":SHA})])
def test_evidence_reference(field, bad):
    with pytest.raises(ValueError):
        proof.reference(dict(ref("fiscal"), **{field:bad}), PINS, "fiscal")


def test_duplicate_excerpts_are_not_resolved_by_last_wins(tmp_path):
    p = tmp_path / "ambiguous.json"
    p.write_text('{"scope":{"count":3,"count":4}}')
    with pytest.raises(ValueError):
        report.read(p)


def refinement():
    sources, baseline, _ = locations()
    baseline["combined"].update(unavailable=0, replayed_page=4, replayed_row=1)
    baseline["scopes"][0].update(baseline["combined"], unavailable_by_reason={})
    summary = dict(checked=1, prior_rows=1, rows=2, geometry=1, remaining_pages=1)
    group = dict(previous=4, prior_rows=1, status="checked", rows=2, geometry=1, remaining_pages=1,
                 mapping_sha256="7" * 64, rules={"grid-table-row-v1":2,"grid-label-anchor-v1":1})
    source = dict(registry=SHA, originals=dict(objects_verified=1, objects_requested=1, bytes_verified=100),
                  series={"a-listed":group}, summary=summary)
    return sources, baseline, dict(**ref("refinement"), result=source)


def test_refinement_splits_pages_but_does_not_increase_coverage():
    cfg, first, second = refinement()
    owners = [{"id":"a"}, {"id":"b"}]
    metrics = dict(indicatori={}, limiti=[], files=PINS)
    proof.attach(metrics, owners, cfg, dict(semantic=first, refinement=second))
    assert owners[0]["storico_replayed_page"] == 1 and owners[0]["storico_replayed_row"] == 1
    assert owners[0]["storico_refined_row"] == 2 and owners[0]["storico_refined_geometry"] == 1
    assert owners[1]["storico_refined_row"] is None
    assert metrics["indicatori"]["localizzate"]["numeratore"] == 5
    with pytest.raises(ValueError):
        proof.attach(metrics, owners, cfg, dict(refinement=second))


@pytest.mark.parametrize("defect", ["scope", "series", "held", "hash", "boolean", "count", "uncertain",
                                    "page", "prior", "approval", "unverified", "extra", "summary"])
def test_refinement_never_steals_a_previously_located_row(defect):
    cfg, first, second = refinement()
    result = second["result"]
    group = result["series"]["a-listed"]
    if defect == "scope":
        first["scopes"][0]["series"] = 2
    elif defect == "series":
        result["series"]["other"] = result["series"].pop("a-listed")
    elif defect == "held":
        group["status"] = "held"
    elif defect == "hash":
        group["mapping_sha256"] = "wrong"
    elif defect == "boolean":
        group["geometry"] = True
    elif defect == "count":
        group["rules"].clear()
    elif defect == "uncertain":
        result["registry"] = "0"*64
    elif defect == "page":
        group["previous"] = 5
    elif defect == "prior":
        group["prior_rows"] = 0
    elif defect == "approval":
        group["remaining_pages"] = 0
    elif defect == "unverified":
        result["originals"]["objects_verified"] = 0
    elif defect == "extra":
        result["summary"]["unverified"] = 1
    else:
        result["summary"]["rows"] += 1
    with pytest.raises(ValueError):
        proof.positions(cfg, first, refinement=second)


def test_timeline_cli_forwards_distinct_metadata_and_rejects_duplicate_fields(monkeypatch, tmp_path):
    seen = []
    jobs = tmp_path / "jobs.ndjson"
    jobs.write_text('{"run_id": 1}\n\n{"run_id": 2}\n')
    assert report.job_receipts(jobs) == [{"run_id": 1}, {"run_id": 2}]
    assert report.job_receipts(None) == ()
    jobs.write_text('{"run_id": 1, "run_id": 2}\n')
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        report.job_receipts(jobs)
    with pytest.raises(ValueError, match="requires the matching Pages"):
        report.build(tmp_path, deployment=tmp_path / "deployment.json")
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["report", str(tmp_path), str(out), "--jobs", str(jobs), "--clocks",
                                      "--delivery", "77-1", "c"*40, "--deployment", "deploy.json"])
    monkeypatch.setattr(report, "build", lambda *a, **kw: seen.append((a, kw)) or ())
    monkeypatch.setattr(report, "render", lambda folder: seen.append(folder))
    report.main()
    assert seen == [((tmp_path, ["77-1", "c"*40], []),
                    dict(jobs=jobs, clocks=True, deployment=Path("deploy.json"), readers=False, queue=None)), out]
    seen.clear()
    monkeypatch.setattr(sys, "argv", ["report", str(tmp_path), str(out), "--readers", "--queue", "queue.json"])
    report.main()
    assert seen == [((tmp_path, None, []),
                    dict(jobs=None, clocks=False, deployment=None, readers=True, queue=Path("queue.json"))), out]
