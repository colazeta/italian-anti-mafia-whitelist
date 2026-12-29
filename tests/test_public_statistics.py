"""Existing statistics only, from the approved historical observation contract."""
import base64
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import subprocess

import pytest

from test_public_history import fixture_registry
from white_list_archive.publishing import public_artifact as artifact

ROOT = Path(__file__).resolve().parents[1]


def example():
    statuses = ["pending"]*9 + ["renewal_update_in_progress"]*4 + ["listed", "renewal_requested"]
    registry = fixture_registry(statuses=statuses)
    for row, day in zip(registry["records"], [
            "2024-02-29", "29/2/2024", "1/1/2025", "2026-06-02", "", "2025-02-29",
            "4/2025", "0001-01-01", "9999-12-31", "2025-12-10", "2025-12-11",
            "31/12/2025", "", "2025-12-12", "2025-12-13"]):
        row.update(application_date=day, observed_expiry_date=day)
    return registry


def test_only_existing_marginals_and_no_rows_or_daily_counts():
    registry = example()
    artifact.validate_registry(registry)
    original = deepcopy(registry)
    encoded = artifact._statistics_body(registry, "1"*64)
    assert original == registry
    document = json.loads(encoded)
    assert set(document) == {"version", "registry_sha256", "meta", "authorities", "counts", "editions"}
    assert document["registry_sha256"] == "1"*64
    assert document["meta"] == {"authority_count": 1, "register_count": 1}
    edition, = document["editions"]
    assert set(edition) == {"authority_key", "authority_name", "register_name", "source_key",
                            "reference_date", "capture_sha256", "population_scope", "resource_url"}
    group, = document["authorities"]
    assert set(group) == {"key", "name", "counts", "dates"}
    assert group["counts"] == document["counts"] == [["pending", 9], ["renewal_update_in_progress", 4],
                                                      ["listed", 1], ["renewal_requested", 1]]
    assert group["dates"] == {
        "pending": dict(months={"2024-02": 2, "2025-01": 1, "2026-06": 1, "0001-01": 1, "9999-12": 1},
                        missing=1, uninterpretable=2, min="0001-01-01", max="9999-12-31", afterReference=2),
        "renewal_update_in_progress": dict(months={"2025-12": 3}, missing=1, uninterpretable=0,
                                           min="2025-12-10", max="2025-12-31", afterReference=0)}
    for private in (b"Synthetic company", b"fixture:2026", b"00000000001", b"2025-12-11", b"registered_office"):
        assert private not in encoded


def test_calendar_marginals_match_existing_reader_exactly_for_every_filter():
    rows = example()["records"]
    obsolete = [dict(rows[0], reference_date="2025-01-01", capture_sha256=char*64) for char in "bc"]
    other = dict(rows[0], authority_key="elsewhere", authority_name="Altro", source_key="elsewhere-list",
                 register_key="elsewhere", capture_sha256="bundle:"+"b"*64, application_date="23/2/2021")
    rows = obsolete+rows[:5]+[other]+rows[5:]
    payload = dict(rows=rows, compact=artifact._statistics(rows))
    js = """
const {publicStatistics,compactStatistics,publicDateDistributions,defaultStatisticsPeriod}=require('./public-site/summary.js');
const {rows,compact}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const assert=require('node:assert/strict');
for(const key of ['all','fixture','elsewhere','unknown']){
  const a=publicStatistics(rows,key),b=compactStatistics(compact,key);
  for(const field of ['total','statuses','prefectures'])assert.deepEqual(a[field],b[field]);
  assert.deepEqual(defaultStatisticsPeriod(a.latest),defaultStatisticsPeriod(b.latest));
  for(const [fromYear,toYear,interval] of [[1,1,'month'],[2001,2100,'month'],[2025,2026,'year'],[9999,9999,'month']]){
    const query={fromYear,toYear,interval};
    assert.deepEqual(publicDateDistributions(a.selected,query),publicDateDistributions(b.selected,query));
  }
  assert.throws(()=>publicDateDistributions(b.selected,{fromYear:1,toYear:101,interval:'month'}));
}
"""
    subprocess.run(["node", "-e", js], cwd=ROOT, input=json.dumps(payload).encode(), check=True)


