"""Build the per-authority completeness gap table. Aggregate counts only.

The table never approves a source, parser, edition or publication. It joins
the territorial roster, inventory, evidence ledger, selected historical
release and a pinned public Pages snapshot of presences, cards and minimized
positions.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUTHORITIES = ROOT / "data/source_registry/territorial_authorities.csv"
INVENTORY = ROOT / "data/source_registry/source_series_inventory.csv"
EVIDENCE = ROOT / "data/monitoring/source_population_evidence.csv"
PENDING = ROOT / "data/source_registry/pending_source_reviews.csv"
ROBOTS = ROOT / "data/source_registry/prefecture_robots.json"
PILOT = ROOT / "data/publication/multi_prefecture_pilot.json"
SNAPSHOT = ROOT / "data/monitoring/authority_gap_publication_snapshot.json"
OUTPUT = ROOT / "data/monitoring/authority_gap_2027_01_01.csv"

LISTED_ROLES = {"listed", "listed_and_applicant", "operational_mixed"}
APPLICANT_ROLES = {"applicant", "listed_and_applicant", "operational_mixed"}

# Documented holds that are not encoded as inventory or evidence states.
SPECIAL_HOLDS = {
    "catania": "Successor captures remain in quarantine pending edition review (#267).",
    "lodi": "Approved sources remain under edition-review quarantine (#267).",
    "milano": "Combined source remains under edition-review quarantine (#267).",
    "taranto": "New edition under review (#204); 7 September original missing (#217).",
    "parma": "Published series is operational_mixed; listed/applicant roles unresolved.",
    "ferrara": "Reconstruction applicant evidence is partial; unified applicant PDF is not a separate reconstruction publication.",
    "brescia": "Selected cards remain the 15 December edition; 22 December successor has 621 denomination/form exclusions pending owner review.",
}

COLUMNS = (
    "authority_key",
    "jurisdiction_name",
    "region",
    "inventory_listed",
    "inventory_applicant",
    "published_listed",
    "published_applicant",
    "published_roles",
    "source_parser_status",
    "robot_sources_approved",
    "selected_historical_release",
    "register_coverage",
    "presences",
    "consultable",
    "minimized",
    "completeness",
    "primary_blocker",
    "blocker_detail",
    "next_owner_decision",
)


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def publication_snapshot(presenze: Path, minime: Path, companies: Path) -> dict:
    """Project Pages files to per-authority aggregates. Drop every row value."""
    national = json.loads(presenze.read_bytes())
    minimal = json.loads(minime.read_bytes())
    index = json.loads(companies.read_bytes())
    series = {row["source_key"]: row for row in national["series"]}
    cards = Counter()
    for item in index["series"]:
        cards[item["authority"]] += len(item.get("rows") or [])
    consultation = Counter()
    for key, count in (minimal.get("consultation") or {}).get("counts", {}).items():
        consultation[series[key]["authority_key"]] += int(count)
    minimized = Counter()
    for key, item in minimal["series"].items():
        cells = item.get("cells") or {}
        if "withheld" in cells:
            n = int(cells["withheld"])
        else:
            n = sum(int(v) for v in cells.values())
        minimized[series[key]["authority_key"]] += n
    authorities = {}
    by_auth = defaultdict(list)
    for row in national["series"]:
        by_auth[row["authority_key"]].append(row)
    for authority, rows in by_auth.items():
        roles = sorted({row["population_scope"] for row in rows})
        coverages = sorted({row.get("coverage") or "national" for row in rows})
        authorities[authority] = dict(
            presences=sum(int(row["presences"]) for row in rows),
            series=len(rows),
            roles=roles,
            coverage=coverages,
            registers=sorted({row["register_key"] for row in rows}),
            index_cards=int(cards[authority]),
            consultation_cards=int(consultation[authority]),
            consultable=int(cards[authority] + consultation[authority]),
            minimized=int(minimized[authority]),
        )
    snapshot = dict(
        schema_version=1,
        captured_from="https://colazeta.github.io/italian-anti-mafia-whitelist/data/",
        captured_on="2027-01-01",
        presenze_sha256=_sha256(presenze),
        minime_sha256=_sha256(minime),
        companies_sha256=_sha256(companies),
        national_total=int(national["total"]),
        national_authorities=int(national["authorities"]),
        national_series=len(national["series"]),
        partial_authorities=int(national["partial_authorities"]),
        corporate=int(minimal["corporate"]),
        minimal=int(minimal["minimal"]),
        authorities=authorities,
    )
    _check_snapshot(snapshot)
    return snapshot


def _check_snapshot(snapshot: dict) -> None:
    authorities = snapshot["authorities"]
    if (snapshot["national_authorities"] != 106 or len(authorities) != 106
            or snapshot["national_total"] != snapshot["corporate"] + snapshot["minimal"]
            or sum(row["presences"] for row in authorities.values()) != snapshot["national_total"]
            or sum(row["consultable"] for row in authorities.values()) != snapshot["corporate"]
            or sum(row["minimized"] for row in authorities.values()) != snapshot["minimal"]):
        raise ValueError("Publication snapshot does not reconcile")
    for authority, row in authorities.items():
        if row["consultable"] + row["minimized"] != row["presences"]:
            raise ValueError(f"Authority partition mismatch: {authority}")
        if row["consultable"] != row["index_cards"] + row["consultation_cards"]:
            raise ValueError(f"Consultable partition mismatch: {authority}")


def _published_flags(roles: list[str]) -> tuple[str, str]:
    if "operational_mixed" in roles and not ({"listed", "applicant", "listed_and_applicant"} & set(roles)):
        return "mixed", "mixed"
    listed = "yes" if any(role in LISTED_ROLES - {"operational_mixed"} or role == "listed_and_applicant"
                          or role == "listed" for role in roles) else "no"
    applicant = "yes" if any(role in {"applicant", "listed_and_applicant"} for role in roles) else "no"
    return listed, applicant


def _inventory_flags(series: list[dict[str, str]]) -> tuple[str, str]:
    scopes = {row["population_scope"] for row in series}
    listed = "yes" if scopes & LISTED_ROLES else "no"
    applicant = "yes" if scopes & APPLICANT_ROLES else "no"
    if not series:
        return "unmapped", "unmapped"
    return listed, applicant


def _evidence_status(rows: list[dict[str, str]]) -> str:
    if not rows:
        return "UNMAPPED"
    statuses = sorted({row["evidence_status"] for row in rows})
    return "+".join(statuses)


def _completeness(published_listed: str, published_applicant: str,
                  consultable: int, presences: int, coverage: list[str],
                  evidence: str) -> str:
    if presences <= 0:
        return "missing"
    if (published_listed == "yes" and published_applicant == "yes"
            and consultable == presences and coverage == ["national"]
            and evidence == "APPROVED_ROBOT_PAIR"):
        return "published_complete_records"
    return "partial"


def _blocker(authority: str, inventory_listed: str, inventory_applicant: str,
             published_listed: str, published_applicant: str, evidence: str,
             coverage: list[str], consultable: int, minimized: int,
             selected: bool) -> tuple[str, str, str]:
    if inventory_listed == "unmapped" or inventory_applicant == "unmapped":
        return (
            "MAPPING_APPLICANT_UNRESOLVED",
            "No verified applicant series is inventoried. Listed observations do not complete the scope.",
            "Confirm a current applicant or combined source, then review parser evidence. Do not treat absence as non-publication.",
        )
    if published_listed != "yes" or published_applicant != "yes":
        missing = []
        if published_listed != "yes":
            missing.append("listed" if published_listed == "no" else "listed role unresolved")
        if published_applicant != "yes":
            missing.append("applicant" if published_applicant == "no" else "applicant role unresolved")
        hold = SPECIAL_HOLDS.get(authority)
        detail = "Published register is missing: " + ", ".join(missing) + "."
        if hold:
            detail += " " + hold
        return (
            "PUBLISHED_POPULATION_GAP" if "mixed" not in (published_listed, published_applicant)
            else "MIXED_SCOPE_ROLES",
            detail,
            "Review the inventoried missing-role source and parser evidence before any publication decision.",
        )
    if authority in SPECIAL_HOLDS:
        return (
            "EDITION_OR_SCOPE_HOLD",
            SPECIAL_HOLDS[authority],
            "Owner reviews the held edition or mixed-scope interpretation.",
        )
    if evidence == "INVENTORY_ONLY" or "INVENTORY_ONLY" in evidence.split("+"):
        return (
            "PARSER_EVIDENCE_OPEN",
            "Inventory covers both populations, but no approved source/parser pair is recorded.",
            "Prepare capture, parser and privacy evidence for owner review. Do not mark the pair approved.",
        )
    if "REVIEWED_CAPTURE_PAIR_NOT_APPROVED" in evidence:
        return (
            "SOURCE_PARSER_APPROVAL",
            "Reviewed capture pair exists and still awaits source/parser approval.",
            "Owner reviews the frozen capture pair, parser compatibility, dates and reuse.",
        )
    if "PARTIAL_DOCUMENT_EVIDENCE" in evidence:
        return (
            "PARTIAL_DOCUMENT_EVIDENCE",
            "At least one register scope lacks a complete documented population pair.",
            "Complete the missing reconstruction or mixed-scope evidence without duplicating observations.",
        )
    if coverage != ["national"]:
        detail = "Register coverage is " + ",".join(coverage) + "."
        if consultable == 0:
            detail += " No consultable company card is published."
        elif minimized:
            detail += f" {minimized} presences remain minimized."
        return (
            "PUBLICATION_PARTIAL",
            detail,
            "Owner decides whether the reviewed pair may enter the selected public release.",
        )
    if minimized:
        return (
            "MINIMIZED_RECORDS",
            f"{minimized} published presences remain minimized.",
            "Classify each minimized group; recover only records already allowed by a reuse decision.",
        )
    if authority in SPECIAL_HOLDS:
        return (
            "EDITION_OR_SCOPE_HOLD",
            SPECIAL_HOLDS[authority],
            "Owner reviews the held edition or mixed-scope interpretation.",
        )
    if selected:
        return (
            "CERTIFICATION_OPEN",
            "Both populations and consultable records are published in the selected national register. Authority certification (#380) remains open.",
            "Owner certifies the authority after source, parser, privacy and live-readback review.",
        )
    return (
        "CERTIFICATION_OPEN",
        "Published records cover both populations. Certification remains open.",
        "Owner certifies the authority.",
    )


def build_rows(snapshot: dict | None = None) -> list[dict[str, str]]:
    snapshot = snapshot or json.loads(SNAPSHOT.read_bytes())
    _check_snapshot(snapshot)
    authorities = _csv(AUTHORITIES)
    inventory = defaultdict(list)
    for row in _csv(INVENTORY):
        inventory[row["authority_key"]].append(row)
    evidence = defaultdict(list)
    for row in _csv(EVIDENCE):
        evidence[row["authority_key"]].append(row)
    pending = {row["authority_key"] for row in _csv(PENDING)}
    robots = {row["authority_key"]: row for row in json.loads(ROBOTS.read_bytes())["robots"]}
    selected = {row["authority_key"] for row in json.loads(PILOT.read_bytes())["sources"]}
    if len(authorities) != 106 or set(snapshot["authorities"]) != {row["authority_key"] for row in authorities}:
        raise ValueError("Authority roster mismatch")
    rows = []
    for authority in authorities:
        key = authority["authority_key"]
        pub = snapshot["authorities"][key]
        inv_listed, inv_applicant = _inventory_flags(inventory[key])
        pub_listed, pub_applicant = _published_flags(pub["roles"])
        evidence_status = _evidence_status(evidence[key])
        robot = robots[key]
        approved = bool(robot.get("sources")) and all(src.get("approved_sha256") for src in robot["sources"])
        completeness = _completeness(pub_listed, pub_applicant, pub["consultable"],
                                     pub["presences"], pub["coverage"], evidence_status)
        blocker, detail, decision = _blocker(
            key, inv_listed, inv_applicant, pub_listed, pub_applicant, evidence_status,
            pub["coverage"], pub["consultable"], pub["minimized"], key in selected)
        if key in pending and blocker != "MAPPING_APPLICANT_UNRESOLVED":
            raise ValueError(f"Pending review is not reflected for {key}")
        rows.append({
            "authority_key": key,
            "jurisdiction_name": authority["jurisdiction_name"],
            "region": authority["region"],
            "inventory_listed": inv_listed,
            "inventory_applicant": inv_applicant,
            "published_listed": pub_listed,
            "published_applicant": pub_applicant,
            "published_roles": ";".join(pub["roles"]),
            "source_parser_status": evidence_status,
            "robot_sources_approved": "yes" if approved else "no",
            "selected_historical_release": "yes" if key in selected else "no",
            "register_coverage": ";".join(pub["coverage"]),
            "presences": str(pub["presences"]),
            "consultable": str(pub["consultable"]),
            "minimized": str(pub["minimized"]),
            "completeness": completeness,
            "primary_blocker": blocker,
            "blocker_detail": detail,
            "next_owner_decision": decision,
        })
    return rows


def write_csv(rows: list[dict[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--presenze", type=Path)
    parser.add_argument("--minime", type=Path)
    parser.add_argument("--companies", type=Path)
    parser.add_argument("--write-snapshot", action="store_true")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    snapshot = None
    if args.presenze or args.minime or args.companies:
        if not (args.presenze and args.minime and args.companies):
            parser.error("Provide --presenze, --minime and --companies together")
        snapshot = publication_snapshot(args.presenze, args.minime, args.companies)
        if args.write_snapshot:
            SNAPSHOT.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                                encoding="utf-8")
    rows = build_rows(snapshot)
    write_csv(rows, args.output)
    counts = Counter(row["completeness"] for row in rows)
    blockers = Counter(row["primary_blocker"] for row in rows)
    print(json.dumps(dict(authorities=len(rows), completeness=counts, blockers=blockers),
                     sort_keys=True))


if __name__ == "__main__":
    main()
