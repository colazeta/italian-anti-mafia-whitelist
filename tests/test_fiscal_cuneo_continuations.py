"""Printed fragments at the Cuneo page edge. All documents and identities are synthetic."""
from copy import deepcopy
import json
import logging
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from test_fiscal_cuneo_roles import (
    NAME, POPPLER, assert_discreet, bind, content, fake_inputs, html, pdf, words,
)
from white_list_archive.publishing.companies import valid_number


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_cuneo_continuations
    return fiscal_cuneo_continuations


def _code(n):
    return next(s for i in range(10) if valid_number(s := f"001234{n:04d}{i}"))


TAIL = "della prova aggiuntiva"


def _block(role, n, offset=0):
    return [(x, y+offset, t) for x, y, t in content(role, code=_code(n), title="", marker="")]


def _pages(role):
    x = 45 if role == "listed" else 205
    return [
        _block(role, 1) + [(x, 194, TAIL)] + _block(role, 2, 235),
        _block(role, 3) + [(x, 194, TAIL)] + _block(role, 4, 235),
        _block(role, 5, 300),
        [(x, 40, TAIL)] + _block(role, 6),
    ]


def _inputs(m, role, first=None, second=None):
    if first is None:
        first = _pages(role)
    capture = m.Capture()
    for stream in (first, second or first):
        doc = m.f.Reading("A", role)
        for items in stream:
            m.f._page(doc, words(items), 842, 595, observer=capture)
    return tuple(zip(*capture.by_role[role].values(), strict=True))


@pytest.mark.parametrize("role", ("listed", "applicant"))
def test_duplicate_witnesses_confirm_only_the_split_literal(api, role):
    readings, streams = _inputs(api, role)
    before = deepcopy(readings)
    result = api._role(readings, streams)
    assert result == dict(kind="text_tail", opening_stage="complete", lead_readback="checked", edge_anchors="checked",
                          date_stage="complete", date_line="complete", marker_stage="complete", tail_template="checked",
                          text_link="checked", date_context="review", isolated_sectors="review",
                          ownership="review", verified_position="review")
    assert readings == before
    for doc in readings:
        assert "continuation" in doc.concerns
        assert TAIL not in doc.positions[-2].sectors[-1].text
    assert_discreet(json.dumps(result))


@pytest.mark.parametrize("role", ("listed", "applicant"))
@pytest.mark.parametrize("defect", ("missing", "duplicate", "shorter", "longer", "alternative", "bad_template",
                                     "candidate", "ambiguous_code", "invalid_code", "new_position", "horizontal",
                                     "above_edge", "below_edge", "overlap", "heading", "glyph", "wrong_band"))
def test_no_adjacency_or_guesswork_even_with_a_majority(api, role, defect):
    pages = _pages(role)
    x = pages[-1][0][0]
    if defect == "missing":
        pages.pop(0)
    if defect == "duplicate":
        pages[0] = list(pages[1])
    if defect in {"shorter", "longer", "alternative", "bad_template"}:
        candidate = _block(role, 7)
        if defect == "bad_template":
            candidate = [(x, y, "00000000000" if t == _code(7) else t) for x, y, t in candidate]
        if defect != "shorter":
            candidate.append((x, 194, TAIL if defect == "longer" else "testo diverso"))
        if defect == "longer":
            candidate.append((x, 205, "altro"))
        pages.insert(0, candidate + _block(role, 8, 235))
    if defect == "candidate":
        pages[-1][0] = (x, 40, TAIL + " diverso")
    if defect in {"ambiguous_code", "invalid_code"}:
        changed = _code(4) if defect == "ambiguous_code" else "00000000000"
        pages[-2] = [(x, y, changed if t == _code(5) else t) for x, y, t in pages[-2]]
    if defect == "new_position":
        pages[-2].append((x, 512, "altro"))
    if defect == "horizontal":
        pages[-1][0] = (x+3.001, 40, TAIL)
    if defect == "above_edge":
        pages[-2] = _block(role, 5)
    if defect == "below_edge":
        pages[-1] = [(x, 202, TAIL)] + _block(role, 6, 180)
    if defect == "overlap":
        pages[-1][0] = (x, 70, TAIL)
    if defect == "heading":
        pages[-1][0] = (x, 40, "Attività")
    if defect == "glyph":
        pages[-1][0] = (x, 40, "(cid:9)" + TAIL)
    if defect == "wrong_band":
        pages[-1][0] = (0, 40, TAIL)
    result = api._role(*_inputs(api, role, pages))
    assert result["text_link"] == result["ownership"] == result["verified_position"] == "review"


