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


def test_margin_partition_covers_inter_table_gap_and_overlapping_grids():
    from types import SimpleNamespace
    grids = [SimpleNamespace(bbox=b) for b in
             ((10, 10, 90, 40), (10, 60, 90, 90), (50, 20, 95, 35))]
    regions = review._margins(grids, 100, 100)
    for y in range(100):
        for x in range(100):
            inside = lambda b: b[0] <= x + .5 < b[2] and b[1] <= y + .5 < b[3]
            assert sum(inside(r) for r in regions) == int(not any(inside(g.bbox) for g in grids))
    gap = next(r for r in regions if r[0] <= 50 < r[2] and r[1] <= 50 < r[3])
    with Image.new("L", (200, 200), 255) as image:
        ImageDraw.Draw(image).rectangle((98, 98, 102, 102), fill=0)
        assert not review._ink_matches(image, gap, 100, 100, "")
    with pytest.raises(ValueError):
        review._margins([SimpleNamespace(bbox=(-1, 0, 10, 10))], 100, 100)


def test_margin_readback_uses_native_crop_and_maps_full_page():
    from collections import Counter
    from types import SimpleNamespace
    class Page:
        width, height = 100.0, 100.0

        def crop(self, box):
            assert all(0 <= v <= 100 for v in box)
            return SimpleNamespace(extract_text=lambda: "")

    calls = []
    def bounded(*coords, errors):
        calls.append(coords)
        assert errors == "strict"
        return ""
    text = SimpleNamespace(get_text_bounded=bounded)
    counts = Counter()
    with Image.new("L", (200, 200), 255) as image:
        review._margin_readback(Page(), text, image, [], 100.125, 99.875, counts)
        assert calls == [(0, 0, 100.125, 99.875)]
        assert counts == {"margin_regions": 1}
        with pytest.raises(review._MarginReadbackError):
            review._margin_readback(Page(), text, image, [], 101, 100, counts)


def test_margin_failure_is_safe_and_does_not_promote(monkeypatch):
    def fail(*args):
        raise review._MarginReadbackError("PRIVATE")
    monkeypatch.setattr(review, "_audit", fail)
    assert review.audit(b"") == {"state": "unverified", "failure_stage": "margin_readback"}


def test_margin_disagreement_quarantines_page_without_skipping_collision_read(monkeypatch):
    raw = _synthetic(("Denominazione", "Codice fiscale", "Data iscrizione", "Settore"))
    original = review.pdf._table
    calls = []
    def capture(*args, **kwargs):
        calls.append(set(kwargs["visual_rows"]))
        return original(*args, **kwargs)
    def disagree(*args):
        args[-1]["margin_text_disagreements"] += 1
        return False
    monkeypatch.setattr(review.pdf, "_table", capture)
    monkeypatch.setattr(review, "_margin_readback", disagree)
    result = review._audit(raw, sha256(raw).hexdigest(), len(raw), review.FIRST)
    assert calls and all(not rows for rows in calls)
    assert result["margin_held_pages"] == 1
    assert result["bound_rows"] == result["aligned_rows"] == 12
    assert not result["threshold_met"] and "candidate_keys" not in result
