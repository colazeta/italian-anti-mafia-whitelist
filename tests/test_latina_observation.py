"""Synthetic documents only. No release or status inference."""
from hashlib import sha256
import json

import pytest

from white_list_archive.acquisition import first_edition, paired_intake as paired
from white_list_archive.acquisition import rovigo_intake as word


def row(pos, name=None, day="25/12/2026", num=None, note=""):
    fields = {"name": [0], "identifier": [1], "application_date": [2]}
    cells = (name or f"TEST {pos}", f"{(pos if num is None else num):011}", day, note, "", "", "")
    return pos, cells, fields


def review(left, right=None):
    result = {}
    primary = paired._dated_word_intersection(left, left if right is None else right,
                                              "applicant", documentary=result)
    return primary["common_dated_keys"], result


def test_window_normalisation_and_holdback_do_not_change_strict_intersection():
    rows = [row(i) for i in range(10)]
    rows += [row(10, day="1.1.2012"), row(11, day="31/12/2011"), row(12, day="26/12/2026"),
             row(13, day="25 dicembre 2026"), row(14, day="29/02/2025"),
             row(15, "te St0", num=0)]
    assert review(rows) == (15, {"threshold_met": True, "candidate_keys": 11,
                                 "held_or_repeated_keys": 4})
    assert review(rows[:9]) == (9, {"threshold_met": False})
    # Another reader's non-matching variant can invalidate a normalised key.
    assert review(rows, rows + [row(16, "test1", num=1, note="variant")])[1]["candidate_keys"] == 10


def test_incomplete_documents_and_different_positions_never_increase_the_subset():
    left = [row(i) for i in range(16)]
    right = list(left)
    right[10] = row(10, note="another cell")
    right[11] = row(11, day="24/12/2026")
    right[12] = row(22, name="TEST 12", num=12)
    right[13] = row(13, day="25 dicembre 2026")
    left[14] = right[14] = (14, left[14][1], {"name": [0], "address": [1], "application_date": [2]})
    left[15] = right[15] = (15, left[15][1][:-1], left[15][2])
    assert review(left, right) == (13, {"threshold_met": True, "candidate_keys": 10,
                                        "held_or_repeated_keys": 3})
    assert review(left, [])[1] == {"threshold_met": False}
    duplicate = {"name": [0], "identifier": [1, 2], "application_date": [2]}
    assert review(left[:9] + [(9, left[9][1], duplicate)])[1] == {"threshold_met": False}


@pytest.fixture
def pair(monkeypatch):
    docs = {"listed": b"synthetic A", "applicant": b"synthetic B"}
    pins = {k: (sha256(v).hexdigest(), len(v)) for k, v in docs.items()}
    monkeypatch.setitem(paired.PAIRS, "latina", pins)
    monkeypatch.setattr(paired, "_LATINA_REVIEW_PAIR", pins.copy())
    header = ("Denominazione", "Codice fiscale", "Data presentazione istanza", "", "", "", "")
    rows = [header, *(row(i)[1] for i in range(10))]
    monkeypatch.setattr(word, "_native", lambda raw: (rows, ["richiedenti"]))
    monkeypatch.setattr(word, "_docbook", lambda raw: (rows, ["richiedenti"]))
    return docs


def test_only_bound_applications_with_both_readers_and_matching_layout(pair, monkeypatch):
    report = paired.inspect_pair(pair, "latina")
    key = "latina_application_review"
    assert key not in report["listed"]
    result = report["applicant"]
    expected = {"threshold_met": True, "candidate_keys": 10, "held_or_repeated_keys": 0}
    assert result[key] == expected
    projected = first_edition._population(dict(result, latina_application_review=dict(expected, secret="private")))
    assert projected[key] == expected
    assert all(v not in json.dumps(projected) for v in ("TEST", "private", "2026", "00000000001"))
    with pytest.raises(ValueError):
        paired.inspect_pair(dict(pair, listed=b"different"), "latina")
    monkeypatch.setattr(word, "_docbook", lambda raw: (word._native(raw)[0], []))
    assert key not in paired.inspect_pair(pair, "latina")["applicant"]
    monkeypatch.setattr(word, "_docbook", lambda raw: (word._native(raw)[0] + [("",)], ["richiedenti"]))
    assert key not in paired.inspect_pair(pair, "latina")["applicant"]
    monkeypatch.setattr(word, "_docbook", word._native)
    monkeypatch.setattr(paired, "_LATINA_REVIEW_PAIR", dict(paired.PAIRS["latina"], listed=("0"*64, 11)))
    assert key not in paired.inspect_pair(pair, "latina")["applicant"]
