"""Finite Sondrio discovery: no target fetching and no private URL disclosure."""
from hashlib import sha256
import json
import pytest

from white_list_archive.acquisition import sondrio_landing_preflight as qa

LISTED = "Elenco ditte iscritte alla White List della Prefettura di Sondrio"
APPLICANT = "Elenco ditte richiedenti iscrizioni"


def html(listed, applicant):
    return (f'<html><a href="{listed}">{LISTED}</a>'
            f'<a href="{applicant}">{APPLICANT}</a></html>').encode()


def test_separate_population_links_are_discovery_only():
    raw = html("/it/prefetture/sondrio/white-list-iscritti",
               "http://www.prefettura.it/sondrio/contenuti/White_list_richiedenti-123.htm")
    p = qa.profile(raw)
    assert p["roles"]["listed"]["target_classes"] == {"official_page_candidate": 1}
    assert p["roles"]["applicant"]["target_classes"] == {"legacy_official_page_candidate": 1}
    assert p["shared_role_targets"] == 0
    assert all(v["population"] == "UNRESOLVED_REQUIRES_REVIEW" for v in p["roles"].values())
    assert not p["population_complete"] and not p["privacy_approved"]


@pytest.mark.parametrize("target", [
    "https://private.example/PRIVATE", "https://prefettura.interno.gov.it/it/prefetture/sondrio/white-list?token=PRIVATE",
    "https://PRIVATE@prefettura.interno.gov.it/it/prefetture/sondrio/white-list",
    "javascript:PRIVATE", "https://prefettura.interno.gov.it/it/prefetture/sondrio/white-list#PRIVATE",
    "https://prefettura.interno.gov.it/it/prefetture/sondrio/white-list-private",
    "https://www.prefettura.it/sondrio/contenuti/White_list_PRIVATE.htm",
])
def test_unreviewed_targets_and_credentials_are_redacted(target):
    p = qa.profile(html(target, target))
    assert "PRIVATE" not in json.dumps(p)
    assert not p["roles"]["listed"]["official_page_candidates"]
    assert not p["roles"]["applicant"]["official_page_candidates"]
    assert not p["population_complete"]


def test_same_target_does_not_establish_both_populations():
    p = qa.profile(html("/it/prefetture/sondrio/white-list",
                        "/it/prefetture/sondrio/white-list"))
    assert p["shared_role_targets"] == 1
    assert not p["population_complete"]


def test_verified_bytes_and_fail_closed_readback():
    raw = html("/it/prefetture/sondrio/white-list", "/it/prefetture/sondrio/white-list-richiedenti")
    class Store:
        def read_digest_verified(self, key):
            return raw
    p = qa.audit(Store(), (sha256(raw).hexdigest(), len(raw)))
    assert p["original_verified"]
    assert p["postgresql_writes"] == p["public_promotions"] == 0
    assert not p["source_edition_approved"]
    p = qa.audit(Store(), ("0" * 64, len(raw)))
    assert not p["original_verified"] and "roles" not in p
    class Broken:
        def read_digest_verified(self, key):
            raise RuntimeError("PRIVATE")
    assert "PRIVATE" not in json.dumps(qa.audit(Broken()))


def test_unclosed_anchor_and_non_html_fail_closed():
    with pytest.raises(ValueError):
        qa.profile(b"<html><a href='/a'>")
    with pytest.raises(ValueError):
        qa.profile(b"not HTML")

def test_main_provider_error_is_redacted(monkeypatch, capsys):
    def broken():
        raise RuntimeError("PRIVATE PROVIDER DETAIL")
    monkeypatch.setattr(qa.StoreConfig, "from_env", broken)
    assert qa.main() == 0
    captured = capsys.readouterr().out
    assert "PRIVATE" not in captured
    assert json.loads(captured)["review_code"] == "protected_source_read_unavailable"
