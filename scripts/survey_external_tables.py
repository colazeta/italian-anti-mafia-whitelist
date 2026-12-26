"""One bounded diagnostic. Never write observations or release decisions."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile


KEYS = ("sondrio", "varese", "salerno")
CHECK = Path(__file__).with_name("check_external_tables.py")


def _call(key, path, *options):
    # A reader may print snippets directly on native stdout or stderr.
    # Consume only the expected machine-readable result in a separate process.
    proc = subprocess.run(
        [sys.executable, str(CHECK), key, str(path), *options],
        capture_output=True, timeout=960,
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError("reader process failed")
    report = json.loads(proc.stdout)
    if report["authority"] != key:
        raise ValueError("authority mismatch")
    if proc.returncode == 1 and report.get("status") == "unverified":
        return None
    if proc.returncode or report.get("status") != "diagnostic_only":
        raise RuntimeError("unexpected reader outcome")
    return report


def review(key):
    with tempfile.TemporaryDirectory(prefix="wl-review-") as root:
        path = Path(root) / key
        first = _call(key, path, "--acquire")
        if first is None:
            return {"authority": key, "status": "unverified", "files_checked": len(list(path.glob("*.bin")))}
        second = _call(key, path, "--replay", first["receipt"])
        if first != second:
            raise RuntimeError("replay mismatch")
        # Only bounded numerical and boolean diagnostics may reach Actions.
        public = {"authority": key, "status": "diagnostic_only", "replay_verified": True}
        for field in ("files", "applicant_pages", "sectors", "distinct_role_tables",
                      "outside_header", "sections", "suspension_notice", "reader_disagreement"):
            if field in first:
                if type(first[field]) not in (int, bool):
                    raise ValueError("invalid diagnostic")
                public[field] = first[field]
        return public


def main(args=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("authority", choices=("all", *KEYS))
    selected = cli.parse_args(args).authority
    failed = False
    for key in KEYS if selected == "all" else (selected,):
        try:
            result = review(key)
        except Exception:
            failed = True
            result = {"authority": key, "status": "reader_error"}
        print(json.dumps(result, sort_keys=True), flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
