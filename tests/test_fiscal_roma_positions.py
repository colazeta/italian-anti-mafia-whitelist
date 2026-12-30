"""Synthetic mixed report and tiny real PDFs. No archive, identifiers or applicant data."""
from copy import deepcopy
import json
import logging
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from test_fiscal_dated_candidates import api, case, example, NAME, TOKEN, BASE, NEED_POPPLER


@pytest.fixture
def check(api):
    import fiscal_roma_positions

    return fiscal_roma_positions


def frozen(check):
    other = dict(
        applicant=dict(checks=["activities", "token_census", "unanchored"], counts=dict(
            expiry_date=0, incomplete_identity=0, positions=None, primary_date=0,
            repeated_fiscal_cell=None, unconfirmed_fiscal_cell=12, unrecognised_activity=0, unreviewed_note=0)),
        listed=dict(checks=["empty_page", "identity", "unanchored"], counts=dict(
            expiry_date=None, incomplete_identity=0, positions=757, primary_date=0,
            repeated_fiscal_cell=20, unconfirmed_fiscal_cell=20, unrecognised_activity=0, unreviewed_note=0)))
    results = {owner: dict(measurement=dict(roles=roles, date_check="concordant", day=day),
                           binding_sha256=check.prior.BINDINGS[owner], route="review_readers")
               for owner, roles, day in (("benevento", other, "2026-12-17"), ("roma", deepcopy(check.BASE), check.DAY))}
    return dict(results=results, prior_sha256=check.prior.DATE_PROOF, scope="dated_candidates_162251667501",
                approvals=0, archive_writes=0, dates_assigned=0, quarantine_changes=0, publications=0)


def test_every_prior_counter_even_a_hidden_or_unrelated_one_is_frozen(check):
    snapshot = frozen(check)
    assert check.verify_review(snapshot)
    for result in snapshot["results"].values():
        for group in result["measurement"]["roles"].values():
            for key, value in group["counts"].items():
                group["counts"][key] = 0 if value is None else None
                with pytest.raises(ValueError):
                    check.verify_review(snapshot)
                group["counts"][key] = value


def document(check, role="listed", replacements=(), **options):
    meta, html, body = example("roma", role, **options)
    for a, b in replacements:
        assert len(a) == len(b) and a.encode() in body
        body = body.replace(a.encode(), b.encode())
    return check._document(role, meta, html, body, options.get("pages", 1), ())


@NEED_POPPLER
@pytest.mark.parametrize("role", ("listed", "applicant"))
def test_original_reader_and_all_four_cell_readings_on_real_pdf(check, role):
    meta, html, body = example("roma", role, pages=2)
    before = check.old.compare("roma", role, meta, html, body, 2, ())
    day, report, rows = document(check, role, pages=2)
    assert (day, report) == before and not report["checks"]
    assert len(rows) == 4 and all(row["row_witness"] for row in rows)
    assert all(not row["identity_disagreement"] and not row["token_page_hold"] for row in rows)
    assert all(type(v) is bool for row in rows for v in row.values())
    assert not any(v in json.dumps(rows) for v in (TOKEN, NAME, BASE))


@NEED_POPPLER
@pytest.mark.parametrize("role", ("listed", "applicant"))
@pytest.mark.parametrize("literal,is_form", [("01234567890", True), ("CUSTOM-ABCD", False)])
def test_bad_checker_or_foreign_surface_stays_unconfirmed_despite_exact_literal(check, role, literal, is_form):
    change = [(TOKEN, literal), ("10/10/2026", "31/02/2026"), ("III", "999")]
    if role == "listed":
        change.append(("10/10/2027", " " * 10))
    _, _, rows = document(check, role, change)
    assert len(rows) == 2
    for row in rows:
        assert row["row_witness"] and row["fiscal_literal"] and not row["fiscal_native_token"]
        assert row["fiscal_failed_check"] is is_form
        assert row["primary_uncalendar"] and not row["primary_blank"]
        assert row["activity_other"] and not row["activity_blank"]
        assert row["expiry_blank"] is (role == "listed")


@NEED_POPPLER
@pytest.mark.parametrize("role", ("listed", "applicant"))
def test_empty_day_and_activity_are_verified_separately(check, role):
    _, _, rows = document(check, role, [("10/10/2026", " " * 10), ("III", "   ")])
    assert all(row["primary_blank"] and row["activity_blank"] and not row["primary_uncalendar"] for row in rows)


