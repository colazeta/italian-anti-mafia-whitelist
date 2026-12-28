"""Simulate an explicit decision on fabricated company records, without publication."""
from copy import deepcopy
import json
from pathlib import Path
from urllib.error import HTTPError

import pytest

from white_list_archive.publishing import companies, documentary_depth as depth
from white_list_archive.publishing.official_names import parse
from white_list_archive.publishing.public_artifact import index_summary


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import company_index
    import savona_supplement
    return company_index, savona_supplement


def test_no_decision_no_release(modules, tmp_path):
    ci, delivery = modules
    assert delivery.load(tmp_path, {}) is None
    (tmp_path / "supplements").mkdir()
    (tmp_path / "supplements" / (delivery.STEM + ".md")).write_bytes(b"test")
    with pytest.raises(ValueError, match="Incomplete"):
        delivery.load(tmp_path, ci.reviews())


@pytest.fixture
def decision(modules, tmp_path, monkeypatch):
    ci, delivery = modules
    groups = []
    for key in sorted(depth.SAVONA_COUNTS):
        source = depth.savona_source(key)
        groups.append(dict(key=key, authority="savona", date=depth.SAVONA_DAY,
                           register=source["register_key"], label=source["authority_name"],
                           url=source["source_url"], population=source["population_scope"],
                           total=source["presences"], rows=[]))
    rows = groups[1]["rows"]
    for i in range(134):
        code = next(f"{1234567800+i}{digit}" for digit in range(10)
                    if companies.valid_number(f"{1234567800+i}{digit}"))
        rows.append(dict(name="" if i < 51 else "ENERGIA ITALIA SRL", form="SRL",
                         identifier=code, status="listed", listed="", expiry="", application="", sections=[]))
    rows.sort(key=companies.encode)
    published = dict(schema_version=1, series=groups)
    candidate = deepcopy(published)
    changes = []
    for row in candidate["series"][1]["rows"]:
        if not row["name"]:
            row.update(parse("ESEMPIO RISERVATO SRL", companies.FORMS))
            changes.append(["savona-listed", depth.SAVONA_DAY, row])
    candidate["series"][1]["rows"].sort(key=companies.encode)
    selection = dict(total=466, authorities=1, series=[depth.savona_source(g["key"]) for g in groups])
    minimal = dict(corporate=134, minimal=332, series={
        "savona-listed": dict(date=depth.SAVONA_DAY, cells={"withheld": 303}),
        "savona-applicants": dict(date=depth.SAVONA_DAY, cells={"documented_request": 29})})
    for key, obj in (("SELECTION", selection), ("INDEX", published), ("PROPOSAL", sorted(changes, key=companies.encode)),
                     ("MINIMAL", minimal)):
        raw = companies.encode(obj)
        monkeypatch.setattr(delivery.national, key, (len(raw), companies.digest(raw)))
    pin = index_summary(candidate)
    base = index_summary(published)["sha256"]
    monkeypatch.setattr(depth, "SAVONA_INDEX_SHA", base)
    path = tmp_path / "supplements" / (delivery.STEM + ".json")
    path.parent.mkdir()
    receipt = tmp_path / "review_receipts" / path.name
    receipt.parent.mkdir()
    receipt.write_bytes(b"{}")
    url = delivery.REPO + "/actions/runs/10/job/20"
    note = (url + " " + "a"*40 + " " + pin["sha256"]).encode()
    path.with_suffix(".md").write_bytes(note)
    config = dict(decision="company_index_and_github_copy_only", proof_url=url, proof_revision="a"*40,
                  review_sha256=companies.digest(note), original_sha256=base, trial_sha256=depth.SAVONA_TRIAL,
                  proof_attempt=1, savona_national_review=dict(
                      proposal_sha256=delivery.national.PROPOSAL[1], baseline_sha256=base,
                      selection_sha256=delivery.national.SELECTION[1], minimal_sha256=delivery.national.MINIMAL[1],
                      approvals=0, publications=0, code_overlaps=0, restored=51, names_before=83, presences=466,
                      minimal=332, series_checked=2, savona_candidate=pin, national_candidate=pin))
    path.write_bytes(companies.encode(config))
    monkeypatch.setattr(delivery, "AUTHORIZED", companies.digest(path.read_bytes()))
    pins = {base: (ci.TRIALS / path.name, dict(trial_sha256=depth.SAVONA_TRIAL))}
    return pins, path, published, selection, companies.encode(minimal), companies.encode(candidate)


@pytest.mark.parametrize("key", ["decision", "proof_url", "proof_revision", "review_sha256", "original_sha256",
                                 "trial_sha256", "proposal_sha256", "baseline_sha256", "receipt"])
