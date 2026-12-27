"""One private command, full verification by default and no partial success output."""
from hashlib import sha256
import sys

import pytest

from test_reviewed_publication_isolation import script
from white_list_archive.publishing import observations


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setitem(sys.modules, "fitz", None)
    monkeypatch.setattr(observations, "OBSERVATIONS", {
        "one": dict(file="one.doc", companion="pair.doc", count=19),
        "two": dict(file="two.pdf", count=10),
    })
    return script("check_first_observations")


def test_list_requires_no_files_or_extra_readers(cli, capsys):
    assert cli.main(["--list"]) == 0
    assert capsys.readouterr().out == "one one.doc pair.doc\ntwo two.pdf\n"
    assert cli.main(["--list", "--authority", "two"]) == 0
    assert capsys.readouterr().out == "two two.pdf\n"


@pytest.mark.parametrize("args", [[], ["--authority", "one"], ["--list", "--authority", "invalid"],
                                   ["--list", "--authority", "one", "--authority", "one"]])
def test_bad_arguments_are_closed(cli, args, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(args)
    assert exc.value.code == 2 and not capsys.readouterr().out


def test_default_checks_everything_and_selection_does_not_read_other_files(cli, monkeypatch, capsys):
    visited = []
    def count(path, meta):
        visited.append(path.name)
        return meta["count"]
    monkeypatch.setattr(cli, "count", count)
    assert cli.main(["private"]) == 0 and visited == ["one.doc", "two.pdf"]
    assert capsys.readouterr().out == "one 19\ntwo 10\n"
    visited.clear()
    assert cli.main(["--authority", "two", "private"]) == 0 and visited == ["two.pdf"]
    assert capsys.readouterr().out == "two 10\n"
    monkeypatch.setattr(cli, "count", lambda path, meta: 19)
    assert cli.main(["private"]) == 1
    output = capsys.readouterr()
    assert not output.out and output.err == "Verification failed: two\n"
    monkeypatch.setattr(cli, "count", lambda *a: (_ for _ in ()).throw(ValueError("private")))
    assert cli.main(["private"]) == 1
    assert capsys.readouterr().err == "Verification failed: one\n"


def test_replay_rejects_length_and_digest_before_starting_any_reader(cli, tmp_path):
    path = tmp_path / "source.pdf"
    meta = dict(byte_size=4, sha256=sha256(b"data").hexdigest())
    for raw in (b"data!", b"dat", b"diff"):
        path.write_bytes(raw)
        with pytest.raises(ValueError):
            cli.count(path, meta)


def test_dedicated_replays_bind_each_original_to_its_own_role_and_reader(monkeypatch, tmp_path):
    module = script("check_first_observations")
    selected = {meta["file"]: meta for meta in observations.OBSERVATIONS.values()
                if meta["file"] in module.REPLAYS}
    assert set(selected) == set(module.REPLAYS)
    for filename, (reader, role, field) in module.REPLAYS.items():
        check = script(reader)
        meta = selected[filename]
        assert (meta["role"], meta["date_field"], meta["observed_on"],
                meta["url"], meta["sha256"], meta["byte_size"]) == (
            role, field, check.OBSERVED, check.URL, check.DIGEST, check.SIZE)
        path = tmp_path / filename
        raw = b"synthetic"
        path.write_bytes(raw)
        monkeypatch.setitem(sys.modules, reader, check)
        monkeypatch.setattr(check, "DIGEST", sha256(raw).hexdigest())
        monkeypatch.setattr(check, "SIZE", len(raw))
        monkeypatch.setattr(check, "verify", lambda path, count: count)
        pin = dict(meta, byte_size=len(raw), sha256=check.DIGEST)
        assert module.count(path, pin) == meta["count"]
        with pytest.raises(ValueError):
            module.count(path, dict(pin, role="unknown"))


@pytest.mark.parametrize("key", ["salerno", "sondrio", "varese"])
def test_linked_groups_require_both_exact_originals(key, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from white_list_archive.publishing import presences

    module = script("check_first_observations")
    meta = observations.OBSERVATIONS[key].copy()
    a, b = b"first", b"second" if key == "varese" else b"first"
    path = tmp_path / meta["file"]
    path.write_bytes(a)
    pair = tmp_path / meta["companion"]
    pair.write_bytes(b)
    meta.update(sha256=sha256(a).hexdigest(), byte_size=len(a),
                companion_sha256=sha256(b).hexdigest(), companion_size=len(b))
    role, n, basis, digest = presences._LINKED_GROUPS[key]
    digest = digest if key == "varese" else meta["sha256"]
    monkeypatch.setitem(presences._LINKED_GROUPS, key, (role, n, basis, digest))
    calls = []

    def review(inputs):
        calls.append(inputs)
        return dict(count=n, sha256=digest)

    monkeypatch.setitem(sys.modules, "review_" + key, SimpleNamespace(review=review))
    assert module.count(path, meta) == n
    assert calls == ([[a]] if key == "salerno" else [[a, b]])
    for change in (dict(url="other"), dict(role="other"), dict(observed_on="2026-12-25"),
                   dict(companion="../other"), dict(companion_size=0), dict(companion_sha256="b"*64)):
        with pytest.raises(ValueError):
            module.count(path, {**meta, **change})
    pair.write_bytes(b + b"!")
    with pytest.raises(ValueError):
        module.count(path, meta)
    assert len(calls) == 1
