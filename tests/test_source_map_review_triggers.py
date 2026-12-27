"""Rebuild on source-map inputs without promoting an older candidate or granting PR access."""
from pathlib import Path


def test_source_map_inputs_rebuild_but_only_worksheet_changes_request_a_new_census():
    raw = Path(".github/workflows/public-registry-review.yml").read_text()
    push, rest = raw.split("\n  pull_request:\n", 1)
    pull_request = rest.split("\n  workflow_dispatch:", 1)[0]
    guard = raw.split("if git diff --quiet", 1)[1].split("; then exit 0;", 1)[0]
    worksheet = "src/white_list_archive/acquisition/worksheet_labels.py"
    for path in (worksheet, "src/white_list_archive/publishing/public_robots.py",
                 "scripts/coverage_queue.py", ".github/workflows/public-pages.yml"):
        for event in (push, pull_request):
            assert event.count(f"      - '{path}'\n") == 1
        assert (path in guard) == (path == worksheet)
    stage = raw.split("\n  stage-reviewed:", 1)[1].split("    steps:", 1)[0]
    assert "github.ref == 'refs/heads/main' && github.event_name != 'pull_request'" in stage