@pytest.mark.parametrize("role", ("listed", "applicant"))
@pytest.mark.parametrize("mismatch", ("different", "missing", "shift", "word", "clipped", "date"))
def test_two_independent_physical_boundaries_are_required(api, role, mismatch):
    left, right = _pages(role), _pages(role)
    x = left[-1][0][0]
    if mismatch == "different":
        right[-1][0] = (x, 40, TAIL + " altro")
    if mismatch == "missing":
        right[-1].pop(0)
    if mismatch == "shift":
        right[-1][0] = (x, 43.001, TAIL)
    if mismatch == "word":
        right[-1].pop(0)
        right[-1] += [(x, 40, "della"), (x+24, 40, "prova aggiuntiva")]
    if mismatch == "clipped":
        right[-2] = [(x+4 if y == 478 and t.startswith("SEZ.") else x, y, t) for x, y, t in right[-2]]
    if mismatch == "date":
        right[-2] = [(x, y, t.replace("2026", "2024") if y == 478 else t) for x, y, t in right[-2]]
    result = api._role(*_inputs(api, role, left, right))
    assert result["text_link"] == "review"
    if mismatch not in {"clipped", "date"}:
        assert result["kind"] == result["lead_readback"] == "review"


def _dated(role, day="same", combined=False, section="VI"):
    pages = _pages(role)
    x = pages[-1][0][0]
    lead = [(x, 47, "SEZ. " + section + " - diversa")]
    if role == "listed":
        lead.extend([(576, 47, "01/12/2026"), (715, 47, "01/12/2027")])
    else:
        lead.append((707, 47, "15-12-2026"))
    if day == "different":
        lead = [(x, y, t.replace("2026", "2024")) for x, y, t in lead]
    if day == "bad":
        lead = [(x, y, t.replace("12", "13")) for x, y, t in lead]
    if combined:
        lead.insert(0, (x, 28, TAIL))
    pages[-1] = lead + _block(role, 6)
    return pages


@pytest.mark.parametrize("role", ("applicant", "listed"))
@pytest.mark.parametrize("day,section,context", (("same", "VI", "checked"), ("different", "VI", "review"),
                                                  ("same", "I", "review"), ("same", "IV", "review")))
def test_new_sector_with_same_dates_is_still_unowned(api, role, day, section, context):
    if day == "same" and (section, role) in {("I", "listed"), ("IV", "applicant")}:
        context = "checked"
    docs, pages = _inputs(api, role, _dated(role, day, section=section))
    out = api._role(docs, pages)
    assert out["kind"] == "dated_sectors" and out["date_context"] == context
    assert out["date_stage"] == out["marker_stage"] == "complete"
    assert out["isolated_sectors"] == out["edge_anchors"] == "checked"
    assert out["text_link"] == out["verified_position"] == out["ownership"] == "review"
    assert not any(api.f._census(d, "dates") for d in docs)


@pytest.mark.parametrize("role", ("applicant", "listed"))
def test_combined_opening_does_not_consume_the_next_dated_row(api, role):
    docs, pages = _inputs(api, role, _dated(role, combined=True))
    out = api._role(docs, pages)
    assert out["kind"] == "combined"
    assert out["text_link"] == out["isolated_sectors"] == out["date_context"] == "checked"
    assert out["ownership"] == out["verified_position"] == "review"
    assert all(len(d.positions[-2].sectors) == 2 for d in docs)
    broken = api._role(*_inputs(api, role, _dated(role, "bad", combined=True)))
    assert broken["date_stage"] == "calendar"
    assert broken["text_link"] == broken["date_context"] == "review"


def _pdf(pages):
    # The existing PDF fixture iterates the item collection anew on each page.
    source = iter(pages)

    class Items:
        def __iter__(self):
            return iter(next(source))

    return pdf(Items(), [(2, 2)]*len(pages))


