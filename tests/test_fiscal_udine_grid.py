"""Private Udine replay with synthetic cells, PDFs and an in-memory, read-only store."""
from collections import Counter
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import shutil
from types import SimpleNamespace as Obj

import pytest

from test_recover_current_holds import _cases
from test_venezia_intake import _pdf


@pytest.fixture
def grid(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_udine_grid
    return fiscal_udine_grid


def test_original_lookups_and_baselines_are_not_interchangeable(grid, monkeypatch):
    cases = list(_cases(grid.prior))
    monkeypatch.setattr(grid.prior.review, "cohort", lambda: cases)
    assert [c[:2] for c in grid._cohort()] == [(2, 4), (2, 5)]
    assert sum(p.confirmed for p in grid.PINS.values()) == 2520
    assert sum(p.disputed for p in grid.PINS.values()) == 363
    assert sum(grid.prior.PINS[k].held for k in grid.PINS) == 17
    assert len({p.snapshot for p in grid.PINS.values()}) == 2
    cases[9][3]["document_sha256"] = cases[10][3]["document_sha256"]
    with pytest.raises(ValueError):
        grid._cohort()


NAME, SEAT, CODE = "DEMO TWO", "SEDE", "12345678903"
START, END = "01/01/2026", "01/01/2027"


def _word(text, x, y=80, width=15):
    return dict(text=text, x0=x, top=y, x1=x + width, bottom=y + 8)


def _line(y=80, *, mark="-", name=NAME):
    words = [_word(name, 70, y), _word(SEAT, 280, y), _word(CODE, 520, y),
             _word(START, 625, y), _word(END, 730, y)]
    if mark:
        words.append(_word(mark, 492, y))
    return words


def _page(grid, words):
    return grid.prior.Page(840, 580, words)


def _pair(name=NAME):
    return dict(name_cell=name, fiscal_cell=CODE)


def _layer(**replace):
    values = {70: NAME, 280: SEAT, 492: "-", 520: CODE, 625: START, 730: END, 591: START}
    values.update({int(k): v for k, v in replace.items()})
    def bounded(x, low, z, high, *, errors):
        assert errors == "strict" and low < high and x < z
        return values[round(x)]
    return Obj(get_text_bounded=bounded)


def _check(grid, a, b, layer=None, pairs=None):
    if pairs is None:
        pairs = {(1, 1): _pair()}
    return list(grid._page(1, _page(grid, a), _page(grid, b), pairs, {}, pairs, layer or _layer(), 580))


def test_old_reader_excludes_foreign_token_new_one_requires_exact_context(grid):
    left = _line()
    page = _page(grid, left)
    assert not list(grid.prior._bands(grid.SOURCE, page))
    # Extra anchor in the other extraction shifts the ordinal, never the chosen physical line.
    [row] = _check(grid, left, _line(25, mark="", name="ALTRO") + _line(81))
    assert row[:3] == ((1, 1), "primary_band_secondary_mark", "exact")
    assert len(row[3]) == len(row[4]) == 6
    assert all(grid.prior._overlap(x, y) for x, y in zip(row[3], row[4], strict=True))
    for x in (70, 280, 492, 520, 625, 730):
        [row] = _check(grid, left, _line(), _layer(**{str(x): "CONFLICT"}))
        assert row[2] == "bounded_text"


def test_overlapping_date_band_requires_an_actual_calendar_date(grid):
    words = _line(mark="")
    words[3] = _word(START, 591)
    [good] = _check(grid, words, words)
    assert good[1:3] == ("primary_band_date", "exact")
    for date in ("31/02/2026", "02/01/2027", "12/2026"):
        bad = words.copy()
        bad[3] = _word(date, 591)
        [held] = _check(grid, bad, bad)
        assert held[2] != "exact"


@pytest.mark.parametrize("drift", ["alias", "name", "fiscal", "seat", "start", "end", "extra_code", "nearby",
                                    "shift", "word", "prefix", "unknown", "missing", "no_seat", "split", "fused",
                                    "repeated", "reused", "overlap", "heading", "slip"])
def test_any_conflict_ambiguity_or_nonliteral_identifier_stays_pending(grid, drift):
    other = _line()
    if drift in {"name", "fiscal", "seat", "start", "end", "alias"}:
        index, text = {"name": (0, "OTHER"), "fiscal": (2, "00000000001"), "seat": (1, "OTHER"),
                       "start": (3, "02/01/2026"), "end": (4, "02/01/2027"), "alias": (5, "–")}[drift]
        other[index]["text"] = text
    elif drift == "extra_code":
        other.append(_word(CODE, 556))
    elif drift == "nearby":
        other.extend(_line(85, name="OTHER"))
    elif drift == "shift":
        other = _line(84)
    elif drift == "word":
        other.append(_word("NOTE", 561))
    elif drift == "prefix":
        other[-1]["text"] = "IT"
    elif drift == "unknown":
        other[-1] = _word("-", 540)
    elif drift == "missing":
        other.pop(2)
    elif drift == "no_seat":
        other.pop(1)
    elif drift == "split":
        other[2:3] = [_word(CODE[:5], 520), _word(CODE[5:], 548)]
    elif drift == "fused":
        other[2]["text"] += START
    elif drift == "repeated":
        other.extend(_line(130))
    elif drift == "reused":
        other.extend(_line(110, name="OTHER"))
        other[1] = _word(SEAT, 280, 108)
    elif drift == "overlap":
        other[1]["x1"] = 500
    elif drift == "heading":
        other.extend([_word("SEZIONE", 100, 79), _word("II", 130, 79)])
    elif drift == "slip":
        other[0]["x1"] += 3.001
    [out] = _check(grid, _line(), other)
    assert out[2] != "exact"
    if drift == "slip":
        assert out[2] == "geometry"


def test_repeated_signature_cannot_be_chosen_by_position(grid):
    words = _line() + _line(130)
    results = _check(grid, words, words, pairs={(1, 1): _pair(), (1, 2): _pair()})
    assert [r[1:3] for r in results] == [("repeated_signature", "ambiguous")] * 2
    with pytest.raises(ValueError):
        _check(grid, words, words)
    with pytest.raises(ValueError):
        _check(grid, _line(), _line(), pairs={(1, 1): _pair("DIFFERENT")})


@pytest.mark.parametrize("other,reason", [
    (_line(mark="", name="DEMOTWO"), "other_name_spacing"),
    (_line(mark="", name="TWO DEMO"), "other_word_order"),
    (_line(mark="", name="OTHER"), "other_name_text"),
    (_line(mark="IT"), "other_band_secondary_text"),
    ([], "other_missing_anchor"),
])
def test_first_failure_is_separate_from_geometry_verdict(grid, other, reason):
    [row] = _check(grid, _line(mark=""), other)
    assert row[1] == reason and row[2] != "exact"
    if reason == "other_name_spacing":
        assert row[2] == "spacing_only"


def test_original_sort_is_validated_against_both_literal_readers(grid):
    # The first word is on a higher baseline but farther to the right.
    words = _line(mark="")
    words[0:1] = [_word("DEMO", 90, 80), _word("TWO", 70, 80.4)]
    [row] = _check(grid, words, words)
    assert row[1:3] == ("primary_name_order", "exact")
    [other] = _check(grid, words, words, _layer(**{"70": "TWO DEMO"}))
    assert other[2] == "bounded_text"


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="Poppler optional outside protected job")
@pytest.mark.parametrize("drift", ["none", "receipt", "replay", "snapshot", "extra", "missing", "pages", "profile"])
def test_real_three_readers_no_creation_or_reuse_of_old_positions(grid, monkeypatch, drift):
    old = grid.prior
    case = next(c for c in _cases(old) if c[:2] == (2, 4))
    key = case[:2]
    first = ("", "DEMO ONE", "", SEAT, "", CODE, START, END)
    second = ("", NAME, "", SEAT, "-", CODE, START, END)
    invalid = ("", "DEMO THREE", "", SEAT, "", "12345678909", START, END)
    # The hyphen in the secondary field enters the broad fiscal search band.
    raw = _pdf(rows=[first, second, invalid], header=[""]*8, grid=False)
    raw = raw.replace(b"412 463 Td (-)", b"495 463 Td (-)")
    out = old.review.pdf_evidence(case[2]["config"], raw)
    assert len(out.rows) == 2 and out.held == [((1, 3), "fiscal")]
    profile = old.review.queue._digest(dict(profile=dict(out.counts), reasons={"fiscal": 1}))
    monkeypatch.setitem(old.PINS, key, old.Pin(len(raw), 2, 1, sha256(raw).hexdigest(), profile))
    receipt = dict(refusal="a"*64, capture_manifest_sha256="b"*64)
    monkeypatch.setattr(old, "_input", lambda *_: (raw, receipt))
    monkeypatch.setattr(old, "_reproduce", lambda *_: None)
    before = {}
    def capture(_, snapshot):
        before.update(snapshot)
        return old.review.queue._digest(snapshot), False
    monkeypatch.setattr(old, "_retain", capture)
    report = {}
    old._process(None, case, True, report)
    assert report["confirmed"] == report["disputed"] == report["unresolved"] == 1
    assert [r["position"] for r in before["cells"]] == [(1, 1)]
    monkeypatch.setattr(old, "_retain", lambda *_: pytest.fail("No retention path allowed"))
    monkeypatch.setattr(old, "save_snapshot", lambda *_: pytest.fail("No write allowed"))
    pin = grid.Pin(1, 1, 1, report["snapshot"])
    monkeypatch.setitem(grid.PINS, key, pin)
    if drift == "receipt":
        receipt["refusal"] = "d"*64
    elif drift == "replay":
        monkeypatch.setattr(old, "_geometry", lambda *_: ())
    elif drift == "snapshot":
        before["publication_approved"] = True
    elif drift == "pages":
        monkeypatch.setitem(grid.PINS, key, pin._replace(pages=2))
    elif drift == "profile":
        monkeypatch.setitem(old.PINS, key, old.PINS[key]._replace(profile="0"*64))
    canonical = json.dumps(before, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    calls = []
    def get(**kw):
        assert kw == {"Bucket": "demo", "Key": f"history/v1/observations/{pin.snapshot}.json.gz"}
        calls.append("get")
        if drift == "missing":
            raise KeyError("private")
        return {"Body": BytesIO(gzip.compress(canonical + (b"x" if drift == "extra" else b"")))}
    store = Obj(config=Obj(bucket="demo"), client=Obj(get_object=get))
    if drift == "none":
        [measurement] = grid._document(store, case)
        assert measurement[:3] == ((1, 2), "primary_band_secondary_mark", "exact")
        assert calls == ["get"]
    else:
        with pytest.raises(KeyError if drift == "missing" else ValueError):
            grid._document(store, case)
        assert len(calls) == int(drift in {"snapshot", "extra", "missing"})


def _results(grid, count=20):
    rows = [((p+1, 1), "primary_name_order" if p < count else "other_name_spacing",
             "exact" if p < count else "spacing_only", [11111111], [22222222]) for p in range(363)]
    return {(2, 4): rows[:182], (2, 5): rows[182:]}


@pytest.mark.parametrize("count", [0, 1, 9, 10, 181, 182, 353, 354, 362, 363])
def test_complete_report_disjoint_privacy_and_no_individual_traces(grid, count):
    results = _results(grid, count)
    report = grid._report(results)
    assert report["previous_verified"] + report["inspected"] + report["original_holds"] == 2900
    assert report["approvals"] == report["writes"] == report["promotions"] == report["bindings"] == 0
    assert sum(sum(v.values()) for v in report["breakdown"].values()) == 363
    assert all(n >= 10 for g in report["breakdown"].values() for n in g.values())
    if 0 < count < 10 or 0 < 363-count < 10:
        assert report["exact"] is report["pending"] is None
        assert report["breakdown"] == {"combined": {"pooled": 363}}
    else:
        assert (report["exact"], report["pending"]) == (count, 363-count)
    assert report["majority_cause"] == ("other_name_spacing" if count < 182 else "primary_name_order")
    assert report["measurement_sha256"] == grid._report(dict(reversed(results.items())))["measurement_sha256"]
    assert not any(token in json.dumps(report) for token in ("11111111", "22222222", CODE, NAME, "position"))
    results[2, 4][0][3][0] += 1
    assert report["measurement_sha256"] != grid._report(results)["measurement_sha256"]
    results[2, 4].pop()
    with pytest.raises(ValueError):
        grid._report(results)


def test_partial_pool_requires_a_safe_complement(grid):
    assert grid._group({"one": 1, "two": 2, "three": 10, "four": 350}) == {"pooled": 13, "four": 350}
    assert grid._group({"one": 1, "two": 9, "three": 353}) == {"pooled": 10, "three": 353}


@pytest.mark.parametrize("drift", ["none", "sha", "branch", "event", "job", "marker", "substring", "repeat",
                                   "checkout", "stale", "after", "fork", "repository"])
def test_trusted_push_and_exact_checkout(grid, tmp_path, monkeypatch, drift):
    sha, alt = "a"*40, "b"*40
    path = tmp_path / "event.json"
    marker = {"marker": grid.prior.MARKER, "substring": "skip"+grid.MARKER,
              "repeat": grid.MARKER + " " + grid.MARKER}.get(drift, grid.MARKER)
    repo = grid.prior.REPOSITORY
    event = dict(head_commit=dict(id=alt if drift == "sha" else sha, message="Review " + marker),
                 after=alt if drift == "after" else sha, ref="refs/heads/main",
                 repository=dict(full_name="other/repo" if drift == "fork" else repo))
    path.write_text(json.dumps(event))
    env = dict(SHA=sha, REF="refs/heads/other" if drift == "branch" else "refs/heads/main",
               EVENT_NAME="pull_request" if drift == "event" else "push", EVENT_PATH=str(path),
               JOB="other" if drift == "job" else "review-914",
               REPOSITORY="other/repo" if drift == "repository" else repo)
    for k, value in env.items():
        monkeypatch.setenv("GITHUB_" + k, value)
    head = alt if drift == "checkout" else sha
    main = alt if drift == "stale" else sha
    def checkout(*args, **kwargs):
        assert kwargs["env"] == grid.prior.SAFE_ENV
        return f"{head}\n{main}\n".encode()
    monkeypatch.setattr(grid.subprocess, "check_output", checkout)
    if drift == "none":
        assert grid._revision() == sha
    else:
        with pytest.raises(ValueError):
            grid._revision()


@pytest.mark.parametrize("drift", ["none", "revision", "private"])
def test_public_command_hides_all_diagnostics_and_requires_both_replays(grid, monkeypatch, capsys, drift):
    from white_list_archive.storage import evidence as storage
    def revision():
        print("private")
        if drift == "revision":
            raise ValueError("private")
        return "f"*40
    def config():
        assert drift != "revision"
        return None
    results = _results(grid)
    def document(store, case):
        print("private")
        if drift == "private" and case[:2] == (2, 5):
            raise OSError("private")
        return results[case[:2]]
    monkeypatch.setattr(grid, "_revision", revision)
    monkeypatch.setattr(grid.prior.review, "cohort", lambda: list(_cases(grid.prior)))
    monkeypatch.setattr(grid, "_document", document)
    monkeypatch.setattr(storage.StoreConfig, "from_env", config)
    monkeypatch.setattr(storage, "client_for", lambda _: None)
    monkeypatch.setattr(storage, "EvidenceStore", lambda *a: None)
    assert grid.main() == int(drift != "none")
    text, err = capsys.readouterr()
    assert not err and "private" not in text
    label, result = text.split(" ", 1)
    assert label == "udine_grid_52421045221"
    if drift == "none":
        assert json.loads(result)["revision"] == "f"*40
    else:
        assert result == "unavailable\n"
