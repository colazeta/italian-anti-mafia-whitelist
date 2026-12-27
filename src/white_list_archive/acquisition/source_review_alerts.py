"""Signal changes in unresolved source reviews, without exporting captures or inferring roles."""
from datetime import datetime
import re


def source_review_alerts(rows, state):
    """Reuse the pinned sweep, including incomplete checks. Never grant publication credit."""
    alerts = {}
    for row in rows:
        key = row["authority_key"]
        if key in alerts or key not in state["robots"]:
            raise ValueError("Invalid pending authority")
        robot = state["robots"][key]
        stamp = robot.get("checked_at")
        if robot.get("authority_key") != key:
            raise ValueError("Mismatched pending authority")
        errors = robot.get("errors", [])
        if (not stamp or robot.get("last_successful_check_at") != stamp
                or robot.get("status") not in {"unchanged", "changed", "baseline"}
                or errors or robot.get("pending_urls")):
            alerts[key] = dict(action="recover_incomplete_check", errors=len(errors),
                               forbidden=sum(error.get("http_status") == 403 for error in errors))
            continue
        checked = datetime.fromisoformat(stamp)
        if checked.tzinfo is None or checked.date().isoformat() < row["checked_on"]:
            alerts[key] = dict(action="await_new_check")
            continue

        url, digest = row["document_url"], row["sha256"]
        if bool(url) != bool(digest) or (url and not re.fullmatch("[a-f0-9]{64}", digest)):
            raise ValueError("Invalid review fingerprint")
        resource = robot.get("resources", {}).get(url, {})
        linked = set(robot.get("discovered_documents", []))
        changed = set(robot.get("changed_urls", [])) | set(robot.get("new_urls", []))
        current = resource.get("sha256")
        if not url:
            status = "not_pinned"
        elif (url not in linked or resource.get("last_checked_at") != stamp
              or not isinstance(current, str) or not re.fullmatch("[a-f0-9]{64}", current)
              or resource.get("archived_sha256") != current):
            status = "recheck_link_and_receipt"
        else:
            status = "same" if current == digest else "changed"

        # Sector copies and forms may be newly linked too. Count signals only.
        others = (linked - {url}) & changed
        page_changed = row["listed_url"] in changed
        action = ("inspect_document_change" if status == "changed" or others else
                  "verify_document_link" if status != "same" else
                  "inspect_page_change" if page_changed else "seek_applicant_source")
        alerts[key] = dict(action=action, reviewed_document=status, page_changed=page_changed,
                           other_new_or_changed_links=len(others))
    return alerts