def _frozen(api, monkeypatch):
    docs = dict(landing=html(api.old), **{role: _pdf(_pages(role)) for role in api.old.ROLES})
    bind(api.old, monkeypatch, docs)
    grids = {r: (4, api.old.digest([[2]*4, {"2": 8}])) for r in api.old.ROLES}
    monkeypatch.setattr(api.old, "GRIDS", grids)
    previous = dict(scope="cuneo_162065571803", state_revision=api.old.STATE,
                    results=api.old._measure(docs), **api.ZERO)
    assert api.old._complete(previous)
    for r in api.old.ROLES:
        assert previous["results"][r]["residue"] == "continuation"
    monkeypatch.setattr(api, "PROFILE", api.old.digest(previous))
    return docs, previous


@POPPLER
def test_true_engines_reproduce_the_prior_and_read_each_pdf_once(api, monkeypatch):
    docs, previous = _frozen(api, monkeypatch)
    calls = []
    original = api.f.extract

    def observe(blob, role, count, **kw):
        calls.append(role)
        assert callable(kw["observer"])
        return original(blob, role, count, **kw)

    monkeypatch.setattr(api.f, "extract", observe)
    out = api._measure(docs)
    assert calls == list(api.old.ROLES) and out["previous"] == previous
    assert all(out["results"][role]["text_link"] == "checked" for role in api.old.ROLES)
    assert all(out[k] == 0 for k in api.ZERO)
    assert_discreet(json.dumps(out))
    assert TAIL not in json.dumps(out)


