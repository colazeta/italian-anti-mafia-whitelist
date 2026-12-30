"""Private, read-only comparison. Never give these hypothetical cards to a publisher."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from hashlib import file_digest
import json
import logging
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import brindisi_fiscal
import company_index
import fiscal_mixed_access as mixed
import replay_companies
import residual_review
from white_list_archive.acquisition import archive_delivery as delivery, reuse_evidence
from white_list_archive.parsers.brindisi_tables import _ROMAN_TO_NUMBER
from white_list_archive.publishing import (
    access_audit, companies, frozen_release, minimal_positions, official_names, presences,
    public_artifact, public_national_build, public_snapshot,
)
from white_list_archive.publishing.frozen_release import configuration_sha256 as digest


# Protected job 161879960220. The historical corporate projection is a control,
# not a decision for December 23, and not a substitute for the extended index.
STEM = "brindisi-2026-12-23"
TRIAL = "bb1c1d28dd1b0015c3a8d46f4e8ea8b7d3ce68023b888640fb0bed943fd09af0"
REVISION = "9308846a85348474da45446aeff765d0373b1fb7"
REUSE = "d466dc7268057aee209279809428ac106679baa46cba07c0397e976a0b42eb77"
PRODUCTS = "b824b8b0ef565753db6afccdd73eb60552c95ed3f19fa13ca751e21218264efb"
AGGREGATE = "61d8588d41b8c312c078a7ea6308f09c5760995101c2b63eb2fd916ea493b30f"
LEGACY = dict(schema_version=1, authorities=1, series=2, observations=450, corporate=278,
              identifiers=247, names=197, bytes=45392,
              sha256="336d56b61c52f2c2cedeb0d68e8207e47e01326a3668152e8e61cc274f76bc24")
SOURCE = Path("data/publication")
REQUEST = SOURCE / "archive_trials" / (STEM+".json")
LISTED, APPLICANTS = "brindisi-listed", "brindisi-applicants"
ROLES = {LISTED: "listed", APPLICANTS: "applicant"}
# Exact inverse of the closed Brindisi parser. Never applied to free text.
SECTIONS = {f"Sezione {n}": roman for roman, n in _ROMAN_TO_NUMBER.items()}


def _require(ok):
    if not ok:
        raise ValueError("Unverified successor comparison")


def _trial():
    trial = json.loads(REQUEST.read_bytes())
    _require(digest(trial) == TRIAL)
    selector = json.loads((SOURCE/"public_snapshot.json").read_bytes())
    public_snapshot.validate_manifest(selector)
    national = json.loads((SOURCE/"multi_prefecture_pilot.json").read_bytes())
    configs = {s["source_key"]: s for s in trial["config"]["sources"]}
    target = dict(national, sources=[configs.get(s["source_key"], s) for s in national["sources"]])
    _require(digest(selector) == trial["trial"]["baseline_manifest_sha256"]
             and digest(target) == trial["trial"]["source_config_sha256"])
    progress = json.loads((Path("docs/operations/edition-progress")/(STEM+".json")).read_bytes())
    _require(progress["trial"] == STEM and progress["trial_sha256"] == TRIAL
             and progress["release_tag"] == selector["release_tag"] and set(progress["products"]) == {"aggregates"}
             and digest(progress["products"]["aggregates"]) == AGGREGATE
             and progress["trial_job"] == company_index.REPO + "/actions/runs/52338980422/job/161879960220")
    return trial, selector


def _products(path, selector):
    _require(Path(path).name == "registry.json" and digest(mixed.FILES) == PRODUCTS)
    folder = Path(path).parent
    for name, spec in selector["files"].items():
        item = folder/name
        _require(item.is_file() and not item.is_symlink() and item.stat().st_size == spec["bytes"])
        with item.open("rb") as stream:
            _require(file_digest(stream, "sha256").hexdigest() == spec["sha256"])
    published, selected, minimal = (mixed._load(folder/name) for name in
                                     ("companies.json", "presenze.json", "minime.json"))
    _require(companies.digest(presences.exports(SOURCE)["presenze.json"]) == mixed.FILES["presenze.json"][1])
    public_artifact.validate_index(published)
    totals, series = access_audit.partition(selected, published, minimal)
    _require((len(series), totals["total"], totals["corporate"], totals["minimal"]) == (188, 85088, 79728, 5360))
    before = brindisi_fiscal.selection(SOURCE)["changes"]
    groups = {g["key"]: g for g in published["series"] if g["authority"] == "brindisi"}
    _require(groups.keys() == before.keys() == ROLES.keys())
    for key, g in groups.items():
        _require(len(g["rows"]) == g["total"] == before[key]["count"] and all(r["name"] for r in g["rows"])
                 and Counter(r["status"] for r in g["rows"]) == before[key]["statuses"])
    return published, selected, minimal


def _replay(store, trial):
    # Reconstruct the frozen inputs without creating a new manifest or receipt
    # in the archive. The historic proof and the executing revision are distinct.
    _require(digest(trial) == TRIAL)
    delivery._revision(REVISION, "HEAD")
    replay_companies._tracked(REQUEST, REVISION)
    replay_companies._tracked(replay_companies.FILTER, REVISION)
    state = delivery.frozen_state(trial["robot_revision"])
    inputs = delivery.select_archive_inputs(trial, state, store)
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
        for key, change in trial["changes"].items():
            qa = json.loads((Path(work)/(key+".diagnostics.json")).read_bytes())
            _require(qa["public_records"] == change["count"] and qa["status_counts"] == change["statuses"]
                     and qa["source_rows"] == (845 if key == LISTED else 32) and not qa["dropped_date_rows"])
    evidence = reuse_evidence.build_evidence(registry, trial)
    reuse_evidence.validate_evidence(evidence, trial["changes"])
    _require(digest(evidence) == REUSE)
    legacy = companies.project(registry, trial["changes"])
    _require(companies.encode(companies.summary(legacy)) == companies.encode(LEGACY))
    return registry["records"], legacy["series"], revision


def _activities(row):
    values = row["requested_activities"]
    if row["source_key"] == LISTED:
        _require(values and row["source_fields"]["sections"] == values and len(set(values)) == len(values)
                 and all(v in SECTIONS for v in values))
        return [SECTIONS[v] for v in values]
    _require(row["source_key"] == APPLICANTS)
    return companies._sections(values)


def _project(group, rows):
    """Propose only fields of this observation. Do not copy previous spellings or exceptions."""
    key = group["key"]
    rows = sorted(rows, key=lambda r: r["source_row_ordinal"])
    _require(group["population"] == ROLES[key] and len(rows) == group["total"])
    for ordinal, row in enumerate(rows, 1):
        _require(type(row["source_row_ordinal"]) is int and row["source_row_ordinal"] == ordinal
                 and row["source_key"] == key and row["source_status"] in
                 ({"listed", "renewal_update_in_progress"} if key == LISTED else {"pending"})
                 and row["population_scope"] == ROLES[key] and row["reference_date"] == group["date"])
    empty = dict(group, rows=[])
    # Existing field reader preserves literal spelling, non-identifying ordinal,
    # typed code labels, source status and dates. It skips uncertain names.
    positions = residual_review.project(rows, empty, Counter(), set())
    proposals = {p["position"]: p for k, day, p in positions if k == key and day == group["date"]}
    _require(len(proposals) == len(positions))
    flags = Counter()
    sections = Counter()
    for row in rows:
        activities = _activities(row)
        sections.update(activities)
        ordinal = row["source_row_ordinal"]
        card = proposals.pop(f'{key}/{group["date"]}/{ordinal}', None)
        parsed = official_names.structured(row["name"], companies.FORMS)
        if card is None or (parsed and parsed["annotation_type"] == "legale rappresentante"):
            flags["name_hold"] += 1
            continue
        _require(card["name"] == row["name"] and card["status"] == row["source_status"])
        if any((row.get(field) or "") != card[target] for target, field in (
                ("listed", "observed_listing_date"), ("expiry", "observed_expiry_date"),
                ("application", "application_date"))):
            flags["date_hold"] += 1
            continue
        card["sections"] = activities
        if row["requested_activities"] and not activities:
            flags["unclassified_activities"] += 1
        number = companies._identifier(row)
        if not number or card["identifier"] != number:
            # No automatic link from a mixed, personal, short or unvalidated value.
            flags["identifier_review"] += 1
            card["identifier"] = ""
        if (card["identifier"] and parsed and card["status_text"] == card["status"]
                and len(card["source_codes"]) == 1 and card["source_codes"][0]["kind"] == "fonte"
                and company_index.reason(row, number, parsed, {row["name"]}) == "admitted"):
            card = dict(parsed, **{k: card[k] for k in ("identifier", "status", "listed", "expiry",
                                                       "application", "sections")})
        else:
            flags["literal_review"] += 1
        empty["rows"].append(card)
    _require(not proposals and len(empty["rows"])+flags["name_hold"]+flags["date_hold"] == group["total"])
    empty["rows"].sort(key=companies.encode)
    public_artifact.validate_index(dict(schema_version=1, series=[empty]))
    return empty, flags, sections


def _codes(card):
    if "source_codes" in card:
        return tuple((v["value"], v["kind"], v["valid"]) for v in card["source_codes"])
    return ((card["identifier"], "fonte", True),) if card["identifier"] else ()


def _fields(card):
    # Exclude only the edition-specific position and redundant status label.
    # Preserve the literal name as well as parsed annotations and code labels.
    return dict(name=card.get("source_name", card["name"]), display_name=card["name"],
                form=card["form"], status=card["status"],
                status_text=card.get("status_text", card["status"]), identifier=card["identifier"],
                codes=_codes(card), sections=tuple(card["sections"]),
                **{k: card.get(k, "") for k in ("listed", "expiry", "application", "annotation",
                    "abbreviation", "previous_name", "annotation_type", "annotation_date")},
                single_member=bool(card.get("single_member")))


def _overlap(old, new):
    """Multisets count preserved observations, never unique companies or legal events."""
    # Additional sections can fill a field absent from the entire former series.
    keys = sorted(k for k in old[0] if any(r[k] for r in old))

    def signature(r):
        return tuple(r[k] for k in keys)

    def missing(row, other, key):
        if key in {"sections", "codes"}:
            return bool(Counter(row[key])-Counter(other[key]))
        if key == "status_text" and row[key] != row["status"]:
            return other[key] == other["status"]
        return bool(row[key] and not other[key])

    before, after = (Counter(map(signature, rows)) for rows in (old, new))
    overlap = sum((before & after).values())
    # Changed signatures are compared only on a strict one-to-one code and
    # literal in the same role. Duplicates never become implicit assignments.
    left, right = (Counter(r["identifier"] for r in rows) for rows in (old, new))
    by_code = {r["identifier"]: r for r in new if r["identifier"] and right[r["identifier"]] == 1}
    paired, lost = 0, 0
    for row in old:
        code = row["identifier"]
        other = by_code.get(code)
        if not other or left[code] != 1 or row["name"] != other["name"] or not companies.valid_number(code):
            continue
        if signature(row) != signature(other):
            paired += 1
            lost += int(any(missing(row, other, k) for k in keys))
    _require(overlap + paired <= min(len(old), len(new)))
    return Counter(unchanged_fields=overlap, changed_with_pair=paired, missing_in_pair=lost,
                   without_comparison=len(old)-overlap-paired)


def _national_review(proposal, published):
    targets, others = defaultdict(set), defaultdict(set)
    for groups, found in ((proposal, targets), (published["series"], others)):
        for group in groups:
            if found is others and group["key"] in ROLES:
                continue
            for card in group["rows"]:
                for token, _, valid in _codes(card):
                    if valid and (found is targets or token in targets):
                        found[token].add((card.get("source_name", card["name"]), card["form"]))
    result = {}
    for g in proposal:
        counts = Counter()
        for row in g["rows"]:
            codes = {code for code, _, valid in _codes(row) if valid}
            counts["external_overlap"] += int(any(others[c] for c in codes))
            counts["conflicting_details"] += int(any(len(targets[c] | others[c]) > 1 for c in codes))
        result[g["key"]] = counts
    return result


def _mask(n, total, *margins):
    _require(type(n) is int and 0 <= n <= total)
    if n == 0:
        return 0
    return None if any(0 < abs(n-m) < reuse_evidence.MIN_GROUP for m in (0, total, *margins)) else n


def _compare(previous, group, flags):
    old, new = ([_fields(r) for r in g["rows"]] for g in (previous, group))
    a, b = previous["total"], group["total"]
    _require(len(old) == a and 0 <= len(new) <= b and a > 0 and previous["key"] == group["key"])
    overlap = _overlap(old, new)
    observed = {k: (sum(bool(r[k]) for r in old), sum(bool(r[k]) for r in new)) for k in old[0]}
    # In particular, "codes" can exceed "identifier" by a small number,
    # even when both pass the minimum size test separately.
    margins = {a, len(new), *flags.values()}
    margins.update(n for x, y in observed.values() for n in (x, y, a-x, b-y))
    margins.update(Counter(row["status"] for row in old).values())
    margins.update(Counter(row["status"] for row in new).values())
    # Withhold the entire partition when any cell or residual could expose a
    # small count. Never add a national total that recovers a suppressed role.
    complete = [overlap["unchanged_fields"], overlap["changed_with_pair"]-overlap["missing_in_pair"],
                overlap["missing_in_pair"], overlap["without_comparison"],
                b-overlap["unchanged_fields"]-overlap["changed_with_pair"]]
    projected = b if len(new) == b else _mask(len(new), b, *margins)
    compared = dict(overlap) if projected is not None and all(
        n == 0 or n >= reuse_evidence.MIN_GROUP for n in complete) else None
    if compared is not None and (0 < len(new)-overlap["unchanged_fields"]-overlap["changed_with_pair"]
                                 < reuse_evidence.MIN_GROUP or any(
                                     _mask(n, a, *margins) is None for n in overlap.values())):
        compared = None

    def marginal(x, y):
        if (None in (_mask(x, a), _mask(y, b, *margins))
                or 0 < abs((a-x)-(b-y)) < reuse_evidence.MIN_GROUP):
            return None
        return [x, y]

    fields = {k: marginal(*pair) for k, pair in observed.items()}
    review = {}
    for keys in (("name_hold", "date_hold"), ("unclassified_activities", "identifier_review", "literal_review"),
                 ("external_overlap", "conflicting_details")):
        visible = all(_mask(flags[k], b, *margins) is not None for k in keys)
        review.update({k: flags[k] if visible else None for k in keys})
    return dict(selected=a, trial=b, projected=projected, comparable=compared,
                observed_fields=fields, review=review, rows_complete=len(new) == b,
                comparison_complete=(len(new) == b and not overlap["without_comparison"]
                                     and not overlap["missing_in_pair"]),
                conflict_check_clear=not flags["conflicting_details"])


def _partition(products, trial, proposals):
    """Exercise all 188 series without changing the historical selector or any other card."""
    old, selected, minimal = products
    groups = {g["key"]: g for g in proposals}
    configs = {c["source_key"]: c for c in trial["config"]["sources"]}
    _require(groups.keys() == configs.keys() == ROLES.keys() and len(proposals) == len(groups))
    index = dict(old, series=[groups.get(g["key"], g) for g in old["series"]])
    public_artifact.validate_index(index)
    rows, cells = [], dict(minimal["series"])
    for prior in selected["series"]:
        key = prior["source_key"]
        if key not in groups:
            rows.append(prior)
            continue
        cfg, group = configs[key], groups[key]
        _require(prior["reference_date"] < cfg["reference_date"]
                 and all(prior[k] == cfg[k] for k in ("authority_key", "register_key", "population_scope", "source_key"))
                 and group["total"] == cfg["expected_source_rows"] == trial["changes"][key]["count"])
        rows.append(dict({k: cfg[k] for k in presences.FIELDS[:-1]}, presences=group["total"],
                         **presences._provenance(cfg)))
        cells[key] = dict(date=group["date"], cells=minimal_positions.minimise(
            trial["changes"][key]["statuses"], group["rows"], group["total"]))
    national = dict(selected, series=rows, total=sum(r["presences"] for r in rows))
    presences._check_selection(national)
    size = sum(len(g["rows"]) for g in proposals)
    residue = dict(minimal, series=cells, corporate=minimal["corporate"]-448+size, minimal=minimal["minimal"]+450-size)
    _, checked = access_audit.partition(national, index, residue)
    _, before = access_audit.partition(selected, old, minimal)
    _require(len(checked) == len(before) == 188 and {r[3] for r in before if r not in checked} == ROLES.keys())
    _require(all(r in before for r in checked if r[3] not in ROLES))


def _assess(products, trial, records, legacy):
    old = {g["key"]: g for g in products[0]["series"] if g["key"] in ROLES}
    _require({g["key"] for g in legacy} == ROLES.keys() and len(legacy) == 2 and len(records) == 450)
    proposals, flags = [], {}
    for group in legacy:
        key = group["key"]
        candidate, flags[key], sections = _project(group, [r for r in records if r["source_key"] == key])
        if key == LISTED:
            _require(sum(sections.values()) == 845 and set(sections) == set(companies.ROMAN))
        proposals.append(candidate)
    _partition(products, trial, proposals)
    cross = _national_review(proposals, products[0])
    reports = {g["population"]: _compare(old[g["key"]], g, flags[g["key"]]+cross[g["key"]]) for g in proposals}
    # Bind only complete hypothetical pairs. No hashes per person or row.
    pair = companies.encode(dict(schema_version=1, series=proposals))
    complete = all(r["rows_complete"] for r in reports.values())
    return dict(roles=reports, series_checked=188, unchanged_series=186, source_sections=845,
                projected_sections=845 if reports["listed"]["rows_complete"] else None,
                pair_sha256=companies.digest(pair) if complete else None,
                pair_bytes=len(pair) if complete else None)


def run(store, path):
    """Only closed aggregate outcomes leave the protected process."""
    fixed = dict(publication_approved=False, approvals=0, publications=0, writes=0, review_required=True)
    prior = logging.root.manager.disable
    stage = "products"
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            trial, selector = _trial()
            products = _products(path, selector)
            stage = "receipt_or_replay"
            records, legacy, revision = _replay(store, trial)
            stage = "comparison"
            report = _assess(products, trial, records, legacy)
            return dict(fixed, **report, status="compared", revision=revision, trial_sha256=TRIAL,
                        reuse_sha256=REUSE, legacy_sha256=LEGACY["sha256"],
                        selected_sha256=mixed.FILES["companies.json"][1])
    except (Exception, SystemExit):
        return dict(fixed, status="held_"+stage)
    finally:
        logging.disable(prior)


def _open_store():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    cfg = StoreConfig.from_env()
    return EvidenceStore(client_for(cfg), cfg)


def main():
    if (os.getenv("GITHUB_JOB") != "review-914" or os.getenv("GITHUB_REF") != "refs/heads/main"
            or os.getenv("GITHUB_REPOSITORY") != "colazeta/italian-anti-mafia-whitelist"
            or os.getenv("GITHUB_EVENT_NAME") != "push"
            or not re.fullmatch("[0-9a-f]{40}", os.getenv("GITHUB_SHA", ""))):
        return 1
    saved = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            head = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())["head_commit"]
            if head["id"] != os.environ["GITHUB_SHA"] or "[brindisi-successor]" not in head["message"].split():
                return 1
            path = Path(os.environ["RUNNER_TEMP"]) / "selected" / "registry.json"
            result = run(_open_store(), path)
            _require(result["publication_approved"] is False and result["review_required"] is True
                     and all(result[key] == 0 for key in ("approvals", "publications", "writes")))
            if result["status"] == "compared":
                _require(result["revision"] == head["id"] and result["trial_sha256"] == TRIAL
                         and result["series_checked"] == 188 and result["unchanged_series"] == 186
                         and result["source_sections"] == 845)
            else:
                _require(result["status"] in {"held_products", "held_receipt_or_replay", "held_comparison"})
            message = json.dumps(result, sort_keys=True, allow_nan=False, separators=(",", ":"))
            _require(len(message) < 8000)
    except (Exception, SystemExit):
        print("Brindisi trial unavailable")
        return 1
    finally:
        logging.disable(saved)
    print("Brindisi trial", message)
    return int(result["status"] != "compared")


if __name__ == "__main__":
    raise SystemExit(main())
