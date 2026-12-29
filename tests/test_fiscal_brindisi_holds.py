"""Brindisi boundary checks on synthetic observations only, with no archive or service."""
from copy import deepcopy
from hashlib import sha256
import json
import logging
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from test_fiscal_successor_trials import group, row


HEAD = "b" * 40
NAME = "Officina + Prova SRL"
NUMBER = "01234567897"
BOXES = [(x, 20, x+80, 40) for x in range(10, 570, 80)]
CELLS = [NAME, "Test", "", NUMBER, "12/10/2026", "12/10/2027", ""]
WORDS = [(x+1, 21, right-1, 38, v) for (x, _, right, _), v in zip(BOXES, CELLS, strict=True) if v]
PAGE = SimpleNamespace(rect=SimpleNamespace(width=600, height=800), get_text=lambda mode: WORDS)
TABLE = SimpleNamespace(cells=BOXES)


@pytest.fixture
def q(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_brindisi_holds
    return fiscal_brindisi_holds


@pytest.fixture
def request_data(q):
    trial = json.loads(q.trial.REQUEST.read_bytes())
    assert q.trial.digest(trial) == q.trial.TRIAL
    return trial


@pytest.fixture
def listed(q, request_data):
    cfg, = [v for v in request_data["config"]["sources"] if v["source_key"] == q.LISTED]
    return group(cfg, 1)


def record(q, g, i=1, sections=(1,), **values):
    activities = [f"Sezione {n}" for n in sections]
    fields = dict(sections=activities, listing_date_raw_variants=[CELLS[4]], expiry_date_raw_variants=[CELLS[5]])
    return row(g, i, name=NAME, requested_activities=activities, source_fields=fields,
               capture_sha256=q.parser.BRINDISI_23[q.LISTED][2], record_locator=f"{q.LISTED}:{q.DAY}:{i}") | values


def loc(grid, section=1, page=1):
    return dict(page=page, grid=grid, section=section, name=BOXES[0], identifier=BOXES[3])


def test_historical_reader_and_rules_must_be_unchanged(q, request_data, monkeypatch):
    checked = []
    monkeypatch.setattr(q.trial.delivery, "_revision", lambda rev, ref: checked.append((rev, ref)))
    monkeypatch.setattr(q.trial.replay_companies, "_tracked", lambda path, rev: checked.append((rev, str(path))))
    selector = dict(release_tag="public-data-51875676598-1")
    monkeypatch.setattr(q.trial, "_trial", lambda: (request_data, selector))
    assert q._inputs() == (request_data, selector)
    assert checked == [(q.ORIGINAL, p) for p in ("HEAD", *q._SCRIPTS)]
    request_data["changes"][q.LISTED]["count"] += 1
    with pytest.raises(ValueError):
        q._inputs()


@pytest.mark.parametrize("changes,held", [
    (dict(name="Officina Prova SRL"), False),
    (dict(name="Officina Prova SRL", identifiers=[], identifier_field_raw=""), False),
    (dict(name="Officina Prova SRL", observed_expiry_date=""), False),
    (dict(name="Officina Prova SRL", observed_expiry_date="2127-10-12"), True),
    (dict(name="Officina Prova SRL", observed_listing_date="12/10/2026"), True),
    (dict(name="Officina Prova SRL LEGALE RAPPRESENTANTE Nome Fittizio"), True),
    (dict(name="Test PEC prova@example.test"), True),
    (dict(name=NAME), True),
])
def test_joint_predicate_reproduces_immutable_projection_without_rewriting_names(q, listed, changes, held):
    entry = record(q, listed, **changes)
    initial = deepcopy(entry)
    proposal, _, _ = q.trial._project(listed, [entry])
    assert (not proposal["rows"]) == held == q._held(entry)
    assert entry == initial and not listed["rows"]


def test_repeated_name_never_supplies_a_location_or_links_two_observations(q, listed):
    one, two = record(q, listed, sections=(1, 2)), record(q, listed, 2, sections=(3,))
    locations = {one["record_locator"]: [loc(1), loc(3, 2)], two["record_locator"]: [loc(2, 3)]}
    mapping = q._plan([one, two], locations, [3])
    assert mapping[1, 1][0] is one and mapping[1, 3][0] is one and mapping[1, 2][0] is two


@pytest.mark.parametrize("bad", [
    "duplicate", "page", "grid", "repeat", "order", "unknown", "ordinal", "bool", "role",
    "status", "name_only", "day", "sha", "fields", "missing", "extra",
])
def test_location_plan_fails_closed(q, listed, bad):
    entry = record(q, listed, sections=(1, 2))
    locs = [loc(1), loc(2, 2)]
    locations = {entry["record_locator"]: locs}
    if bad == "duplicate":
        locs[1]["grid"] = 1
    elif bad == "page":
        locs[1]["page"] = 0
    elif bad == "grid":
        locs[0]["grid"] = 3
    elif bad == "repeat":
        locs[1]["section"] = 1
        entry["requested_activities"][1] = "Sezione 1"
    elif bad == "order":
        locs.reverse()
    elif bad == "unknown":
        locs[1]["section"] = 11
        entry["requested_activities"][1] = "Sezione 11"
    elif bad == "ordinal":
        entry["source_row_ordinal"] = 2
    elif bad == "bool":
        locs[0]["section"] = True
    elif bad == "role":
        entry["population_scope"] = "applicant"
    elif bad == "status":
        entry["source_status"] = "pending"
    elif bad == "name_only":
        entry["record_locator"] = NAME
    elif bad == "day":
        entry["reference_date"] = "2026-12-18"
    elif bad == "sha":
        entry["capture_sha256"] = q.parser.PINS[q.LISTED][2]
    elif bad == "fields":
        entry["source_fields"]["sections"] = ["Sezione 1"]
    elif bad == "missing":
        locations.clear()
    elif bad == "extra":
        locations["extra"] = []
    with pytest.raises(ValueError):
        q._plan([entry], locations, [2])


@pytest.mark.parametrize("change,review", [
    ("exact", "policy_review"), ("spacing", "spacing_review"), ("glyph", "text_review"),
    ("zero", "text_review"), ("anchor", "text_review"), ("blank", "text_review"),
    ("expiry", "text_review"), ("calendar", "text_review"), ("date", "text_review"),
    ("span", "boundary_review"), ("crossing", "boundary_review"), ("merge", "boundary_review"),
    ("duplicate", "boundary_review"), ("shared", "boundary_review"), ("offset", "boundary_review"),
    ("box", "boundary_review"), ("overflow", "boundary_review"),
])
def test_whole_field_witnesses_are_strict_and_whitespace_never_repairs_a_token(q, listed, change, review):
    entry = record(q, listed)
    boxes, cells, words = list(BOXES), list(CELLS), list(WORDS)
    table = SimpleNamespace(cells=list(BOXES))
    if change == "spacing":
        words[0] = (*words[0][:4], NAME.replace(" ", ""))
    elif change == "glyph":
        words[0] = (*words[0][:4], NAME.lower())
    elif change == "zero":
        words[2] = (*words[2][:4], NUMBER[1:])
    elif change == "anchor":
        cells[3] = "other"
    elif change == "blank":
        entry["identifier_field_raw"] = ""
    elif change == "expiry":
        words[-1] = (*words[-1][:4], "11/10/2027")
    elif change == "calendar":
        entry["source_fields"]["expiry_date_raw_variants"] = ["31/02/2027"]
    elif change == "date":
        entry["observed_listing_date"] = "2026-10-11"
    elif change == "span":
        boxes[4] = table.cells[4] = (330, 10, 410, 40)
    elif change == "crossing":
        words[0] = (*words[0][:2], 92, 38, NAME)
    elif change == "merge":
        table.cells.append((10, 60, 70, 80))
    elif change == "duplicate":
        table.cells.append(boxes[0])
    elif change == "shared":
        table.cells.append((10, 21, 90, 60))
    elif change == "offset":
        boxes[5] = table.cells[5] = (410, 21, 490, 40)
    elif change == "box":
        boxes[4] = None
    elif change == "overflow":
        boxes[5] = table.cells[5] = (410, 20, float("inf"), 40)
    assert q._quality(entry, loc(1), cells, boxes, PAGE, words, table).name == review


def test_unrelated_cell_cannot_be_substituted_at_a_matching_ordinal(q, listed):
    place = dict(loc(1), name=BOXES[1])
    with pytest.raises(ValueError):
        q._quality(record(q, listed), place, CELLS, BOXES, PAGE, WORDS, TABLE)


def test_two_actual_readers_use_the_same_synthetic_table_cells(q, listed):
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=600, height=800)
        for x in range(10, 571, 80):
            page.draw_line((x, 20), (x, 60))
        for y in (20, 40, 60):
            page.draw_line((10, y), (570, y))
        page.insert_text((11, 34), "Ragione sociale", fontsize=6)
        for c, text in enumerate(CELLS):
            if text:
                page.insert_text((11 + c * 80, 54), text, fontsize=6)
        raw = pdf.tobytes()
    seen = []
    for _, cells, boxes, other, table in q.fields._facts(raw, [2]):
        if q.parser.shape("brindisi", "listed", cells) != "matches_prior_shape":
            continue
        name = dict(loc(2), name=boxes[0], identifier=boxes[3])
        grade = q._quality(record(q, listed), name, cells, boxes, other, other.get_text("words"), table)
        seen.append(grade.name)
    assert seen == ["policy_review"]