@pytest.mark.parametrize("change", [
    {"reference_date": "2026-02-30"}, {"reference_date": "1/6/2026"}, {"capture_sha256": "c"*64},
    {"authority_name": "Conflicting"}, {"resource_url": "javascript:alert(1)"}, {"source_status": "unapproved"},
])
def test_bad_provenance_never_becomes_a_chart(change):
    rows = example()["records"]
    rows[0].update(change)
    with pytest.raises(ValueError):
        artifact._statistics(rows)


@pytest.fixture
def build(tmp_path):
    template = (ROOT/"public-site/summary.js").read_bytes()
    # Pages jobs can run tests on an already assembled script.
    template = re.sub(rb"const STATISTICS_INTEGRITY='sha256-[a-zA-Z0-9+/]{43}=';", artifact._SUMMARY_MARKER, template)
    assert hashlib.sha256(template).hexdigest() == artifact._SUMMARY_SHA256
    (tmp_path/"data").mkdir()
    (tmp_path/"summary.js").write_bytes(template)
    registry = example()
    fingerprint = hashlib.sha256(json.dumps(registry).encode()).hexdigest()
    artifact._statistics_artifact(tmp_path, registry, fingerprint, build=True)
    return tmp_path, registry, fingerprint


def test_idempotent_build_only_fills_approved_sri_marker(build):
    root, registry, fingerprint = build
    script = (root/"summary.js").read_bytes()
    body = (root/"data/statistics.json").read_bytes()
    assert json.loads(body)["registry_sha256"] == fingerprint
    pin = b"sha256-"+base64.b64encode(hashlib.sha256(body).digest())
    assert script.count(pin) == 1
    assert hashlib.sha256(script.replace(pin, b"")).hexdigest() == artifact._SUMMARY_SHA256
    artifact._statistics_artifact(*build, build=True)
    artifact._statistics_artifact(*build)
    assert (root/"summary.js").read_bytes() == script and (root/"data/statistics.json").read_bytes() == body
    with pytest.raises(ValueError):
        artifact._statistics_artifact(root, registry, "f"*64)


def test_staging_by_hard_link_never_writes_to_the_source_copy(build):
    root, registry, fingerprint = build
    script = root/"summary.js"
    pin = re.compile(rb"sha256-[a-zA-Z0-9+/]{43}=")
    source = root/"original.js"
    script.write_bytes(pin.sub(b"", script.read_bytes()))
    source.hardlink_to(script)
    artifact._statistics_artifact(root, registry, fingerprint, build=True)
    assert hashlib.sha256(source.read_bytes()).hexdigest() == artifact._SUMMARY_SHA256
    assert pin.search(script.read_bytes()) and not script.samefile(source)


@pytest.mark.parametrize("change", ["new_key", "counts", "unbound", "reader", "no_marker", "missing", "symlink"])
def test_failed_build_never_overwrites_or_ignores_drift(build, change):
    root, registry, fingerprint = build
    data, script = root/"data/statistics.json", root/"summary.js"
    if change in {"new_key", "counts"}:
        obj = json.loads(data.read_bytes())
        if change == "new_key":
            obj["records"] = []
        else:
            obj["authorities"][0]["counts"][0][1] += 1
        data.write_text(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")))
    elif change == "reader":
        script.write_bytes(script.read_bytes()+b"/* drift */")
    elif change in {"unbound", "no_marker"}:
        script.write_bytes(re.sub(rb"sha256-[a-zA-Z0-9+/]{43}=", b"sha256-" + b"A"*43 + b"=" if change == "unbound" else b"", script.read_bytes()))
    else:
        data.unlink()
        if change == "symlink":
            data.symlink_to(script)
    with pytest.raises(ValueError):
        artifact._statistics_artifact(*build)
    if change not in {"missing", "no_marker"}:
        before = (data.read_bytes(), script.read_bytes())
        with pytest.raises(ValueError):
            artifact._statistics_artifact(root, registry, fingerprint, build=True)
        assert before == (data.read_bytes(), script.read_bytes())
