import json

import pytest

from white_list_archive.acquisition.source_review_alerts import source_review_alerts

PAGE, DOC, OTHER = "private-page", "private-document", "private-secondary"
STAMP = "2026-12-26T01:10:00+00:00"


def inspect(*, pin="a"*64, now="a"*64, archived=None, checked=STAMP, **overrides):
    row = dict(authority_key="a", listed_url=PAGE, document_url=DOC if pin else "",
               sha256=pin, checked_on="2026-12-26")
    resource = dict(last_checked_at=checked, sha256=now, archived_sha256=archived or now)
    robot = dict(authority_key="a", status="changed", checked_at=STAMP, last_successful_check_at=STAMP,
                 resources={DOC: resource}, discovered_documents=[DOC, OTHER])
    robot.update(overrides)
    result = source_review_alerts([row], dict(robots={"a": robot}))
    assert not any(token in json.dumps(result) for token in ("private-", "a"*64, "b"*64, STAMP))
    return result["a"]


def test_unchanged_review_still_requires_applicant_evidence():
    assert inspect() == dict(action="seek_applicant_source", reviewed_document="same",
                             page_changed=False, other_new_or_changed_links=0)
    assert source_review_alerts([], {}) == {}


def test_only_currently_linked_signals_count_and_do_not_assign_roles():
    assert inspect(now="b"*64)["reviewed_document"] == "changed"
    assert inspect(changed_urls=[PAGE])["action"] == "inspect_page_change"
    assert inspect(new_urls=[OTHER, "private-unlinked"], changed_urls=[OTHER, PAGE]) == dict(
        action="inspect_document_change", reviewed_document="same",
        page_changed=True, other_new_or_changed_links=1)


@pytest.mark.parametrize("overrides", [dict(discovered_documents=[]), dict(checked="older"),
                                       dict(archived="b"*64), dict(now=None), dict(pin="")])
def test_never_reuses_an_old_or_missing_attachment(overrides):
    assert inspect(**overrides)["action"] == "verify_document_link"


def test_failed_fetch_does_not_report_old_material_as_live():
    assert inspect(status="partial", errors=[{"http_status": 403, "url": PAGE}, {"http_status": 500}]) == dict(
        action="recover_incomplete_check", errors=2, forbidden=1)
    assert inspect(last_successful_check_at="older")["action"] == "recover_incomplete_check"
    assert inspect(pending_urls=[OTHER])["action"] == "recover_incomplete_check"
    before = "2026-12-25T23:59:59+00:00"
    assert inspect(checked_at=before, last_successful_check_at=before)["action"] == "await_new_check"


def test_mismatched_metadata_is_not_an_alert():
    with pytest.raises(ValueError):
        inspect(authority_key="different")
    with pytest.raises(ValueError):
        inspect(pin="bad")