def view(q, request_data, monkeypatch):
    objects, manifests = {}, {}
    for cfg in request_data["config"]["sources"]:
        key = cfg["source_key"]
        body = b"%PDF-1.4 generated " + key.encode()
        _, _, _, pages, shapes = q.parser.BRINDISI_23[key]
        pin = sha256(body).hexdigest()
        cfg["sha256"] = request_data["changes"][key]["sha256"] = pin
        monkeypatch.setitem(q.parser.BRINDISI_23, key, (q.DAY, len(body), pin, pages, shapes))
        objects[key] = body
        manifests[key] = dict(source_key=key, sha256=pin, capture_id="synthetic-" + key,
                              byte_size=len(body), resource_url=cfg["resource_url"], resolved_url=cfg["resource_url"],
                              http_status=200, reference_date=None, content_type="application/pdf")
    client = SimpleNamespace(get_object=lambda: None, put_object=lambda: pytest.fail("No archive writes"))
    store = SimpleNamespace(config=object(), client=client, read_verified=lambda item: objects[item["source_key"]])
    return store, manifests, objects


@pytest.mark.parametrize("bad", ["sha256", "byte_size", "http_status", "reference_date", "content_type",
                                   "capture_id", "resolved_url", "resource_url", "replaced", "body", "missing"])
