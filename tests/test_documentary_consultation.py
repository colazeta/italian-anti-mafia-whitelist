"""Only synthetic corporate names. No individual row from the reviewed scope."""
import gzip
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

from white_list_archive.publishing import access_audit, companies, consultation as view, presences

with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
    import company_index as ci


def test_exact_decision_and_selection():
    assert view.authorised()
    assert companies.digest(presences.exports("data/publication")["presenze.json"]) == view.NATIONAL


def sign_fixture(tmp_path, monkeypatch):
    file = tmp_path / "synthetic.md"
    file.write_text(" ".join((view.RECEIPT, view.NATIONAL, view.INDEX, view.BASE)))
    monkeypatch.setattr(view, "REVIEW", file)
    monkeypatch.setattr(view, "REVIEW_SHA", companies.digest(file.read_bytes()))


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    # One repeated literal, one escaped ampersand, two roles and a distinct authority.
    original = json.loads(presences.exports("data/publication")["presenze.json"])
    amounts = {"mantova-listed-observed-20261226": 21, "latina-observed-20261225": 22}
    selected = [s for s in original["series"] if s["source_key"] in amounts]
    total = sum(s["presences"] for s in selected)
    national = dict(original, series=selected, total=total, authorities=2)
    index = dict(schema_version=1, series=[])
    base = dict(schema_version=1, corporate=0, minimal=total, series={})
    rows = []
    for source in selected:
        key = source["source_key"]
        base["series"][key] = dict(date=source["reference_date"],
            cells={view.ROLES[source["population_scope"]]: source["presences"]})
        for i in range(amounts[key]):
            name = "AMBIENTE & SERVIZI S.R.L." if i % 2 else "COSTRUZIONI TEST S.R.L."
            rows.append(dict(view._origin(source), name=name))
    raw = presences.encode(dict(schema_version=1, observations=sorted(rows, key=presences.encode)))
    for attr, value in (("NATIONAL", national), ("BASE", base), ("INDEX", index)):
        monkeypatch.setattr(view, attr, presences.fingerprint(value))
    monkeypatch.setattr(view, "RECEIPT", companies.digest(raw))
    monkeypatch.setattr(view, "COUNT", len(rows))
    monkeypatch.setattr(view, "SIZE", len(raw))
    sign_fixture(tmp_path, monkeypatch)
    pages = view.project(raw, national, companies.corporate_name)
    target = tmp_path / "data" / "consultazione"
    target.mkdir(parents=True)
    for k, body in pages.items():
        (target / (k+".html")).write_bytes(body)
    prior = presences.encode(base)
    updated = json.loads(view.local(tmp_path, national, prior, view.INDEX, companies.corporate_name, required=True))
    return raw, national, index, prior, updated, pages


def test_reversible_delivery_and_complete_readback(prepared, tmp_path, monkeypatch):
    raw, national, index, base, minimal, pages = prepared
    assert raw not in pages.values() and len(pages) == 2
    for body in pages.values():
        assert b'<meta name="robots" content="noindex,nofollow,noarchive,nosnippet">' in body
        assert b"AMBIENTE &amp; SERVIZI" in body and b"<script" not in body
        assert b"identifier" not in body and b"status" not in body
    assert b"AMBIENTE" not in presences.encode(minimal)
    assert minimal["corporate"] == 43 and minimal["minimal"] == national["total"] - 43
    counts, records = access_audit.partition(national, index, minimal)
    assert counts["corporate"] == 43 and sorted(r[-2] for r in records) == [21, 22]
    assert access_audit.partition(national, index, json.loads(base))[0]["corporate"] == 0
    assert view.online(national, minimal, view.INDEX, companies.corporate_name, lambda name, size: (tmp_path/name).read_bytes()) == base
    with pytest.raises(ValueError):
        view.online(national, minimal, view.INDEX, companies.corporate_name, lambda name, size: b'<h2>fake</h2>')
    monkeypatch.setattr(view, "ACTIVE", False)
    with pytest.raises(ValueError):
        view.local(tmp_path, national, base, view.INDEX, companies.corporate_name)


@pytest.mark.parametrize("drift", ["field", "role", "day", "url", "extra", "name", "unknown", "omitted", "small",
                                   "missing", "tag", "withdrawal", "link", "balance", "index", "selection", "baseline"])
