from datetime import datetime, timezone
from pathlib import Path
import runpy

windows = runpy.run_path("scripts/schedule_health.py")["windows"]
NOW = datetime(2026, 12, 28, 20, 32, tzinfo=timezone.utc)
PATH = ".github/workflows/prefecture-robots.yml"


def test_midnight_and_weekday_split_exclude_push_and_future_runs():
    def event(key, when, trigger="schedule", path=PATH):
        return dict(event=trigger, path=path, created_at=when, id=key)

    rows = [
        event(1, "2026-12-27T16:17:00Z"),
        event(2, "2026-12-28T13:14:06Z", path=PATH+"@main"),
        event(3, "2026-12-28T17:37:50Z", "push"),
        event(4, "2026-12-28T20:33:00Z"),
        event(5, "2026-12-28T16:17:00Z", path="other"),
    ]
    first, second, current = windows(Path(PATH).read_text(), PATH, rows, NOW)
    assert first["first_seconds"] == 0
    assert second["observed_ids"] == [2] and second["first_seconds"] == 32226
    assert current["open"] and current["seconds_elapsed"] == 15300
    assert current["observed_ids"] == [] and current["first_seconds"] is None
    rows.extend([event(6, "2026-12-28T17:17:00+01:00"), event(7, "2026-12-28T16:19:00Z")])
    result = windows(Path(PATH).read_text(), PATH, rows, NOW)
    assert result[-2] == second and result[-1]["observed_ids"] == [6, 7]


def test_weekly_windows_and_unsupported_rules():
    path = ".github/workflows/transform-reviewed-captures.yml"
    weekly = Path(path).read_text()
    assert [r["start"][:10] for r in windows(weekly, path, [], NOW)] == [
        "2026-12-13", "2026-12-20", "2026-12-27"]
    for expression in ("*/5 * * * *", "43 18 * * 6-1", "60 25 * * 0"):
        assert windows(weekly.replace("43 18 * * 0", expression), path, [], NOW) is None
