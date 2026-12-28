from datetime import datetime, timezone
from pathlib import Path
import json
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import national_quality as q

NOW = datetime(2026, 12, 27, 21, tzinfo=timezone.utc)
SHA = "a"*64
DAY = "2026-12-10"
STAMP = NOW.isoformat()


def inputs():
    source = dict(source_key="a-listed", authority_key="a", register_key="a-ordinary",
                  population_scope="listed", presences=2, reference_date=DAY, date_basis="observation",
                  digest_basis="raw", sha256=SHA, source_url="https://example.org/a")
    group = dict(key="a-listed", authority="a", register="a-ordinary", population="listed",
                 date=DAY, total=2, rows=[dict(name="DO NOT PUBLISH")])
    minimal = dict(series={"a-listed": dict(cells={"withheld":1}, date=DAY)}, corporate=1, minimal=1)
    roster = [dict(authority_key=k, landing_pages=["https://example.org/"+k]) for k in ("a","b","c")]
    scopes = [dict(authority_key="a", regime_code="WL-REGIME-A", approved_robot_pair_complete=True,
                   automation_next_gate="MAINTAIN_APPROVED_SOURCES_AND_CHECK_FRESHNESS")]
    robots = {k:dict(authority_key=k, checked_at=STAMP, last_successful_check_at=STAMP,
                     status="unchanged") for k in ("a","b")}
    robots["a"].update(resources={"private":dict(sha256=SHA, archived_sha256=SHA,
        capture_history=[dict(sha256=SHA, captured_at="2026-12-11T00:00:00Z",
                              http_status=200, capture_id="NEVER_COPY")])},
        document_observations={"private":{"first_seen_at":"2026-12-10T00:00:00Z"}})
    return (dict(total=2,authorities=1,series=[source]), dict(series=[group]), minimal,
            roster, scopes, robots, dict(editions=[dict(authority_key="a")], checks=[]), NOW)


def test_balance_clock_and_output_boundary(tmp_path):
    result = q.build(*inputs())
    assert result["coverage"] == {"parziale":1, "assente":1, "non verificabile":1}
    totals = result["totals"]
    assert totals["cards"] == totals["names"] == totals["minimal"] == totals["within_24h"] == 1
    s = result["authorities"][0]["series"][0]
    assert s["edition"] is None and s["observation"] == DAY and s["timing"]["hours"] == 24
    result.update(run="123-1",selector="public-data-1-1",revision="b"*40,robot_sha256=SHA)
    path = tmp_path/"output"
    q.save(path,result)
    assert (path/"row").read_text().count(",") == (path/"header").read_text().count(",")
    assert json.loads((path/"qualita.json").read_text()) == result
    for f in path.iterdir():
        assert all(x not in f.read_text() for x in ("DO NOT PUBLISH","private","NEVER_COPY"))


def test_replacement_does_not_inherit_discovery_or_cross_authority_capture():
    args = inputs()
    resource = args[5]["a"]["resources"]["private"]
    resource["capture_history"].append(dict(sha256="b"*64, http_status=200, capture_id="different",
                                             captured_at="2026-12-10T23:59:59Z"))
    item = q.build(*args)["authorities"][0]
    assert item["series"][0]["timing"]["hours"] is None
    args[5]["b"]["resources"] = args[5]["a"].pop("resources")
    assert q.build(*args)["totals"]["unmatched"] == 1
    args[0]["series"][0]["digest_basis"] = "bundle"
    assert q.build(*args)["totals"]["other_basis"] == 1


@pytest.mark.parametrize("field,value", [("checked_at","2026-12-20T01:00:00Z"),
    ("checked_at","2026-12-27T21:00:00"), ("checked_at","2099-01-01T00:00:00Z"),
    ("status","partial"),("pending_urls",["secret"]), ("errors",[{"url":"secret"}])])
def test_unverified(field,value):
    args = inputs()
    args[5]["a"][field] = value
    row = q.build(*args)["authorities"][0]
    assert row["coverage"] == "non verificabile" and "secret" not in str(row)