def test_only_same_two_immutable_bindings_reach_the_second_reader(q, request_data, monkeypatch, bad):
    store, manifests, objects = view(q, request_data, monkeypatch)
    limited = q._ReadOnly(store, request_data)
    assert not hasattr(limited, "write") and not hasattr(limited.client, "put_object")
    assert not hasattr(limited.client, "list_objects") and not hasattr(limited.client, "delete_object")
    listed = manifests[q.LISTED]
    if bad == "missing":
        limited.read_verified(listed)
        with pytest.raises(ValueError):
            limited.listed()
        return
    if bad == "body":
        objects[q.LISTED] = objects[q.LISTED][::-1]
    elif bad == "replaced":
        limited.read_verified(listed)
        listed["capture_id"] = "another"
    else:
        listed[bad] = "" if bad == "capture_id" else "unexpected"
    with pytest.raises(ValueError):
        limited.read_verified(listed)


def full(q, request_data, listed, monkeypatch):
    """The grid is sized like the trial. All names, cells, locations and outcomes are synthetic."""
    monkeypatch.setitem(sys.modules, "pymupdf", SimpleNamespace(__version__="1.26.6"))
    store, manifests, objects = view(q, request_data, monkeypatch)
    pages = q.parser.BRINDISI_23[q.LISTED][3]
    coords = [(p, n) for p, count in enumerate(pages, 1) for n in range(1, count+1)]
    series = []
    locations = {}
    geometry = {}
    for i, coord in enumerate(coords[:11]):
        geometry[coord] = [""] * 7 if i == 0 else ["Ragione sociale"] + [""] * 6
    remaining = iter(coords[11:])
    for ordinal in range(1, 419):
        sectors = (1, 2, 3) if ordinal <= 9 else (1, 2)
        item = record(q, listed, ordinal, sectors)
        series.append(item)
        places = []
        for section in sectors:
            p, n = next(remaining)
            places.append(loc(n, section, p))
            geometry[p, n] = list(CELLS)
        locations[item["record_locator"]] = places
    assert next(remaining, None) is None
    apps = [dict(source_key=q.APPLICANTS, record_locator=f"application-{i}") for i in range(32)]
    reviewed = deepcopy(series + apps)
    for key, rows in ((q.APPLICANTS, apps), (q.LISTED, series)):
        request_data["changes"][key]["records_sha256"] = q.records_digest(rows)
    masked = dict(replayed="synthetic", observation_summary=None)
    monkeypatch.setattr(q, "MASKED", q.trial.digest(masked))
    monkeypatch.setattr(q, "_inputs", lambda: (request_data, {}))
    monkeypatch.setattr(q.trial, "_products", lambda *_: ())
    monkeypatch.setattr(q.trial, "_assess", lambda *_: masked)

    def replay(view, trial):
        assert trial == request_data
        for manifest in manifests.values():
            view.read_verified(manifest)
        return reviewed, [], HEAD

    def parse(path, cfg, *, private_locations):
        assert path.read_bytes() == objects[q.LISTED]
        assert cfg["source_key"] == q.LISTED and cfg["reference_date"] == "2026-12-23"
        private_locations.update(locations)
        return SimpleNamespace(records=series, diagnostics=dict(source_rows=845, dropped_date_rows=0))

    def facts(body, expected):
        assert body == objects[q.LISTED] and expected == pages
        for (page, _), cells in geometry.items():
            yield page, cells, BOXES, PAGE, TABLE

    monkeypatch.setattr(q.trial, "_replay", replay)
    monkeypatch.setattr(q.parser, "parse", parse)
    monkeypatch.setattr(q.fields, "_facts", facts)
    return SimpleNamespace(store=store, records=reviewed, reparsed=series, locations=locations, geometry=geometry,
                           masked=masked, objects=objects)


