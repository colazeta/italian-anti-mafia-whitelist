"""Synthetic workbooks only. No live document, receipt or credentials required."""
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

openpyxl = pytest.importorskip("openpyxl")


@pytest.fixture
def vi(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_vicenza
    return depth_vicenza


def _identifier(i):
    digits = [int(x) for x in f"{i:010d}"]
    n = sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])
    return f"{i:010d}{-n % 10}"


def _entry(i, section=1, **change):
    fields = dict(name=f"Agent {i}", address="Seat", secondary_office=None, status=None,
                  identifier=_identifier(i), listing_date=date(2026, 1, 1), expiry_date=date(2027, 1, 1))
    fields.update(change)
    return section, False, fields


@pytest.mark.parametrize("change", [
    {"name": "Different"}, {"address": "Different"}, {"secondary_office": "Secondary"},
    {"listing_date": date(2026, 1, 2)}, {"expiry_date": date(2027, 1, 2)},
    {"status": "in aggiornamento"}, {"identifier": ""}, {"name": ""},
])
def test_conflicting_entries_veto_every_occurrence(vi, change):
    result = vi._analyse([_entry(1), _entry(1, 2), _entry(1, 3, **change)], "listed")
    assert result["listed"] == 0 and result["listed_rows"] == 3


@pytest.mark.parametrize("value", [123456, "10000000000", "00000000000", _identifier(1)[1:], _identifier(1) + " "])
def test_no_repaired_identifiers(vi, value):
    assert not vi._identifier(value)


def test_selective_veto_and_section_bound_repetition(vi):
    rows = [_entry(1), _entry(1, 2), _entry(2), _entry(2), _entry(3), _entry(4)]
    result = vi._analyse(rows, "listed", {vi._name("AGENT-3")})
    assert result == dict(listed_rows=6, listed=2, listed_repeated=1, listed_collision=2, listed_overlap=1)


@pytest.mark.parametrize("field,value", [
    ("listing_date", date(2026, 12, 22)), ("expiry_date", date(2026, 12, 21)),
    ("listing_date", datetime(2026, 1, 1, 10)), ("expiry_date", "31/2/2027"),
])
def test_unusable_date(vi, field, value):
    assert vi._analyse([_entry(1, **{field: value})], "listed")["listed_date"] == 1


def test_wrong_or_swapped_original_refused_before_decoding(vi, monkeypatch, capsys):
    monkeypatch.setattr(vi, "_table", lambda *args: pytest.fail("unexpected decoding"))
    with pytest.raises(ValueError, match="^Vicenza check 0$"):
        vi.review(b"bad listed", b"bad applicant")
    assert capsys.readouterr() == ("", "")


def _shared(raw):
    # The previously approved reader expects shared strings for A/B.
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    target = BytesIO()
    with ZipFile(BytesIO(raw)) as src, ZipFile(target, "w", ZIP_DEFLATED) as dst:
        strings = ET.Element(ns + "sst")
        for path in src.namelist():
            content = src.read(path)
            if path == "xl/worksheets/sheet1.xml":
                sheet = ET.fromstring(content)
                for c in sheet.iter(ns + "c"):
                    inline = c.find(ns + "is")
                    if inline is None:
                        continue
                    c.remove(inline)
                    c.set("t", "s")
                    ET.SubElement(c, ns + "v").text = str(len(strings))
                    inline.tag = ns + "si"
                    strings.append(inline)
                content = ET.tostring(sheet)
            if path == "[Content_Types].xml":
                content = content.replace(b"</Types>", b'<Override PartName="/xl/sharedStrings.xml" '
                    b'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>')
            dst.writestr(path, content)
        dst.writestr("xl/sharedStrings.xml", ET.tostring(strings))
    return target.getvalue()


