"""Order only comparable versions using the first complete, successful pair."""

from copy import deepcopy
from datetime import datetime, timezone

from test_reviewed_publication_isolation import script

pipeline = script("edition_pipeline")
NOW = datetime(2026, 12, 26, 13, tzinfo=timezone.utc)
ORIGINALS = {"listed": "a" * 64, "applicant": "b" * 64}


def history(owner, day):
    def event(role, when):
        return {
            "sha256": ORIGINALS[role],
            "source_key": owner + "-robot-discovery",
            "byte_size": 5,
            "http_status": 200,
            "captured_at": when,
        }

    first = event("listed", "2026-12-10T00:00:00Z")
    last = event("applicant", f"2026-12-{day}T14:00:00+01:00")
    future = event("applicant", "2027-01-10T00:00:00Z")
    return {
        "authority_key": owner,
        "resources": {
            "first": {"capture_history": [first]},
            "second": {
                "capture_history": [
                    future,
                    last,
                    event("applicant", "2026-12-26T12:30:00Z"),
                ]
            },
        },
    }


def test_first_matching_capture_per_role_and_later_of_the_two():
    robot = history("a", 22)
    entries = robot["resources"]["second"]["capture_history"]
    for change in (
        {"http_status": 304},
        {"source_key": "b-robot-discovery"},
        {"byte_size": 0},
        {"sha256": "c" * 64},
        {"captured_at": "2026-12-11T00:00:00"},
        {"captured_at": None},
    ):
        entries.append({**entries[1], "captured_at": "2026-12-11T00:00:00Z", **change})
    assert (
        pipeline.acquisition_time(robot, ORIGINALS, NOW).isoformat()
        == "2026-12-22T13:00:00+00:00"
    )
    del entries[1:3]
    assert pipeline.acquisition_time(robot, ORIGINALS, NOW) is None
    assert (
        pipeline.acquisition_time(
            robot, {"listed": "a" * 64, "applicant": "a" * 64}, NOW
        )
        is None
    )


def test_rechecks_cannot_rejuvenate_the_queue_or_override_product_gates():
    def item(owner):
        return {
            "authority": owner,
            "version": owner,
            "action": "review_binding_packet",
            "originals": ORIGINALS,
        }

    robots = {
        key: history(key, day)
        for key, day in (("a", 25), ("z", 22), ("u", 24), ("p", 26))
    }
    robots["u"]["resources"] = {}
    ready = {
        **item("p"),
        "products": {"companies": "approved"},
        "action": "resume_product_review",
    }
    other = {"authority": "gap", "action": "review_changed_inputs"}
    watch = {**item("published"), "action": "watch_selected"}
    work = [other, item("a"), item("u"), watch, item("z"), ready]
    frozen = deepcopy(robots)
    totals = pipeline.prioritise_waiting(work, robots, NOW)
    assert [i["authority"] for i in work] == ["p", "gap", "z", "a", "published", "u"]
    assert totals["pending_pairs"] == 4 and totals["approved_pending"] == 1
    assert totals["age_unknown"] == 1 and totals["at_least_48h_from_discovery"] == 1
    assert [i.get("waiting_hours") for i in work] == [0, None, 96, 24, None, None]
    assert robots == frozen and ready["products"] == {"companies": "approved"}
    assert "waiting_hours" not in other and "waiting_hours" not in watch