def test_all_845_contributions_checked_even_if_cards_or_dates_repeat(q, request_data, listed, monkeypatch, capsys):
    job = full(q, request_data, listed, monkeypatch)
    before = deepcopy(job.records)
    reads = []
    cell = q.trial.brindisi_fiscal.cell
    monkeypatch.setattr(q.trial.brindisi_fiscal, "cell", lambda words, box: reads.append(box) or cell(words, box))
    report = q.run(job.store, "fixture")
    assert q._complete(report) and report == q._result(HEAD, "policy_review")
    assert len(reads) == 4 * 845 and job.records == before
    assert report["listed_projection"] == report["national_conflict"] == "held"
    assert not any(s in json.dumps(report) for s in (NAME, NUMBER, "name_hold", "date_hold", "projected",
                                                    "observation_summary", "capture_id", "record_locator"))
    assert capsys.readouterr() == ("", "")


def test_all_joint_dispositions_remain_on_hold_and_report_no_differences_in_size(q, request_data, listed, monkeypatch):
    job = full(q, request_data, listed, monkeypatch)
    inputs = list(job.geometry.values())
    inputs[-1][0] = NAME.replace(" ", "")
    assert q.run(job.store, "fixture") == q._result(HEAD, "spacing_review")
    inputs[-1][0] = "Different field"
    first = q.run(job.store, "fixture")
    assert first == q._result(HEAD, "text_review")
    for cells in inputs[-100:]:
        cells[0] = "Different field"
    assert q.run(job.store, "fixture") == first
    monkeypatch.setattr(q, "_exclusive", lambda *_: False)
    assert q.run(job.store, "fixture") == q._result(HEAD, "boundary_review")


