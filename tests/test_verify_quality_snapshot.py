import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_quality_snapshot as audit


@pytest.fixture
def snapshot(tmp_path):
    root = Path("data/publication")
    manifest = json.loads((root / "public_snapshot.json").read_bytes())
    exports = audit.presences.exports(root)
    national = json.loads(exports["presenze.json"])
    files = {k: v["sha256"] for k, v in manifest["files"].items()}
    files.update({k: sha256(v).hexdigest() for k, v in exports.items()})
    files.update({"companies.json": "a"*64, "minime.json": "b"*64})
    with open("data/source_registry/territorial_authorities.csv", newline="") as stream:
        owners = {r["authority_key"]: dict(authority=r["authority_key"], series=[], presences=0,
                  cards=0, minimal=0, missing_names=0) for r in csv.DictReader(stream)}
    for s in national["series"]:
        row = owners[s["authority_key"]]
        row["presences"] += s["presences"]
        row["minimal"] += s["presences"]
        row["series"].append(dict(
            source=s["source_key"], register=s["register_key"], role=s["population_scope"],
            coverage=s.get("coverage", "national"), url=s["source_url"], sha256=s["sha256"],
            basis=s["digest_basis"], presences=s["presences"], cards=0, missing_names=0,
            minimal=s["presences"], edition=s["reference_date"] if s["date_basis"] == "source_reference" else None,
            observation=s["reference_date"] if s["date_basis"] == "observation" else None))
    totals = dict(authorities=len(owners), series=len(national["series"]), names=0, missing_names=0,
                  cards=0, minimal=national["total"], presences=national["total"], with_cards=0,
                  with_presences=sum(r["presences"] > 0 for r in owners.values()))
    report = dict(schema_version=1, selector=manifest["release_tag"], files=files, totals=totals,
                  authorities=list(owners.values()), run="123-1", revision="a"*40,
                  checked_at="2020-12-28T01:00:00Z", robot_sha256=sha256(b"{}").hexdigest())
    (tmp_path / "qualita.json").write_text(json.dumps(report))
    (tmp_path / "state.json").write_bytes(b"{}")
    (tmp_path / "qualita-stato.txt").write_text("Verificato nel ciclo 123-1\n")
    with (tmp_path / "indicatori.csv").open("w", newline="") as stream:
        keys = ("run", "checked_at", "revision", "robot_sha256")
        writer = csv.writer(stream)
        writer.writerow([*keys, *audit.FIELDS])
        writer.writerow([report[k] for k in keys] + [totals.get(k, 0) for k in audit.FIELDS])
    return tmp_path, report


def test_offline_and_live_mismatch(snapshot, monkeypatch):
    folder, _ = snapshot
    monkeypatch.setattr(audit.public_snapshot, "download", lambda *_: b"wrong")
    result = audit.verify(folder)
    assert result["pages_verified"] is None and result["local_pins"] == 7
    with pytest.raises(ValueError, match="Pages mismatch"):
        audit.verify(folder, live=True)


@pytest.mark.parametrize("file", ["state.json", "indicatori.csv", "qualita-stato.txt"])
def test_mixed_cycle(snapshot, file):
    folder, _ = snapshot
    path = folder / file
    path.write_text(path.read_text() + path.read_text().splitlines()[-1])
    with pytest.raises(ValueError):
        audit.verify(folder)


@pytest.mark.parametrize("change", ["swap", "duplicate", "balance", "clock", "pin", "authority"])
def test_stale_evidence_with_unchanged_national_total(snapshot, change):
    folder, report = snapshot
    rows = [r for r in report["authorities"] if r["series"]]
    first = rows[0]["series"][0]
    if change == "swap":
        rows[0]["series"][0], rows[1]["series"][0] = rows[1]["series"][0], first
    elif change == "duplicate":
        rows[0]["series"].append(first)
    elif change == "balance":
        first["minimal"] += 1
    elif change == "clock":
        first["edition"], first["observation"] = first["observation"], first["edition"]
    elif change == "pin":
        report["files"]["presenze.csv"] = "0"*64
    else:
        rows[0]["authority"] = rows[1]["authority"]
    (folder / "qualita.json").write_text(json.dumps(report))
    with pytest.raises(ValueError):
        audit.verify(folder)