def test_bad_partition_and_surplus():
    args = inputs()
    args[1]["series"].append(dict(key="foreign",rows=[]))
    with pytest.raises(ValueError):
        q.build(*args)
    args = inputs()
    args[2]["series"]["a-listed"]["cells"]["withheld"] = 2
    with pytest.raises(ValueError):
        q.build(*args)


def test_every_selected_group_and_official_landing_page_is_routable():
    from white_list_archive.publishing.presences import exports
    data = json.loads(exports(Path("data/publication"))["presenze.json"])
    robots = json.loads(Path("data/source_registry/prefecture_robots.json").read_bytes())["robots"]
    assert len({r["authority_key"] for r in robots}) == len(robots) == 106
    for row in data["series"]:
        assert q.KEY.fullmatch(row["source_key"]) and row["population_scope"] in q.ROLES
    for robot in robots:
        assert q.re.fullmatch(r"https://[A-Za-z0-9./_-]+",robot["landing_pages"][0])


def test_late_and_unverifiable_discovery():
    args = inputs()
    obs = args[5]["a"]["document_observations"]["private"]
    obs["first_seen_at"] = "2026-12-09T23:59:59Z"
    assert "oltre 24 h" in q.build(*args)["authorities"][0]["issues"]
    obs["first_seen_at"] = "2026-12-11T00:01:00Z"
    assert "links_timed" not in q.build(*args)["totals"]


def clock_data():
    args = inputs()
    resource = args[5]["a"]["resources"]["private"]
    resource.update(last_checked_at=STAMP)
    return args, resource


def observed_report(args, run="987-1"):
    return dict(q.build(*args), run=run)


def test_same_route_variants_and_reversions():
    args, resource = clock_data()
    def state():
        return observed_report(args)["authorities"][0]["series"][0]["route"]
    assert state() == "same_bytes"
    resource["last_checked_at"] = None
    assert state() == "not_rechecked"
    resource.update(last_checked_at=STAMP, sha256="e"*64)
    assert state() == "unconfirmed"
    resource.update(archived_sha256="e"*64)
    assert state() == "unconfirmed"
    resource["capture_history"].append(dict(sha256="e"*64, http_status=200, capture_id="other", captured_at=STAMP))
    assert state() == "changed_bytes"
    assert "variante allo stesso URL" in observed_report(args)["authorities"][0]["issues"]
    assert observed_report(args)["authorities"][0]["series"][0]["edition"] is None
    args[5]["a"]["resources"]["alias"] = resource
    assert state() == "multiple_routes"


def test_readback_bounds_and_legacy_prior():
    args, resource = clock_data()
    previous = observed_report(args)
    previous["checked_at"] = "2026-12-11T23:59:59+00:00"
    now = observed_report(args, "988-1")
    q.attach_readback(now, previous)
    assert now["readback"]["seen_by_48h"] == 1
    assert now["readback"]["bounded"] == now["readback"]["also_seen_previously"] == 1
    proof = now["authorities"][0]["series"][0]["readback"]
    assert proof["first_run"] == previous["run"] and proof["upper_seconds_from_link"] == 172800
    assert proof["last_seen"] == STAMP
    next_report = observed_report(args, "989-1")
    q.attach_readback(next_report, now)
    assert next_report["authorities"][0]["series"][0]["readback"] == proof
    previous["checked_at"] = "2026-12-12T00:00:00+00:00"
    q.attach_readback(now, previous)
    assert now["readback"]["seen_by_48h"] == 0
    assert "late" not in str(now["readback"])


@pytest.mark.parametrize("k,v",[("role","applicant"), ("sha256","c"*64), ("url","https://other.invalid"),
                               ("observation","2026-12-09"), ("presences",3), ("register","other")])
def test_changed_selection_does_not_inherit_date(k,v):
    args, _ = clock_data()
    previous = observed_report(args)
    previous["authorities"][0]["series"][0][k] = v
    now = observed_report(args, "988-1")
    q.attach_readback(now, previous)
    assert not now["readback"]["also_seen_previously"]
    assert now["authorities"][0]["series"][0]["readback"]["first_run"] == "988-1"


