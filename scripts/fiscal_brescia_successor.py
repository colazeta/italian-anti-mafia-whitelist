"""Read-only Brescia successor evidence. No publication or identity resolution."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import replay_companies
from white_list_archive.acquisition import archive_delivery as delivery, reuse_evidence
from white_list_archive.publishing import companies, edition_manifest, frozen_release, public_national_build
from white_list_archive.publishing.frozen_release import configuration_sha256 as digest
from white_list_archive.semantic.fiscal_audit import measure

# National trial 52704899044, job 163112888713. No exceptions inherited from the 15th.
STEM = edition_manifest.BRESCIA_22.stem
REQUEST = Path("data/publication/archive_trials") / (STEM + ".json")
REVISION = "68164cdddce8ac93edc20e598f435e68d55d4fef"
TRIAL = edition_manifest.BRESCIA_22.digest
REUSE = "eadd1c81b546dcedc23116a3c1f4085de6988a53e890706b1aa893edc6916fa0"
SIZES = {"brescia-listed": [299355], "brescia-applicants": [105581]}
PROJECTION = dict(schema_version=1, authorities=1, series=2, observations=3174,
                  corporate=1841, identifiers=1359, names=1218, bytes=280217,
                  sha256="e06f630c0277ae8432e00ef58244f4b95cac617c5246dc9f7e4952f288c21f8b")


def _require(condition):
    if not condition:
        raise ValueError("Unbound Brescia successor")


def _balance(statuses, group):
    # Suppress the entire partition if a cell or its complement would be rare.
    projected = Counter(row["status"] for row in group["rows"])
    _require(projected <= Counter(statuses) and sum(statuses.values()) == group["total"])
    residual = {key: total - projected[key] for key, total in statuses.items()}
    if any(min(projected[key], residual[key]) < 10 for key in statuses):
        return None
    return dict(corporate=dict(projected), outside_projection=residual)


def _audit(trial, registry, projection):
    _require(digest(trial) == TRIAL and companies.summary(projection) == PROJECTION)
    result = {}
    for group in projection["series"]:
        key = group["key"]
        change = trial["changes"][key]
        rows = [r for r in registry["records"] if r["source_key"] == key]
        _require(key not in result and group["date"] == change["reference_date"]
                 and len(rows) == change["count"] == group["total"]
                 and Counter(r["source_status"] for r in rows) == change["statuses"])
        metrics = measure(rows)
        result[key] = dict(total=len(rows), by_status=_balance(change["statuses"], group),
                           confirmed_single=metrics["confirmed_single"],
                           without_single_confirmation=len(rows) - metrics["confirmed_single"])
    _require(set(result) == set(SIZES) and len(registry["records"]) == PROJECTION["observations"])
    return dict(series=result, projection_verified=True, publication_approved=False)



def _partition(total, matched):
    _require(type(matched) is int and 0 <= matched <= total)
    remaining = total - matched
    if any(0 < n < 10 for n in (matched, remaining)):
        return dict(total=total, suppressed=True)
    return dict(total=total, matched=matched, remaining=remaining)


def _access(records, projection, *, reconcile=None, cells=None):
    """Measure private candidates only. Do not inherit any December 15 exceptions."""
    from copy import deepcopy
    from company_index import restore_edition_names
    from residual_review import batch

    _require(companies.summary(projection) == PROJECTION)
    review = deepcopy(projection)
    keys = set(SIZES)
    names = restore_edition_names(review, records, keys, allow_repeated=True)
    unnamed = PROJECTION["corporate"] - PROJECTION["names"]
    restored = names["restored"] + names["repeated"]
    _require(sum(names.values()) == unnamed and
             sum(bool(row["name"]) for group in review["series"] for row in group["rows"])
             == PROJECTION["names"] + restored)
    # Match against the reviewed copy so a recovered literal is consumed first.
    entries, counts = batch(records, review["series"], keys)
    outside = PROJECTION["observations"] - PROJECTION["corporate"]
    _require(len(entries) == counts["visible"] == outside - counts["mixed_or_ambiguous"])
    dates = {group["key"]: group["date"] for group in review["series"]}
    positions = set()
    for key, day, item in entries:
        position = item["position"]
        _require(key in keys and day == dates[key] and position.startswith(f"{key}/{day}/")
                 and position not in positions and item["name"])
        positions.add(position)
    result = dict(names=_partition(unnamed, restored), positions=_partition(outside, len(entries)),
                  publication_approved=False)
    if reconcile is not None:
        result["partition"] = reconcile(records, projection, review, names, entries)
    if cells is not None:
        result["source_names"] = _coverage(records, review, cells)
    return result


def _coverage(records, review, cells):
    blanks = Counter((s["key"], s["date"], item["identifier"])
                     for s in review["series"] for item in s["rows"] if not item["name"])
    _require(sum(blanks.values()) == 38 and len(records) == len(cells) == 3174)
    seen = set()
    for row in records:
        locator = row["record_locator"]
        _require(locator not in seen and locator in cells and type(cells[locator]) is bool)
        seen.add(locator)
    # With repeated identifiers require evidence for every possible source occurrence.
    matches = {key: [] for key in blanks}
    for row in records:
        key = row["source_key"], row["reference_date"], companies._identifier(row)
        if key in matches:
            matches[key].append(cells[row["record_locator"]])
    _require(all(len(matches[k]) >= n for k, n in blanks.items()))
    verified = sum(n for k, n in blanks.items() if all(matches[k]))
    return dict(observations=_partition(len(cells), sum(cells.values())),
                residual_names=_partition(38, verified), publication_approved=False)


def _source_cells(folder, trial, records):
    import fiscal_brescia_cells as reader

    edition_manifest.BRESCIA_22.verify(trial)
    cells = {}
    physical = 0
    for cfg in trial["config"]["sources"]:
        key = cfg["source_key"]
        body = (folder / (key + ".xlsx")).read_bytes()
        _require([len(body)] == SIZES[key] and companies.digest(body) == cfg["sha256"])
        rows = [r for r in records if r["source_key"] == key]
        _require(reader.records_digest(rows) == trial["changes"][key]["records_sha256"])
        members = reader._reviewed_members(body, cfg, rows)
        facts = reader._read(body, cfg, members, names_only=True)
        counts = Counter(row["record_locator"] for _, row in members.values())
        _require(len(counts) == len(rows) and not cells.keys() & counts.keys()
                 and counts == {k: len(v) for k, v in facts.items()})
        for locator, values in facts.items():
            _require(values and all(type(value) is bool for value in values))
            cells[locator] = all(values)
        physical += len(members)
    return cells, physical


def run(store):
    trial = json.loads(REQUEST.read_bytes())
    _require(digest(trial) == TRIAL)
    delivery._revision(REVISION, "HEAD")
    replay_companies._tracked(REQUEST, REVISION)
    replay_companies._tracked(replay_companies.FILTER, REVISION)
    state = delivery.frozen_state(trial["robot_revision"])
    inputs = delivery.select_archive_inputs(trial, state, store)
    sizes = {item["source_key"]: [r["capture"]["byte_size"] for r in item["resources"]]
             for item in inputs}
    _require(len(inputs) == 2 and sizes == SIZES)
    revision = delivery._head_revision()
    manifest = delivery.select_verified_release(
        trial["config"], dict(schema_version=2, release_id=STEM, sources=inputs), store,
        code_revision=revision, created_at=datetime.now(timezone.utc).isoformat())
    marker = dict(archive_delivery=dict(trial_revision=REVISION, trial_file=str(REQUEST)))
    delivery._check_trial_receipt(marker, trial, manifest, store)
    with TemporaryDirectory() as work:
        registry = frozen_release.build_registry_from_release(trial["config"], Path(work), manifest, store)
        registry = public_national_build._restore_declared_parser_revisions(registry, trial["config"], Path(work))
        frozen_release.validate_release_runtime(manifest, registry, runtime_code_revision=revision)
        cells, physical = _source_cells(Path(work), trial, registry['records'])
    evidence = reuse_evidence.build_evidence(registry, trial)
    reuse_evidence.validate_evidence(evidence, trial["changes"])
    _require(digest(evidence) == REUSE)
    from white_list_archive.publishing.edition_projections import candidate
    build = candidate(edition_manifest.BRESCIA_22, trial, registry, project=companies.project)
    result = _audit(trial, registry, build.corporate)
    _require(len(build.identifiers) == PROJECTION["identifiers"])
    result["coordinated"] = dict(observations=build.national["total"],
                                 corporate=build.residual["corporate"],
                                 residual=build.residual["minimal"],
                                 identifiers=len(build.identifiers), exports=len(build.exports))
    from functools import partial
    from fiscal_brescia_partition import reconcile
    result["access_review"] = _access(registry["records"], build.corporate,
                                      reconcile=partial(reconcile, build=build), cells=cells)
    _require(result["access_review"]["partition"]["national_trial"]["coordinated_verified"] is True)
    result["physical_members_checked"] = physical
    return result
