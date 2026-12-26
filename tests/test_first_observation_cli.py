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
