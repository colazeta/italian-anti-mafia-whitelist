"""Private Terni literals, synthetic workbooks only."""
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import sys

import pytest

from test_fiscal_access_residue import number, wrong

sys.path.insert(0, str(Path("scripts").resolve()))
import fiscal_terni_literals as t


def test_repeated_literals_keep_exact_offsets_and_all_identical_d_cells():
    a, b = number(1), number(2)
    raw = f" {a} / {b} - {a}"
    record = dict(identifier_field_raw=raw)
    rows = {i: (None, None, None, raw) for i in [12, 14]}
    values = t._literals(record, [12, 14], rows, set())
    assert [v["raw_value"] for v in values] == [a, b, a]
    assert all(raw[v["start"]:v["end"]] == v["raw_value"] for v in values)
    assert not t._literals(record, [12, 14], rows, {14})
    for other in (raw.strip(), int(a), None, b):
        rows[14] = (None, None, None, other)
        assert not t._literals(record, [12, 14], rows, set())
    for bad in (wrong(1), a+" / "+wrong(2), a[1:], "A"+a):
        assert not t._literals(dict(identifier_field_raw=bad), [1], {1: (0, 0, 0, bad)}, set())


def test_terni_recover_without_changing_original_or_releasing_holds(monkeypatch):
    pin, = t.books.pins("terni")
    item = dict(source_key=t.members.SOURCE, authority_key="terni", population_scope="listed",
                sha256=pin["sha256"], reference_date=pin["observed_on"], presences=383,
                date_basis="observation", register_key="terni-white-list", authority_name="Synthetic",
                source_url=pin["url"], coverage="documentary_only", digest_basis="raw")
    codes = [number(i) for i in range(374)]+[wrong(i) for i in range(7)]+[None]*2
    codes[30:75] = [v+" / "+number(i+500) for i, v in enumerate(codes[30:75])]
    rows = {i: ("Test "+str(i), "Seat", None, code, datetime(2026, 6, 1),
                datetime(2027, 6, 1), None) for i, code in enumerate(codes, 12)}
    for i in range(12, 345):
        rows[i+383] = (*rows[i][:3], number(i+383) if i < 24 else rows[i][3], *rows[i][4:])
    physical = {(i, j): row[j-1] for i, row in rows.items() for j in (1, 2)}
    grid = (rows, {(i, 4) for i in range(24, 28)}, physical)
    positions = []
    grouped = t.books.terni_groups(*grid, members=positions)
    selected = t.books.project("terni", [item], grouped, {"listed": dict(pin, day=pin["observed_on"])})
    before = deepcopy(selected)
    links = [dict(ordinal=i, workbook_rows=p) for i, p in enumerate(positions, 1)]
    fields = t._project(item, selected, links, grid, set())
    assert len(fields) == 358 and selected == before
    assert min(v["ordinal"] for v in fields) == 17
    assert len(t._project(item, selected, links, grid, {411})) == 357
    encode = t.companies.encode
    digest = t.companies.digest
    payload = dict(schema_version=1, method="terni_literal_positions_v1", source=item,
                   membership=t.MEMBERSHIP, fields=fields, publication_approved=False, binding_approved=False)
    monkeypatch.setattr(t, "_read", lambda store, key: encode(dict(links=links)) if key == t.MEMBERSHIP else None)
    monkeypatch.setattr(t, "_terni_hidden", lambda raw: set())
    monkeypatch.setattr(t, "LITERALS", digest(encode(payload)))
    monkeypatch.setattr(t.members.national, "SELECTION", digest(encode([item])))
    monkeypatch.setattr(t.companies, "digest", lambda raw: item["sha256"] if raw == b"fixture" else digest(raw))
    result = t.national(None, [item], selected, [(b"fixture", grid)])
    assert t.fiscal.measure(result)["structured"] == 313 and selected == before
    assert t._balanced(selected, fields[:9]) == selected
    assert t.fiscal.measure(t._balanced(selected, fields[:10]))["structured"] == 10
    monkeypatch.setattr(t, "LITERALS", "0"*64)
    with pytest.raises(ValueError):
        t.national(None, [item], selected, [(b"fixture", grid)])
    links[16]["workbook_rows"].pop()
    with pytest.raises(ValueError):
        t._project(item, selected, links, grid, set())


def test_national_only_whole_verified_numeric_fields():
    a, b = number(18), number(21)
    values = (a, " "+a, a+" / "+b, b, wrong(1))
    selected = [dict(identifier_field_raw=v) for v in values]
    fields = [dict(ordinal=i+1, literals=t._literals(r, [1], {1: (None, None, None, v)}, set()))
              for i, (r, v) in enumerate(zip(selected, values)) if i != 3]
    assert t._whole(selected, fields) == [dict(r, identifiers=[a]) for r in selected[:2]] + selected[2:]
    fields[1]["literals"][0]["start"] = 0
    assert t._whole(selected, fields)[1] == selected[1]
    assert all("identifiers" not in r for r in selected)


def test_numeric_sequences_never_choose_a_value_or_force_a_single():
    a, b = number(18), number(21)
    values = (a, a+" / "+a, a+" / "+b, "("+a+")")
    selected = [dict(identifier_field_raw=v) for v in values]
    fields = [dict(ordinal=i+1, literals=t._literals(r, [1], {1: (None, None, None, v)}, set()))
              for i, (r, v) in enumerate(zip(selected, values))]
    result = t._numeric_sequence(selected, fields)
    assert result[0] == selected[0] and result[2] == selected[2]
    assert result[1]["identifiers"] == [a, a] and result[3]["identifiers"] == [a]
    assert not t.fiscal.measure(result)["confirmed_single"]
    fields[1]["literals"].pop()
    with pytest.raises(ValueError):
        t._numeric_sequence(selected, fields)