@NEED_POPPLER
def test_any_extra_token_on_the_page_keeps_all_its_rows_held(check):
    _, previous, rows = document(check, extra=True)
    assert previous["checks"] == ["token_census"]
    assert all(row["token_page_hold"] and not row["row_witness"] and not row["fiscal_literal"] for row in rows)


@NEED_POPPLER
@pytest.mark.parametrize("engine", ("_mu_trace", "_pdfium_trace"))
@pytest.mark.parametrize("problem", ("missing", "extra", "unicode", "hidden", "drift", "duplicate"))
def test_a_missing_ambiguous_or_moved_character_vetoes_a_cell(check, monkeypatch, engine, problem):
    real = getattr(check.native, engine)

    def perturb(*args):
        layer = real(*args)
        for group in layer.values():
            for i, (code, x, y) in enumerate(group):
                if 325 <= x < 426:
                    if problem == "missing":
                        group.pop(i)
                    elif problem == "duplicate":
                        group.append((code, x, y))
                    elif problem == "extra":
                        group.append((code, x + 70, y))
                    elif problem == "hidden":
                        group[i] = (None, x, y)
                    elif problem == "drift":
                        group[i] = (code, x + .2, y)
                    else:
                        group[i] = (33, x, y)
                    return layer
        pytest.fail("No fiscal glyph")

    monkeypatch.setattr(check.native, engine, perturb)
    _, _, rows = document(check, replacements=[(TOKEN, "CUSTOM-ABCD")])
    assert sum(row["row_witness"] for row in rows) == 1
    assert sum(row["fiscal_literal"] for row in rows) == 1


def _bulk(check, role, pages, total, holds):
    """Repeat the synthetic geometry with unique test codes and an exact position count."""
    from hashlib import sha256
    import pymupdf as fitz

    meta, html, _ = example("roma", role)
    with fitz.open() as pdf:
        for i in range(pages):
            page = pdf.new_page(width=850, height=600)
            shape = page.new_shape()
            shape.insert_text((630, 572), "23/12/2026", fontsize=6)
            shape.insert_text((686, 572), "09:25:00", fontsize=6)
            for j, index in enumerate(range(i, total, pages)):
                prefix = f"0123{index:06d}"
                code = next(prefix + d for d in "0123456789" if check.old.valid_number(prefix + d))
                if index < holds:
                    code = "CUSTOM-ABCD"
                values = [(15, f"Test {index}"), (181, "Comune"), (335, code), (430, "10/10/2026")]
                if role == "listed":
                    values += [(501, "Prot."), (590, "10/10/2027"), (651, "III")]
                else:
                    values.append((500, "III"))
                for x, v in values:
                    shape.insert_text((x, 95 + j*25), v, fontsize=6)
            shape.commit()
        raw = pdf.tobytes(deflate=True)
    meta[2][1:] = [len(raw), sha256(raw).hexdigest()]
    counts = dict.fromkeys(check.old.COUNTS, 0)
    counts.update(positions=total, unconfirmed_fiscal_cell=holds)
    return meta, (html, raw), dict(counts=counts, checks=[])


@NEED_POPPLER
def test_bounded_isolated_process_uses_the_two_exact_pdf_copies(check, monkeypatch):
    import os

    full = os.getenv("ROMA_SYNTHETIC_321") == "1"
    sizes = ((171, 2207, 157), (150, 2384, 223)) if full else ((2, 30, 12), (2, 32, 14))
    api, pins, meta, chunks, measurements = check.prior, {}, {}, {}, {}
    for role, size in zip(api.ROLES, sizes, strict=True):
        meta[role], chunks[role], measurements[role] = _bulk(check, role, *size)
        pins[api._key("roma", role)] = ("2026-09-10", 2, api._prior()._pin(meta[role]))
    monkeypatch.setattr(check, "BASE", measurements)
    monkeypatch.setitem(api.SOURCES, "roma", api.SOURCES["roma"]._replace(pages=tuple(s[0] for s in sizes)))
    for k, pin in pins.items():
        monkeypatch.setitem(api._prior().PINS, k, pin)
    scripts = Path(check.__file__).resolve().parent
    original = subprocess.run

    def launch(args, **kw):
        assert args[1] == "-I" and args[-1] == "--read"
        assert TOKEN not in str(args) and kw["env"] == api.ENV and kw["stderr"] == subprocess.DEVNULL
        paths = [str(scripts.parent / "src"), str(scripts)]
        code = (f"import sys; sys.path[:0] = {paths!r}; import fiscal_roma_positions as m; "
                f"m._limits(); m.prior._prior().PINS.update({pins!r}); m.BASE = {measurements!r}; "
                f"m.prior.SOURCES['roma'] = m.prior.SOURCES['roma']._replace(pages={api.SOURCES['roma'].pages!r}); "
                "m._child()")
        return original([args[0], args[1], "-c", code], **kw)

    monkeypatch.setattr(subprocess, "run", launch)
    if full:
        import resource
        import time
        start = time.monotonic()
    result = check._compare(meta, chunks)
    assert check.complete(result)
    assert result["roles"]["listed"]["positions"] == sizes[0][1]
    assert result["roles"]["applicant"]["positions"] == sizes[1][1]
    if full:
        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        print("Synthetic isolated comparison", dict(seconds=round(time.monotonic()-start, 3),
              cpu=round(usage.ru_utime+usage.ru_stime, 3), peak_kib=usage.ru_maxrss))
        assert result["roles"]["listed"]["fiscal_literal"] == 157
        assert result["roles"]["listed"]["row_witness"] == 2207
        assert result["roles"]["applicant"]["row_witness"] == 2384
    assert not any(v in json.dumps(result) for v in (TOKEN, NAME, BASE, "CUSTOM"))


