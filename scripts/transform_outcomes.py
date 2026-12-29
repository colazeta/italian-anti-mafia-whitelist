"""Reconcile only the public counters from the three protected transformer steps."""
import json
import os
from pathlib import Path

LABELS = {"archive": "Archivio", "sql": "SQL", "candidate": "Candidati"}
LANES = {
    "archive": "white-list-auto-transform",
    "sql": "white-list-db-transform",
    "candidate": "white-list-candidate-extract",
}


def counts(data, *fields):
    values = [data[key] for key in fields]
    if any(type(n) is not int or n < 0 for n in values):
        raise ValueError("Invalid count")
    return values


def reviewed(data, sql):
    jobs, fresh, reused, held, blocked, deferred, archive, database, flags = counts(
        data, "changed_sources", "transformed", "reused", "quarantined", "blocked",
        "deferred", "archive_verified", "database_verified", "source_quality_flags")
    tls, report = data["database_tls_verified"], data["private_report_verified"]
    if (jobs != fresh + reused + held + blocked or fresh + reused != archive + database
            or (archive if sql else database + reused) or tls is not bool(database)
            or type(report) is not bool):
        raise ValueError("Unbalanced reviewed results")
    detail = (f"Serie {jobs}, nuove letture {fresh}, riusi {reused}, riscontri {archive + database}, "
              f"quarantene {held}, blocchi {blocked}, rinvii {deferred}, segnali di qualità {flags}. "
              f"Rapporto privato riletto {'sì' if report else 'no' if jobs else 'n.d.'}.")
    if sql:
        detail += f" TLS verificato {'sì' if tls else 'no'}."
    return detail, bool(held or blocked or (jobs and not report))


def candidates(data):
    new, current, history, extracted, reused, held, fresh, prior, failed, blocked, checks, files, deferred = counts(
        data, "new_attempts", "current_check_attempts", "historical_attempts", "extracted", "reused",
        "quarantined", "fresh_quarantines", "reused_quarantines", "unverified_attempts", "blocked",
        "private_readback_verified", "attachment_reviews", "deferred")
    # The unbound triage log provides an independent new-attachment count.
    new_files = new - extracted - fresh - failed
    if (current + history != new or not 0 <= new_files <= files or held != fresh + prior + failed
            or checks != extracted + reused + fresh + prior + files):
        raise ValueError("Unbalanced candidate results")
    return (f"Tentativi nuovi {new} ({current} correnti, {history} storici), estrazioni {extracted}, "
            f"riusi positivi {reused}, allegati da esaminare {files}, "
            f"rifiuti nuovi {fresh}, rifiuti riusati {prior}, tentativi non verificati {failed}, "
            f"riscontri privati {checks}, blocchi {blocked}, rinvii {deferred}."), bool(held or blocked)


def summary(root, shard, outcomes, sql_available):
    if type(shard) is not int or shard not in range(4):
        raise ValueError("Invalid shard")
    lines = [f"## Trasformazione privata · partizione {shard}", ""]
    invalid = False
    for lane, folder in LANES.items():
        state = outcomes.get(lane)
        if state == "skipped" and lane == "sql" and sql_available == "false":
            lines.append("- **SQL** · non eseguito.")
            continue
        try:
            if lane == "sql" and sql_available != "true":
                raise ValueError("No affirmative SQL probe")
            if state not in ("failure", "success"):
                raise ValueError("Missing worker outcome")
            with (root / folder / "summary.json").open("rb") as stream:
                raw = stream.read(32769)
            if len(raw) > 32768:
                raise ValueError("Oversized summary")
            data = json.loads(raw)
            if counts(data, "schema_version", "shards", "shard", "publications") != [1, 4, shard, 0]:
                raise ValueError("Unexpected report")
            details, refusals = candidates(data) if lane == "candidate" else reviewed(data, lane == "sql")
            if refusals and state == "success":
                raise ValueError("Unreported failure")
            label = "riuscito" if state == "success" else "fallito"
            lines.append(f"- **{LABELS[lane]}** · {label}. {details}")
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            # A missing report never hides the other lanes or becomes a zero.
            lines.append(f"- **{LABELS[lane]}** · esito incompleto o incoerente.")
            invalid = True
    return "\n".join(lines) + "\n", invalid


if __name__ == "__main__":
    result, invalid = summary(Path("/tmp/public-actions"), int(os.environ["SHARD"]),
                              {k: os.environ.get(k.upper() + "_OUTCOME") for k in LANES},
                              os.environ.get("SQL_AVAILABLE"))
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as output:
        output.write(result)
    # A balanced report of a refusal leaves the failed worker unchanged.
    raise SystemExit(int(invalid))
