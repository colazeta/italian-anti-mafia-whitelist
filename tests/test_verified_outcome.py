"""Only a verified change in public evidence counts as a registry update."""
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
from urllib.parse import urlparse

import pytest

from test_public_history import fixture_registry, reconcile
from white_list_archive.publishing import public_snapshot
from test_reviewed_publication_isolation import script

verified_outcome = script("verified_outcome")


def snapshot(registry, *, tag="old", mapped=False, alias="spezia"):
    published = {row["authority_key"] for row in registry["records"]}
    rows = [{"authority_key": "fixture", "mapped": True, "published": True},
            {"authority_key": alias, "mapped": mapped, "published": "la-spezia" in published}]
    directory = dict(meta=dict(authority_count=2, mapped_count=1 + mapped, published_count=len(published)),
                     prefectures=rows)
    bodies = {name: name.encode() for name in public_snapshot.FILES}
    bodies["registry.json"] = json.dumps(registry).encode()
    bodies["prefectures.json"] = json.dumps(directory).encode()
    manifest = dict(schema_version=1, repository=public_snapshot.REPOSITORY, release_tag="public-data-" + tag,
                    files={k: dict(bytes=len(v), sha256=hashlib.sha256(v).hexdigest()) for k, v in bodies.items()})
    return manifest, bodies


def measure(monkeypatch, old, new, *, corrupt_previous=False):
    calls = []

    def download(url, limit):
        calls.append(url)
        name = urlparse(url).path.split("/")[-1]
        if url.startswith(public_snapshot.PAGES_URL):
            return new[1][name]
        assert "/releases/download/public-data-old/" in url and name.endswith(".gz")
        return gzip.compress(b"tampered" if corrupt_previous else old[1][name[:-3]])

    monkeypatch.setattr(public_snapshot, "download", download)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for name, body in new[1].items():
            (root/name).write_bytes(body)
        comparison = verified_outcome.compare(old[0], new[0], root)
    assert "registry_publication" not in comparison and "live_files_verified" not in comparison
    result = verified_outcome.confirm(comparison, new[0])
    assert result["live_files_verified"] == new[0]["files"]
    assert sum(url.startswith(public_snapshot.PAGES_URL) for url in calls) == 5
    assert "Synthetic company" not in json.dumps(result) and "example.test" not in json.dumps(result)
    return result, calls


def test_recheck_and_new_tag_do_not_count_or_redownload(monkeypatch):
    before = snapshot(fixture_registry())
    for after in (before, snapshot(fixture_registry(), tag="new")):
        result, calls = measure(monkeypatch, before, after)
        assert result["state"] == "no_publication_delta" and len(calls) == 5


def test_directory_change_and_aliases_do_not_inflate_coverage(monkeypatch):
    before = snapshot(fixture_registry())
    after = snapshot(fixture_registry(), tag="new", mapped=True, alias="la-spezia")
    result, calls = measure(monkeypatch, before, after)
    assert result["state"] == "directory_only" and not result["registry_publication"]
    assert result["mapped_added"] == ["la-spezia"] and not result["roster_changed"]
    assert result["published_added"] == [] and result["after"]["published"] == 1
    assert len(calls) == 6 and calls[0].endswith("prefectures.json.gz")


def test_parser_order_check_time_and_wrapper_changes_do_not_count(monkeypatch):
    changed = fixture_registry(sha="b" * 64, parser="2")
    changed["records"].reverse()
    changed["records"][0]["source_fields"] = {"physical_locator": "p10:r14"}
    changed["meta"]["sources"][0]["document_checked_at"] = "2026-12-01T10:00:00Z"
    result, _ = measure(monkeypatch, snapshot(fixture_registry()), snapshot(changed, tag="new"))
    assert not result["registry_publication"] and result["source_changes"] == {}


@pytest.mark.parametrize("day,statuses,expected", [
    ("2026-06-01", ("listed", "listed"), "observations_updated"),
    ("2026-06-15", ("pending", "listed"), "newer_edition_same_observations"),
    ("2026-05-01", ("listed", "listed"), "date_regressed"),
])
def test_refresh_same_counts_and_backdating(monkeypatch, day, statuses, expected):
    new = snapshot(fixture_registry(day, "b" * 64, statuses), tag="new")
    result, _ = measure(monkeypatch, snapshot(fixture_registry()), new)
    change = result["source_changes"]["fixture-combined"]
    assert change["kind"] == expected and change["before_count"] == change["after_count"] == 2
    assert result["registry_publication"] == (expected != "date_regressed")
    assert result["source_regressions"] == (["fixture-combined"] if expected == "date_regressed" else [])


def test_added_or_lost_sources_and_authorities(monkeypatch):
    base = fixture_registry()["records"]
    extra = deepcopy(base[0])
    extra.update(record_locator="extra:1", authority_key="la-spezia",
                 source_key="extra-combined", register_key="extra-register")
    old, new = snapshot(reconcile(base)), snapshot(reconcile(base + [extra]), tag="new", mapped=True, alias="la-spezia")
    result, _ = measure(monkeypatch, old, new)
    assert result["registry_publication"] and result["published_added"] == ["la-spezia"]
    assert result["after"]["source_presences"] == 3
    new[0]["release_tag"], old[0]["release_tag"] = "public-data-old", "public-data-new"
    loss, _ = measure(monkeypatch, new, old)
    assert loss["state"] == "regression" and loss["published_lost"] == ["la-spezia"]


