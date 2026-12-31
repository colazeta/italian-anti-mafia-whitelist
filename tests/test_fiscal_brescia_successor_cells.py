from pathlib import Path
from xml.etree import ElementTree

import openpyxl
import pytest


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_brescia_cells
    import fiscal_brescia_successor
    return fiscal_brescia_cells, fiscal_brescia_successor


def test_xml_and_both_workbook_views(modules):
    reader, _ = modules
    sheet, saved = openpyxl.Workbook().active, openpyxl.Workbook().active
    sheet["A3"] = saved["A3"] = "Example"
    node = ElementTree.fromstring('<c r="A3" t="s"><v>0</v></c>')
    shared = [ElementTree.fromstring("<si><t>Example</t></si>")]
    row = dict(name="Example", population_scope="listed")
    args = (3, {"A3": node}, sheet, saved, shared)
    header = ("C", "E", "CF")
    assert reader._name_anchor(row, header, *args)
    assert not reader._name_anchor(row, ("C", "E", ""), *args)
    assert not reader._name_anchor(dict(row, population_scope="applicant"), header, *args)
    saved["B3"] = "occupied"
    assert not reader._name_anchor(row, header, *args)
    saved["B3"] = None
    sheet["A3"] = "Changed"
    assert not reader._name_anchor(row, header, *args)
    sheet["A3"] = "Example"
    ElementTree.SubElement(node, "f").text = "1"
    assert not reader._name_anchor(row, header, *args)


def test_all_possible_members_required(modules, monkeypatch):
    _, successor = modules
    monkeypatch.setattr(successor.companies, "_identifier", lambda row: row["number"])
    records = [dict(record_locator=i, source_key="test", reference_date="day", number=i % 38)
               for i in range(3174)]
    review = dict(series=[dict(key="test", date="day",
                               rows=[dict(identifier=i, name="") for i in range(38)])])
    anchors = dict.fromkeys(range(3174), True)
    assert successor._coverage(records, review, anchors)["residual_names"]["matched"] == 38
    anchors[38] = False
    result = successor._coverage(records, review, anchors)
    assert result["residual_names"] == dict(total=38, suppressed=True)
    assert result["observations"] == dict(total=3174, suppressed=True)
    records[-1] = records[0]
    with pytest.raises(ValueError):
        successor._coverage(records, review, anchors)
