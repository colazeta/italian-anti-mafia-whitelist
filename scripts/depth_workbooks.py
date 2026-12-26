"""Read back the exact joint or paired spreadsheet and Word originals, with no public output rows."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
import logging
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from white_list_archive.publishing.observations import OBSERVATIONS
from white_list_archive.storage.capture_catalogue import CaptureCatalogue
from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for


PAIRS = {
    "latina": (("latina-robot-discovery", "b2bba382-3921-4461-b839-8f301e2e07c7"),
               ("latina-robot-discovery", "300ddc52-b8ca-42a4-95d9-469263816d9c")),
    "novara": (("novara-robot-discovery", "00dd193f-56ec-4929-a395-884974ad5362"),
               ("novara-robot-discovery", "e21f952a-1a25-4a74-930a-2fdc701e671e")),
    "mantova": (("mantova-robot-discovery", "f3d207ed-d658-42fc-92d5-867704c4c37c"),),
    "terni": (("terni-robot-discovery", "1932dcf5-f04f-4502-aba1-d5df34379480"),),
    "vicenza": (("vicenza-listed", "728ad71f-dfe7-4078-bff6-c6cf85e23291"), ("vicenza-applicants", "f0040a4b-73f4-48e0-9da5-71da54b0c6f2")),
}
METRICS = set(("listed applicant applicant_strict listed_rows applicant_rows review_distinct extra_listing_candidates "
               "text_listing_rows formula_rows layout_issues no_review no_note complete_dates exact_code "
               "valid_code unique_code named formulas sections listed_excluded_rows listed_agree_rows listed_repetitions "
               "combined_rows unassigned_rows").split())
METRICS.update(role + "_" + reason for role in ("listed", "applicant")
               for reason in ("collision", "repeated", "status", "sector", "date", "identifier",
                              "unusable", "secondary", "overlap"))


def require(ok):
    if not ok:
        raise ValueError("workbook check refused")


def pins(key):
    if key in ("vicenza", "latina"):
        source = Path(__file__).parents[1] / "data/source_registry/reviewed_capture_bindings.json"
        pair = [r for r in json.loads(source.read_bytes())["bindings"] if r["authority_key"] == key]
        require([r["population_scope"] for r in pair] == ["listed", "applicant"])
        return pair
    if key == "novara":
        listed = dict(
            sha256="db8376d3a4fc4994e77f1f6261b482753eba7d2325b66513df6b04e0cd09c6e4", byte_size=37064,
            url="https://prefettura.interno.gov.it/sites/default/files/0/2026-12/imprese-iscritte-white-list.xlsx")
        return [listed, OBSERVATIONS[key]]
    return [OBSERVATIONS[key]]


def checked(raw, expected):
    require(len(raw) == expected["byte_size"] and sha256(raw).hexdigest() == expected["sha256"])
    return raw


def validate(metrics):
    report = {k: v for k, v in metrics.items() if k in METRICS}
    require(all(type(v) is int and 0 <= v <= 10000 for v in report.values()))
    require({"listed", "listed_rows", "applicant_rows"} <= report.keys())
    return report


def analyze(key, folder):
    docs = [checked((folder / f"{i}.bin").read_bytes(), pin) for i, pin in enumerate(pins(key))]
    if key == "terni":
        import depth_terni
        return dict(counts=validate(depth_terni.diagnostics(*docs)), candidate=False)
    if key == "mantova":
        import depth_mantova as reader
        values = reader.diagnostics(*docs)
    elif key == "latina":
        import depth_latina as reader
        values = reader.diagnostics(*docs)
    elif key == "novara":
        import depth_novara as reader
        values = reader.diagnostics(*docs)
    else:
        import depth_vicenza as reader
        values = reader.profile(*docs)
    report = validate(values)
    try:
        decision = reader.review(*docs)
    except ValueError:
        return dict(counts=report, candidate=False)
    require(all(report[k] == decision[k] for k in ("listed", "applicant", "listed_rows", "applicant_rows")))
    return dict(counts=report, candidate=True)


def process(key, folder, progress):
    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config), config)
    evidence = []
    for i, ((source, cid), pin) in enumerate(zip(PAIRS[key], pins(key), strict=True)):
        progress["index"] = i
        manifest, receipt = load_catalogued_capture(CaptureCatalogue(store), source_key=source, capture_id=cid)
        require(manifest["resource_url"] == pin["url"] and manifest["sha256"] == pin["sha256"]
                and manifest["byte_size"] == pin["byte_size"])
        raw = checked(store.read_verified(manifest), pin)
        with (folder / f"{i}.bin").open("xb") as target:
            target.write(raw)
        evidence.append(dict(sha256=pin["sha256"], captured_at=manifest["captured_at"],
                             catalogue_sha256=receipt["catalogue_record_sha256"]))
    progress["stage"] = "offline"
    child = subprocess.run([sys.executable, __file__, key, str(folder)], env={"PYTHONUTF8": "1"},
                           capture_output=True, timeout=300, check=True)
    metrics = json.loads(child.stdout)
    if "refused" in metrics:
        require(type(metrics["refused"]) is int and 0 <= metrics["refused"] <= 20)
        return dict(authority=key, refused=metrics["refused"], candidate=False, approved=False)
    return dict(authority=key, evidence=evidence, counts=validate(metrics["counts"]),
                candidate=metrics["candidate"] is True, approved=False, publications=0)


def main(args):
    key = args[0]
    require(key in PAIRS)
    progress = {"stage": "catalogue"}
    logging.disable(logging.CRITICAL)
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            if len(args) == 2:
                try:
                    result = analyze(key, Path(args[1]))
                except ValueError as exc:
                    code = re.fullmatch(r"Vicenza check ([0-9]{1,2})", str(exc))
                    result = {"refused": int(code[1]) if code else 20}
            else:
                with tempfile.TemporaryDirectory() as root:
                    result = process(key, Path(root), progress)
    except Exception:
        print(json.dumps({"authority": key, "status": "blocked", **progress}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return int(len(args) == 1 and "refused" in result)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
