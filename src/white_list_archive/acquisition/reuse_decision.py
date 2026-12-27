"""Render the existing finite review from an independently approved policy.

Use policy_template(trial, profile) to propose the class of editions. Its
observed statuses and count ceilings are suggestions. It has no approval,
expiry or evidence. The controller must decide and substantiate all of them.
Schema 2 is opt-in. It bounds physical sector rows separately for Biella and
binds Potenza's two-response observation method independently of the day.

Schema 1 fixes the research and civic monitoring purpose, source_scope_sha256
(series, issuing authorities, registers, population scopes, official pages,
labelled resource URLs and versioned parsers), field_contract_sha256 (the full
v3 projection including nested values and CSV), channels, allowed_statuses per
series and max_counts for rows and every measured indicator across the class.
valid_from is the earliest covered edition and first permitted use. No use is
permitted before approved_on, or after valid_until. All dates are inclusive.
decision must be "approved". Each evidence_sha256 reference is the digest of
a full, private supporting document, NEVER a name, address or contact string.

Only supply an authenticated, current controller policy and a fresh profile
from the protected replay of the exact trial. This pure renderer cannot verify
the authorship, existence, legal sufficiency or withdrawal of private evidence.
Check those independently, including before export. Recompute the exact
document at each public handoff. No clock, network or row contents are read.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date
import hashlib
import inspect
import re
from urllib.parse import urlsplit

from white_list_archive.publishing import public_contract as contract
from white_list_archive.publishing.frozen_release import PUBLIC_PROJECTOR_REVISION, configuration_sha256
from white_list_archive.publishing.public_history import STATUSES
from white_list_archive.publishing.public_national_registry import _bundle_digest, write_registry_csv

from .reuse_evidence import PURPOSE
from .reuse_profile import validate_profile

CHANNELS = ("consultation", "bulk_csv", "bulk_json", "release_history")
REVIEWS = ("purpose", "legal_basis", "identifier_necessity", "retention",
           "transparency_and_rights", "distribution_approved")
EVIDENCE = ("controller", "private_contact", "source_reuse", "safeguards", *REVIEWS)
_EDITION_FIELDS = {"reference_date", "last_source_update", "sha256", "semantic_sha256",
                   "expected_source_rows", "notes"}
_DIGEST = re.compile("[0-9a-f]{64}")
_REVISION = re.compile("[0-9a-f]{40}")
RECURRING = ("biella", "como", "potenza", "taranto")
_MONTHS = "January February March April May June July August September October November December".split()
_OBSERVED = ("Observed official mutable-source boundary on {} after matching two independently "
             "archived responses. No edition timestamp or legal effect inferred.")


def _day(value):
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError
    return day


def _contract_digest():
    # The profile is aggregate only. Never infer a smaller permissible field
    # set from fields that happened to be blank during the first rehearsal.
    fields = {name: sorted(getattr(contract, name)) for name in (
        "RECORD_FIELDS", "TEXT_FIELDS", "IDENTIFIER_FIELDS", "SOURCE_FIELDS",
        "SOURCE_LIST_FIELDS", "OUTCOME_FIELDS", "DATE_FIELDS", "SOURCE_REPORT_FIELDS", "META_FIELDS")}
    return configuration_sha256(dict(
        contract_version=3, fields=fields, projector=PUBLIC_PROJECTOR_REVISION,
        csv_sha256=hashlib.sha256(inspect.getsource(write_registry_csv).encode()).hexdigest()))


def _source_scope(trial):
    if (type(trial) is not dict or set(trial) != {"config", "parser_versions", "changes", "trial", "robot_revision"}
            or not _REVISION.fullmatch(trial["robot_revision"])):
        raise ValueError
    sources = trial["config"]["sources"]
    versions, changes = trial["parser_versions"], trial["changes"]
    if (type(sources) is not list or type(versions) is not dict or not sources
            or {s["source_key"] for s in sources} != set(versions)
            or set(versions) != set(changes) or len(sources) != len(changes)):
        raise ValueError
    scope = {}
    for source in sources:
        key = source["source_key"]
        row = changes[key]
        if (not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", key)
                or set(row) != {"count", "statuses", "reference_date", "parser", "sha256", "records_sha256"}
                or not _DIGEST.fullmatch(row["records_sha256"])
                or not set(row["statuses"]) <= STATUSES
                or any(row[k] != source[k] for k in ("parser", "sha256", "reference_date"))
                or source.get("expected_source_rows", row["count"]) != row["count"]
                or source["population_scope"] not in {"listed", "applicant", "listed_and_applicant"}
                or any(type(v) is not str or not v.strip() for v in (
                    source["authority_key"], source["register_key"], source["parser"], versions[key]))):
            raise ValueError
        fixed = {field: value for field, value in source.items() if field not in _EDITION_FIELDS}
        urls = [source["source_page_url"]]
        if source.get("resources") is None:
            if not _DIGEST.fullmatch(source["sha256"]):
                raise ValueError
            urls.append(source["resource_url"])
        else:
            members = source["resources"]
            if source["sha256"] != _bundle_digest({k: v["sha256"] for k, v in members.items()}):
                raise ValueError
            fixed["resources"] = {k: {f: value for f, value in v.items() if f != "sha256"}
                                  for k, v in members.items()}
            urls.extend(item["resource_url"] for item in members.values())
        for url in urls:
            location = urlsplit(url)
            if (location.scheme not in {"http", "https"} or not location.hostname
                    or location.username is not None or location.password is not None):
                raise ValueError
        scope[key] = dict(source=fixed, parser_version=versions[key])
    return configuration_sha256(dict(purpose=PURPOSE, series=scope))


def policy_template(trial, profile):
    """Propose an incomplete decision. No approval or evidence is inferred."""
    try:
        changes = trial["changes"]
        validate_profile(profile, changes)
        return dict(
            schema_version=1, decision="pending", approved_on=None,
            valid_from=min(_day(s["reference_date"]) for s in changes.values()).isoformat(),
            valid_until=None, source_scope_sha256=_source_scope(trial),
            field_contract_sha256=_contract_digest(), channels=list(CHANNELS),
            allowed_statuses={key: sorted(row["statuses"]) for key, row in sorted(changes.items())},
            max_counts={"rows": profile["rows"], **profile["counts"]},
            evidence_sha256=dict.fromkeys(EVIDENCE))
    except Exception:
        raise ValueError("Invalid trial or reuse inventory") from None


def recurring_template(trial, profile):
    """Keep the original trial and v1 intact. Only these complete series have two reviewed profiles."""
    template = policy_template(trial, profile)
    sample = deepcopy(trial)
    sources = sample["config"]["sources"]
    authority = sources[0]["authority_key"]
    roles = ({"combined": "listed_and_applicant"} if authority == "potenza"
             else {"listed": "listed", "applicants": "applicant"})
    if authority not in RECURRING or set(sample["changes"]) != {f"{authority}-{role}" for role in roles}:
        raise ValueError("Unreviewed recurring series")
    sectors = {}
    for source in sources:
        key = source["source_key"]
        role = key.split("-", 1)[1]
        parser = "potenza_combined" if authority == "potenza" else f"{authority}_html_{role}"
        day = _day(source["reference_date"])
        if (source["authority_key"] != authority or source["register_key"] != authority + "-ordinary"
                or source["population_scope"] != roles[role] or source["parser"] != parser
                or source.get("last_source_update") != day.isoformat()
                or type(source.get("expected_source_rows")) is not int):
            raise ValueError("Changed recurring source identity")
        if authority == "biella":
            n = source.pop("expected_sector_rows", None)
            if type(n) is not int or n < source["expected_source_rows"]:
                raise ValueError("Missing or inconsistent physical sector rows")
            sectors[key] = n
        if authority == "potenza":
            label = f"{day.day} {_MONTHS[day.month - 1]} {day.year}"
            if source.get("last_source_update_basis") != _OBSERVED.format(label):
                raise ValueError("Unbound observation date or changed observation method")
            source["last_source_update_basis"] = _OBSERVED.format("{reference_date}")
    scope = configuration_sha256(dict(schema_version=2, source_scope=_source_scope(sample)))
    return dict(template, schema_version=2, source_scope_sha256=scope, max_sector_rows=sectors)


def _validate(policy, template, trial, revision, today):
    if (type(policy) is not dict or set(policy) != set(template) or not _REVISION.fullmatch(revision)
            or type(policy["schema_version"]) is not int or policy["schema_version"] != template["schema_version"]
            or policy["decision"] != "approved"
            or any(policy[k] != template[k] for k in ("source_scope_sha256", "field_contract_sha256", "channels"))):
        raise ValueError
    now = today if type(today) is date else _day(today)
    first, approved, last = map(_day, (policy["valid_from"], policy["approved_on"], policy["valid_until"]))
    if (not max(approved, first) <= now <= last
            or any(not first <= _day(row["reference_date"]) <= now for row in trial["changes"].values())):
        raise ValueError
    for k in ("max_counts", "allowed_statuses", "evidence_sha256"):
        if type(policy[k]) is not dict or set(policy[k]) != set(template[k]):
            raise ValueError
    for k, values in policy["allowed_statuses"].items():
        if (type(values) is not list or values != sorted(set(values)) or not set(values) <= STATUSES
                or "other_or_unknown" in values or not set(template["allowed_statuses"][k]) <= set(values)):
            raise ValueError
    for k, limit in policy["max_counts"].items():
        if type(limit) is not int or not template["max_counts"][k] <= limit <= policy["max_counts"]["rows"]:
            raise ValueError
    if template["schema_version"] == 2:
        limits = policy["max_sector_rows"]
        if (type(limits) is not dict or set(limits) != set(template["max_sector_rows"])
                or any(type(n) is not int or n < template["max_sector_rows"][k] for k, n in limits.items())):
            raise ValueError
    if any(not _DIGEST.fullmatch(pin) or pin == "0"*64 for pin in policy["evidence_sha256"].values()):
        raise ValueError


def render_approved(trial, revision, profile, policy, *, today):
    """Render only an applicable prior decision. Pass today as a date or ISO calendar date."""
    try:
        prepare = recurring_template if policy["schema_version"] == 2 else policy_template
        _validate(policy, prepare(trial, profile), trial, revision, today)
        # Rechecking tomorrow must produce identical bytes, or stop on expiry.
        lines = [
            "# Riuso delle osservazioni documentali",
            "",
            "La decisione del titolare riguarda la ricerca storica e il monitoraggio civico "
            "delle White List. Comprende la consultazione, il download in CSV e JSON e le "
            "versioni pubblicate. Le finalità dichiarate richiedono una base giuridica documentata.",
            "",
            f"Decisione del {policy['approved_on']}, applicabile alle edizioni dal "
            f"{policy['valid_from']} e valida fino al {policy['valid_until']} incluso.",
            "Le prove e i contatti riservati restano nella documentazione del titolare.",
            "",
            "## Identità dell’edizione e della decisione",
            "",
            "```text",
            f"auto.review_policy_sha256={configuration_sha256(policy)}",
            f"auto.review_profile_sha256={configuration_sha256(profile)}",
            f"trial_sha256={configuration_sha256(trial)}",
            f"trial_revision={revision}",
            *(f"records_sha256={spec['records_sha256']}" for _, spec in sorted(trial["changes"].items())),
            *(f"review.{name}=yes" for name in REVIEWS),
            "```",
            "",
        ]
        return "\n".join(lines)
    except Exception:
        raise ValueError("No current, complete reuse decision covers this edition") from None