def test_corrupt_previous_asset_or_incomplete_live_receipt_never_counts(monkeypatch):
    old = snapshot(fixture_registry())
    new = snapshot(fixture_registry(), tag="new", mapped=True)
    with pytest.raises(ValueError, match="integrity"):
        measure(monkeypatch, old, new, corrupt_previous=True)
    monkeypatch.setattr(public_snapshot, "verify_live", lambda *a, **k: {"live_files_verified": {}})
    with pytest.raises(ValueError, match="Incomplete"):
        measure(monkeypatch, old, new)


def test_prepared_comparison_must_match_every_selected_byte_and_deploy_job(tmp_path, monkeypatch, capsys):
    selected, bodies = snapshot(fixture_registry())
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(selected))
    args = ["--manifest", str(manifest), "--previous", str(manifest), "--prepare-from", str(tmp_path)]
    target = tmp_path / "githuboutput"
    monkeypatch.setenv("GITHUB_OUTPUT", str(target))
    for name, body in bodies.items():
        (tmp_path/name).write_bytes(body)
    (tmp_path/"registry.csv").write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="integrity"):
        verified_outcome.main(args)
    assert not target.exists()
    (tmp_path/"registry.csv").write_bytes(bodies["registry.csv"])
    verified_outcome.main(args)
    assert not capsys.readouterr().out
    prepared = target.read_text().removeprefix("comparison=")
    monkeypatch.setenv("PREPARED_COMPARISON", prepared)
    with pytest.raises(ValueError, match="Mismatched"):
        verified_outcome.confirm(json.loads(prepared), {**selected, "release_tag": "public-data-other"})
    monkeypatch.setattr(public_snapshot, "download", lambda url, limit: bodies[urlparse(url).path.split("/")[-1]])
    verified_outcome.main(["--confirm-prepared", "--manifest", str(manifest)])
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["state"] == "no_publication_delta"
    assert receipt["live_files_verified"] == selected["files"]


def test_regressive_comparison_stops_before_upload(tmp_path, monkeypatch):
    before, previous_files = snapshot(fixture_registry(), mapped=True)
    after, files = snapshot(fixture_registry(), tag="second")
    for name, body in files.items():
        (tmp_path/name).write_bytes(body)
    for name, selector in (("before", before), ("after", after)):
        (tmp_path/name).write_text(json.dumps(selector))
    monkeypatch.setattr(public_snapshot, "download", lambda url, limit: gzip.compress(previous_files["prefectures.json"]))
    with pytest.raises(SystemExit, match="regressed before upload"):
        verified_outcome.main(["--previous", str(tmp_path/"before"), "--manifest", str(tmp_path/"after"),
                               "--prepare-from", str(tmp_path)])


def test_selector_pr_reproduces_review_and_exact_commit(tmp_path, monkeypatch):
    from test_publication_handoff import fixture, _manifest
    from white_list_archive.publishing import publication_handoff as handoff
    import subprocess

    args = fixture()
    proof, files = handoff.prepare_proposal(**args)
    directory = tmp_path / "assets"
    directory.mkdir()
    monkeypatch.chdir(tmp_path)

    def write(path, body):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")

    write("data/publication/multi_prefecture_pilot.json", json.dumps(args["config"]))
    write(handoff.INTENT, json.dumps(args["intent"]))
    write(args["intent"]["review_document"], "Reviewed fixture only")
    for path, body in files.items():
        write(path, body)
    _, bodies = _manifest(json.loads(args["candidate_bytes"]), args["candidate_manifest"]["release_tag"])
    for name, body in bodies.items():
        (directory / name).write_bytes(body)

    changes = list(files)

    def git(command, **kwargs):
        if command[1] == "diff":
            assert command[-3:] == ["a"*40, "HEAD", "--"]
            return "\n".join(changes)
        assert command == ["git", "show", "a"*40 + ":" + handoff.MONITORING]
        return json.dumps(args["monitoring"]).encode()

    def restore(manifest, target):
        assert manifest == args["selected_manifest"]
        (target / "registry.json").write_bytes(args["selected_bytes"])

    monkeypatch.setattr(subprocess, "check_output", git)
    monkeypatch.setattr(public_snapshot, "restore", restore)
    repo = {"full_name": public_snapshot.REPOSITORY}
    pr = dict(draft=False, base=dict(sha="a"*40, repo=repo, ref="main"),
              head=dict(sha="b"*40, repo=repo, ref=proof["branch"]))

    def verify(event=pr):
        return verified_outcome.selector_check(event, "a"*40, args["selected_manifest"],
                                               args["candidate_manifest"], directory)

    assert verify() == dict(selector_pr_verified="b"*40, base="a"*40,
                            release_tag="public-data-new", proposal_identity=proof["proposal_identity"],
                            publications=0, approval_granted=False)
    for wrong in (dict(pr, draft=True), dict(pr, head=dict(pr["head"], repo={"full_name": "other/repo"})),
                  dict(pr, base=dict(pr["base"], sha="c"*40)),
                  dict(pr, head=dict(pr["head"], ref="release/select-validated-" + "0"*24))):
        with pytest.raises(ValueError):
            verify(wrong)
    changes.append("data/another.json")
    with pytest.raises(ValueError, match="files"):
        verify()
    changes.pop()
    for path, body in files.items():
        write(path, body + " ")
        with pytest.raises(ValueError, match="differs"):
            verify()
        write(path, body)
    (directory / "history.json").write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="integrity"):
        verify()


def test_selector_workflow_rechecks_ready_transition():
    """Draft refusal must be followed by a fresh check when marked ready."""
    workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/public-pages.yml").read_text(encoding="utf-8")
    assert "  pull_request:\n    types: [opened, synchronize, reopened, ready_for_review]\n    paths:\n" in workflow
    assert "github.event_name == 'pull_request' && startsWith(github.head_ref, 'release/select-validated-')" in workflow
