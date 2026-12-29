"""One private read-back of selected source bytes, independent of the robot's current URLs."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from white_list_archive.publishing import presences, structural_rows

BASE = Path("data/publication")
SELECTION = "3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09"
CONFIG = "6ed3e0ee4aba0e444718f1023800339812b86920e95a93d983af3931e6d1ffde"
REVISION = "506e681e4b7ac85ac57ede4c2845612c982216d1"
INDEX = "5c624fdb96f811e5b7fd040bca948367d99b54069cea0dbc1f38a22256b66d43"
OBJECT_PLAN = "c98afe8a119ff4090d05db7fd3174e17aae126ba8d5da17f8e896a415be4b2ec"
MARKER = "[original-evidence]"
REPO = "colazeta/italian-anti-mafia-whitelist"
PAIRED = {"salerno": ("applicant", "listed"), "varese": ("listed",), "sondrio": ("applicant", "listed")}
LEGACY = {
    "lodi-listed": ("0cb78eec4e7c902a9ec9e6fa3b64ef52c276a2de32cd86cba3e59cf68775d945", 36404),
    "milano-combined": ("fe508b739494d6af29e494f90ac45646a3d24c6bd7bd5448ccaed4d779096b6d", 968796),
}


def require(ok):
    if not ok:
        raise ValueError("Unverified original selection")


def digest(value):
    return sha256(value).hexdigest()


def selection():
    raw = presences.exports(BASE)["presenze.json"]
    require(digest(raw) == SELECTION)
    rows = json.loads(raw)["series"]
    require(len({s["source_key"] for s in rows}) == len(rows) == 188)
    require(len({s["authority_key"] for s in rows}) == 106 and sum(s["presences"] for s in rows) == 85088)
    return {s["source_key"]: s for s in rows}


def _configs():
    raw = (BASE / "multi_prefecture_pilot.json").read_bytes()
    require(digest(raw) == CONFIG)
    sources = json.loads(raw)["sources"]
    result = {c["source_key"]: c for c in sources}
    require(len(result) == len(sources) == 142)
    replaced = set()
    for stem, expected in presences.SELECTION.items():
        trial = json.loads((BASE / "archive_trials" / (stem + ".json")).read_bytes())
        require(presences.fingerprint(trial) == expected)
        for cfg in trial["config"]["sources"]:
            key = cfg["source_key"]
            require(key in result and key not in replaced)
            result[key] = cfg
            replaced.add(key)
    return result


def _index():
    blob = subprocess.check_output(["git", "show", REVISION + ":state.json"], timeout=60,
                                   env={"GIT_NO_LAZY_FETCH": "1", "PATH": os.environ["PATH"]})
    require(digest(blob) == INDEX)
    return json.loads(blob)["robots"]


def _sizes(robots):
    # The index supplies a size bound only. A capture from a different role,
    # URL or time cannot supply a missing acquisition receipt here.
    sizes = defaultdict(set)
    for area, robot in robots.items():
        require(area == robot["authority_key"])
        for src in robot["resources"].values():
            for record in src.get("capture_history", ()):
                if record.get("http_status") == 200 and record.get("capture_id"):
                    sizes[area, record["sha256"]].add(record["byte_size"])
    return sizes


def _members(item, cfg):
    mode = item["digest_basis"]
    key = item["source_key"]
    if mode == "raw":
        return [item["sha256"]]
    if key == "ragusa-listed-observed-20261226":
        from depth_workbooks import pins
        require(mode == "bundle" and item["presences"] == 209)
        group = [pin["sha256"] for pin in pins("ragusa")[:-1]]
        require(len(group) == 10 and digest("".join(group).encode("ascii")) == item["sha256"])
        return group
    require(all(item[k] == cfg[k] for k in ("authority_key", "population_scope", "register_key",
                                           "reference_date", "source_key")))
    require(item["presences"] + structural_rows.correction(item) == cfg["expected_source_rows"])
    require(presences._provenance(cfg).items() <= item.items())
    if mode == "bundle":
        return [cfg["resources"][label]["sha256"] for label in sorted(cfg["resources"])]
    require(mode == "semantic" and cfg["semantic_sha256"] == item["sha256"])
    return [cfg["sha256"]]


def plan(selected, configs, sizes):
    from depth_workbooks import pins
    members, lengths = {}, {}
    supplemental = {pin["sha256"]: pin["byte_size"] for pin in pins("ragusa")[:-1]}
    indexed = {}
    for key, row in selected.items():
        area = row["authority_key"]
        if area in PAIRED:
            continue
        parts = _members(row, configs.get(key))
        require(len(set(parts)) == len(parts) > 0)
        members[key] = parts
        for part in parts:
            require(re.fullmatch(r"[a-f0-9]{64}", part))
            if key in LEGACY:
                expected, size = LEGACY[key]
                require(part == expected)
            elif key == "ragusa-listed-observed-20261226":
                size = supplemental[part]
            else:
                size, = sizes[area, part]
                indexed[part] = size
            require(type(size) is int and 0 < size <= 8000000 and lengths.setdefault(part, size) == size)
    require(len(members) == 183 and sum(map(len, members.values())) == 207)
    require(len(indexed) == 192 and sum(indexed.values()) == 136481033)
    require(len(lengths) == 204 and sum(lengths.values()) <= 142000000)
    return members, lengths


def _read(store, part, expected, folder):
    try:
        body = store.read_verified(dict(sha256=part, byte_size=expected))
        require(type(body) is bytes and len(body) == expected and digest(body) == part)
        if folder is not None:
            with (folder / part).open("xb") as out:
                out.write(body)
        return True
    except Exception:
        return False


def _stage(store, selected, members, sizes, folder):
    semantic = {parts[0] for key, parts in members.items() if selected[key]["digest_basis"] == "semantic"}

    def fetch(part):
        return _read(store, part, sizes[part], folder if part in semantic else None)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return {part for part, ok in zip(sizes, pool.map(fetch, sizes), strict=True) if ok}


def _semantic(folder):
    """Five dated configurations only. A matching PDF/HTML alone is insufficient."""
    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.parsers import multi_prefecture_tables
    selected, configs = selection(), _configs()
    out = {}
    extensions = {"aosta": ".pdf", "potenza": ".json", "taranto": ".html"}
    for key, item in selected.items():
        area = item["authority_key"]
        if item["digest_basis"] != "semantic" or area not in extensions:
            continue
        out[key] = False
        try:
            cfg = configs[key]
            part, = _members(item, cfg)
            raw = (folder / part).read_bytes()
            require(0 < len(raw) <= 8000000 and digest(raw) == part)
            with TemporaryDirectory() as tmp:
                path = Path(tmp) / ("source" + extensions[area])
                path.write_bytes(raw)
                if area == "aosta":
                    batch = multi_prefecture_tables.PARSERS[cfg["parser"]](path, cfg)
                else:
                    batch = registry._parse_source(path, cfg)
                registry._validate_batch(cfg, batch)
                require(len(batch.records) == item["presences"]
                        and registry._semantic_digest(batch.records) == item["sha256"])
            out[key] = True
        except Exception:
            pass
    require(len(out) == 5)
    return out


def _offline(args, folder):
    # No store, token, credential files or workflow event in the reader environment.
    proc = subprocess.run([sys.executable, *args], env=dict(
        PATH="/usr/bin:/bin", PYTHONPATH="src:scripts", HOME=str(folder), TMPDIR=str(folder),
        LANG="C.UTF-8", PYTHONUTF8="1", AWS_EC2_METADATA_DISABLED="true"),
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=360)
    require(0 < len(proc.stdout) <= 8192)
    return json.loads(proc.stdout)


def _classify(selected, members, obtained, replay):
    semantic = {k for k in members if selected[k]["digest_basis"] == "semantic"}
    require(set(replay) == semantic and all(type(v) is bool for v in replay.values()))
    status = {}
    for key, components in members.items():
        if not set(components) <= obtained:
            status[key] = "bytes_unverified"
        elif key in semantic and not replay[key]:
            status[key] = "semantics_unverified"
        else:
            status[key] = "verified"
    return status


def _paired(store, area, selected):
    """Replay the two independent catalogue passes without the write-capable parent."""
    import depth_replay as depth

    rows = {r["population_scope"]: r for r in selected.values() if r["authority_key"] == area}
    require(set(rows) == set(PAIRED[area]))
    require(all(r["reference_date"] == "2026-12-26" for r in rows.values()))
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        receipts = depth.receipts(area)
        with ThreadPoolExecutor(max_workers=4) as pool:
            urls = list(pool.map(lambda entry: depth.restore(store, folder, entry), enumerate(receipts)))
        depth.tables._save(folder / "urls.json", json.dumps(urls).encode("ascii"))
        # Exactly TWO arguments select depth_replay.replay, not depth_replay.run.
        data = _offline([str(Path(depth.__file__).resolve()), area, tmp], folder)
        report = depth.safe(area, data)
        for role, item in rows.items():
            require(report[role] == item["presences"] and report[role + "_sha256"] == item["sha256"])
    return len(receipts)


def run(store):
    selected, configs = selection(), _configs()
    members, sizes = plan(selected, configs, _sizes(_index()))
    contract = digest(json.dumps(sorted(sizes.items()), separators=(",", ":")).encode())
    require(contract == OBJECT_PLAN)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        good = _stage(store, selected, members, sizes, folder)
        try:
            results = _offline([str(Path(__file__).resolve()), "--semantics", tmp], folder)
            statuses = _classify(selected, members, good, results)
        except Exception:
            # Keep raw outcomes, never credit a semantic identity on byte equality.
            statuses = _classify(selected, members, good, {
                k: False for k in members if selected[k]["digest_basis"] == "semantic"})
    catalogue = {}
    for area in PAIRED:
        keys = [k for k, row in selected.items() if row["authority_key"] == area]
        require(len(keys) == len(PAIRED[area]))
        try:
            catalogue[area] = _paired(store, area, selected)
            state = "verified"
        except (Exception, SystemExit):
            state = "catalogue_unverified"
        statuses.update(dict.fromkeys(keys, state))
    require(statuses.keys() == selected.keys())
    held = {k: v for k, v in statuses.items() if v != "verified"}
    basis = Counter(selected[k]["digest_basis"] for k in statuses if k not in held)
    return dict(schema=1, selection=SELECTION, index=INDEX, scope=contract,
                series=len(selected), verified=basis.total(), by_basis=dict(basis), held=held,
                direct_objects=len(sizes), verified_direct=len(good), direct_bytes=sum(sizes[k] for k in good),
                paired_receipts=catalogue, writes=0, publications=0)


def complete(result):
    """The same exact proof is required by the producer and the optional readback."""
    expected = dict(schema=1, selection=SELECTION, index=INDEX, scope=OBJECT_PLAN,
                    series=188, verified=188, by_basis=dict(raw=177, bundle=5, semantic=6),
                    held={}, direct_objects=204, verified_direct=204, direct_bytes=140602588,
                    paired_receipts=dict(varese=24, salerno=136, sondrio=6), writes=0, publications=0)
    # Do not let True, False or a JSON float substitute for a counter.
    return (result == expected
            and json.dumps(result, sort_keys=True, allow_nan=False) == json.dumps(expected, sort_keys=True))


def _trusted():
    from review_current_holds import _trusted as trust
    if not trust(MARKER) or os.getenv("GITHUB_REPOSITORY") != REPO:
        return False
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    message = event["head_commit"]["message"]
    return (event["repository"]["full_name"] == REPO and event["ref"] == "refs/heads/main"
            and event["after"] == os.environ["GITHUB_SHA"] and message.count(MARKER) == 1
            and message.split().count(MARKER) == 1 and subprocess.check_output(
                ["git", "rev-parse", "HEAD"], timeout=10).decode().strip() == event["after"])


def main(args):
    saved = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            if len(args) == 2 and args[0] == "--semantics":
                result = _semantic(Path(args[1]))
                prefix, ok = "", True
            elif not args and _trusted():
                from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
                cfg = StoreConfig.from_env()
                result = run(EvidenceStore(client_for(cfg), cfg))
                prefix = "Selected originals "
                ok = complete(result)
            else:
                return 1
            text = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
        print(prefix + text)
        return int(not ok)
    except (Exception, SystemExit):
        print("Original check unavailable")
        return 1
    finally:
        logging.disable(saved)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
