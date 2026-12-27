from pathlib import Path
import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_replay
    return depth_replay


def test_independent_receipts(check):
    proof = [cid for key in check.SIZES for _, cid, _ in check.receipts(key)]
    assert len(set(proof)) == len(proof) == 166
    assert check.bundle([b"x", b"yz"]) != check.bundle([b"xy", b"z"])
    assert check.bundle([b"x", b"y"]) != check.bundle([b"y", b"x"])


def test_order_and_identity(check, monkeypatch):
    urls = [check.tables._hash(str(i).encode()) for i in range(6)]
    parts = [b"a", b"b", b"c"] * 2
    monkeypatch.setattr(check.tables, "survey", lambda key, get: [get(str(i)) for i in range(6)])
    check.verify_order("sondrio", parts, urls)
    with pytest.raises(ValueError):
        check.verify_order("sondrio", parts, urls[::-1])
    with pytest.raises(ValueError):
        check.verify_order("sondrio", [*parts[:-1], b"d"], urls)


@pytest.mark.parametrize("error", ["pin", "date", "bytes", "digest", "redirect"])
def test_failed_readback_never_accepted(check, monkeypatch, tmp_path, error):
    manifest = dict(resource_url="a", resolved_url="a", byte_size=1, captured_at="2026-12-26",
                    sha256=check.tables._hash(b"x"))
    receipt = {"catalogue_record_sha256": "proof"}
    if error == "pin":
        receipt["catalogue_record_sha256"] = ""
    if error == "date":
        manifest["captured_at"] = "2026-12-25"
    if error == "bytes":
        manifest["byte_size"] = 2
    if error == "digest":
        manifest["sha256"] = "wrong"
    if error == "redirect":
        manifest["resolved_url"] = "b"
    monkeypatch.setattr(check, "load_catalogued_capture", lambda *a, **k: (manifest, receipt))
    store = type("Store", (), {"read_verified": lambda self, m: b"x"})()
    with pytest.raises(ValueError):
        check.restore(store, tmp_path, (0, ("source", "id", "proof")))
    assert not list(tmp_path.iterdir())


def test_boundary(check, monkeypatch, capsys):
    candidate = dict(listed_rows=40, listed=25, listed_sha256="b" * 64, private="excluded")
    assert "private" not in check.safe("varese", candidate)
    for count in (9, False, 41):
        with pytest.raises(ValueError):
            check.safe("varese", dict(candidate, listed=count))
    with pytest.raises(KeyError):
        check.safe("salerno", candidate)

    def fail(*args):
        print("PRIVATE")
        raise ValueError("PRIVATE")

    monkeypatch.setattr(check, "run", fail)
    assert check.main(["sondrio"]) == 1
    out, err = capsys.readouterr()
    assert "PRIVATE" not in out + err and "blocked" in out
