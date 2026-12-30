"""Aggregate-only comparison against the live Pages files and robot-state branch."""
from collections import Counter
import json
from pathlib import Path
import subprocess

from white_list_archive.publishing import presences
from white_list_archive.publishing.public_snapshot import PAGES_URL, download


def main():
    revision = subprocess.check_output(["git", "rev-parse", "origin/robot-state"], text=True).strip()
    robots = json.loads(subprocess.check_output(["git", "show", revision+":state.json"]))["robots"]
    checks = [r["checked_at"][:10] for r in robots.values() if r.get("checked_at")]
    print("robot_summary", json.dumps(dict(revision=revision, count=len(robots),
          checks=Counter(checks), status=Counter(r.get("status", "unknown") for r in robots.values()))))
    expected = presences.exports(Path("data/publication"))["presenze.json"]
    data = download(PAGES_URL+"data/presenze.json", 5000000)
    national = json.loads(data)
    minimal = json.loads(download(PAGES_URL+"data/minime.json", 10000000))
    companies = json.loads(download(PAGES_URL+"data/companies.json", 100000000))
    series = national["series"]
    hidden = sum(sum(g["cells"].values()) for g in minimal["series"].values())
    from white_list_archive.publishing.companies import corporate_name
    from white_list_archive.publishing import consultation, access_audit
    consultation.online(national, minimal, presences.fingerprint(companies), corporate_name,
                        lambda path, limit: download(PAGES_URL + path, limit))
    counts, records = access_audit.partition(national, companies, minimal)
    rows = counts["corporate"]
    if (hidden != minimal["minimal"] or rows != minimal["corporate"] or rows+hidden != national["total"]
            or any(minimal["series"][s["source_key"]]["date"] != s["reference_date"] for s in series)):
        raise ValueError("Unbalanced live release")
    print("live_summary", json.dumps(dict(selected=data == expected, total=national["total"],
          authorities=national["authorities"], partial=national.get("partial_authorities"),
          series=len(series), latest=national["latest"], hidden=hidden, cards=rows,
          named=rows-sum(not r.get("name") for s in companies["series"] for r in s["rows"]),
          with_cards=len({r[0] for r in records if r[-2]}),
          date_basis=Counter(s["date_basis"] for s in series),
          months=Counter(s["reference_date"][:7] for s in series if s["date_basis"]=="source_reference"))))


if __name__ == "__main__":
    main()