@pytest.mark.parametrize("drift,stage", [
    ("applicant", "locations"), ("listed", "locations"), ("signature", "prior_comparison"),
    ("reader", "second_reader"), ("pin", "replay"), ("raw", "replay"),
    ("missing", "second_reader"), ("header", "second_reader"), ("location", "locations"),
    ("geometry", "second_reader"), ("not_reproduced", "second_reader"), ("new_version", "second_reader"),
])
def test_any_unbound_or_missing_witness_suspends_without_a_partial_measure(
        q, request_data, listed, monkeypatch, drift, stage):
    job = full(q, request_data, listed, monkeypatch)
    if drift == "applicant":
        job.records[-1]["unexpected"] = True
    elif drift == "listed":
        job.reparsed[0]["name"] = "different"
    elif drift == "signature":
        job.masked["observation_summary"] = "different"
    elif drift == "reader":
        monkeypatch.setattr(q.fields, "_facts", lambda *args: ())
    elif drift == "pin":
        request_data["config"]["sources"][0]["reference_date"] = "2026-12-18"
    elif drift == "raw":
        job.objects[q.LISTED] += b"!"
    elif drift == "missing":
        job.geometry.pop(next(reversed(job.geometry)))
    elif drift == "header":
        job.geometry[next(reversed(job.geometry))][0] = "Ragione sociale"
    elif drift == "location":
        job.locations.pop(next(iter(job.locations)))
    elif drift == "geometry":
        job.locations[next(iter(job.locations))][0]["name"] = BOXES[1]
    elif drift == "not_reproduced":
        monkeypatch.setattr(q, "_held", lambda *_: False)
    elif drift == "new_version":
        monkeypatch.setattr(sys.modules["pymupdf"], "__version__", "unknown")
    result = q.run(job.store, "fixture")
    assert result == dict(q._FIXED, status="held_" + stage) and not q._complete(result)


@pytest.mark.parametrize("stage", ["inputs", "products", "replay", "prior_comparison", "locations", "second_reader"])
def test_each_failure_is_sanitised_and_restores_logging(q, listed, request_data, monkeypatch, capsys, stage):
    job = full(q, request_data, listed, monkeypatch)

    def failed(*args):
        print("private")
        logging.error("private")
        raise SystemExit("private")

    module, fn = {"inputs": (q, "_inputs"), "products": (q.trial, "_products"), "replay": (q.trial, "_replay"),
                  "prior_comparison": (q.trial, "_assess"), "locations": (q, "_locations"),
                  "second_reader": (q, "_diagnose")}[stage]
    monkeypatch.setattr(module, fn, failed)
    previous = logging.root.manager.disable
    result = q.run(job.store, "fixture")
    assert result == dict(q._FIXED, status="held_" + stage)
    assert capsys.readouterr() == ("", "") and previous == logging.root.manager.disable


