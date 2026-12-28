from copy import deepcopy
from pathlib import Path
import runpy

import pytest

module = runpy.run_path(str(Path(__file__).parents[1] / "scripts/source_contractions.py"))
catalog = {"robots":[dict(authority_key="a", sources=[dict(source_key="one",url="u")])]}


def sample(*sizes):
    events = [dict(capture_id=str(n), captured_at=f"2026-12-{n+1:02}T00:00:00+00:00",
                   byte_size=size, sha256=f"{size:064x}", source_key="one", http_status=200)
              for n, size in enumerate(sizes)]
    item = dict(role="source", source_keys=["one"], last_checked_at="now",
                sha256=events[-1]["sha256"], archived_sha256=events[-1]["sha256"],
                capture_ids=[events[-1]["capture_id"]], byte_size=sizes[-1], capture_history=events)
    return dict(robots={"a":dict(authority_key="a", checked_at="now", resources={"u":item})})


def test_one_focused_recheck_preserves_originals_and_repeat_alert():
    state = sample(992023, 992023, 12128)
    before = deepcopy(state)
    assert module["targets"](catalog, state) == ["a"]
    assert state == before
    repeated = sample(992023, 992023, 12128, 12128)
    assert list(module["contractions"](catalog, repeated))[0]["small_reads"] == 2
    assert not module["targets"](catalog, repeated)
    assert not list(module["contractions"](catalog, sample(992023, 992023, 12128, 992522)))


@pytest.mark.parametrize("sizes", [(9999,9999,1), (10000,10000,2001), (10000,20000,1), (10000,5)])
def test_no_stable_large_baseline_or_no_drop(sizes):
    assert not module["targets"](catalog, sample(*sizes))


@pytest.mark.parametrize("change", [dict(capture_id="0"),dict(source_key="two"),
                                    dict(http_status=403),dict(sha256="b"*64),dict(captured_at="1")])
def test_bad_provenance(change):
    s = sample(10000,10000,2000)
    s["robots"]["a"]["resources"]["u"]["capture_history"][-1].update(change)
    assert not module["targets"](catalog, s)
