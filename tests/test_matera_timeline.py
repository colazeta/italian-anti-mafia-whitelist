from pathlib import Path
import pytest


def test_overlaps_are_not_extra_candidates(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import matera_timeline as mt

    def row(loc, name="Synthetic"):
        return dict(name=name, record_locator=loc,
                    source_fields=dict(confirmed=dict(fiscal="01234567897")))
    journal = [dict(result="absent", role="listed", row=row("current"))]
    files = {"first":[row("a")], "second":[row("a")]}
    counts, trace = mt.join(journal, files)
    assert counts["absent_confirmed"] == counts["all_confirmed"] == 1
    assert len(trace[0]["intermediate"]) == 2
    assert "Synthetic" not in str(counts)
    files["first"].append(row("another"))
    assert mt.join(journal, files)[0]["absent_review"] == 1
    files["first"] = [row("a","Other name")]
    assert mt.join(journal, files)[0]["absent_review"] == 1
    assert mt.join(journal, {})[0]["absent_no_hit"] == 1
    with pytest.raises(ValueError):
        mt.join(journal, {"first":[row("a"),row("a")]})


def test_bad_intermediate_file_does_not_hide_two_readable_files(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import matera_timeline as mt

    def fake(store,pin):
        if pin == mt.HISTORY["listed_2"][1]:
            raise ValueError("NEVER_PUBLISH")
        return b"data", dict(captured_at="2026-10-01T00:00:00Z")

    records = [dict(name="Example", record_locator="a", source_fields=dict(confirmed=dict(fiscal="01234567897")))]
    monkeypatch.setattr(mt.mt,"original",fake)
    monkeypatch.setattr(mt.mt,"inspect",lambda *_, **kw: (records,{}))
    _, files, profiles, failed = mt.replay(None,[dict(sha256=d)for d in mt.mt.BASE.values()])
    assert set(files) == set(profiles) == {"requests","listed_1"}
    assert set(failed) == {"listed_2"}
    assert failed["listed_2"]["stage"] == "catalogue_and_bytes"
    assert "NEVER_PUBLISH" not in str(failed)


def test_receipt_digest_and_scope(monkeypatch):
    from types import SimpleNamespace
    from io import BytesIO
    import gzip, json
    from hashlib import sha256
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import matera_timeline as mt
    def load(count, approved=False, drift=False):
        data = dict(schema_version=1, method="matera_paired_review_v1", publication_approved=approved,
                    journal=[{}]*count, originals={k:dict(sha256=pin[3]) for k,pin in mt.mt.PINS.items()})
        raw = json.dumps(data).encode()
        monkeypatch.setattr(mt,"REVIEW","b"*64 if drift else sha256(raw).hexdigest())
        client = SimpleNamespace(get_object=lambda **k: {"Body":BytesIO(gzip.compress(raw))})
        return mt.review(SimpleNamespace(config=SimpleNamespace(bucket="testing"),client=client))
    assert len(load(387)["journal"]) == 387
    with pytest.raises(ValueError):
        load(388)
    with pytest.raises(ValueError):
        load(387,approved=True)
    with pytest.raises(ValueError):
        load(387,drift=True)


def test_distinct_cross_role_status_combinations(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import matera_timeline as mt
    def row(status):
        return dict(name="Synthetic", source_fields=dict(confirmed=dict(fiscal="01234567897",status=status)))
    for left,right in [("request","request"),("listed","update")]:
        result = mt.cross_roles(dict(listed=[row(left)], applicant=[row(right)]))
        assert result == {"matched_across_files":1, left+"_and_"+right:1}
    assert mt.cross_roles(dict(listed=[row("listed"),row("listed")])) == {"repeated_in_file":1}


def test_status_overlap_is_not_a_record_merge(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import matera_timeline as mt
    def row(loc, status, name="Example"):
        return dict(name=name, record_locator=loc, source_fields=dict(
            confirmed=dict(fiscal="01234567897",status=status)))
    journal = [dict(result="absent", role="listed", row=row("current", "listed"))]
    files = {"first":[row("a","update"),row("b","listed")]}
    counts, trace = mt.join(journal, files)
    assert counts["review_same_identity_distinct_states"] == counts["absent_review"] == 1
    assert len(trace[0]["intermediate"]) == 2 and not mt.residuals(journal, trace)
    files["first"][1] = row("b","listed","Different")
    assert mt.join(journal, files)[0]["review_disagreeing_fields"] == 1
    assert len(mt.residuals(journal, mt.join(journal,{})[1])) == 1
    with pytest.raises(ValueError):
        mt.residuals(journal, [dict(trace[0],current="other")])


def test_holds_never_copy_a_valid_identifier(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import matera_timeline as mt
    held = [dict(name="Example", fiscal="", status="update")]
    row = dict(name="Example", record_locator="a", source_fields=dict(
        confirmed=dict(fiscal="01234567897",status="update")))
    report = mt.compare_holds(held,[row],{mt.identity(row)})
    assert report["field_empty"] == report["name_alone"] == report["residual_partial_hits"] == 1
    assert held[0]["fiscal"] == "" and "Example" not in str(report)
    assert "01234567897" not in str(held)


def test_mixed_positions_need_complete_bijection(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import matera_timeline as mt
    def held(code, name):
        return dict(columns=["A","B","C","E"], name=code, fiscal=name,
                    status="update",literal_cells={"B":name, "C":code})
    def row(code, name, status="update"):
        return dict(name=name, record_locator=name+status, source_fields=dict(
            confirmed=dict(fiscal=code,status=status)))
    values = [("01234567897","Example"),("12345678903","Second")]
    records = [row(*v) for v in values] + [row(*values[0],"listed")]
    rows = [held(*v) for v in reversed(values)]
    audit = mt.held_grid(rows,records,{mt.identity(r) for r in records})
    assert audit["block_confirmed"] and audit["residual_exact"] == 2
    assert audit["patterns"] == [dict(fiscal="C",name="B",rows=2)]
    assert rows[0]["fiscal"] == "Second" and rows[0]["grid_review"]["candidate"] == "Secondupdate"
    assert not any(v in str(audit) for pair in values for v in pair)
    assert not mt.held_grid(rows[:1],records,set())["block_confirmed"]
    assert not mt.held_grid(rows[:1]*2,records,set())["block_confirmed"]
    assert not mt.held_grid([held("01234567897","Second")],records,set())["matched"]
    rows[0]["literal_cells"]["F"] = "01234567897"
    assert not mt.held_grid(rows,records,set())["block_confirmed"]
    rows[0]["literal_cells"]["C"] = "modified"
    with pytest.raises(ValueError):
        mt.held_grid(rows,records,set())
