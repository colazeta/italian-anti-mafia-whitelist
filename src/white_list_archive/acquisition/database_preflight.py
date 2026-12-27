"""Bounded read-only availability probe for existing protected transformer shards.

This is not a persistence, privilege or production checkpoint acceptance test.
Only fixed, non-sensitive status codes leave the protected connection boundary.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from white_list_archive.acquisition.auto_transform import private_connection


def probe(dsn: str, connect=private_connection) -> tuple[bool, str]:
    if not dsn:
        return False, "private_database_configuration_missing"
    try:
        # Reuse the production client TLS check. Exactly one connection attempt
        # and a read-only constant query; never retry or inspect provider messages.
        with connect(dsn) as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1")
                if cursor.fetchone() != (1,):
                    return False, "private_database_probe_not_verified"
    except Exception:
        return False, "private_database_unavailable"
    return True, "private_database_read_available"


def main() -> int:
    available, reason = probe(os.environ.get("EVIDENCE_DATABASE_URL", ""))
    flag = "true" if available else "false"
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write(f"available={flag}\nreason={reason}\n")
    print(json.dumps({"private_database_read_available": available, "reason": reason,
                      "database_writes": 0, "public_promotions": 0}, sort_keys=True))
    # Continue independent work. The workflow's explicit terminal gate fails
    # the shard when this result is false or absent.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