def test_decision_is_instance_specific(modules, decision, key, tmp_path):
    _, delivery = modules
    pins, path, *_ = decision
    config = json.loads(path.read_bytes())
    if key == "receipt":
        (tmp_path / "review_receipts" / path.name).unlink()
    else:
        target = config if key in config else config["savona_national_review"]
        target[key] = "changed"
        path.write_bytes(companies.encode(config))
    with pytest.raises(ValueError, match="Savona"):
        delivery.load(tmp_path, pins)


def test_distribution_and_reuse(modules, decision, tmp_path, monkeypatch):
    ci, delivery = modules
    pins, _, base, national, minimal, body = decision
    item = delivery.load(tmp_path, pins)
    monkeypatch.setattr(ci, "read_release", lambda url, size: body)
    assert item.prepare(tmp_path / "out") == 0
    assert not (tmp_path / "out").exists()
    assert companies.encode(item.apply(base, national, minimal, False)) == body
    assert index_summary(base)["names"] == 83
    with pytest.raises(ValueError):
        item.apply(base, dict(national, total=467), minimal, False)
    with pytest.raises(ValueError):
        item.apply(base, national, minimal + b" ", False)
    with pytest.raises(ValueError):
        item.apply(json.loads(body), national, minimal, False)
    with pytest.raises(ValueError):
        item.checked(body + b" ")
    item.result = dict(item.result, names=0)
    with pytest.raises(ValueError, match="national delivery"):
        item.apply(base, national, minimal, False)


def test_preview_is_not_a_release(modules, decision, tmp_path, monkeypatch, capsys):
    ci, delivery = modules
    pins, _, base, national, minimal, body = decision
    item = delivery.load(tmp_path, pins)

    def missing(*_):
        raise HTTPError("x", 404, "absent", {}, None)

    def rejected():
        print("PRIVATE")
        raise ValueError("PRIVATE")

    monkeypatch.setattr(ci, "read_release", missing)
    assert item.apply(base, national, minimal, True) is base
    with pytest.raises(HTTPError):
        item.apply(base, national, minimal, False)
    monkeypatch.setattr(item, "_replay", rejected)
    output = tmp_path / "out"
    with pytest.raises(ValueError, match="Protected Savona"):
        item.prepare(output)
    assert not output.exists() and capsys.readouterr() == ("", "")
    monkeypatch.setattr(item, "_replay", lambda: body)
    assert item.prepare(output) == 1
    assert (output / (item.sha + ".json")).read_bytes() == body


def test_replay_to_verified_retention(modules, decision, monkeypatch, tmp_path, capsys):
    import company_review
    import replay_companies

    ci, delivery = modules
    pins, _, base, national, minimal, body = decision
    item = delivery.load(tmp_path, pins)
    records = [dict(name="ESEMPIO RISERVATO SRL", source_key="savona-listed", reference_date=depth.SAVONA_DAY,
                    identifier_field_raw=r["identifier"], identifiers=[r["identifier"]], source_status="listed")
               for r in base["series"][1]["rows"] if not r["name"]]
    monkeypatch.setattr(replay_companies, "_verified_pair", lambda *_: (dict(records=records), deepcopy(base)))
    monkeypatch.setattr(company_review, "at_revision", lambda *_: None)
    pages = {"presenze.json": companies.encode(national), "minime.json": minimal, "companies.json": companies.encode(base)}
    monkeypatch.setattr(delivery.presences, "exports", lambda _: pages)
    monkeypatch.setattr(delivery.national, "_read", lambda name, pin: pages[name])
    retained = []

    def read(url, size):
        assert item.sha in url and size == len(body)
        if retained:
            return body
        raise HTTPError("x", 404, "absent", {}, None)

    def simulate_release(args, **kwargs):
        assert args[:4] == ["gh", "release", "create", "companies-" + item.sha]
        assert Path(args[4]).read_bytes() == body
        retained.append(item.sha)

    monkeypatch.setattr(ci, "read_release", read)
    monkeypatch.setattr(ci, "ROOT", tmp_path)
    monkeypatch.setattr(ci, "reviews", lambda: pins)
    monkeypatch.setenv("GITHUB_SHA", "b"*40)
    monkeypatch.setattr(ci.subprocess, "run", simulate_release)
    output = tmp_path / "out"
    assert item.prepare(output) == 1
    assert [p.name for p in output.iterdir()] == [item.sha + ".json"]
    ci.retain(output)
    ci.retain(output)
    assert retained == [item.sha]
    assert item.prepare(output) == 0
    assert capsys.readouterr() == ("", "")


