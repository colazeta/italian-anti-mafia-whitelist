"""Synthetic tests for the finite Siena direct and rendered evidence."""
from hashlib import sha256
from urllib.error import HTTPError

import pytest
from PIL import Image, ImageDraw

from white_list_archive.acquisition import siena_presence_audit as review
from test_single_pdf_intake import _synthetic


def test_direct_comparison_keeps_versions_and_rejects_nonoriginal(monkeypatch):
    raw = b"%PDF-archived"
    url = review.PINS["listed"][0]
    digest = sha256(raw).hexdigest()
    monkeypatch.setitem(review.PINS, "listed", (url, digest, len(raw), "application/pdf", b"%PDF-"))
    def fetch(expected, previous, hosts, *, force):
        assert expected == url and not previous and force and hosts == ["prefettura.interno.gov.it"]
        return {"status": 200, "resolved_url": url, "content_type": "application/pdf", "body": raw}
    assert review.direct_comparison("listed", raw, fetch=fetch) == {
        "state": "matching_original", "sha256": digest, "byte_size": len(raw)}
    assert review.direct_comparison("listed", raw+b"x", fetch=fetch)["state"] == "archive_pin_mismatch"
    def changed(*args, **kwargs):
        return dict(fetch(*args, **kwargs), body=b"%PDF-new")
    assert review.direct_comparison("listed", raw, fetch=changed) == {
        "state": "distinct_unarchived_original", "sha256": sha256(b"%PDF-new").hexdigest(),
        "byte_size": len(b"%PDF-new")}
    def redirect(*args, **kwargs):
        return dict(fetch(*args, **kwargs), resolved_url=url+"x")
    assert review.direct_comparison("listed", raw, fetch=redirect)["state"] == "official_response_unverified"
    def forbidden(*args, **kwargs):
        raise HTTPError(url, 403, "PRIVATE", {}, None)
    assert review.direct_comparison("listed", raw, fetch=forbidden) == {"state": "forbidden"}


def test_image_interior_does_not_confuse_ruling_with_text():
    with Image.new("L", (200, 200), 255) as image:
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, 199, 199), outline=0)
        box = (0, 0, 100, 100)
        assert review._ink_matches(image, box, 100, 100, "")
        assert not review._ink_matches(image, box, 100, 100, "SYNTHETIC")
        draw.rectangle((50, 50, 70, 60), fill=0)
        assert not review._ink_matches(image, box, 100, 100, "")
        assert review._ink_matches(image, box, 100, 100, "SYNTHETIC")
        assert not review._ink_matches(image, None, 100, 100, "")


def test_rendered_audit_holds_globally_repeated_names_without_exposing_them():
    raw = _synthetic(("Denominazione", "Codice fiscale", "Data iscrizione", "Settore"))
    result = review._audit(raw, sha256(raw).hexdigest(), len(raw), review.FIRST)
    assert result["state"] == "diagnostic_only"
    assert result["pages"] == result["rendered_pages"] == 1
    assert result["bound_rows"] == 12
    assert result["image_checked_cells"] >= 48
    assert result["threshold_met"] is False
    assert "candidate_keys" not in result and "PRIVATE" not in repr(result)
    with pytest.raises(ValueError):
        review._audit(raw+b"!", sha256(raw).hexdigest(), len(raw), review.FIRST)