@POPPLER
def test_credential_free_child_reads_only_three_pinned_inputs(api, monkeypatch):
    docs, previous = _frozen(api, monkeypatch)
    original = subprocess.run
    folder = Path(api.__file__).resolve().parent

    def launch(argv, **kwargs):
        assert argv[1] == "-I" and argv[-1] == "--read"
        assert kwargs["env"] == {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        assert kwargs["stderr"] == subprocess.DEVNULL and kwargs["check"] is True and kwargs["timeout"] <= 215
        assert kwargs["input"] == b"".join(docs.values())
        pin = (f"import sys, runpy; sys.path[:0] = [{str(folder)!r}, {str(folder.parent / 'src')!r}]; "
               f"import fiscal_cuneo_roles as m; m.BLOBS = {api.old.BLOBS!r}; m.GRIDS = {api.old.GRIDS!r}; "
               f"import fiscal_cuneo_continuations as c; c.PROFILE = {api.PROFILE!r}; "
               f"sys.argv = [{argv[2]!r}, '--read']; runpy.run_path({argv[2]!r}, run_name='__main__')")
        return original([argv[0], argv[1], "-c", pin], **kwargs)

    monkeypatch.setenv("ARCHIVE_SECRET", NAME)
    monkeypatch.setattr(subprocess, "run", launch)
    result = api._compare(docs)
    assert result["previous"] == previous
    assert result["results"]["listed"]["text_link"] == "checked"
    assert_discreet(json.dumps(result))


def _prior(api):
    fields = dict.fromkeys(api.old._STATES, "review")
    fields.update(day_relation="between", partition="partial", residue="continuation", anchor="checked",
                  fiscal_cell="checked", headers="checked", identifier_census="checked", positions=None, sectors=None)
    listed = dict(fields, all_fields="partial", fiscal_heading="checked", formal="partial", margin="print_every_page",
                  name="checked", office="checked", sector_heading="checked", title="absent")
    applicant = dict(fields, expiry="not_applicable", formal="checked", margin="print_only",
                     status="not_applicable", title="matching")
    results = dict(listed=listed, applicant=applicant, role_dates="agree", role_separation="review")
    return dict(scope="cuneo_162065571803", state_revision=api.old.STATE, results=results, **api.ZERO)


def _report(api):
    row = dict.fromkeys(api.METRICS, "review")
    row.update(date_stage="complete", date_line="complete", marker_stage="description", opening_stage="word_boxes",
               kind="review", ownership="review", verified_position="review")
    return dict(method=api.METHOD, previous_job=api.JOB, previous_revision=api.REVISION, previous=_prior(api),
                results={r: dict(row) for r in api.old.ROLES}, **api.ZERO)


def test_published_profile_immutable_including_hidden_totals_and_no_actions(api):
    prior = _prior(api)
    assert api.old._complete(prior)
    assert api.old.digest(prior) == api.PROFILE
    assert api._validate(_report(api))
    assert api.JOB == 162312285455
    assert api.REVISION == "4a87231c871f8f7a1d6b9767b3d7a2109727c343"


@pytest.mark.parametrize("drift", ("margin", "role_dates", "other_role", "grid", "suspended", "omitted", "count"))
def test_prior_comparison_must_finish_before_new_evidence(api, monkeypatch, drift):
    initial = _prior(api)["results"]
    if drift == "margin":
        initial["listed"]["margin"] = "print_only"
    if drift == "role_dates":
        initial["role_dates"] = "different"
    if drift == "other_role":
        initial["applicant"]["formal"] = "review"
    if drift == "grid":
        initial = "grid_drift"
    if drift == "suspended":
        initial = "reader_hold"
    if drift == "omitted":
        del initial["listed"]
    if drift == "count":
        initial["listed"]["positions"] = 100
    monkeypatch.setattr(api.old, "_measure", lambda blobs, observer: initial)
    monkeypatch.setattr(api.Capture, "pair", lambda *a: pytest.fail("No new analysis after drift"))
    with pytest.raises(ValueError):
        api._measure({})


@pytest.mark.parametrize("key,value", [
    ("text_link", "checked"), ("tail_template", "checked"), ("date_context", "checked"),
    ("edge_anchors", "checked"), ("lead_readback", "checked"), ("date_stage", "missing"),
    ("marker_stage", NAME), ("marker_stage", "complete"), ("kind", "dated_sectors"), ("opening_stage", "complete"), ("ownership", "checked"),
    ("verified_position", "checked"), ("debug", NAME), ("positions", 0), ("lead_readback", "partial"),
    ("lead_readback", True), ("kind", 35),
])
def test_parent_rejects_an_open_or_inconsistent_measure(api, key, value):
    out = _report(api)
    out["results"]["applicant"][key] = value
    with pytest.raises(ValueError):
        api._validate(out)


@pytest.mark.parametrize("key,value", [
    ("method", NAME), ("previous_job", 162312285455.0), ("previous_revision", "c"*40), ("results", None),
    ("publications", 1), ("approvals", False), ("dates_assigned", 1), ("archive_writes", 1),
    ("quarantine_changes", True), ("debug", NAME), ("prior_formal", "review"),
])
def test_parent_rejects_a_modified_envelope(api, key, value):
    out = _report(api)
    if key == "prior_formal":
        out["previous"]["results"]["applicant"]["formal"] = value
    else:
        out[key] = value
    with pytest.raises(ValueError):
        api._validate(out)


@pytest.mark.parametrize("yes,no,state,kind", [
    (1, 0, "checked", "text_tail"), (0, 1, "review", "dated_sectors"), (9, 10, "review", "review"),
    (10, 9, "review", "review"), (10, 10, "partial", "mixed"), (20, 10, "partial", "mixed"),
])
def test_aggregate_suppresses_either_small_side(api, yes, no, state, kind):
    openings = [("text_tail", dict.fromkeys(api.METRICS, True))]*yes
    openings += [("dated_sectors", dict.fromkeys(api.METRICS, False))]*no
    result = api._summary(openings)
    assert result["kind"] == kind
    assert all(result[key] == state for key in api.METRICS)
    with pytest.raises(ValueError):
        api._summary([])


@pytest.mark.parametrize("drift,stage", [
    ("none", "complete"), ("missing", "missing"), ("token", "tokenization"),
    ("box", "word_match"), ("value", "word_match"), ("calendar", "calendar"),
    ("off_band", "columns"), ("expiry_only", "columns"), ("repeated", "columns"),
])
def test_occurrence_ledger_separates_columns_from_calendar_and_literal(api, drift, stage):
    a, b = _pages("listed"), _pages("listed")
    for pages in (a, b):
        if drift == "missing":
            for i, items in enumerate(pages):
                pages[i] = [v for v in items if "/" not in v[2]]
        if drift == "token":
            pages[-1].append((576, 305, "nota 01/12/2026"))
        if drift == "calendar":
            pages[-1].append((576, 305, "31/02/2026"))
        if drift == "off_band":
            pages[-1].append((549, 305, "01/12/2026"))
        if drift == "expiry_only":
            pages[-1].append((715, 305, "01/12/2027"))
        if drift == "repeated":
            pages[-1].append((630, 178, "01/12/2026"))
    if drift == "box":
        b[-1] = [(x+3.01 if "/" in t else x, y, t) for x, y, t in b[-1]]
    if drift == "value":
        b[-1] = [(x, y, t.replace("2026", "2024")) for x, y, t in b[-1]]
    out = api._ledger(*_inputs(api, "listed", a, b))
    assert out["date_stage"] == stage
    if drift != "none":
        assert out["marker_stage"] == "dates"


@pytest.mark.parametrize("defect,stage", [
    ("all", "missing"), ("one", "single_reader"), ("last", "page_profile"), ("bad", "notation"),
    ("prefix", "prefix"), ("extra_day", "dates"), ("description", "description"),
])
def test_marker_and_date_proofs_are_distinct_from_the_description(api, defect, stage):
    a, b = _pages("listed"), _pages("listed")
    if defect in {"all", "one", "last"}:
        for i, page in enumerate(b):
            if defect != "last" or i == len(b)-1:
                b[i] = [v for v in page if not v[-1].startswith("SEZ.")]
        if defect == "all":
            a = b
    if defect == "bad":
        a[-1] = b[-1] = [(x, y, t.replace("SEZ. IV", "SEZ. XV")) for x, y, t in b[-1]]
    if defect == "prefix":
        b[-1] = [(x+4 if t.startswith("SEZ.") else x, y, t) for x, y, t in b[-1]]
    if defect == "extra_day":
        for pages in (a, b):
            pages[-1].append((576, 305, "01/12/2026"))
    if defect == "description":
        a[-1].append((155, 140, "altra"))
    out = api._ledger(*_inputs(api, "listed", a, b))
    assert out["date_stage"] == "complete" and out["marker_stage"] == stage


@pytest.mark.parametrize("problem", ("none", "receipt", "digest", "reader", "report", "index", "oversize", "duplicate"))
def test_read_once_no_retry_and_no_partial_result(api, problem, monkeypatch, capsys):
    import fiscal_pdf_dates as dates

    docs = fake_inputs(api.old, monkeypatch)
    calls = []

    def read(store, entry):
        key = entry["url"]
        calls.append(key)
        print(NAME)
        if key == "listed" and problem == "receipt":
            raise ValueError(NAME)
        if key == "applicant" and problem == "digest":
            return docs["listed"]
        return docs[key]

    def child(argv, **kwargs):
        assert kwargs["input"] == b"".join(docs.values())
        if problem == "reader":
            raise subprocess.TimeoutExpired(NAME, 215)
        if problem == "oversize":
            return SimpleNamespace(stdout=b" "*4200)
        data = _report(api)
        if problem == "report":
            data["results"]["applicant"]["debug"] = NAME
        payload = json.dumps(data).encode()
        if problem == "duplicate":
            payload = b'{"previous_job": 162312285455, ' + payload[1:]
        return SimpleNamespace(stdout=payload)

    monkeypatch.setattr(dates, "_read", read)
    monkeypatch.setattr(subprocess, "run", child)
    if problem == "index":
        monkeypatch.setattr(api.old, "frozen_inputs", lambda: {})
    disabled = logging.root.manager.disable
    if problem == "none":
        assert api.run(object()) == _report(api)
    else:
        with pytest.raises((KeyError, ValueError, subprocess.TimeoutExpired)):
            api.run(object())
    assert calls == list(docs)[:{"index": 0, "receipt": 2}.get(problem, 3)]
    assert logging.root.manager.disable == disabled and capsys.readouterr() == ("", "")


@pytest.mark.parametrize("mode", ("no_marker", "suffix", "twice", "embedded", "other", "other_case",
                                  "repository", "branch", "job", "revision", "event", "head", "event_sha",
                                  "event_repo", "event_ref", "failure", "other_roles", "ok"))
def test_guard_before_credentials_and_sanitized_failure(api, mode, monkeypatch, tmp_path, capsys):
    from white_list_archive.storage import evidence

    revision = "a"*40
    message = dict(no_marker="", suffix=api.MARKER+"suffix", twice=api.MARKER+" "+api.MARKER,
                   embedded=api.MARKER+" msg"+api.MARKER.upper(), other=api.MARKER+" "+api.old.MARKER,
                   other_case=api.MARKER+" "+api.old.MARKER.upper(),
                   other_roles="[parma-columns] "+api.MARKER+" [prato-roles]").get(mode, api.MARKER)
    payload = dict(repository=dict(full_name=api.old.REPOSITORY), ref="refs/heads/main", after=revision,
                   head_commit=dict(id=revision, message=message))
    if mode == "event_sha":
        payload["after"] = "b"*40
    if mode == "head":
        payload["head_commit"]["id"] = "b"*40
    if mode == "event_repo":
        payload["repository"]["full_name"] = "another"
    if mode == "event_ref":
        payload["ref"] = "refs/heads/another"
    path = tmp_path / "event.json"
    path.write_text(json.dumps(payload))
    for k, v in dict(REPOSITORY=api.old.REPOSITORY, REF="refs/heads/main", JOB="review-914", EVENT_NAME="push",
                     EVENT_PATH=str(path), SHA=revision).items():
        monkeypatch.setenv("GITHUB_" + k, v)
    key = dict(repository="REPOSITORY", branch="REF", job="JOB", event="EVENT_NAME").get(mode)
    if key:
        monkeypatch.setenv("GITHUB_" + key, "unknown")
    head = "b"*40 if mode == "revision" else revision
    monkeypatch.setattr(subprocess, "check_output", lambda *args, **kwargs: head.encode())
    calls = []
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: calls.append("setup"))
    monkeypatch.setattr(evidence, "client_for", lambda cfg: None)
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: None)

    def invoke(store):
        print(NAME)
        if mode == "failure":
            raise SystemExit(NAME)
        return _report(api)

    monkeypatch.setattr(api, "run", invoke)
    ok = mode in {"ok", "other_roles"}
    assert api.main() == int(not ok)
    assert calls == (["setup"] if ok or mode == "failure" else [])
    out, err = capsys.readouterr()
    assert not err
    if ok:
        assert out.startswith("cuneo_continuations_review ")
        assert json.loads(out.split(" ", 1)[1]) == _report(api)
    else:
        assert out == ("cuneo_continuations_review unavailable\n" if mode == "failure" else "")
    assert_discreet(out)