def _book(listed, *, extra=0):
    wb = openpyxl.Workbook()
    sheet = wb.active
    if listed:
        wb.create_sheet()
        n = 0
        for section in range(1, 11):
            if section > 1:
                sheet.append([None])
            for title in (["Title", "Comment", "Notice"] if section == 1 else []) + [
                    f"Sezione {section}", "Heading"]:
                sheet.append([title])
                sheet.merge_cells(f"A{sheet.max_row}:J{sheet.max_row}")
            sheet.append(["Ragione sociale", "Sede legale", "Sede secondaria", "Codice fiscale",
                          "Data iscrizione", "Scadenza iscrizione", "Note"])
            for _ in range(120 + (section == 1)):
                n += 1
                _, _, r = _entry(2 if n == 122 else n)
                sheet.append([r["name"], r["address"], None, r["identifier"] if n < 1201 else None,
                              r["listing_date"], "bad" if n == 1200 else r["expiry_date"]])
    else:
        sheet.append(["Heading"])
        sheet.merge_cells("A1:F1")
        sheet.append(["Ragione sociale", "Sede legale", "Sede secondaria", "Attività",
                      "Data di presentazione dell'istanza", "Esito"])
        for i in range(1, 92 + extra):
            name = "Agent 1" if i == 1 else f"Applicant {max(i, 3)}"
            sheet.append([name, f"Seat {i}", None, "I,II", date(2026, 12, 1)])
    wb.create_sheet()
    stream = BytesIO()
    wb.save(stream)
    wb.close()
    return _shared(stream.getvalue())


def test_complete_workbooks_with_legacy_application_identity(vi, monkeypatch, capsys):
    pair = dict(listed=_book(True), applicant=_book(False))
    pins = {k: (sha256(v).hexdigest(), len(v)) for k, v in pair.items()}
    monkeypatch.setattr(vi, "PINS", pins)
    monkeypatch.setattr(vi.intake, "_DEC18", pins)
    result = vi.profile(*pair.values())
    assert result == dict(listed=1197, listed_rows=1201, listed_date=1, listed_identifier=1,
                          listed_repeated=1, listed_overlap=1, applicant=91, applicant_rows=91,
                          applicant_strict=89, applicant_collision=2)
    assert vi.review(*pair.values()) == dict(listed=1197, listed_rows=1201, applicant=91, applicant_rows=91)
    assert capsys.readouterr() == ("", "")
    with pytest.raises(ValueError, match="^Vicenza check 0$"):
        vi.review(*reversed(pair.values()))


def test_prior_identity_uses_tuple_set_and_keeps_diagnostics_private(vi, monkeypatch, capsys):
    raw = _book(False)

    def wrong(*args):
        print("never log document data")
        yield ("different", "other"), datetime(2026, 1, 1)

    monkeypatch.setattr(vi.previous, "sheet_rows", wrong)
    monkeypatch.setattr(vi, "PINS", {role: (sha256(raw).hexdigest(), len(raw)) for role in vi.PINS})
    def table(raw, role, stage):
        stage[0] += 4
        return []

    monkeypatch.setattr(vi, "_table", table)
    with pytest.raises(ValueError, match="^Vicenza check 9$"):
        vi.review(raw, raw)
    assert capsys.readouterr() == ("", "")


def test_xml_and_decoded_cells_must_match(vi, monkeypatch):
    raw = _book(False)
    monkeypatch.setitem(vi.intake._DEC18, "applicant", (sha256(raw).hexdigest(), len(raw)))
    rows = vi.intake._read(raw, "applicant")[1]
    path = vi.intake._physical(raw, "applicant")[0]
    vi._check_xml(raw, path, rows)
    rows[2], rows[3] = rows[3], rows[2]
    with pytest.raises(ValueError):
        vi._check_xml(raw, path, rows)



def test_current_exact_pair_is_separate_from_historical_replay(vi, monkeypatch, capsys):
    pair = dict(listed=_book(True), applicant=_book(False, extra=4))
    pins = {k: (sha256(v).hexdigest(), len(v)) for k,v in pair.items()}
    monkeypatch.setattr(vi, "PINS_28", pins)
    monkeypatch.setattr(vi.intake, "_DEC28", pins)
    result = vi.profile_28(*pair.values())
    assert result["applicant_rows"] == result["applicant"] == 95
    assert result["applicant_strict"] == 93
    assert result["listed_rows"] == 1201 and result["listed"] == 1197
    assert result["listed_unusable"] == 1
    assert capsys.readouterr() == ("", "")
    with pytest.raises(ValueError, match="^Vicenza check 0$"):
        vi.profile_28(pair["listed"], _book(False))
    with pytest.raises(ValueError, match="^Vicenza check 0$"):
        vi.profile(*pair.values())
