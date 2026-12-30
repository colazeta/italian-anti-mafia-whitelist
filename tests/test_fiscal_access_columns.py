"""Private columns on the existing synthetic national fixture and no remote originals."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

from test_fiscal_minimal_review import number, population
from test_fiscal_access_candidates import coordinates
from test_fiscal_access_sources import national
from test_recover_five_cells import Store
from white_list_archive.semantic import brescia_replay as runner

with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
    import fiscal_access_columns as cols

MARKERS = "[access-sources] [documentary-columns]"


@pytest.mark.parametrize("heading,role", [
    ("Cod. fisc", "cf"), (" CODICE FISCALE ", "cf"), ("PARTITA I.V.A.", "vat"),
    ("Codice fiscale/partita iva", "untyped"), ("C.F. e P.IVA", "untyped"),
    ("codice fiscale - partita iva", "untyped"), ("P.IVA o altro", "untyped"),
])
def test_whole_labels_only(heading, role):
    assert cols._scheme(heading) == role


@pytest.fixture
def frozen(national, monkeypatch):
    inputs, current, supplement, seen = national
    def read(raw, selected):
        area = selected["listed"]["authority_key"]
        seen.append(area)
        for i, row in enumerate(supplement):
            if row["authority_key"] == area:
                role, pair = row["population_scope"], (row["name"], row["identifier_field_raw"])
                heading = {"varese": "Cod. fisc", "la-spezia": "Partita I.V.A.",
                           "latina": "Codice fiscale", "vicenza": "P. IVA"}.get(area, "CF / P. IVA")
                point = coordinates(area, role, i+2)
                bound = area != cols.sources.MONZA
                yield cols.sources._Trace(role, pair, (point,), bound, True,
                                           columns=((1, 3, heading),) if bound else ())

    for area in cols.sources.READERS:
        monkeypatch.setitem(cols.sources.READERS, area, read)
    monkeypatch.setattr(cols, "_documents", lambda *_: [{}] * 24)
    monkeypatch.setattr(cols.candidates, "_digest", lambda _: cols.candidates.ANCHOR)
    return inputs, current, supplement, seen


def test_confirm_all_positions_without_output_or_double_credit(frozen, monkeypatch, capsys):
    inputs, current, supplement, seen = frozen
    before = deepcopy(supplement)
    payloads = []
    def keep(store, payload):
        assert store is inputs and len(store._copies) == 38
        payloads.append(payload)
        return cols.companies.digest(cols.companies.encode(payload)), False

    monkeypatch.setattr(cols, "_retain", keep)
    reports = []
    result = cols.sources.run(inputs, "synthetic", current, supplement,
                              on_columns=lambda r, e: reports.append(cols.retain(inputs, r, e, supplement)))
    assert result["status"] == "compared"
    report, = reports
    assert cols.complete(report) and report["structured"] == 1197 and report["newly_valid"] == 0
    assert (report["added_cf"], report["added_vat"], report["untyped"]) == (442, 330, 425)
    assert not cols.complete(dict(report, added_cf=True)) and not cols.complete(dict(report, private=[]))
    assert Counter(seen) == Counter({a: 1 for a in cols.sources.READERS})
    payload, = payloads
    assert "Fixture" not in json.dumps(payload)
    assert number(0) not in json.dumps(report)
    assert {k: len(v) for k, v in payload["positions"].items()} == cols.SERIES
    assert not inputs._copies and before == supplement and capsys.readouterr() == ("", "")


def test_real_dispatch_reuses_one_verified_object_and_holds_bad_readback(frozen, capsys):
    inputs, current, supplement, _ = frozen
    inputs._store = store = Store()
    copies = inputs._copies.copy()
    plan = inputs._plan.copy()
    for i in range(3):
        inputs._copies.update(copies)
        inputs._plan.update(plan)
        if i == 2:
            store.bodies[store.creations[0]] = b"corrupt"
        failed = runner._field_checks(MARKERS.split(), inputs, store, "synthetic", current, supplement)
        output = capsys.readouterr().out
        assert not inputs._copies and len(store.creations) == 1
        assert "Fixture" not in output and number(0) not in output
        if i < 2:
            assert not failed
            result = json.loads(output.splitlines()[0].removeprefix("Documentary columns "))
            assert result["reused"] is bool(i) and cols.complete(result)
        else:
            assert "documentary-columns" in failed and "snapshot" not in output


@pytest.mark.parametrize("change", ["position", "column", "row", "missing", "label", "value", "shape"])
def test_sector_repetition_is_verified_at_every_occurrence(change):
    original = cols.sources._Trace("listed", ("Synthetic", number(1)), ((0, 3), (0, 12)), True, True,
                                    columns=((1, 4, "Codice fiscale"), (10, 4, "C.F.")))
    item = cols._cell("latina", original, [{}], set())
    assert item["scheme"] == "cf" and [v["row"] for v in item["cells"]] == [4, 13]
    altered = {"position": dict(positions=((0, 3), (0, 3))),
               "column": dict(columns=((1, 0, "C.F."), original.columns[1])),
               "row": dict(columns=(original.columns[0], (13, 4, "C.F."))),
               "missing": dict(columns=original.columns[:1]),
               "label": dict(columns=(original.columns[0], (10, 4, "P.IVA"))),
               "value": dict(pair=("", int(number(1)))),
               "shape": dict(fiscal_heading=False)}
    with pytest.raises(ValueError):
        cols._cell("latina", replace(original, **altered[change]), [{}], set())


@pytest.mark.parametrize("change", ["receipt", "day", "url", "object", "success"])
def test_latina_requires_catalogued_manifest_on_already_read_bytes(change, monkeypatch):
    inputs = cols.sources.Inputs(None)
    proofs, selected, plan = {}, {}, []
    for role, (cid, when) in zip(("listed", "applicant"), cols.LATINA, strict=True):
        raw = role.encode()
        sha = sha256(raw).hexdigest()
        url = "https://prefettura.interno.gov.it/" + role
        item = selected[role] = dict(population_scope=role, reference_date=when[:10], source_url=url, sha256=sha)
        pin = dict(url=url, byte_size=len(raw), sha256=sha, population_scope=role)
        inputs._copies[sha] = (raw, sha, sha256(url.encode()).hexdigest())
        inputs._plan[sha] = ("latina", pin)
        plan.append((sha, pin))
        meta = dict(sha256=sha, byte_size=len(raw), capture_id=cid, source_key="latina-robot-discovery")
        proofs[cid] = (dict(meta, captured_at=when, resolved_url=url, resource_url=url),
                       dict(meta, catalogue_record_sha256="b"*64, content_object_key=cols.digest_object_key(sha)))
    if change == "receipt":
        proofs[cid][1]["capture_id"] = "other"
    if change == "day":
        item["reference_date"] = "2026-12-24"
    if change == "url":
        proofs[cid][0]["resolved_url"] = "elsewhere"
    if change == "object":
        proofs[cid][1]["content_object_key"] = "other"
    monkeypatch.setattr(cols.sources, "_plans", lambda area: plan)
    monkeypatch.setattr(cols, "load_catalogued_capture", lambda _, **kw: proofs[kw["capture_id"]])
    if change == "success":
        assert len(cols._documents(inputs, "latina", selected)) == 2
    else:
        with pytest.raises(ValueError):
            cols._documents(inputs, "latina", selected)


def test_separate_protected_marker(monkeypatch, tmp_path):
    sha, repo, ref = "1" * 40, "colazeta/italian-anti-mafia-whitelist", "refs/heads/main"
    path = tmp_path / "event.json"
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    for key, value in dict(REPOSITORY=repo, SHA=sha, REF=ref, JOB="protected-pairs", EVENT_NAME="push",
                           EVENT_PATH=str(path)).items():
        monkeypatch.setenv("GITHUB_"+key, value)

    def send(message, after=sha):
        path.write_text(json.dumps(dict(after=after, ref=ref, repository=dict(full_name=repo),
                                        head_commit=dict(id=sha, message=message))))
        return runner._field_source(None)

    assert send(MARKERS)[1] == MARKERS.split()
    for message in (MARKERS * 2, MARKERS+" [access-projection]", "[documentary-columns]", "x"+MARKERS):
        with pytest.raises(SystemExit):
            send(message)
    with pytest.raises(SystemExit):
        send(MARKERS, "0" * 40)