@pytest.mark.parametrize("role", ("listed", "applicant"))
def test_a_caption_without_a_distinct_following_code_is_not_a_physical_boundary(api, role):
    for code in ("", _code(5)):
        items = _pages(role)
        items[-1] = [(x, y, code if t == _code(6) else t) for x, y, t in items[-1] if t != _code(6) or code]
        out = api._role(*_inputs(api, role, items))
        assert out["edge_anchors"] == out["text_link"] == "review"


@pytest.mark.parametrize("role", ("listed", "applicant"))
def test_first_page_or_foreign_role_cannot_lend_an_owner(api, role):
    pages = _dated(role)
    out = api._role(*_inputs(api, role, pages[-1:]))
    assert out["isolated_sectors"] == "checked"
    assert out["edge_anchors"] == out["date_context"] == "review"
    left = _inputs(api, role)[0][0]
    other = "listed" if role == "applicant" else "applicant"
    right = _inputs(api, other)[0][1]
    with pytest.raises(ValueError):
        api._positions((left, right))


def test_an_activity_that_overlaps_a_date_cannot_be_a_template(api):
    pages = _dated("listed")
    pages[-1] = [(550 if x == 576 and y == 47 else x, y, t) for x, y, t in pages[-1]]
    pages[-1].append((520, 47, "osservazione"))
    out = api._role(*_inputs(api, "listed", pages))
    assert out["kind"] == "other" and out["isolated_sectors"] == "review"