def trusted(q, monkeypatch, tmp_path):
    payload = tmp_path / "push.json"
    hook = dict(after=HEAD, ref="refs/heads/main", repository=dict(full_name=q.REPOSITORY),
                head_commit=dict(id=HEAD, message="Synthetic\n" + q.MARKER))
    payload.write_text(json.dumps(hook))
    env = dict(GITHUB_REPOSITORY=q.REPOSITORY, GITHUB_JOB="review-914", GITHUB_REF="refs/heads/main",
               GITHUB_EVENT_NAME="push", GITHUB_EVENT_PATH=str(payload), GITHUB_SHA=HEAD, RUNNER_TEMP=str(tmp_path))
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(q.trial.delivery, "_head_revision", lambda: HEAD)
    return payload, hook


@pytest.mark.parametrize("drift", [
    "GITHUB_REPOSITORY", "GITHUB_JOB", "GITHUB_REF", "GITHUB_EVENT_NAME", "GITHUB_SHA", "fork", "topic",
    "after", "checkout", "message", "old_marker", "duplicate", "head", "event",
])
def test_untrusted_job_never_opens_store(q, drift, tmp_path, monkeypatch, capsys):
    path, hook = trusted(q, monkeypatch, tmp_path)
    if drift.startswith("GITHUB_"):
        monkeypatch.setenv(drift, "different")
    elif drift == "fork":
        hook["repository"]["full_name"] = "other/archive"
    elif drift == "topic":
        hook["ref"] = "refs/heads/topic"
    elif drift == "after":
        hook["after"] = "c" * 40
    elif drift == "checkout":
        monkeypatch.setattr(q.trial.delivery, "_head_revision", lambda: "d" * 40)
    elif drift == "message":
        hook["head_commit"]["message"] = "prefix" + q.MARKER
    elif drift == "old_marker":
        hook["head_commit"]["message"] = "[brindisi-successor]"
    elif drift == "duplicate":
        hook["head_commit"]["message"] += " " + q.MARKER
    elif drift == "head":
        hook["head_commit"]["id"] = "a" * 40
    path.write_text(json.dumps(hook) if drift != "event" else "private event error")
    monkeypatch.setattr(q.trial, "_open_store", lambda: pytest.fail("unexpected archive read"))
    assert q.main() == 1
    out, err = capsys.readouterr()
    assert "private" not in out and not err


@pytest.mark.parametrize("change", [
    "passed", "held", "provider", "approval", "publication", "permission", "writes", "effective",
    "grade", "extra", "type", "stage", "proposal", "transfer", "revision", "conflict", "coverage", "replay",
])
def test_only_the_bounded_aggregate_projection_leaves_the_job(q, change, tmp_path, monkeypatch, capsys):
    trusted(q, monkeypatch, tmp_path)
    report = q._result(HEAD, "policy_review")
    if change == "held":
        report = dict(q._FIXED, status="held_replay")
    elif change == "stage":
        report = dict(q._FIXED, status="held_private")
    else:
        report.update({
            "approval": dict(approvals=1), "publication": dict(publications=1), "permission": dict(publication_approved=True),
            "writes": dict(writes=1), "effective": dict(review_required=False), "grade": dict(review="private"),
            "extra": dict(name="private"), "type": dict(writes=False), "proposal": dict(proposals=1),
            "transfer": dict(exceptions_transferred=1), "revision": dict(revision="d"*40),
            "conflict": dict(national_conflict="clear"), "coverage": dict(listed_projection="complete"),
            "replay": dict(masked_sha256="e"*64),
        }.get(change, {}))
    operations = []

    def store():
        operations.append("open")
        print("private")
        if change == "provider":
            raise ValueError("private")
        return object()

    def run(opened, path):
        operations.append(path)
        print("private")
        return report

    monkeypatch.setattr(q.trial, "_open_store", store)
    monkeypatch.setattr(q, "run", run)
    assert q.main() == int(change != "passed")
    assert operations == (["open"] if change == "provider" else ["open", tmp_path/"selected"/"registry.json"])
    out, err = capsys.readouterr()
    assert not err and "private" not in out
    if change in {"passed", "held"}:
        assert json.loads(out.removeprefix("Brindisi holds ")) == report
    else:
        assert out == "Brindisi holds unavailable\n"
