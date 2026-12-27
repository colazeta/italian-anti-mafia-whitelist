"""Completely synthetic archival HTML. No network or original documents."""
from hashlib import sha256
from pathlib import Path
import pytest


@pytest.fixture
def nu(monkeypatch):
    pytest.importorskip("lxml.html")
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_nuoro
    return depth_nuoro


def _html(nu, stamp="a", body="", title="Elenco delle iscritte", target=None):
    ref = target or "/sites/default/files/" + nu._SOURCES["nuoro"][1]
    return (f'<!DOCTYPE html><html lang="it"><head><title>{stamp}</title></head>'
            f'<body><h1>{title}</h1><a href="{ref}">PDF <b>ufficiale</b></a>'
            f'<script>richiedenti {stamp}</script><!-- {stamp} -->'
            f'<span hidden>Domanda di iscrizione {stamp}</span>{body}</body></html>').encode()


def _pin(nu, monkeypatch, *docs):
    pins = tuple(dict(url=nu._URL, byte_size=len(raw), sha256=sha256(raw).hexdigest()) for raw in docs)
    monkeypatch.setitem(nu._PAIRS, "nuoro", pins)


def test_only_non_visible_differences(nu, monkeypatch):
    docs = _html(nu), _html(nu, "b")
    _pin(nu, monkeypatch, *docs)
    result = nu.diagnostics(*docs)
    assert result == dict(parsers_agree=1, visible_text_equal=1, h1_equal=1, links_equal=1,
                          links_before=1, links_after=1, expected_pdf_before=1, expected_pdf_after=1,
                          pdf_targets_before=1, pdf_targets_after=1, applicant_hints_before=0,
                          applicant_hints_after=0, applicant_links_before=0, applicant_links_after=0)
    assert all(type(v) is int for v in result.values())


@pytest.mark.parametrize("body,visible,hints", [
    ('<b>Altre informazioni</b>', 0, 0), ('<p>Domanda di <b>iscrizione</b></p>', 0, 1),
    ('<span aria-hidden="true">Richiedenti</span>', 1, 0),
    ('<div style="display: none">Prima iscrizione</div>', 1, 0),
    ('<style>Richiedenti</style>', 1, 0), ('<span hidden>test</span>richiedenti', 0, 1),
])
def test_body_text(nu, monkeypatch, body, visible, hints):
    docs = _html(nu), _html(nu, body=body)
    _pin(nu, monkeypatch, *docs)
    report = nu.diagnostics(*docs)
    assert report["parsers_agree"] == report["links_equal"] == report["h1_equal"] == 1
    assert report["visible_text_equal"] == visible and report["applicant_hints_after"] == hints


def test_changed_url_without_visible_label_change(nu, monkeypatch):
    docs = _html(nu), _html(nu, target="/elenco-richiedenti.pdf")
    _pin(nu, monkeypatch, *docs)
    report = nu.diagnostics(*docs)
    assert report["visible_text_equal"] == report["applicant_links_after"] == 1
    assert report["links_equal"] == report["expected_pdf_after"] == 0


def test_new_link_and_heading(nu, monkeypatch):
    docs = _html(nu), _html(nu, title="Altro", body='<a href="/x.pdf">Imprese richiedenti</a>')
    _pin(nu, monkeypatch, *docs)
    report = nu.diagnostics(*docs)
    assert report["h1_equal"] == report["links_equal"] == report["visible_text_equal"] == 0
    assert report["pdf_targets_after"] == report["links_after"] == 2
    assert report["expected_pdf_after"] == report["applicant_hints_after"] == report["applicant_links_after"] == 1


def test_unapproved_or_reordered_pages_and_silent_rejection(nu, monkeypatch, capsys):
    docs = _html(nu), _html(nu, "b")
    _pin(nu, monkeypatch, *docs)
    for wrong in [docs[:1], docs[::-1], (*docs, docs[0]), (docs[0], b"changed")]:
        with pytest.raises(ValueError, match="^Nuoro page comparison failed$"):
            nu.diagnostics(*wrong)

    def fail(*args):
        print("private")
        raise ValueError("private")

    monkeypatch.setattr(nu, "_tree", fail)
    with pytest.raises(ValueError, match="^Nuoro page comparison failed$"):
        nu.diagnostics(*docs)
    assert capsys.readouterr() == ("", "")


def test_different_parsers_cannot_confirm_equality(nu, monkeypatch):
    docs = _html(nu), _html(nu, "b")
    _pin(nu, monkeypatch, *docs)
    monkeypatch.setattr(nu, "_stream", lambda *args: ("richiedenti", (), ()))
    report = nu.diagnostics(*docs)
    assert all(report[k] == 0 for k in ("parsers_agree", "visible_text_equal", "h1_equal", "links_equal"))
    assert report["applicant_hints_before"] == report["applicant_hints_after"] == 1