@pytest.mark.parametrize("role", ("listed", "applicant"))
@pytest.mark.parametrize("failure", ("no_text", "intrusion", "glyph", "missing", "repeated", "displaced",
                                       "readback", "complete", "unread"))
def test_date_first_probe_never_repairs_prefixes_or_reads_bad_glyphs(api, role, failure):
    a, b = _dated(role), _dated(role)
    x = a[-1][0][0]
    for pages in (a, b):
        if failure == "no_text":
            pages[-1].pop(0)
        if failure == "intrusion":
            pages[-1].append((32 if role == "listed" else 182, 47, "altra"))
        if failure == "glyph":
            pages[-1].append((x+120, 47, "(cid:9)"))
        if failure == "missing":
            pages[-1][0] = (x, 47, "IX - non definito")
        if failure == "repeated":
            pages[-1].append((x+120, 47, "SEZ. II"))
        if failure == "displaced":
            pages[-1][0] = (x+50, 47, "SEZ. VI - prova")
            pages[-1].append((x, 47, "testo"))
        if failure == "unread":
            pages[-1].append((760, 47, "01/13/2020"))
    if failure == "readback":
        b[-1][0] = (x+4, 47, b[-1][0][2])
    readings, pages = _inputs(api, role, a, b)
    out = api._ledger(readings, pages)
    assert out["date_line"] == failure
    if failure == "displaced":
        assert out["marker_stage"] == "dates"
    if failure == "glyph":
        assert all(any("(cid:9)" in line.text for line in page[4].intro) for page in pages)


