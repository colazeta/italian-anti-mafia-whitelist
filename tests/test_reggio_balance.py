"""Check source coordinates, dates and repeated observations without real identifiers."""
import datetime as dt
from pathlib import Path


def test_private_history_balance(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/"scripts"))
    from depth_reggio import partition, date_shape
    meta = dict(layout=[3,1,2], date_field="expiry")
    row = ["TEST", "Sede", "2027"]
    pages = [[[row,row]]]
    entries = [(0,r,row,dt.datetime(2027,1,1)) for r in range(2)]
    links = partition(meta, pages, entries)
    assert len(links) == 2 and links[0][2] == links[1][2]
    assert not partition(dict(meta, date_field="listing"), pages, entries)
    assert date_shape("03-ott-24") == "short_month"
    assert date_shape("03.10.2024") == "numeric_date"
    assert date_shape(None) == "empty"