def test_hold_every_page_on_any_drift(prepared, tmp_path, monkeypatch, drift):
    raw, national, index, base, minimal, pages = prepared
    directory = tmp_path / "data" / view.FOLDER
    path = directory / (next(iter(pages)) + ".html")
    proposal = json.loads(raw)
    row = proposal["observations"][0]
    if drift in {"field", "role", "day", "url", "extra", "name", "unknown", "omitted", "small"}:
        if drift == "field":
            row["identifier"] = ""
        elif drift == "role":
            row["role"] = "applicant" if row["role"] == "listed" else "listed"
        elif drift == "day":
            row["observed_on"] = "2026-12-14"
        elif drift == "url":
            row["source_url"] = "https://example.org"
        elif drift == "name":
            row["name"] = "COSTRUZIONI <script>"
        elif drift == "unknown":
            row["authority"] = "X"
        elif drift == "extra":
            proposal["observations"].append(row)
        elif drift == "omitted":
            proposal["observations"].pop()
        else:
            proposal["observations"][:18] = [proposal["observations"][-1]] * 18
        proposal["observations"].sort(key=presences.encode)
        modified = presences.encode(proposal)
        with pytest.raises(ValueError):
            view.project(modified, national, companies.corporate_name)
        # Even with a new receipt the ordinary structural checks must still hold.
        monkeypatch.setattr(view, "RECEIPT", companies.digest(modified))
        monkeypatch.setattr(view, "SIZE", len(modified))
        sign_fixture(tmp_path, monkeypatch)
        with pytest.raises(ValueError):
            view.project(modified, national, companies.corporate_name)
        return
    if drift == "missing":
        path.unlink()
    elif drift == "tag":
        path.write_bytes(path.read_bytes() + b'<img src="//example.org/tracker">')
    elif drift == "withdrawal":
        monkeypatch.setattr(view, "REVIEW_SHA", "0"*64)
    elif drift == "link":
        (directory/"evil.html").symlink_to(path)
    elif drift == "balance":
        counts = minimal["consultation"]["counts"]
        first, second = counts
        counts[first] += 1
        counts[second] -= 1
        with pytest.raises(ValueError):
            access_audit.partition(national, index, minimal)
        return
    elif drift == "index":
        index["series"].append({})
    elif drift == "selection":
        national["series"][0]["reference_date"] = "2026-12-28"
    elif drift == "baseline":
        base += b" "
    with pytest.raises(ValueError):
        view.local(tmp_path, national, base, presences.fingerprint(index), companies.corporate_name, required=True)


def test_separated_handoff_preserves_ordinary_previews(tmp_path):
    base = b"original"
    assert view.local(tmp_path, {}, base, "", companies.corporate_name) == base
    with pytest.raises(ValueError):
        view.local(tmp_path, {}, base, "", companies.corporate_name, required=True)
    with pytest.raises(ValueError):
        ci.prepare_consultation(tmp_path / "out")


def test_protected_job_hands_off_only_reversible_html(prepared, tmp_path, monkeypatch, capsys):
    with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
        import replay_companies as replay
    raw, national, _, _, _, pages = prepared
    sha = "a"*40
    for key, value in dict(GITHUB_REPOSITORY=ci.snapshot.REPOSITORY, GITHUB_JOB="prepare-companies",
                           GITHUB_EVENT_NAME="push", GITHUB_REF="refs/heads/main", GITHUB_SHA=sha).items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(ci.subprocess, "check_output", lambda *a, **k: (sha+"\n").encode()*2)
    monkeypatch.setattr(presences, "exports", lambda _: {"presenze.json": presences.encode(national)})
    monkeypatch.setattr(replay.StoreConfig, "from_env", lambda: None)
    monkeypatch.setattr(replay, "client_for", lambda _: None)
    monkeypatch.setattr(replay, "EvidenceStore", lambda *args: None)

    def private(_, key, limit):
        assert key == "history/v1/observations/" + view.RECEIPT + ".json.gz"
        print(raw)
        return gzip.compress(raw)

    monkeypatch.setattr(replay, "read_private", private)
    target = tmp_path / "out"
    ci.prepare_consultation(target)
    assert {q.name: q.read_bytes() for q in target.iterdir()} == {k+".html": v for k, v in pages.items()}
    monkeypatch.setattr(replay, "read_private", lambda *a: gzip.compress(raw + b" "))
    with pytest.raises(ValueError):
        ci.prepare_consultation(tmp_path / "drift")
    assert not (tmp_path / "drift").exists()
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    with pytest.raises(ValueError, match="Protected"):
        ci.prepare_consultation(tmp_path / "pr")
    output = capsys.readouterr()
    assert "AMBIENTE" not in output.out + output.err
    assert "COSTRUZIONI" not in output.out + output.err