def test_unprovable_intervals_and_bad_state():
    args, resource = clock_data()
    now = observed_report(args)
    q.attach_readback(now, None)
    assert now["readback"]["bounded"] == 1 and not now["readback"]["seen_by_48h"]
    for value in ["2026-11-01T00:00:00Z", "2026-12-10T12:05:00Z"]:
        previous = dict(observed_report(args),checked_at=value)
        q.attach_readback(now, previous)
        assert not now["readback"]["bounded"]
    for key, value in [("run","untrusted"), ("checked_at","2027-01-01T00:00:00Z"), ("schema_version",99)]:
        with pytest.raises(ValueError):
            q.attach_readback(now, dict(previous, **{key:value}))


def test_previous_report_reads_only_blob(monkeypatch, tmp_path):
    import subprocess
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    def git(*args):
        subprocess.run(["git",*args], check=True, capture_output=True)
    git("init")
    assert q.previous_report() is None
    f = tmp_path / "qualita.json"
    f.write_text('{"run":"987-1"}')
    git("add", "qualita.json")
    git("-c","user.name=test","-c","user.email=test@example.org","commit","-m","fixture")
    git("update-ref","refs/remotes/origin/robot-state","HEAD")
    f.write_text("invalid")
    assert q.previous_report() == {"run":"987-1"}
    monkeypatch.delenv("GITHUB_ACTIONS")
    assert q.previous_report() is None


def test_all_landing_pages_and_selection_links():
    args, _ = clock_data()
    args[3][0]["landing_pages"].append("https://example.org/extra")
    report = dict(observed_report(args), revision="b"*40, selector="release")
    q.attach_readback(report, None)
    assert "[2](https://example.org/extra)" in q.markdown(report)
    assert "[a-listed](https://example.org/a)" in q.markdown(report)
    args[3][0]["landing_pages"].append("https://example.org/)|unsafe")
    with pytest.raises(ValueError):
        q.markdown(report)


def test_certification_keeps_approval_capture_and_individual_access_separate():
    args = inputs()
    result = q.build(*args)
    q.attach_certification(result)
    a, b, c = [r["certification"] for r in result["authorities"]]
    assert a["inventory"] == "all_mapped_scopes_approved"
    assert a["capture"] == "all_selected_matched" and a["exact_captures"] == 1
    assert a["access"] == "mixed" and a["published_card_names"] == 1
    assert a["latest_selected_capture"] == "2026-12-11T00:00:00+00:00"
    assert a["oldest_reference"] is a["newest_reference"] is None
    assert b["inventory"] == "unmapped" and b["capture"] == "no_selection"
    assert b["access"] == "no_presences" and b["check_complete_24h"]
    assert not c["check_complete_24h"]
    assert all(sum(counts.values()) == 3 for counts in result["certification"].values())
    for status in (a, b, c):
        for key in ("extraction_complete", "latest_official_edition_confirmed",
                    "automatic_update_verified", "full_publication_verified"):
            assert status[key] is None
    assert "NEVER_COPY" not in json.dumps(result)


def test_other_digest_and_gate_block_positive_classifications():
    args = inputs()
    args[0]["series"][0].update(digest_basis="semantic", date_basis="source_reference")
    args[4][0]["automation_next_gate"] = "RESOLVE_EVIDENCE_CONFIGURATION"
    result = q.build(*args)
    q.attach_certification(result)
    level = result["authorities"][0]["certification"]
    assert level["other_basis"] == 1 and level["unmatched"] == 0
    assert level["capture"] == "no_raw_match" and level["inventory"] == "review_required"
    assert level["oldest_reference"] == level["newest_reference"] == DAY


def test_certification_verifier_detects_stale_labels_and_missing_summary():
    from verify_quality_snapshot import check_certification
    result = q.build(*inputs())
    check_certification(result)
    q.attach_certification(result)
    check_certification(result)
    assert "Evidenze per autorità" in q.markdown(dict(result, run="123-1", selector="test", revision="a"*40))
    result["authorities"][0]["certification"]["access"] = "cards_only"
    with pytest.raises(ValueError, match="Inconsistent certification"):
        check_certification(result)
    q.attach_certification(result)
    del result["certification"]
    with pytest.raises(ValueError, match="Inconsistent certification"):
        check_certification(result)
