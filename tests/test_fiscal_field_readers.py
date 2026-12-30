"""Only closed aggregates from requested, trusted residue-map observers."""
import json
from pathlib import Path
import pytest

from test_fiscal_residue_map import _report
from white_list_archive.semantic import brescia_replay as runner


@pytest.fixture
def request_event(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    name = tmp_path / "push.json"
    sha = "a" * 40
    ref = "refs/heads/main"
    repo = "colazeta/italian-anti-mafia-whitelist"
    for k, v in dict(REPOSITORY=repo, JOB="protected-pairs", EVENT_NAME="push", REF=ref,
                     SHA=sha, EVENT_PATH=str(name)).items():
        monkeypatch.setenv("GITHUB_" + k, v)

    def invoke(msg):
        name.write_text(json.dumps(dict(after=sha, ref=ref, repository=dict(full_name=repo),
                                        head_commit=dict(id=sha, message=msg))))
        return msg

    return invoke


ALL = "[residue-map] [word-cells] [html-cells] [pdf-fields]"
LEGACY_WORD = "[word-52393971951] [word-sectors] [word-cells]"


def test_frozen_candidate_markers_do_not_open_the_national_fields(request_event, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("A candidate-only request cannot use the national partition")

    monkeypatch.setattr(runner, "_field_results", unexpected)
    message = request_event(LEGACY_WORD)
    assert runner._readback_markers(message) == ()
    assert runner._residue_map(message, None, None, None, None, []) == []


def test_separate_candidate_continuation_does_not_change_fiscal_scope(request_event):
    message = request_event("[word-continuations] [campobasso-applicant-history] [residue-map] [word-cells]")
    assert runner._readback_markers(message) == ("[word-cells]",)


@pytest.mark.parametrize("message", [
    "[word-52393971951] [word-cells]", "[word-sectors] [word-cells]",
    LEGACY_WORD + " [word-cells]", LEGACY_WORD + " [word-sectors]",
    LEGACY_WORD + " [word-52393971951]", LEGACY_WORD + " [residue-map]",
    LEGACY_WORD + " [html-cells]", LEGACY_WORD + " [pdf-fields]",
    "[residue-map] [word-sectors] [word-cells]", "[residue-map] skip[word-52393971951] [word-cells]",
])
def test_incomplete_duplicate_or_ambiguous_word_opt_in_is_held(request_event, message):
    with pytest.raises(SystemExit):
        runner._readback_markers(request_event(message))


@pytest.mark.parametrize("event", ["missing", "duplicate", "other", "static", "branch", "outside",
                                  "pushref", "revision", "job", "message", "unrelated", "map"])
@pytest.mark.parametrize("marker", runner._FIELD_READERS)
def test_readback_requires_one_exact_trusted_request(request_event, monkeypatch, event, marker):
    message = "[residue-map] " + marker
    if event == "missing":
        message = marker
    if event == "duplicate":
        message += " " + marker
    if event == "other":
        message += " skip" + marker
    if event == "unrelated":
        message = "[residue-map] skip" + marker
    if event == "map":
        message += " [residue-map]"
    request_event(message)
    for k, (reason, v) in dict(REPOSITORY=("outside", "other"), EVENT_NAME=("branch", "pull_request"),
                               REF=("pushref", "refs/heads/another"), SHA=("revision", "b"*40),
                               JOB=("static", "static-and-db")).items():
        if event == reason:
            monkeypatch.setenv("GITHUB_" + k, v)
    if event == "job":
        monkeypatch.delenv("GITHUB_JOB")
    if event == "message":
        message += " test"
    if event == "unrelated":
        assert not runner._readback_markers(message)
    else:
        with pytest.raises(SystemExit):
            runner._readback_markers(message)


@pytest.mark.parametrize("issue", ["none", "held", "invalid", "map", "partial", "malformed", "raise", "prior",
                                   "missing", "secret", "schema"])
def test_observers_are_opt_in_independent_and_closed(request_event, monkeypatch, capsys, issue):
    import fiscal_residue_map as mapping
    import fiscal_word_cells as word
    import fiscal_html_cells as html
    import fiscal_pdf_fields as pdf

    main = _report(mapping)
    assert mapping.complete(main)
    sources, inputs, current, groups = object(), {"html": b"PRIVATE"}, [], {}
    calls = []

    def mapper(*args, inspect_groups):
        if issue == "map":
            return dict(status="held_evidence", unexpected="PRIVATE")
        if issue != "missing":
            inspect_groups(current, groups, main)
        return main

    def callback(reader):
        def read(source, selected, rows, prior):
            calls.append(reader)
            assert source is (inputs if reader is html else sources)
            assert selected is current and rows is groups and prior is main
            if reader is word:
                if issue == "raise":
                    raise SystemExit("PRIVATE")
                if issue == "held":
                    return {"status": "held_population", "raw": "PRIVATE"}
                if issue == "malformed":
                    return "PRIVATE"
                return dict(word.FIXED, status="partial" if issue == "partial" else "compared",
                            evidence={"pooled": 0, "same_text": 98})
            if reader is html:
                return dict(html.FIXED, status="compared",
                            all_rows="PRIVATE" if issue == "secret" else "literal", prior_short_class="review")
            if reader is pdf:
                return dict(pdf.FIXED, status="compared", evidence=pdf._evidence(19),
                            literal_support="PRIVATE" if issue == "invalid" else None,
                            **({"raw": "PRIVATE"} if issue == "schema" else {}))
            raise ValueError("Unexpected reader")
        return read

    monkeypatch.setattr(mapping, "review", mapper)
    for reader in word, html, pdf:
        monkeypatch.setattr(reader, "run", callback(reader))
    blocked = runner._residue_map(request_event(ALL), None, current, [], [], ["blocked"] if issue == "prior" else [],
                                  store=sources, html_inputs=inputs)
    out, err = capsys.readouterr()
    assert "PRIVATE" not in out and not err
    assert calls == ([] if issue in {"map", "prior", "missing"} else [word, html, pdf])
    assert out.count("Fiscal residue map") == 1
    if issue in {"map", "prior"}:
        assert blocked == ["residue-map"] and "cells" not in out and "PDF fields" not in out
        return
    assert out.count("Word cells") == out.count("HTML cells") == out.count("PDF fields") == 1
    assert blocked == ({"none": [], "secret": ["html-cells"], "invalid": ["pdf-fields"],
                        "schema": ["pdf-fields"], "missing": ["word-cells", "html-cells", "pdf-fields"]}
                       .get(issue, ["word-cells"]))
    assert ("partial" in out) == (issue == "partial")


@pytest.mark.parametrize("markers", [(), ("[pdf-fields]",), ("[word-cells]", "[html-cells]"), runner._FIELD_READERS])
def test_precise_reader_allowlist(request_event, markers):
    message = request_event(" ".join(("[residue-map]", *markers)))
    jobs = runner._field_results(runner._readback_markers(message), None, None)
    assert tuple(reader.MARKER for _, reader, _ in jobs) == markers
