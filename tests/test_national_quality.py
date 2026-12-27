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
