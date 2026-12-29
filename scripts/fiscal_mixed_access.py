"""Private reconciliation of six selected editions. No row, key or status is exported."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
import json
import logging
import os
from pathlib import Path
import re
import traceback

import fiscal_minimal_review as national
from white_list_archive.parsers import oristano_ods, selective
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing import access_audit, companies, documentary_depth as depth
from white_list_archive.publishing import official_names, presences, public_artifact, source_positions
from white_list_archive.publishing.publication_handoff import records_digest
from white_list_archive.semantic.fiscal_audit import key

# National products after the authorised Savona supplement. The reviewed public
# subsets predate some name restorations and cannot replace this final index.
FILES = {
    "companies.json": (22238078, "9979542168bc86255434b5813adc9afc1db81d6de8840666e505d1a68847f8fc"),
    "presenze.json": (86008, "3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09"),
    "minime.json": (11321, "5e9b130d4217fb3b1bb024380bf5588ecec9128428ad8062babaf876c4da6c6a"),
}
# Read-back snapshots in job 162181758800, run 52428473024. Recheck in memory.
SNAPSHOTS = {
    "venezia": "8aea359b7e9294d1082e06fc1a60d80c695a7dee25844022b2819970c196000c",
    "savona": "e93f1e93bb908dc7d4d016222564fd3f81de81a7eda963b3fb7e933fc0ff82d6",
}
TRIALS = {"oristano": depth.ORISTANO_TRIAL, "venezia": depth.VENEZIA_TRIAL, "savona": depth.SAVONA_TRIAL}
CARDS = {**{k: v[3] for k, v in depth.ORISTANO_COUNTS.items()},
         **{k: v[3] for k, v in depth.VENEZIA_COUNTS.items()},
         **{k: v[2] for k, v in depth.SAVONA_COUNTS.items()}}
LOCATORS = {
    "oristano": r"sheet-[1-9][0-9]*![1-9][0-9]*",
    "venezia": r"page-[1-9][0-9]*!group-[1-9][0-9]*",
    "savona": r"page-[1-9][0-9]*![1-9][0-9]*",
}
OUTCOMES = ("reader_review", "field_review", "name_review", "ambiguous", "repeated", "source_hold", "single_pair")


def _require(ok):
    if not ok:
        raise ValueError("Mixed cohort verification failed")


def prepare(path, folder=Path("data/publication")):
    """Reconstruct the three public products before opening the private archive."""
    from white_list_archive.publishing import minimal_positions, public_snapshot

    path = Path(path)
    manifest = json.loads((folder / "public_snapshot.json").read_bytes())
    public_snapshot.validate_manifest(manifest)
    _require(path.name == "registry.json" and path.is_file() and not path.is_symlink())
    item = manifest["files"][path.name]
    _require(path.stat().st_size == item["bytes"])
    archive = path.read_bytes()
    public_snapshot.verify(archive, item, path.name)
    for name in FILES:
        target = path.parent / name
        _require(not target.exists() and not target.is_symlink())
    size, digest = FILES["companies.json"]
    index = public_snapshot.download(public_snapshot.PAGES_URL + "data/companies.json", size)
    _require(len(index) == size and companies.digest(index) == digest)
    products = {"companies.json": index,
                "presenze.json": presences.exports(folder, archive)["presenze.json"],
                "minime.json": minimal_positions.render(folder, archive, json.loads(index))}
    _require({k: (len(v), companies.digest(v)) for k, v in products.items()} == FILES)
    for name, body in products.items():
        with (path.parent / name).open("xb") as stream:
            stream.write(body)


def _load(path):
    size, digest = FILES[path.name]
    _require(path.is_file() and not path.is_symlink() and path.stat().st_size == size)
    with path.open("rb") as stream:
        raw = stream.read(size+1)
    _require(len(raw) == size and companies.digest(raw) == digest)
    return json.loads(raw)


def _products(path, current):
    folder = Path(path).parent
    index, selected, minimal = (_load(folder / name) for name in ("companies.json", "presenze.json", "minime.json"))
    _require(companies.encode(current) == companies.encode(selected["series"]))
    counts, _ = access_audit.partition(selected, index, minimal)
    _require((counts["total"], counts["corporate"], counts["minimal"]) == (85088, 79728, 5360))
    targets = {s["source_key"]: s for s in current if s["authority_key"] in TRIALS}
    cards = {g["key"]: g for g in index["series"] if g["key"] in targets}
    _require(targets.keys() == cards.keys() == CARDS.keys() and sum(t["presences"] for t in targets.values()) == 2518)
    public_artifact.validate_index(dict(schema_version=index["schema_version"], series=list(cards.values())))
    _require({k: len(v["rows"]) for k, v in cards.items()} == CARDS)
    return targets, {k: v["rows"] for k, v in cards.items()}


def _oristano(store, cfg, change, item, supplied):
    """The fiscal supplement lacks sectors. Recover them only at the actual ODS coordinates."""
    role = cfg["population_scope"]
    body = store.read_digest_verified(cfg["sha256"])
    _require(len(body) == oristano_ods.intake.ods.SUCCESSOR_PINS[role][-1] and companies.digest(body) == cfg["sha256"])
    rows, _ = selective.read(body, cfg)
    _require(len(rows) == change["count"] and records_digest(rows) == change["records_sha256"])
    positions = {r["source_fields"]["physical_locator"]: r for r in rows}
    _require(len(positions) == len(rows))
    checked = []
    for cell in oristano_ods.intake._read_book(body, role).records:
        row = positions.pop(f"sheet-{cell.slot.sheet}!{cell.slot.row}")
        if not cell.header_bound:
            _require(role == "listed" and row["source_status"] == "other_or_unknown")
            continue
        if row["source_status"] != "other_or_unknown":
            _require((row["name"], row["identifier_field_raw"], row["requested_activities"]) ==
                     (_clean(cell.name), cell.raw_identifier, ["Sezione "+cell.section] if cell.section else []))
        checked.append(dict(row, name=cell.name, identifier_field_raw=cell.raw_identifier))
    _require(not positions and len(checked) == item["presences"])
    restored = Counter(companies.encode(dict(item, name=r["name"], identifier_field_raw=r["identifier_field_raw"]))
                       for r in checked)
    _require(restored == Counter(map(companies.encode, supplied)))
    return checked


def _snapshot(area, records):
    payload = dict(schema_version=1, trial=TRIALS[area], records=records, publication_approved=False)
    if area == "venezia":
        payload["proof"] = depth.VENEZIA_PROOF_SHA
    _require(companies.digest(companies.encode(payload)) == SNAPSHOTS[area])


def _physical(store, targets, groups):
    observations = {}
    for area, digest in TRIALS.items():
        stem = area + "-" + targets[area+"-listed"]["reference_date"]
        trial = json.loads((Path("data/publication/archive_trials") / (stem+".json")).read_bytes())
        _require(presences.fingerprint(trial) == digest)
        records = []
        for cfg in trial["config"]["sources"]:
            source = cfg["source_key"]
            item = targets[source]
            change = trial["changes"][source]
            _require(source not in observations and key(item) == key(cfg) and cfg["authority_key"] == area
                     and cfg["sha256"] == item["sha256"] == change["sha256"])
            supplied = groups[key(item)]
            if area == "oristano":
                rows = _oristano(store, cfg, change, item, supplied)
            else:
                # The protected readers emitted rows in trial source and ordinal
                # order. Sorting reproduces the receipt, never a physical location.
                rows = sorted(supplied, key=lambda r: r["source_row_ordinal"])
            _require(len(rows) == item["presences"])
            seen = set()
            for row in rows:
                loc = row["source_fields"]["physical_locator"]
                _require(key(row) == key(item) and row["capture_sha256"] == cfg["sha256"]
                         and row["source_status"] in change["statuses"]
                         and row["parser_name"] == cfg["parser"] and row["parser_version"] == selective.version(cfg)
                         and type(row["source_row_ordinal"]) is int and 1 <= row["source_row_ordinal"] <= change["count"]
                         and re.fullmatch(LOCATORS[area], loc) and loc not in seen)
                seen.add(loc)
            _require(len({r["record_locator"] for r in rows}) == len(rows))
            observations[source] = rows
            records.extend(rows)
        if area in SNAPSHOTS:
            _snapshot(area, records)
    _require(observations.keys() == CARDS.keys())
    return observations


def _public_key(card):
    name = card.get("source_name", card["name"])
    _require(name and companies.valid_number(card["identifier"]) and "position" not in card)
    return (name, card["identifier"], card["status"], tuple(card["sections"]),
            card["listed"], card["expiry"], card["application"])


def _private_key(row):
    # Each source is compared separately. Only the standard selective parser's
    # whitespace treatment is allowed for the name and the literal number.
    if row.get("reader_review") or row["source_status"] == "other_or_unknown":
        return None
    code = _clean(row["identifier_field_raw"])
    _require(companies.valid_number(code) and row["identifiers"] == [code] and _clean(row["name"]))
    return (_clean(row["name"]), code, row["source_status"], tuple(companies._sections(row["requested_activities"])),
            companies._date(row["observed_listing_date"]), companies._date(row["observed_expiry_date"]),
            companies._date(row["application_date"]))


def _partition(private, public):
    """Match multisets. A repeated public signature cannot identify a private occurrence."""
    groups = defaultdict(list)
    for row in private:
        groups[_private_key(row)].append(row)
    singles = repeated = 0
    for signature, n in Counter(map(_public_key, public)).items():
        _require(n == len(groups.pop(signature, ())))
        if n == 1:
            singles += 1
        else:
            repeated += n
    residual = [row for rows in groups.values() for row in rows]
    _require(len(private) == len(residual) + singles + repeated and singles + repeated == len(public))
    return singles, repeated, residual


def _classify(residual, groups, *, positions=None):
    """One reason per occurrence. Broad national signals only veto a candidate."""
    result = Counter()
    candidates, indices = [], []
    for index, row in enumerate(residual):
        name, code = row["name"], row["identifier_field_raw"]
        if row.get("reader_review"):
            result["reader_review"] += 1
        elif (not companies.valid_number(code)
              or row["authority_key"] != "oristano" and row["identifiers"] != [code]):
            result["field_review"] += 1
        elif (source_positions.literal(name, companies) is None
              or official_names.MIXED.search(companies._fold(name))):
            result["name_review"] += 1
        else:
            candidates.append((row["source_status"], name, code))
            indices.append(index)

    outcomes = national._pair_outcomes(groups, candidates)
    for index, candidate, match in zip(indices, candidates, outcomes, strict=True):
        _require(candidate == match[:3])
        status, _, _, outcome = match
        if outcome == "single_pair" and status == "other_or_unknown":
            outcome = "source_hold"
        # In-process indices into this residual only. Never return rows, keys or locations.
        if positions is not None and outcome in {"single_pair", "repeated"}:
            _require(index not in positions)
            positions[index] = outcome
        result[outcome] += 1
    _require(result.total() == len(residual) and result.keys() <= set(OUTCOMES))
    return result


def _summary(counts):
    # One table only. Also mask a second positive count when a small cell or
    # its complement could be recovered by subtracting from the public total.
    total = counts.total()
    masked = {k for k in OUTCOMES if not national._safe(counts[k], total)}
    if masked:
        others = [k for k in OUTCOMES if counts[k] and k not in masked]
        if others:
            masked.add(min(others, key=lambda k: (k == "single_pair", counts[k])))
    return {k: None if k in masked else counts[k] for k in OUTCOMES}


def run(store, path, current, supplement):
    """Return log-safe aggregate evidence only. A partial failure earns no credit."""
    fixed = dict(publication_approved=False, recoverable_cards=None, writes=0)
    previous = logging.root.manager.disable
    stage = "products"
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            targets, cards = _products(path, current)
            stage = "selection"
            groups = national._groups(path, current, supplement)
            _require(len(groups) == 188 and sum(map(len, groups.values())) == 85088)
            stage = "evidence"
            observations = _physical(store, targets, groups)
            stage = "multiplicity"
            single = grouped = 0
            remaining = []
            for source in CARDS:
                a, b, residual = _partition(observations[source], cards[source])
                single += a
                grouped += b
                remaining.extend(residual)
            _require((single, grouped, len(remaining)) == (509, 412, 1597))
            stage = "comparison"
            counts = _classify(remaining, groups)
            return dict(fixed, status="compared", series=len(targets), selected=2518, cards=single+grouped,
                        one_to_one=single, equal_multiplicity=grouped, minimal=len(remaining),
                        detailed=85088, outcomes=_summary(counts))
    except (Exception, SystemExit) as exc:
        lines = [frame.lineno for frame in traceback.extract_tb(exc.__traceback__) if frame.filename == __file__]
        return dict(fixed, status="held_"+stage, local_lines=lines[-3:])
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        raise SystemExit("Supply the restored public registry")
    try:
        prepare(sys.argv[1])
    except Exception:
        raise SystemExit("Public products unavailable or outside the reviewed selection") from None