def test_retention_rejects_changed_selection_before_remote_access(modules, decision, monkeypatch, tmp_path):
    ci, delivery = modules
    pins, _, _, selection, _, body = decision
    output = tmp_path / "out"
    output.mkdir()
    (output / (companies.digest(body) + ".json")).write_bytes(body)
    monkeypatch.setattr(ci, "ROOT", tmp_path)
    monkeypatch.setattr(ci, "reviews", lambda: pins)
    monkeypatch.setattr(delivery.presences, "exports",
                        lambda _: {"presenze.json": companies.encode(dict(selection, total=467))})
    monkeypatch.setattr(ci, "read_release", lambda *_: pytest.fail("unexpected release read"))
    monkeypatch.setattr(ci.subprocess, "run", lambda *_a, **_kw: pytest.fail("unexpected release write"))
    with pytest.raises(ValueError, match="Savona national evidence changed"):
        ci.retain(output)


def test_tampering_is_not_hidden_by_rehashing(modules, decision, tmp_path):
    _, delivery = modules
    pins, *_, body = decision
    item = delivery.load(tmp_path, pins)
    changed = json.loads(body)
    row = next(r for r in changed["series"][1]["rows"] if "source_name" not in r)
    row["status"] = "renewal_update_in_progress"
    item.local = index_summary(changed)
    item.sha = item.local["sha256"]
    with pytest.raises(ValueError, match="preimage"):
        item.checked(companies.encode(changed))


def test_decision_is_bound_to_the_logged_job_and_old_copy(modules):
    ci, delivery = modules
    pins = ci.reviews()
    item = ci.savona_supplement(pins)
    original = pins[depth.SAVONA_INDEX_SHA][1]["corporate_projection"]
    assert item.revision == "1ea86f89af54bc7fde24bead32d8cac4703cf85e"
    assert item.sha == "5c4262cd4382157bcc3d45b3348f3fe3b0f0561de5fa50258bfdcde023cf1bf0"
    assert item.sha not in pins
    assert (original["bytes"], original["names"]) == (19759, 83)
    assert item.local == dict(original, names=134, bytes=25872, sha256=item.sha)
    assert item.result["sha256"] == "9979542168bc86255434b5813adc9afc1db81d6de8840666e505d1a68847f8fc"
    assert item.result["bytes"] == 22238078
    assert item.report["series_checked"] == 188
    assert len(item.selection()["series"]) == 188
    assert item.result["names"] == item.report["names_before"] + 51 == 79708
    assert item.report["presences"] == item.result["corporate"] + item.report["minimal"] == 85088
    assert item.report["approvals"] == item.report["publications"] == item.report["code_overlaps"] == 0


def test_reused_original_still_triggers_new_derivative(modules, decision, monkeypatch, tmp_path):
    ci, delivery = modules
    import verify_company_review_receipts as receipts
    pins, _, _, _, _, body = decision
    called = []
    output = {}
    monkeypatch.setattr(ci, "ROOT", tmp_path)
    monkeypatch.setattr(ci, "reviews", lambda: pins)
    monkeypatch.setattr(ci, "output", lambda k, v: output.update({k: v}))
    monkeypatch.setattr(ci, "fetch", lambda sha, _: called.append(("reused", sha)))
    monkeypatch.setattr(receipts, "verify", lambda path: called.append(("verified", path.name)))
    for fn in ("prepare_extra", "prepare_salerno", "prepare_documentary"):
        monkeypatch.setattr(ci, fn, lambda _: 0)

    def missing(url, size):
        assert companies.digest(body) in url and size == len(body)
        raise HTTPError("x", 404, "absent", {}, None)

    monkeypatch.setattr(ci, "read_release", missing)
    monkeypatch.setattr(delivery.Supplement, "_replay", lambda self: body)
    ci.probe()
    assert output == {"missing": True}
    directory = tmp_path / "out"
    ci.prepare(directory, include_extra=True)
    assert output["generated"] == 1
    assert [p.name for p in directory.iterdir()] == [companies.digest(body) + ".json"]
    assert called == [("reused", depth.SAVONA_INDEX_SHA), ("verified", delivery.STEM + ".json"),
                      ("reused", depth.SAVONA_INDEX_SHA)]


def test_supplement_only_diff_triggers_original_receipt(modules, monkeypatch):
    ci, delivery = modules
    import verify_company_review_receipts as receipts
    from types import SimpleNamespace
    path = ci.ROOT / "supplements" / (delivery.STEM + ".md")
    monkeypatch.setattr(receipts.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0))
    monkeypatch.setattr(receipts.subprocess, "check_output", lambda *a, **k: str(path).encode() + b"\0")
    assert receipts.affected_receipts("a"*40) == [ci.ROOT / "review_receipts" / (delivery.STEM + ".json")]