def fiscal_pair(check):
    token = next(f"0123456789{x}" for x in range(10) if check.old.valid_number(f"0123456789{x}"))
    fields = dict(name=NAME, office="Comune", secondary="", identifier=token,
                  listing_date="10/10/2026", expiry="10/10/2027", activities="III", notes="", protocol="")
    b = check.old.Position((1, 1, 1), 111, (108, 136), fields, fields["listing_date"])
    a = deepcopy(b)
    a.values["identifier"] = token[:3] + " " + token[3:]
    chars = [dict(x0=330+4*i, x1=334+4*i, top=111, bottom=117, text=value) for i, value in enumerate(token)]
    return a, b, chars


@pytest.mark.parametrize("kind", ["intact", "source_space", "gap", "different", "newline", "two",
                                  "primary_exact", "office", "peer", "changed_name", "anchor", "page"])
def test_without_a_complete_contiguous_original_never_join_fragments(check, kind):
    a, b, chars = fiscal_pair(check)
    values = dict(b.values)
    if kind == "source_space":
        chars.insert(2, dict(chars[1], text=" "))
    elif kind == "gap":
        chars[2]["x1"] -= .8
    elif kind == "different":
        chars[0]["text"] = "9"
    elif kind == "newline":
        chars[-1]["top"] += .5
    elif kind == "two":
        values["identifier"] += " " + values["identifier"]
    elif kind == "primary_exact":
        a.values["identifier"] = b.values["identifier"]
    elif kind == "office":
        b.values["office"] = "Unresolved"
    elif kind == "peer":
        b.values["identifier"] = a.values["identifier"]
    elif kind == "changed_name":
        values["name"] += " X"
    row = check._profile(a, b, True, kind != "anchor", kind == "page", values.get, chars)
    assert row["fiscal_native_token"] is (kind in ("intact", "office"))
    assert not row["fiscal_literal"]
    assert row["row_witness"] is (kind == "primary_exact")
    if kind == "office":
        assert row["identity_disagreement"] and not row["identity_primary_supported"]


def test_a_native_reading_cannot_override_the_original_identity_objection(check):
    _, b, chars = fiscal_pair(check)
    a = deepcopy(b)
    b.values["name"] = "Other"
    row = check._profile(a, b, True, True, False, a.values.get, chars)
    assert row["identity_disagreement"] and row["identity_primary_supported"]
    assert not row["row_witness"] and not row["fiscal_literal"]
    assert not check._profile(a, b, True, True, False, b.values.get, chars)["identity_primary_supported"]


@pytest.mark.parametrize("kind", ["drift", "double", "missing", "page"])
def test_row_correspondence_is_injective_and_not_positional(check, kind):
    a, b, _ = fiscal_pair(check)
    assert list(check._pairs([a], [b])) == [(a, b)]
    left, right = [a], [b]
    if kind == "drift":
        b.anchor += 3
    elif kind == "double":
        left.append(deepcopy(a))
        right.append(deepcopy(b))
    elif kind == "missing":
        right.clear()
    else:
        b.location = (2, 1, 1)
    with pytest.raises(ValueError):
        list(check._pairs(left, right))


