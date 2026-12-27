from datetime import datetime
from hashlib import sha256
from pathlib import Path
import json
import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import compare_selected_routes
    return compare_selected_routes


def pair(left, right, source="lodi-applicants"):
    def pin(raw, day):
        return day, sha256(raw).hexdigest(), len(raw), f"2026-12-{day}T08:00:00+00:00"
    data = {"14": left, "27": right}
    return ((source, "a"*64, pin(left, "14"), pin(right, "27")),
            lambda key, url, p: (data[p[0]], True))


def test_html_and_context(audit):
    pytest.importorskip("lxml")
    row = b"<table><tr><td>redacted</td></tr></table>"
    for second, decision in [(row, "equal"), (row.replace(b"td>", b"td colspan='2'>",1),"different"),
                             (row+row,"different"), (row.replace(b"redacted", b"other"),"different")]:
        result = audit.compare("example-listed", *pair(row, b"<h1>changed</h1>"+second, "example-listed"))
        assert result == dict(tables=decision, catalogue_pair_verified=True)
    with pytest.raises(ValueError):
        audit.grid(b"<html>not an attachment</html>", False)


def test_lodi_keeps_csv_fields_and_order(audit):
    a = b'a,b\n"one,two",3\nX,Y\n'
    assert audit.compare("lodi-applicants", *pair(a, a.replace(b"\n", b"\r\n")))["tables"] == "equal"
    assert audit.compare("lodi-applicants", *pair(a, b'a,b\nX,Y\n"one,two",3\n'))["tables"] == "different"
    with pytest.raises(ValueError):
        audit.grid(b"not csv", True)


def test_reject_cross_source_reordering_and_substitution(audit):
    pins, loader = pair(b"a,b\n1,2", b"a,b\n3,4")
    with pytest.raises(ValueError):
        audit.compare("como-listed", pins, loader)
    with pytest.raises(ValueError):
        audit.compare("lodi-applicants", (*pins[:2], pins[3], pins[2]), loader)
    with pytest.raises(ValueError):
        audit.compare("lodi-applicants", pins, lambda *args: (b"a,b\n9,9", True))


def test_diagnostics_cannot_leak_failures(audit, capsys):
    def fail(*args):
        print("secret cell")
        raise ValueError("private value")
    result = audit.run(fail)
    assert len(result) == 6 and all(not row["catalogue_pair_verified"] for row in result.values())
    assert capsys.readouterr() == ("", "")
    assert "private" not in json.dumps(result)


def test_exact_freeze(audit):
    assert set(audit.PAIRS) == {"biella-applicants","biella-listed","como-applicants","como-listed",
                                "la-spezia-observed-20261226","lodi-applicants"}
    assert len({v[1] for v in audit.PAIRS.values()}) == 5
    assert len({p[0] for v in audit.PAIRS.values() for p in v[2:]}) == 12
    assert len({p[1] for v in audit.PAIRS.values() for p in v[2:]}) == 10
    for series, (source, route, old, new) in audit.PAIRS.items():
        assert len(route) == 64 and int(route, 16)
        assert old[1] != new[1] and datetime.fromisoformat(old[3]) < datetime.fromisoformat(new[3])
        assert all(0 < p[2] <= 1_000_000 for p in (old,new))


def test_no_fallback_on_conflicting_receipt(audit, monkeypatch):
    def conflict(*_a, **_kw):
        raise ValueError("bad provenance")
    monkeypatch.setattr(audit, "load_catalogued_capture", conflict)
    with pytest.raises(ValueError,match="bad provenance"):
        audit.read(object(), *audit.PAIRS["como-listed"][:3])


def test_shared_page_changes_only_one_role(audit):
    pytest.importorskip("lxml")
    from white_list_archive.parsers import biella_html as b
    def table(title, header, value):
        names = "".join("<th>"+label+"</th>" for label in header)
        return ("<table><tr><td>"+title+"</td></tr><tr>"+names+"</tr><tr><td>"+value+"</td></tr></table>").encode()
    listed = table(b._LISTED_TITLE, b._LISTED_HEADER, "before")
    applicants = table(b._APPLICANT_TITLE, b._APPLICANT_HEADER, "other")
    a = listed + applicants
    changed = a.replace(b"before", b"after")
    for series, state in [("biella-applicants","equal"), ("biella-listed","different_same_length")]:
        result = audit.compare(series, *pair(a,changed,series))
        assert result["role_cells"] == state and result["tables"] == "different"
        assert "before" not in repr(result)
    with pytest.raises(ValueError):
        audit.role_table("biella-applicants", a + applicants)
    with pytest.raises(ValueError):
        audit.role_table("biella-listed", listed)


def test_diagnostics_preserve_order_and_multiplicity(audit):
    a, b = ["a","1"], ["b","1"]
    assert audit.difference([a,b],[a,b]) == "equal"
    assert audit.difference([a,b],[b,a]) == "reordered"
    assert audit.difference([a,b,a],[a,b,b]) == "different_same_length"
    assert audit.difference([a,a],[a]) == "fewer_rows"
    assert audit.difference([a],[a,b]) == "more_rows"


@pytest.mark.parametrize("series,stage", [("biella-listed", "biella_roles"), ("como-applicants", "role_cells")])
@pytest.mark.parametrize("changed", [True, False])
def test_failed_role_preserves_completed_checks(audit, monkeypatch, capsys, series, stage, changed):
    pytest.importorskip("lxml")
    first = b"<table><tr><td>redacted</td></tr></table>"
    second = first.replace(b"redacted", b"secret") if changed else b"<p>secret</p>" + first
    example, loader = pair(first, second, series)
    monkeypatch.setattr(audit, "PAIRS", {series: example})
    result = audit.run(loader)[series]
    decision = "different" if changed else "equal"
    expected = {"tables": decision, "stage": stage, "catalogue_pair_verified": True}
    if series.startswith("biella-"):
        expected["whole_page_tables"] = decision
    assert result == expected
    assert capsys.readouterr() == ("", "")
