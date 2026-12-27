"""Check the scope and threshold of Vibo's private replay."""
from hashlib import sha256
from pathlib import Path


def test_vibo_replay_bound_page_and_pdf(monkeypatch, tmp_path, capsys):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import check_vibo_observation as check

    page, original = check.vibo.PINS["applicant"]
    data = b"synthetic pdf"
    monkeypatch.setitem(check.vibo.PINS, "applicant", (page, (original[0], sha256(data).hexdigest(), len(data))))
    profile = dict(physical_rows=17, header_rows=2, application_review=dict(
        threshold_met=True, header_verified=True, exact_candidate_rows=13, candidate_keys=12,
        held_or_repeated_rows=2, blank_agreement_rows=1))
    monkeypatch.setattr(check.vibo, "document_profile", lambda raw, role: profile)
    first, second = tmp_path / "private.html", tmp_path / "private.pdf"
    html = f'<h1>Elenco aziende richiedenti iscrizione</h1><a href="{original[0]}">Link</a>'.encode()
    monkeypatch.setattr(check, "LANDING", (sha256(html).hexdigest(), len(html)))
    first.write_bytes(html)
    second.write_bytes(data)
    assert check.main([first, second, "12"]) == 0
    assert capsys.readouterr().out == "vibo-valentia applicant candidate_keys 12\n"
    for args in ([first, second, "13"], [second, first], [first, tmp_path / "missing.pdf"]):
        assert check.main(args) == 1
        output = capsys.readouterr()
        assert not output.out and output.err == "Vibo application review unavailable or mismatched\n"
    profile["physical_rows"] += 1
    assert check.main([first, second]) == 1
