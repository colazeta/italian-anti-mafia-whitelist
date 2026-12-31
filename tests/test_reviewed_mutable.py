"""Small synthetic fixtures for the restricted replays, with no live source rows."""
import csv
import hashlib
import io
import json

import pytest

from white_list_archive.acquisition import auto_transform as worker
from white_list_archive.parsers import reviewed_mutable as rm


def _cfg():
    return dict(authority_key="lodi", authority_name="Lodi", register_key="lodi-ordinary",
                register_name="White list", parser="lodi_applicants", source_key="lodi-applicants",
                population_scope="applicant", reference_date="", resource_url="https://example.org/csv",
                source_page_url="https://example.org", sha256=rm.PINS["lodi_applicants"][3])


def _applicants():
    rows = [["Title"] + [""]*6, ["Subtitle"] + [""]*6, [""]*7,
            ["Ragione sociale","Sede Legale","Sede secondaria con rappresentanza stabile in Italia",
             "Codice Fiscale/Partita IVA","Attività per cui è richiesta l'iscrizione",
             "Data di presentazione dell'istanza","Esito"]]
    for i in range(8):
        result = ("CHIUSA CON PROVV. INTERDITTIVO DI DINIEGO DELL'ISCRIZIONE IN WHITE LIST IL 03/01/2026"
                  if i < 2 else "in istruttoria")
        rows.append(["Example "+str(i), "City", "", f"{i:011d}", "Sector", "02/01/2026", result])
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue().encode()


@pytest.mark.parametrize("change", [dict(authority_key="other"),dict(population_scope="listed"),
                                    dict(register_key="lodi-other"),dict(source_key="wrong"),
                                    dict(reference_date="2026-09-21"),dict(sha256="0"*64)])
def test_scope_and_version_before_parser(change):
    assert rm.eligible(_cfg())
    assert not rm.eligible(dict(_cfg(),**change))


def test_unapproved_body_still_blocked(tmp_path):
    p = tmp_path / "input.csv"
    p.write_bytes(_applicants())
    with pytest.raises(ValueError):
        rm.parse(p, _cfg())
    with pytest.raises(worker.EditionReviewRequired):
        worker.parse_verified({"primary":p}, {}, dict(_cfg(), sha256="f"*64), {}, None)


def test_lodi_independent_dates_and_lineage(tmp_path, monkeypatch):
    cfg = _cfg()
    body = _applicants()
    cfg["sha256"] = hashlib.sha256(body).hexdigest()
    monkeypatch.setitem(rm.PINS, cfg["parser"], (cfg["source_key"], "applicant", len(body),cfg["sha256"]))
    p = tmp_path / "input.csv"
    p.write_bytes(body)
    batch = worker.parse_verified({"primary":p}, {}, cfg, {}, None)
    assert batch.diagnostics["publication_approved"] is False
    assert len(batch.records) == 8 and batch.records[0]["identifiers"] == ["00000000000"]
    assert batch.records[0]["source_fields"]["physical_rows"][0]["row"] == 5
    assert all(not r["reference_date"] for r in batch.records)
    assert worker._parser_revision(batch,cfg["parser"]) == "lodi_applicants@"+rm.VERSION
    json.dumps(batch.records, ensure_ascii=False).encode()


@pytest.mark.parametrize("value", [(b"03/01/2026",b"01/01/2026"),(b"Esito",b"Esiti"),
                                    (b"in istruttoria",b"unexpected"),(b"02/01/2026",b"29/02/2026")])
def test_bad_dates_status_or_moved_header(value):
    with pytest.raises((ValueError,RuntimeError)):
        rm._lodi(_applicants().replace(*value), _cfg())


def test_milan_hold_keeps_following_physical_locators():
    table = [["section"], ["header"], ["bad\udc81"]+[""]*5, ["following"]+[""]*5]
    assert rm._isolate([table]) == [dict(section=1,row=3,column=1,reason="undefined_cp1252_byte")]
    assert table[2] == [] and table[3][0] == "following"
    assert worker._quality_flags({},[],dict(held=[3])) == ["physical_rows_held"]
    with pytest.raises(ValueError):
        rm._isolate([[["heading"], ["header"], ["name","", "code\udc81","","",""]]])


@pytest.mark.parametrize("name", sorted(rm.DEC30))
def test_december_pin_is_role_specific(name, tmp_path):
    source, role, _, previous = rm.PINS[name]
    authority = source.split("-")[0]
    cfg = dict(_cfg(), parser=name, authority_key=authority, register_key=authority+"-ordinary",
               population_scope=role, source_key=source, sha256=rm.DEC30[name][1])
    assert rm.eligible(cfg) and rm.eligible(dict(cfg, sha256=previous))
    assert not rm.eligible(dict(cfg, reference_date="2026-12-30"))
    assert not rm.eligible(dict(cfg, population_scope="other"))
    p = tmp_path / "altered"
    p.write_bytes(b"x" * rm.DEC30[name][0])
    with pytest.raises(ValueError):
        rm.parse(p, cfg)


def test_december_applicant_rows_are_not_september_totals(tmp_path, monkeypatch):
    raw = b"".join(_applicants().splitlines(keepends=True)[:-1])
    digest = hashlib.sha256(raw).hexdigest()
    monkeypatch.setitem(rm.DEC30, "lodi_applicants", (len(raw), digest))
    path = tmp_path / "input.csv"
    path.write_bytes(raw)
    batch = rm.parse(path, dict(_cfg(), sha256=digest))
    assert len(batch.records) == 7
    assert batch.diagnostics["physical_rows"] == 11
    assert not batch.diagnostics["publication_approved"]
    assert not batch.diagnostics["edition_verified"]


def test_section_labels_are_singletons_not_fixed_columns():
    rows = [["Title"] + [""] * 6, ["Subtitle"] + [""] * 6]
    for section, activity in rm.sheets._SECTION_ACTIVITY.items():
        if section == "X":
            rows.append([""] * 7)
        rows.extend([
            ["", "", "Sezione " + section, "", "", "", ""],
            [activity] + [""] * 6,
            ["RAGIONE SOCIALE", "SEDE LEGALE",
             "SEDE SECONDARIA CON RAPPRESENTANZA IN ITALIA",
             "PARTITA IVA" if section == "VIII" else "CODICE FISCALE/PARTITA IVA",
             "DATA DI ISCRIZIONE", "DATA SCADENZA ISCRIZIONE", "AGGIORNAMENTO IN CORSO"],
            ["Example", "Office", "", "00000000000", "01/01/2026", "01/01/2027", ""],
        ])

    def read_rows():
        stream = io.StringIO()
        csv.writer(stream).writerows(rows)
        return list(rm._csv_rows(stream.getvalue().encode(), True, december=True))

    assert [r[2]["section"] for r in read_rows()] == list(rm.sheets._SECTION_ACTIVITY)
    rows[2][3] = "unexpected"
    with pytest.raises(ValueError):
        read_rows()
