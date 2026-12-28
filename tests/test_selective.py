import json
import pytest
from white_list_archive.parsers import selective as s
from white_list_archive.acquisition import first_delivery as d
from test_reviewed_publication_isolation import script


def test_partition_conserves_occurrences_and_blocks_both_sides():
    cfg = dict(s.config("oristano","listed"), expected_source_rows=4)
    items = [("a","A SRL","12345678903","listed","","I"),
             ("b","B SRL","12345678903","listed","reader","II"),
             ("c","C SRL","01114601006","listed","","III"),
             ("d","D SRL","01114601006","listed","worksheet","IV")]
    rows, counts = s.partition(cfg, items)
    assert counts == dict(identity=2,reader=1,worksheet=1)
    assert all(not r["name"] and not r["identifiers"] and not r["requested_activities"]
               and r["source_status"] == "other_or_unknown" for r in rows)
    items[1] = ("b","A SRL","12345678903","listed","reader","II")
    rows, counts = s.partition(cfg, items)
    assert counts["candidate"] == 1 and rows[0]["name"] == "A SRL"
    assert not rows[1]["name"]
    for bad in (items[:-1], items[:-1]+items[:1]):
        with pytest.raises(ValueError):
            s.partition(cfg, bad)


@pytest.mark.parametrize("key", list(s.TOTALS))
def test_pinned_trials_only(tmp_path,key):
    review = {}
    for role in s.ROLES:
        cfg = s.config(key,role)
        with pytest.raises(ValueError):
            s.read(b"changed",cfg)
        n = cfg["expected_source_rows"]
        review[role] = dict(total=n,held=n,corporate=0,statuses={"other_or_unknown":n},
                            partition={"status":n},records_sha256="b"*64)
    args = key, review, "a"*40, {}, {"sources":[]}
    request = d.selective_trial(*args)
    assert "publication" not in request
    path = tmp_path/"bad.json"
    path.write_text(json.dumps(dict(request,publication=request["trial"])))
    with pytest.raises(ValueError,match="Quarantine"):
        script("stage_reviewed_national_candidate").stage(path, tmp_path)
    review["listed"]["held"] -= 1
    with pytest.raises(ValueError):
        d.selective_trial(*args)


@pytest.mark.parametrize("key", list(s.TOTALS))
def test_partition_reaches_corporate_review_for_both_populations(monkeypatch, key):
    from white_list_archive.acquisition.first_edition import selective_review
    def synthetic(body, cfg, *, calendar_counts=None, calendar_context_counts=None):
        n = cfg["expected_source_rows"]
        reasons = ["reader"] * n
        if cfg["population_scope"] == "listed":
            reasons[0] = ""
        return s.partition(cfg, [(str(i), "TEST SRL", "12345678903", "listed", reason, "")
                                 for i, reason in enumerate(reasons)])
    monkeypatch.setattr(s, "read", synthetic)
    report = selective_review(key, dict.fromkeys(s.ROLES, b""))
    assert report["listed"]["corporate"] == 1
    assert report["applicant"]["corporate"] == 0
    assert "TEST" not in repr(report) and "12345678903" not in repr(report)
    trial = d.selective_trial(key, report, "a"*40, {}, {"sources":[]})
    assert sum(v["count"] for v in trial["changes"].values()) == sum(s.TOTALS[key])


def test_venezia_report_checks_first_calendar_partition(monkeypatch):
    from white_list_archive.acquisition.first_edition import selective_review

    def synthetic(body, cfg, *, calendar_counts=None, calendar_context_counts=None):
        n = cfg["expected_source_rows"]
        assert calendar_counts is not None
        calendar_counts["both_dates_before_document"] = 1
        if cfg["population_scope"] == "listed":
            calendar_context_counts["iscrizione_validita|note_blank|365_or_366_days"] = 1
        else:
            assert calendar_context_counts is None
        return s.partition(cfg, [(str(i), "TEST SRL", "12345678903", "", "calendar" if i == 0 else "reader", "")
                                 for i in range(n)])

    monkeypatch.setattr(s, "read", synthetic)
    report = selective_review("venezia", dict.fromkeys(s.ROLES, b""))
    assert all(r["calendar_hold_reasons"] == {"both_dates_before_document": 1}
               and r["partition"]["calendar"] == 1 for r in report.values())
    assert report["listed"]["calendar_hold_context"] == {
        "iscrizione_validita|note_blank|365_or_366_days": 1}
    assert "calendar_hold_context" not in report["applicant"]
    assert "TEST" not in repr(report) and "12345678903" not in repr(report)

    def inconsistent(body, cfg, *, calendar_counts=None, calendar_context_counts=None):
        result = synthetic(body, cfg, calendar_counts=calendar_counts,
                           calendar_context_counts=calendar_context_counts)
        calendar_counts.clear()
        return result

    monkeypatch.setattr(s, "read", inconsistent)
    with pytest.raises(ValueError, match="Incomplete Venezia calendar partition"):
        selective_review("venezia", dict.fromkeys(s.ROLES, b""))

    def incomplete_context(body, cfg, *, calendar_counts=None, calendar_context_counts=None):
        result = synthetic(body, cfg, calendar_counts=calendar_counts,
                           calendar_context_counts=calendar_context_counts)
        if calendar_context_counts is not None:
            calendar_context_counts.clear()
        return result

    monkeypatch.setattr(s, "read", incomplete_context)
    with pytest.raises(ValueError, match="Incomplete Venezia calendar context"):
        selective_review("venezia", dict.fromkeys(s.ROLES, b""))