@pytest.mark.parametrize("starts,expected", [(([115], [115.05]), True), (([], [115]), False),
                                           (([115], [115.2]), False), (([115], [115, 129]), False)])
def test_both_native_baselines_must_fit_both_old_bands(check, starts, expected):
    a, b, _ = fiscal_pair(check)
    assert check._aligned(starts, a, b) is expected
    a.bounds = (118, 125)
    assert not check._aligned(starts, a, b)


def test_refuse_clipped_letters_crossing_a_column_and_out_of_sequence_characters(check):
    _, _, chars = fiscal_pair(check)
    assert check._bounded_chars(chars, 325, 108, 426, 130) == chars
    chars[0]["x0"] = 324.95
    assert check._bounded_chars(chars, 325, 108, 426, 130) is None
    assert check._ordered([(65, 50, 100), (66, 75, 100), (67, 25, 100)]) == "CAB"


def profiles(check):
    rows = {r: [dict.fromkeys(check.METRICS, False) for _ in range(group["counts"]["positions"])]
            for r, group in check.BASE.items()}
    for role, group in rows.items():
        group[0]["identity_disagreement"] = True
        if role == "listed":
            for row in group[:44]:
                row["token_page_hold"] = True
        for row in group[50:150]:
            row["row_witness"] = row["fiscal_literal"] = True
    return rows


def test_actual_scope_and_hidden_fields_cannot_be_revealed_by_new_margins(check):
    rows = profiles(check)
    for row in rows["listed"][150:152]:
        row["fiscal_native_token"] = True
    out = check._protected(rows)
    assert check.complete(out)
    listed = out["roles"]["listed"]
    assert listed["identity_disagreement"] is None
    assert listed["identity_primary_supported"] is None
    assert listed["activity_blank"] is listed["activity_other"] is None
    assert listed["fiscal_native_token"] is None
    assert out["roles"]["applicant"]["token_page_hold"] == 0
    assert not out["publication_approved"] and out["archive_writes"] == out["approvals"] == 0


@pytest.mark.parametrize("n,total,known,expected", [
    (True, 123, set(), False), (10, None, set(), False), (0, 100, set(), True),
    (9, 100, set(), False), (10, 100, set(), True), (90, 100, set(), True),
    (91, 100, set(), False), (100, 100, set(), True), (101, 100, set(), False),
    (30, 100, {37}, False), (30, 100, {69}, False), (30, 100, {80}, True),
])
def test_margins_subtraction_and_known_complements(check, n, total, known, expected):
    assert check._safe(n, total, {0, *known}) is expected


def test_new_splits_do_not_isolate_a_tiny_cross_cell(check):
    rows = profiles(check)
    for row in rows["listed"][50:150]:
        row["fiscal_literal"] = False
    for row in rows["listed"][50:120]:
        row["fiscal_literal"] = True
    for row in rows["listed"][119:179]:
        row["primary_blank"] = row["row_witness"] = True
    result = check._protected(rows)
    assert result["roles"]["listed"]["fiscal_literal"] == 70
    assert result["roles"]["listed"]["primary_blank"] is None


@pytest.mark.parametrize("kind", ["output", "text", "partial", "role", "count", "bool", "small",
                                  "reveal", "larger", "parent", "legacy", "unknown", "writes", "approved"])
def test_reject_drift_and_unvalidated_subprocess_outputs(check, kind):
    result = check._protected(profiles(check))
    role = result["roles"]["listed"]
    if kind == "output":
        result["field"] = NAME
    elif kind == "text":
        role["fiscal_literal"] = NAME
    elif kind == "partial":
        del result["roles"]["applicant"]
    elif kind == "role":
        result["roles"]["other"] = role
    elif kind == "count":
        role["positions"] -= 1
    elif kind == "bool":
        role["row_witness"] = False
    elif kind == "small":
        role["fiscal_literal"] = 9
    elif kind == "reveal":
        role["activity_other"] = 0
    elif kind == "larger":
        role["fiscal_literal"] = 210
    elif kind == "parent":
        role["fiscal_literal"] = None
        role["fiscal_failed_check"] = 0
    elif kind == "legacy":
        role["row_witness"] = 2167
    elif kind == "unknown":
        role["location"] = [5, 6]
    elif kind == "writes":
        result["archive_writes"] = False
    else:
        result["publication_approved"] = True
    assert not check.complete(result)