@pytest.mark.parametrize("role", ("listed", "applicant"))
@pytest.mark.parametrize("defect", ("none", "missing", "different", "prefix", "glyph", "overlap"))
def test_left_margin_requires_both_readers_without_assigning_an_owner(api, role, defect):
    a, b = _dated(role), _dated(role)
    for stream in (a, b):
        stream[-1].append((10, 47, "nota"))
    if defect == "missing":
        b[-1].pop()
    elif defect == "different":
        b[-1][-1] = (10, 47, "dati")
    elif defect != "none":
        x = 40 if role == "listed" else 190
        for stream in (a, b):
            stream[-1][-1] = {"prefix": (5, 47, "SEZ. II"), "glyph": (5, 47, "(cid:9)"),
                               "overlap": (x-8, 47, "nota")}[defect]
    readings, pages = _inputs(api, role, a, b)
    before = deepcopy(readings)
    result = api._role(readings, pages)
    assert result["date_stage"] == "complete"
    assert result["date_line"] == ("left_intrusion" if defect == "none" else "intrusion")
    assert result["ownership"] == result["verified_position"] == "review"
    assert readings == before


@pytest.mark.parametrize("case", ("ink", "blank", "drift", "clean", "second_blank", "annotation"))
def test_glyph_rendering_only_reports_shared_dark_pixels(api, case):
    import pymupdf

    with pymupdf.open() as pdf:
        page = pdf.new_page(width=842, height=595)
        box = pymupdf.Rect(50, 40, 70, 52)
        if case == "annotation":
            page.add_rect_annot(box).update()
        elif case != "blank":
            page.draw_rect(box, fill=(0, 0, 0))
        raw = pdf.tobytes()

    def stream(offset):
        def line(top):
            word = dict(x0=50+offset, x1=70+offset, top=top, bottom=top+12,
                        text="ok" if case == "clean" or offset else "(cid:9)")
            return api.f.Line(1, (word,))
        intro = (line(40), line(70)) if case == "second_blank" else (line(40),)
        return {1: api.Page(842, 595, intro, (), True)}

    pages = (stream(0), stream(5 if case == "drift" else 1))
    before = deepcopy(pages)
    assert api._glyph_stage(raw, pages, [1]) == ("glyph_ink" if case == "ink" else "glyph")
    assert pages == before


@pytest.mark.parametrize("case", ("inside", "frame", "cross", "diagonal", "touch", "noise", "large"))
def test_interior_mark_rejects_rules_and_edge_connected_ink(api, case):
    # Non-zero origin and padded scanlines. Black padding must never be sampled.
    pixels = bytearray(16 * 12)
    for y in range(2, 11):
        pixels[y*16+3:y*16+12] = b"\xff" * 9
    mark = {(6, 4), (6, 5), (6, 6), (7, 6), (8, 6)}
    frame = {(x, y) for x in range(3, 12) for y in range(2, 11)
             if x in (3, 11) or y in (2, 10)}
    if case == "large":
        assert not api._interior_mark(pixels, 16, 0, 0, 100, 100)
        return
    points = {
        "inside": frame | mark,
        "frame": frame,
        "cross": {(7, i) for i in range(2, 11)} | {(i, 6) for i in range(3, 12)},
        "diagonal": {(i, i) for i in range(4, 10)},
        "touch": mark | {(5, 3), (4, 2)},
        "noise": {(6, 5)},
    }[case]
    for x, y in points:
        pixels[y*16+x] = 0
    assert api._interior_mark(pixels, 16, 3, 2, 12, 11) is (case == "inside")
