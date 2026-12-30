"""Second, credential-free pass over the historical page-only observations."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import traceback

from fiscal_archived_positions import _stage
import fiscal_grid_anchors as grid
import fiscal_page_profiles as profiles
import fiscal_row_anchors as fields
from white_list_archive.publishing import public_contract, public_snapshot
from white_list_archive.semantic.field_repair import review
from white_list_archive.semantic.locator_replay import replay


# Exact registry in the public snapshot and the scope of the previous
# protected readback (52425402240 / 162171544877). Only original PDFs.
REGISTRY = "c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7"
# Observations, prior page-only observations and byte size. Original hashes
# are bound by the exact registry, then cross-checked against the pilot.
PINS = {
    "agrigento-listed": (855, 855, 858929),
    "ancona-combined": (577, 577, 1439904),
    "ascoli-piceno-applicants": (57, 57, 61123),
    "ascoli-piceno-listed": (544, 544, 474484),
    "asti-applicants": (17, 17, 342446),
    "asti-listed": (284, 284, 1549730),
    "avellino-applicants": (244, 244, 387247),
    "avellino-listed": (383, 383, 990198),
    "barletta-andria-trani-listed": (493, 493, 1949183),
    "benevento-applicants": (204, 204, 347366),
    "benevento-listed": (734, 734, 928183),
    "brindisi-applicants": (26, 26, 317271),
    "brindisi-listed": (385, 385, 2447798),
    "cagliari-applicants": (51, 51, 125176),
    "cosenza-combined": (1334, 1334, 1077994),
    "cremona-combined": (187, 187, 438436),
    "firenze-applicants": (125, 125, 350462),
    "forli-cesena-combined": (749, 749, 485001),
    "genova-applicants": (110, 6, 435460),
    "gorizia-applicants": (10, 10, 143930),
    "laquila-applicants": (276, 276, 532439),
    "laquila-listed": (419, 419, 460894),
    "napoli-applicants": (2571, 2571, 3566448),
    "napoli-listed": (2259, 2259, 3081398),
    "pesaro-urbino-combined": (484, 484, 685269),
}
# First protected proof #1024 (52435164117 / 162204300237). For each
# series pin its recovered rows, recovered geometries and COMPLETE map.
FIRST = {
    "agrigento-listed": (855, 0, "329177cff50c4135dc7d89c7675b3537fc9465ca27c600588ab1c15bd5ab532d"),
    "ancona-combined": (567, 0, "14bc5835ba6f3b78e6783cbecd23306e6520c417d8498de0585169a1e876e1ee"),
    "ascoli-piceno-applicants": (0, 53, "5c511072736b1d282ac66b34dac48b2a7d372011e3606f446ca0193edc6ab76e"),
    "ascoli-piceno-listed": (0, 468, "018584fbec6b61243843b712b0464a13d26439c7ac3fbe3f255aae39da53693c"),
    "asti-applicants": (17, 0, "3ed5ec9f37b53f62592d7f1f25f59d845794b5e40b8d79fe300017b0f5e92dc9"),
    "asti-listed": (0, 269, "646ec0c4397de81b79a9d82b06c3a83efc98989b3280c5a74d71d078bcd8edea"),
    "avellino-applicants": (0, 244, "37a1e3987776e0afa0d47a9ade38ace0a70221e7c139179428af6f2cb4e3e087"),
    "avellino-listed": (0, 380, "27bd076f9eef9bebc85dd982423297adbccce810e2163e0a07e78e7183f829d5"),
    "barletta-andria-trani-listed": (385, 0, "6bcb11f8ce09f8f121dc6a634c7f1e1cede3f85d0c19f8e508f87a4804485e83"),
    "benevento-applicants": (0, 204, "8791d87f1c22893b5494e884fe57552c5fdebca75e8d6a47b2264c3f51e078be"),
    "benevento-listed": (0, 734, "48650cc6b26ee5da8fa4de8e23bc848f33e4cda4dbc0a1df7cd858c8a4652a5d"),
    "brindisi-applicants": (26, 0, "6b11d4b7eadfec3b10f6bf7a0315938b1301d8e486ad361be0eb750d5ded5e39"),
    "brindisi-listed": (368, 0, "1943ae1f6a5abc4af8bb2e178d228832b37986770f27f2769640edbc2fcdaa87"),
    "cagliari-applicants": (51, 0, "65cc37827641005d6e14ab394c3372fb298d6abdef45e96c07ab3a89c8a889dd"),
    "cosenza-combined": (0, 1334, "a0640d115ceaa6dcd813f151bbb426953434a6e76974aadd599f2e45ba902704"),
    "cremona-combined": (187, 0, "cdfb5b796aef0202b17699ce99eb141be0f9ee542bb4c810efe2ef73e2fefe35"),
    "firenze-applicants": (0, 125, "e771bf3fad962c189a29988815bd183911ebb1cbdb40b76248bcdf96f2ce710e"),
    "forli-cesena-combined": (0, 749, "0847c4cad2c78278d1364d629eca4cd15a5d31a310c4f5b3f9dab84b3967ee66"),
    "genova-applicants": (0, 6, "6c1d6e9fb52f09000d0cdb0647142dda352ed0fb0962cb0bc382775bb0d9c9d1"),
    "gorizia-applicants": (0, 9, "cb2cea0a8b12ea83abfd06eea09582b0e0a16f5ea2132da7c35fc3cabcf02f14"),
    "laquila-applicants": (276, 0, "142775a80e54e91a034070974e528b98b2a829e4e273c072bd385852ab278dd6"),
    "laquila-listed": (419, 0, "c15c12600db5965a79b59e3e5f9046a127da0b36495b47a0d40e6475d5844d38"),
    "napoli-applicants": (2571, 0, "9dd78580e09959c3f5be0e6020b51aed1b4403c07a504f273d8c27c0b1234c9c"),
    "napoli-listed": (2259, 0, "8cbaa99c52a53cbf01d0d7e7ac21fb3f7aefb3e71d4467131b8f417caad33e58"),
    "pesaro-urbino-combined": (484, 0, "542c72298112ead32f85050a8413f53c4ccd31650f019e384316a1c4beee196b"),
}
PAGE = re.compile(r"p[1-9][0-9]*")
ROW = re.compile(r"p[1-9][0-9]*:t[1-9][0-9]*:r[1-9][0-9]*")
BOX = re.compile(r"p[1-9][0-9]*(?::t[1-9][0-9]*)?:x([0-9]+)-([0-9]+):y([0-9]+)-([0-9]+)")
SUPPLEMENT = {**grid.SUPPLEMENT, "ancona-combined": "combined-unaltered-field-v2"}
RULES = {
    "row": {"grid-table-row-v1", "profile-table-row-v1", "napoli-printed-and-reviewed-v1",
            "napoli-printed-row-v1", "combined-grid-v1", "cagliari-application-grid-v1",
            "agrigento-grid-v1"},
    "geometry": {"grid-date-anchor-v1", "grid-label-anchor-v1", "profile-date-anchor-v1",
                 "genova-split-grids-v1", "gorizia-fiscal-glyph-v1", "cosenza-name-start-v1",
                 "forli-record-start-v1", *SUPPLEMENT.values()},
}
COMMON = ("source_key", "authority_key", "register_key", "population_scope", "reference_date")


def _check(condition):
    if not condition:
        raise ValueError("Unverified page refinement")


def _route(key):
    routes = [mod.refine for group, mod in (
        (fields.SOURCES, fields), (grid.SOURCES, grid), (profiles.PROFILES, profiles)
    ) if key in group]
    _check(len(routes) == 1)
    return routes[0]


def selection(path):
    base = Path("data/publication")
    manifest = json.loads((base / "public_snapshot.json").read_bytes())
    public_snapshot.validate_manifest(manifest)
    raw = Path(path).read_bytes()
    public_snapshot.verify(raw, manifest["files"]["registry.json"], "registry.json")
    _check(sha256(raw).hexdigest() == REGISTRY)
    registry = json.loads(raw)
    public_contract.validate_registry(registry)
    sources = json.loads((base / "multi_prefecture_pilot.json").read_bytes())["sources"]
    groups = defaultdict(list)
    for record in registry["records"]:
        if record["source_key"] in PINS:
            groups[record["source_key"]].append(record)
    cfg = {v["source_key"]: v for v in sources}
    metadata = {v["source_key"]: v for v in registry["meta"]["sources"]}
    _check(len(cfg) == len(sources) and len(metadata) == len(registry["meta"]["sources"]))
    _check(groups.keys() == PINS.keys() == fields.SOURCES | set(profiles.PROFILES) | set(grid.SOURCES))
    _check(FIRST.keys() == PINS.keys() and SUPPLEMENT.keys() <= PINS.keys())
    sizes = {}
    tasks = []
    for key, (n, _, size) in PINS.items():
        _route(key)
        item = cfg[key]
        digest = item["sha256"]
        _check(digest not in sizes and re.fullmatch("[a-f0-9]{64}", digest))
        _check(all(metadata[key][f] == item[f] for f in (*COMMON, "sha256", "parser")))
        _check(len(groups[key]) == item["expected_source_rows"] == n)
        _check(all(all(row[k] == item[k] for k in COMMON) and row["capture_sha256"] == digest
                   and review(row)["locator"]["state"] == "unavailable" for row in groups[key]))
        sizes[digest] = size
        tasks.append((item, groups[key]))
    _check(len(sizes) == 25 and sum(sizes.values()) == 23_476_769)
    return sizes, tasks


def _validate_positions(key, before, after):
    """No page extrapolation, no virtual table number and no mixed coordinates."""
    _check(before["precision"] == "page" and all(PAGE.fullmatch(p) for p in before["positions"]))
    new = after["positions"]
    _check(type(new) is list and new and list(dict.fromkeys(p.split(":")[0] for p in new)) == before["positions"])
    _check(len(set(new)) == len(new))
    level = after["precision"]
    _check(after["rule"] in RULES[level])
    if after["rule"] in SUPPLEMENT.values():
        _check(SUPPLEMENT.get(key) == after["rule"])
    if level == "row":
        _check(all(ROW.fullmatch(p) for p in new))
        return
    if after["rule"] == "genova-split-grids-v1":
        _check(key == "genova-applicants" and len(new) == 3 and ROW.fullmatch(new[0]) and ROW.fullmatch(new[2])
               and new[0].startswith("p7:t1:") and new[2].startswith("p7:t2:"))
        new = [new[1]]
    for value in new:
        match = BOX.fullmatch(value)
        _check(match)
        a, b, c, d = map(int, match.groups())
        _check(0 <= a < b < 10_000_000 and 0 <= c < d < 10_000_000)


def balance(cfg, records, before, after):
    key = cfg["source_key"]
    n, prior, _ = PINS[key]
    _check(len(records) == len(before) == len(after) == n)
    _check(before.keys() == after.keys() == {r["record_locator"] for r in records})
    counts, rules, used = Counter(), Counter(), set()
    for record in records:
        locator = record["record_locator"]
        old, new = before[locator], after[locator]
        _check(old["capture_sha256"] == record["capture_sha256"] == cfg["sha256"]
               and (old["parser"], old["version"]) == (record["parser_name"], record["parser_version"])
               and old["rule"] == "source-replay-v1" and old["positions"]
               and old.keys() == new.keys() == {"capture_sha256", "parser", "version", "rule",
                                               "positions", "precision"}
               and all(old[k] == new[k] for k in ("capture_sha256", "parser", "version")))
        if old["precision"] == "row":
            _check(old == new and all(ROW.fullmatch(p) for p in old["positions"]))
            counts["prior_rows"] += 1
        else:
            _check(old["precision"] == "page" and all(PAGE.fullmatch(p) for p in old["positions"]))
            if old == new:
                counts["remaining_pages"] += 1
                continue
            _validate_positions(key, old, new)
            counts[new["precision"]] += 1
            rules[new["rule"]] += 1
        _check(not used.intersection(new["positions"]))
        used.update(new["positions"])
    _check(counts["prior_rows"] == n - prior and sum(counts.values()) == n)
    # A reproducible commitment over the complete private mapping, including
    # every unrefined observation. Never send the mapping to the logger.
    raw = json.dumps(after, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    return dict(status="checked", previous=prior, prior_rows=n - prior, rows=counts["row"],
                geometry=counts["geometry"], remaining_pages=counts["remaining_pages"],
                mapping_sha256=sha256(raw).hexdigest(), rules=dict(rules))


def _supplement(path, cfg, records, result, evidence):
    """Only after reproducing the frozen first map. One credit per record."""
    key = cfg["source_key"]
    if key == "ancona-combined":
        from white_list_archive.parsers.ancona_combined import _EXPECTED_PAGES as pages
        signatures = {row["record_locator"]: fields._identity(row, fields.ENTRY) for row in records}
    else:
        pages = grid.SOURCES[key].pages
        signatures = {row["record_locator"]: grid._signature(key, row) for row in records}
    repeated = Counter(signatures.values())
    identifiers = Counter(r["identifier_field_raw"].upper() for r in records)
    occupied = {pos for item in result.values() if item["precision"] != "page" for pos in item["positions"]}
    rectangles = set()
    candidates = {}
    for record in records:
        locator = record["record_locator"]
        sig, old = signatures[locator], result[locator]
        if old["precision"] != "page" or sig not in evidence or repeated[sig] != 1:
            continue
        if key == "ancona-combined" or key.startswith("ascoli-piceno-"):
            if identifiers[record["identifier_field_raw"].upper()] != 1:
                continue
        anchors = evidence[sig]
        if not anchors or list(dict.fromkeys(f"p{f.page}" for f in anchors)) != old["positions"]:
            raise ValueError("Incomplete field coverage")
        for field in anchors:
            rect = (field.page, field.position.split(":x")[-1])
            _check(rect not in rectangles)
            rectangles.add(rect)
            if field.physical_row:
                _check(field.physical_row not in occupied)
                occupied.add(field.physical_row)
        candidates[locator] = anchors
    if not candidates:
        return result
    body = Path(path).read_bytes()
    _check(sha256(body).hexdigest() == cfg["sha256"])
    improved = dict(result)
    try:
        accepted = grid.confirm_pdf(body, pages, candidates)
    except grid.DocumentGate as exc:
        if str(exc) != "repaired" or not key.startswith("ascoli-piceno-"):
            raise
        # A veto applies to the new cross-page fields, never to the separately
        # pinned first map. Keep *every* new field at page precision.
        proof = grid.inspect_structure(body, pages)
        raise _DeclinedFields(proof) from None
    for locator in accepted:
        improved[locator] = dict(result[locator], precision="geometry", rule=SUPPLEMENT[key],
                                 positions=[f.position for f in candidates[locator]])
    return improved


class _DeclinedFields(Exception):
    """No v2 position accepted from a reconstructed document."""


def _conserve(key, report):
    rows, geometry, digest = FIRST[key]
    extra = report["geometry"] - geometry
    rules = set(SUPPLEMENT.values()) & report["rules"].keys()
    _check(report["rows"] == rows and extra >= 0)
    if extra:
        _check(rules == {SUPPLEMENT.get(key)} and report["mapping_sha256"] != digest
               and report["rules"][SUPPLEMENT[key]] == extra)
    else:
        _check(not rules and report["mapping_sha256"] == digest)


def _after_first(path, cfg, records, previous, result, evidence, *, residue=False, sections=False):
    key = cfg["source_key"]

    def finish(report, mapping):
        if not residue or not report["remaining_pages"]:
            return report
        from fiscal_row_residue import measure
        extra = {"sections": True} if sections else {}
        return dict(report, extension=measure(path, cfg, records, mapping, report, evidence, **extra))

    first = balance(cfg, records, previous, result)
    _check((first["rows"], first["geometry"], first["mapping_sha256"]) == FIRST[key])
    if not evidence:
        return finish(first, result)
    try:
        upgraded = _supplement(path, cfg, records, deepcopy(result), evidence)
    except _DeclinedFields as exc:
        _conserve(key, first)
        veto = dict(exc.args[0], reason="pymupdf_repair", added=0)
        return finish(dict(first, supplement_veto=veto), result)
    for loc, old in result.items():
        new = upgraded[loc]
        _check(old == new or (old["precision"] == "page" and new["precision"] == "geometry"
                              and SUPPLEMENT[key] == new["rule"]))
    report = balance(cfg, records, previous, upgraded)
    _conserve(key, report)
    return finish(report, upgraded)


def _verify_one(task):
    directory, cfg, records, *mode = task
    key = cfg["source_key"]
    step = "input"
    try:
        with open(os.devnull, "w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
            path = Path(directory) / cfg["sha256"]
            _check(path.is_file() and not path.is_symlink() and path.stat().st_size == PINS[key][2])
            step = "baseline"
            previous = replay(path, cfg, records)
            step = "refine"
            evidence = {}
            options = {"evidence": evidence} if key in SUPPLEMENT else {}
            result = _route(key)(path, cfg, records, deepcopy(previous), **options)
            step = "balance"
            _check(mode in ([], [False], [True], [True, True]))
            return key, _after_first(path, cfg, records, previous, result, evidence,
                                     residue=bool(mode and mode[0]), sections=len(mode) == 2)
    except grid.DocumentGate as exc:
        return key, dict(status="held", stage=str(exc), lines=[])
    except Exception as exc:
        # Fixed stage and code locations only. Never print library exceptions
        # or any fragment of the source, paths or private store responses.
        trace = [frame.lineno for frame in traceback.extract_tb(exc.__traceback__)
                 if Path(frame.filename).name in {Path(__file__).name, "fiscal_grid_anchors.py",
                                                   "fiscal_page_profiles.py", "fiscal_row_anchors.py"}]
        return key, dict(status="held", stage=step, lines=trace[-5:])


def validate(results):
    _check(results.keys() == PINS.keys())
    total = Counter()
    for key, (n, previous, _) in PINS.items():
        value = results[key]
        if value["status"] == "held":
            _check(value.keys() == {"status", "stage", "lines"}
                   and value["stage"] in {"input", "baseline", "refine", "balance", "locked", "page_count",
                                          "repaired", "pdfium_structure", "poppler_structure"}
                   and type(value["lines"]) is list and len(value["lines"]) <= 5
                   and all(type(i) is int and 0 < i < 10000 for i in value["lines"]))
            total["held_series"] += 1
            total["unverified"] += previous
            continue
        allowed = {"status", "previous", "prior_rows", "rows", "geometry", "remaining_pages", "mapping_sha256", "rules"}
        if "supplement_veto" in value:
            allowed.add("supplement_veto")
            veto = value["supplement_veto"]
            _check(key in ("ascoli-piceno-listed", "ascoli-piceno-applicants")
                   and (value["rows"], value["geometry"], value["mapping_sha256"]) == FIRST[key]
                   and veto.keys() == {"pdfium_xref_valid", "poppler_warnings", "pages_confirmed", "reason", "added"}
                   and type(veto["pdfium_xref_valid"]) is type(veto["poppler_warnings"]) is bool
                   and type(veto["pages_confirmed"]) is int and veto["pages_confirmed"] == grid.SOURCES[key].pages
                   and veto["reason"] == "pymupdf_repair"
                   and type(veto["added"]) is int and veto["added"] == 0)
        _check(value["status"] == "checked" and value.keys() == allowed)
        _check(value["previous"] == previous and value["prior_rows"] == n - previous
               and re.fullmatch("[a-f0-9]{64}", value["mapping_sha256"]))
        _check(all(type(value[s]) is int and value[s] >= 0
                   for s in ("previous", "prior_rows", "rows", "geometry", "remaining_pages")))
        _check(value["rows"] + value["geometry"] + value["remaining_pages"] == previous)
        counts = value["rules"]
        _check(isinstance(counts, dict) and counts.keys() <= RULES["row"] | RULES["geometry"]
               and all(type(x) is int and x > 0 for x in counts.values()))
        for level in ("row", "geometry"):
            _check(sum(counts.get(k, 0) for k in RULES[level]) == value["rows" if level == "row" else level])
        _conserve(key, value)
        total["checked"] += 1
        total.update({k: value[k] for k in ("rows", "geometry", "remaining_pages", "prior_rows")})
    _check(total["unverified"] + total["remaining_pages"] + total["rows"] + total["geometry"] ==
           sum(v[1] for v in PINS.values()))
    return dict(summary=dict(total), series=results)


def _finish(reports, *, sections=False, originals=None):
    if sections:
        import fiscal_row_sections
        _check(fiscal_row_sections.REGISTRY == REGISTRY)
        return fiscal_row_sections.finish(reports, validate, originals=originals)
    from fiscal_row_residue import finish
    return finish(reports, validate)


def offline(path, directory, *, residue=False, sections=False):
    _check(not sections or residue)
    _, tasks = selection(path)
    with ProcessPoolExecutor(max_workers=2) as pool:
        flags = (residue, sections) if sections else (residue,)
        reports = dict(pool.map(_verify_one, [(directory, cfg, rows, *flags) for cfg, rows in tasks]))
    if residue:
        _finish(reports, sections=sections)  # Verify the historical commitments in both processes.
        return dict(series=reports)
    return validate(reports)


def run(store, path, *, residue=False, sections=False):
    _check(not sections or residue)
    sizes, _ = selection(path)
    with TemporaryDirectory() as work:
        profile = _stage(store, sizes, Path(work))
        if sections:
            _check(profile == dict(objects_requested=25, objects_verified=25, bytes_verified=23476769))
        result = subprocess.run(
            [sys.executable, "scripts/fiscal_row_precision.py", *(["--residue"] if residue else []),
             *(["--sections"] if sections else []), str(path), work],
            env={"PATH": os.environ["PATH"], "HOME": work, "TMPDIR": work,
                 "LANG": "C.UTF-8", "PYTHONPATH": "src:scripts"},
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=600,
        )
        _check(0 < len(result.stdout) < 28000)
        payload = json.loads(result.stdout)
        if sections:
            _check(payload.keys() == {"series"})
        series = payload["series"]
        if residue:
            report = _finish(series, sections=sections, originals=profile)
        else:
            report = validate(series)
    return dict(report, originals=profile, registry=REGISTRY)


def archive(path):
    if (os.getenv("GITHUB_REF") != "refs/heads/main" or os.getenv("GITHUB_JOB") != "protected-pairs"
            or os.getenv("GITHUB_REPOSITORY") != "colazeta/italian-anti-mafia-whitelist"
            or os.getenv("GITHUB_EVENT_NAME") != "push" or not re.fullmatch("[a-f0-9]{40}", os.getenv("GITHUB_SHA", ""))):
        return 1
    saved = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
            event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
            head = event["head_commit"]
            if head["id"] != os.environ["GITHUB_SHA"] or "[row-precision]" not in head["message"].split():
                return 1
            options = {}
            if "[row-residue]" in head["message"]:
                tokens = head["message"].split()
                _check(all(tokens.count(mark) == head["message"].count(mark) == 1
                           for mark in ("[row-precision]", "[row-residue]")))
                options["residue"] = True
            if "[row-sections]" in head["message"]:
                _check(options.get("residue") and head["message"].split().count("[row-sections]") == 1
                       and head["message"].count("[row-sections]") == 1 and event["ref"] == "refs/heads/main"
                       and event["after"] == head["id"]
                       and event["repository"]["full_name"] == os.environ["GITHUB_REPOSITORY"])
                options["sections"] = True
            from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
            config = StoreConfig.from_env()
            result = run(EvidenceStore(client_for(config), config), path, **options)
            message = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
            _check(len(message) < 28000)
    except (Exception, SystemExit):
        print("Row precision unavailable")
        return 1
    finally:
        logging.disable(saved)
    print("Row precision", message)
    return int(result["summary"].get("checked") != 25 or result["summary"].get("prior_rows") != 104
               or result["summary"].get("held_series", 0) != 0
               or result["originals"] != dict(objects_requested=25, objects_verified=25, bytes_verified=23476769))


if __name__ == "__main__":
    sections = len(sys.argv) == 5 and sys.argv[1:3] == ["--residue", "--sections"]
    residue = sections or (len(sys.argv) == 4 and sys.argv[1] == "--residue")
    if not residue and len(sys.argv) != 3:
        sys.exit(1)
    if not residue and sys.argv[1] == "--archive":
        sys.exit(archive(Path(sys.argv[2])))
    try:
        print(json.dumps(offline(Path(sys.argv[-2]), Path(sys.argv[-1]), residue=residue, sections=sections),
                         sort_keys=True))
    except Exception:
        sys.exit(1)