@pytest.mark.parametrize("kind", ["row", "child", "double", "page", "direct", "conflict", "token", "count"])
def test_failed_accounting_cannot_emit_a_partial_result(check, kind):
    data = profiles(check)
    rows = data["listed"]
    if kind == "row":
        rows[50]["row_witness"] = False
    elif kind == "child":
        rows[150]["fiscal_failed_check"] = True
    elif kind == "double":
        rows[50].update(primary_blank=True, primary_uncalendar=True)
    elif kind == "page":
        rows[50]["native_alignment_hold"] = True
    elif kind == "direct":
        rows[50]["fiscal_native_token"] = True
    elif kind == "conflict":
        rows[0]["identity_disagreement"] = False
    elif kind == "token":
        data["applicant"][0]["token_page_hold"] = True
    else:
        rows.pop()
    with pytest.raises(ValueError):
        check._protected(data)


def test_pinned_code_and_historical_rome_report(check, monkeypatch):
    check._previous()
    monkeypatch.setitem(check.BASE["listed"]["counts"], "positions", 2208)
    with pytest.raises(ValueError):
        check._previous()


@pytest.mark.parametrize("problem", [None, "packet", "missing", "extra", "body", "bind", "reader", "fifth",
                                      "excess", "timeout", "new_text", "pooled"])
def test_only_four_selected_receipts_and_no_partial_or_private_return(check, case, monkeypatch, capsys, problem):
    inputs = case("roma")
    original_meta = deepcopy(inputs.meta)
    result = check._protected(profiles(check))
    calls = []

    def read(store, entry):
        assert store is None and "/2026-09/" not in entry["url"]
        calls.append(entry["url"])
        logging.error(NAME)
        print(TOKEN)
        if problem == "missing":
            raise ValueError(NAME)
        return b"other" if problem == "body" else entry["raw"]

    def child(args, **kw):
        assert args[1] == "-I" and args[-1] == "--read"
        assert TOKEN not in str(args) and kw["env"] == check.prior.ENV
        assert kw["stderr"] == subprocess.DEVNULL and kw["check"] and kw["timeout"] == 420
        if problem == "reader":
            raise RuntimeError(NAME)
        if problem == "timeout":
            raise subprocess.TimeoutExpired(NAME, 420)
        if problem == "excess":
            return SimpleNamespace(stdout=b"X" * 4097)
        response = deepcopy(result)
        if problem == "new_text":
            response["name"] = NAME
        if problem == "pooled":
            response["roles"]["both"] = response["roles"].pop("listed")
        return SimpleNamespace(stdout=json.dumps(response).encode())

    def packet(owner, context, day):
        assert owner == "roma" and day == check.DAY
        if problem == "bind":
            raise ValueError(TOKEN)
        return [] if problem == "packet" else [owner]

    check._previous()
    monkeypatch.setattr(check, "_previous", lambda: None)
    if problem == "extra":
        inputs.meta["listed"][2][1] += 1
    if problem == "fifth":
        inputs.inputs["listed"] += (inputs.inputs["applicant"][0],)
    monkeypatch.setattr(check.prior, "frozen_inputs", lambda: {"roma": vars(inputs), "benevento": {}})
    monkeypatch.setattr(check.prior, "_packet", packet)
    monkeypatch.setitem(check.prior.BINDINGS, "roma", check.prior._digest(["roma"]))
    monkeypatch.setattr(check.prior._prior(), "_read", read)
    monkeypatch.setattr(subprocess, "run", child)
    report = check.run(None)
    assert check.complete(report) is (problem is None)
    expected = 0 if problem in ("packet", "bind", "fifth") else 1 if problem == "missing" else 4
    assert len(set(calls)) == len(calls) == expected
    if problem is None:
        assert report == result and inputs.meta == original_meta
    else:
        assert set(report) == set(check.FIXED) | {"status"} and report["status"].startswith("held_")
    assert not any(v in json.dumps(report) for v in (TOKEN, NAME, BASE))
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("drift", ["role", "swap", "selected", "page", "pdf"])
def test_no_unbound_inputs_reach_the_process(check, case, monkeypatch, drift):
    sample = case("roma")
    if drift == "role":
        sample.meta.pop("applicant")
    if drift == "swap":
        sample.chunks["applicant"], sample.chunks["listed"] = sample.chunks["listed"], sample.chunks["applicant"]
    if drift == "selected":
        sample.meta["listed"][1][1] += 1
    if drift == "page":
        sample.chunks["listed"] = b"other", sample.chunks["listed"][1]
    if drift == "pdf":
        sample.chunks["listed"] = sample.chunks["listed"][0], sample.chunks["listed"][1] + b"!"
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("unbound"))
    with pytest.raises(ValueError):
        check._compare(sample.meta, sample.chunks)


