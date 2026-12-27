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


def test_reconstruct_private_relations(monkeypatch):
    import pytest
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/"scripts"))
    from edition_history import reconstruct
    meta = dict(layout=[4,0,3,1,2], date_field="expiry", count=2)
    a = ["Città", "ALFA", "ISCRITTA", "12/03/24"]
    b = [*a[:3], "12/03/25"]
    pages = [[[a, a, b, ["Città","Alfa","IN AGGIORNAMENTO","12/03/23"],
               [None,"ALFA","ISCRITTA","12/03/24"], ["Altrove","ALFA","SCADUTA","29/02/23"]],
              [["Sezione I"]], [["ALFA","Città"],["ALFA","Altrove"]]]]
    links = [[0,0,"a"],[0,1,"a"],[0,2,"b"]]
    residual = [[0,0,3,"different_status","2023-03-12"],[0,0,4,"optional_seat","2024-03-12"],
                [0,0,5,"different_status",None],[0,1,0,"other_grid",None],
                [0,2,0,"other_grid",None],[0,2,1,"other_grid",None]]
    history, counts = reconstruct(meta,pages,links,residual)
    assert counts["repeat_occurrences"] == counts["expiry"] == counts["update"] == 1
    assert history["occurrences"][0] == [[0,0,0],[0,0,1]]
    rows = history["residual"]
    assert [r["candidate_positions"] for r in rows] == [[1,2],[1],[],[],[1,2],[]]
    assert rows[2]["date"] is None and rows[2]["raw_date"] == "29/02/23"
    assert rows[0]["date_field"] == "expiry" and rows[3]["kind"] == "section_label"
    with pytest.raises(ValueError):
        reconstruct(meta,pages,links,residual[:-1])
    with pytest.raises(ValueError):
        reconstruct(meta,pages,links,residual+[residual[0]])


def test_literal_sequences_and_repeated_layout(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/"scripts"))
    from edition_history import reconstruct, timelines
    meta = dict(layout=[4,0,3,1,2], date_field="expiry", count=0)
    pages = [[[["A","Test","SCADUTA","12/03/25"]],[["Header"]]],
             [[["A","Test","IN AGGIORNAMENTO","12/03/24"],["B","Test","SCADUTA",None]],[["Header"]]]]
    residual = [[0,0,0,"different_status","2025-03-12"],[1,0,0,"different_status","2024-03-12"],
                [1,0,1,"different_status",None],[0,1,0,"other_grid",None],[1,1,0,"other_grid",None]]
    history,_ = reconstruct(meta,pages,[],residual)
    sequences, counts = timelines(meta,pages,history)
    assert len(sequences)==2 and sequences[0][0]["cell"] == (1,0,0)
    assert counts["single_cell_every_page"] == 2 and counts["without_date"] == 1
    assert counts["multiple_rows"] == 1 and counts["single_row"] == 1