@pytest.mark.parametrize("drift", ["day", "check", "counts", "other_role"])
def test_the_exact_preceding_report_is_required_on_each_role(check, case, monkeypatch, drift):
    sample = case("roma")
    data = profiles(check)

    def wrong(role, *args):
        day = check.DAY
        report = deepcopy(check.BASE[role])
        if role == "applicant":
            if drift == "day":
                day = "2026-12-22"
            if drift == "check":
                report["checks"].clear()
            if drift == "counts":
                report["counts"]["primary_date"] += 1
            if drift == "other_role":
                report = check.BASE["listed"]
        return day, report, data[role]

    monkeypatch.setattr(check, "_document", wrong)
    with pytest.raises(ValueError):
        check._measure(sample.meta, sample.chunks)


@pytest.mark.parametrize("bad", ["event", "repository", "foreign", "branch", "job", "marker", "after",
                                "head", "duplicate", "fragment", "prior", "dates", "good"])
def test_exact_protected_event_before_opening_any_provider(check, monkeypatch, tmp_path, bad):
    from white_list_archive.storage import evidence

    head = "b" * 40
    path = tmp_path / "event.json"
    values = dict(GITHUB_REPOSITORY=check.prior.REPOSITORY, GITHUB_JOB="review-914", GITHUB_EVENT_NAME="push",
                  GITHUB_REF="refs/heads/main", GITHUB_EVENT_PATH=str(path), GITHUB_SHA=head)
    event = dict(head_commit=dict(id=head, message="test " + check.MARKER),
                 repository=dict(full_name=check.prior.REPOSITORY), ref="refs/heads/main", after=head)
    if bad == "event":
        values["GITHUB_EVENT_NAME"] = "workflow_run"
    elif bad == "repository":
        values["GITHUB_REPOSITORY"] = "other/repository"
    elif bad == "foreign":
        event["repository"]["full_name"] = "other/repository"
    elif bad == "branch":
        event["ref"] = "refs/heads/another"
    elif bad == "job":
        values["GITHUB_JOB"] = "protected-pairs"
    elif bad == "after":
        event["after"] = "c"*40
    event["head_commit"]["message"] += {
        "marker": "suffix", "duplicate": " " + check.MARKER, "fragment": " word" + check.MARKER,
        "prior": " " + check.prior.MARKER, "dates": " [pdf-dates]",
    }.get(bad, "")
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    path.write_text(json.dumps(event))
    monkeypatch.setattr(subprocess, "check_output",
                        lambda *a, **kw: b"0"*40 if bad == "head" else head.encode())
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: pytest.fail("No store here"))
    if bad == "good":
        assert check._trusted()
    else:
        assert check.main() == 1


@pytest.mark.parametrize("kind", ["provider", "extra", "held", "success"])
def test_console_cannot_leak_service_output_or_bypass_the_last_validation(check, monkeypatch, capsys, kind):
    from white_list_archive.storage import evidence

    def cfg():
        print(NAME)
        logging.error(TOKEN)
        if kind == "provider":
            raise ValueError(TOKEN)
        return object()

    previous = logging.root.manager.disable
    monkeypatch.setattr(check, "_trusted", lambda: True)
    monkeypatch.setattr(evidence.StoreConfig, "from_env", cfg)
    monkeypatch.setattr(evidence, "client_for", lambda settings: None)
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *a: None)
    result = check._protected(profiles(check))
    if kind == "extra":
        result["fields"] = NAME
    if kind == "held":
        result = dict(check.FIXED, status="held_reader", fields=NAME)
    monkeypatch.setattr(check, "run", lambda store: result)
    assert check.main() == int(kind != "success")
    log = capsys.readouterr()
    assert logging.root.manager.disable == previous
    assert log.err == "" and log.out.startswith("roma_positions_review ")
    assert NAME not in log.out and TOKEN not in log.out and BASE not in log.out
    if kind == "success":
        assert json.loads(log.out.split(" ", 1)[1]) == result
    elif kind == "held":
        assert json.loads(log.out.split(" ", 1)[1]) == dict(check.FIXED, status="held_reader")
    else:
        assert log.out == "roma_positions_review unavailable\n"
