"""Private Cuneo comparison on synthetic PDFs and in-memory receipt doubles."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import logging
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_cuneo_roles
    return fiscal_cuneo_roles


@pytest.fixture
def fields(api):
    import fiscal_cuneo_fields
    return fiscal_cuneo_fields


POPPLER = pytest.mark.skipif(not shutil.which("pdftotext"), reason="Poppler on the protected reader")
TITLES = {"listed": "Elenco delle ditte iscritte nella White List",
          "applicant": "Elenco delle ditte richiedenti l'iscrizione nella White List"}
LABELS = {"listed": "Elenco iscritti White List", "applicant": "Elenco richiedenti iscrizione White List"}
CODES = {"listed": "01234567897", "applicant": "12345678903"}
NAME, OFFICE = "Impresa Prova", "Citta Fittizia"
PRINT = "mercoledì 23 dicembre 2026"
SELECTED, OBSERVED = "2026-09-15", "2026-12-23"


def html(api, labels=LABELS):
    return "".join(f'<a href="{api.urls(r)[2]}">{label}</a>' for r, label in labels.items()).encode()


def content(role, code=None, marker=PRINT, title=None, note="Iscritta", name=NAME, office=OFFICE):
    listed = role == "listed"
    code = code if code is not None else CODES[role]
    result = [(30, 25, title if title is not None else TITLES[role]), (32, 571, marker)]
    if listed:
        result.extend([(40, 77, "Ragione Sociale"), (350, 77, "Sede legale"), (660, 77, "Codice fiscale"),
                       (40, 96, name), (350, 96, office), (660, 96, code),
                       (42, 116, "Attività"), (310, 116, note), (575, 116, "Data di iscrizione"),
                       (715, 116, "Data scadenza")])
        for y, section in [(140, "III"), (178, "IV")]:
            result.extend([(45, y, "SEZ. " + section + " - Attivita"), (576, y, "01/12/2026"),
                           (715, y, "01/12/2027")])
    else:
        result.extend([(30, 77, name), (210, 77, office), (455, 77, code), (655, 77, "Data presentazione istanza"),
                       (205, 106, "Attività")])
        for y, section in [(140, "I"), (178, "II")]:
            result.extend([(205, y, "SEZ. " + section + " - Richiesta"), (707, y, "15-12-2026")])
    return [v for v in result if v[-1]]


def pdf(items, grid=((2, 2),)):
    """Plain Helvetica with incidental one/two-column tables away from the words."""
    root = b"<< /Type /Catalog /Pages 2 0 R >>"
    ids = b" ".join(b"%d 0 R" % (4 + 2*i) for i in range(len(grid)))
    pages = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(grid), ids)
    objects = [root, pages, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    for lines, width in grid:
        items_pdf = [f"BT /F1 8 Tf {x} {595-y} Td ({s}) Tj ET" for x, y, s in items]
        if lines:
            for x in range(50, 51 + 80*width, 80):
                items_pdf.append(f"{x} 80 m {x} {80 + 10*lines} l S")
            for y in range(80, 81 + 10*lines, 10):
                items_pdf.append(f"50 {y} m {50 + 80*width} {y} l S")
        stream = "\n".join(items_pdf).encode("cp1252")
        objects.extend([b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] "
                        b"/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % (len(objects) + 2),
                        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream)])
    doc = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, record in enumerate(objects, 1):
        offsets.append(len(doc))
        doc.extend(b"%d 0 obj\n%s\nendobj\n" % (i, record))
    start = len(doc)
    doc.extend(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    doc.extend(b"".join(b"%010d 00000 n \n" % n for n in offsets))
    doc.extend(b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, start))
    return bytes(doc)


def words(items):
    return [dict(text=text, x0=x, x1=x+4*len(text), top=y, bottom=y+8) for x, y, text in items]


def readings(f, role="listed", first=None, second=None):
    raw = content(role) if first is None else first
    docs = f.Reading("A", role), f.Reading("A", role)
    for doc, items in zip(docs, (raw, second if second is not None else raw)):
        f._page(doc, words(items), 842, 595)
    return docs


def report(f, docs, role="listed", label=None):
    return f._summary(docs, label or LABELS[role], SELECTED, OBSERVED)[0]


@POPPLER
@pytest.mark.parametrize("role", ("listed", "applicant"))
def test_independent_word_readers_recover_source_locations(fields, role):
    blob = pdf(content(role))
    docs, layout = fields.extract(blob, role, 1)
    assert layout == [[2], {"2": 2}]
    for doc in docs:
        row, = doc.positions
        assert row.locator[:3] == (sha256(blob).hexdigest(), role, 1)
        assert row.name == NAME and row.office == OFFICE and row.codes == (CODES[role],)
        assert row.formal and row.consistent
        assert len(row.sectors) == 2 and row.sectors[0].line.box != row.sectors[1].line.box
        assert all(s.primary == ("01/12/2026" if role == "listed" else "15-12-2026") for s in row.sectors)
    out = report(fields, docs, role)
    assert out["title"] == "matching" and out["partition"] == "balanced"
    assert out["margin"] == "print_every_page" and out["day_relation"] == "first_observation"
    assert out["raw_position"] == out["formal"] == out["identifier_census"] == "checked"
    assert out["status"] == out["expiry"] == ("checked" if role == "listed" else "not_applicable")
    assert out["positions"] is out["sectors"] is None


# Physical denominators only, from the public job of #993. There are no position counts here.
APPLICANT_GRID = (
    8, 13, 8, 8, 5,
)
LISTED_GRID = (
    2, 1, 3, 2, 1, 2, 2, 4, 5, 5, 1, 1, 1, 0, 1, 5, 4, 3, 2, 5, 6, 4, 6, 3, 1, 4, 6, 5, 2, 0, 5, 1, 2, 5, 3, 4,
    5, 4, 3, 2, 5, 4, 4, 3, 3, 5, 2, 4, 1, 2, 5, 4, 5, 4, 3, 3, 3, 3, 5, 0, 2, 3, 4, 1, 2, 1, 1, 3, 1, 4, 4, 3,
    3, 2, 7, 6, 4, 4, 2, 2, 5, 4, 2, 4, 5, 2, 4, 5, 2, 1, 2, 2, 3, 2, 4, 2, 4, 2, 1, 5, 3, 2, 2, 0, 3, 4, 2, 3,
    2, 1, 7, 3, 3, 4, 0, 3, 2, 4, 2, 7, 4, 5, 3, 4, 5, 5, 1, 2, 2, 2, 5, 2, 3, 4, 3, 2, 4, 1, 1, 0, 3, 2, 5, 5,
    2, 2,
)


def bind(api, monkeypatch, blobs):
    monkeypatch.setattr(api, "BLOBS", {k: (len(b), sha256(b).hexdigest()) for k, b in blobs.items()})


@POPPLER
def test_replay_the_pinned_physical_grid_without_importing_any_positions(api, monkeypatch):
    listed = [(n, 1 if i == 0 else 2) for i, n in enumerate(LISTED_GRID)]
    applicant = [(n, 1 if i < 4 else 2) for i, n in enumerate(APPLICANT_GRID)]
    blobs = dict(landing=html(api), listed=pdf(content("listed"), listed),
                 applicant=pdf(content("applicant"), applicant))
    bind(api, monkeypatch, blobs)
    result = api._measure(blobs)
    assert result["role_dates"] == "agree"
    assert result["listed"]["positions"] == 146 and result["listed"]["sectors"] == 292
    assert result["applicant"]["positions"] is result["applicant"]["sectors"] is None
    assert result["role_separation"] == result["listed"]["distinct"] == "review"
    for r in api.ROLES:
        assert result[r]["raw_position"] == result[r]["anchor"] == "checked"
    assert_discreet(json.dumps(result))


def assert_discreet(output):
    for text in (OFFICE, NAME, *CODES.values(), "01/12/2026", "15-12-2026", OBSERVED, "private value", "https://"):
        assert text not in output


@pytest.mark.parametrize("old,new,expected", [
    ("mercoledì 23 dicembre 2026", None, ("print_every_page", "first_observation")),
    ("aggiornato al 23 dicembre 2026", None, ("update", "first_observation")),
    ("aggiornato al mercoledì 23 dicembre 2026", "aggiornamento al 23/12/2026", ("label_and_update", "first_observation")),
    ("mercoledì 23 dicembre 2026", "aggiornato al 23/12/2026", ("label_and_print", "first_observation")),
    ("giovedì 23 dicembre 2026", None, ("review", "review")),
    ("aggiornato al 31 febbraio 2026", None, ("review", "review")),
    ("aggiornato al 22 dicembre 2026", "aggiornamento al 23/12/2026", ("conflict", "review")),
    ("aggiornamento del 15 settembre 2026", None, ("update", "selected")),
    ("edizione del 14 settembre 2026", None, ("update", "before_selected")),
    ("", "aggiornamento al 20/10/2026", ("label", "between")),
    ("", "aggiornamento al 24/12/2026", ("label", "later")),
    ("", "elenco-23-12-2026.pdf", ("absent", "observation_only")),
    ("", None, ("absent", "observation_only")),
    ("", "aggiornamento al 23/12/2026 e 22/12/2026", ("review", "review")),
])
def test_documentary_dates(fields, old, new, expected):
    docs = readings(fields, first=content("listed", marker=old))
    out = report(fields, docs, label=new)
    assert (out["margin"], out["day_relation"]) == expected


def test_margin_requires_independent_agreement_and_does_not_consume_row_dates(fields):
    a = content("listed")
    for b in (content("listed", marker=""), content("listed", marker="martedì 22 dicembre 2026"),
              [(x, y-5 if t == PRINT else y, t) for x, y, t in a]):
        assert report(fields, readings(fields, first=a, second=b))["margin"] == "review"
    a = content("listed", marker="") + [(45, 205, "aggiornato al 24/12/2026")]
    result = report(fields, readings(fields, first=a))
    assert result["margin"] == "absent" and result["date_census"] == "review"


@pytest.mark.parametrize("value,kind,formal", [
    ("", "review", "review"), ("0123456789", "checked", "review"),
    ("012345678977", "checked", "review"), ("01234567890", "checked", "review"),
    ("ABCDEFLLALLALLLW", "checked", "checked"), ("ABCDEFLLALLALLLA", "checked", "review"),
    ("01234567897 12345678903", "review", "review"), ("Citta 01234567897", "review", "review"),
])
def test_fiscal_issues_are_not_repaired(fields, value, kind, formal):
    docs = readings(fields, first=content("listed", code=value))
    out = report(fields, docs)
    assert out["name_code"] == kind and out["formal"] == formal
    assert docs[0].positions[0].fiscal == value
    assert docs[0].positions[0].office == OFFICE


@pytest.mark.parametrize("field,replacement,metric", [
    (NAME, "Altro Nome", "name"), (OFFICE, "Altro luogo", "office"),
    (CODES["listed"], CODES["applicant"], "fiscal_cell"), ("Iscritta", "Iscritto", "status"),
    ("SEZ. III - Attivita", "SEZ. III - diversa", "sector_text"), ("01/12/2026", "02/12/2026", "sector_dates"),
    ("01/12/2027", "01/12/2028", "expiry"),
])
def test_disagreement_is_local_and_never_accepted_as_a_full_record(fields, field, replacement, metric):
    b = [(x, y, replacement if t == field else t) for x, y, t in content("listed")]
    out = report(fields, readings(fields, second=b))
    assert out[metric] == out["raw_position"] == "review"
    assert out["name"] == ("review" if metric == "name" else "checked")


@pytest.mark.parametrize("label", ("Aggiornamnto in corso", "Non iscritta", "", "da verificare"))
def test_an_old_spelling_exception_cannot_classify_this_edition(fields, label):
    docs = readings(fields, first=content("listed", note=label))
    assert report(fields, docs)["status"] == "review"
    assert docs[0].positions[0].status == label


def test_sector_continuations_do_not_inherit_the_next_date(fields):
    items = content("listed") + [(46, 156, "seconda linea")]
    items = [(x, y, "02/12/2026" if y == 178 and t == "01/12/2026" else t) for x, y, t in items]
    docs = readings(fields, first=items)
    row = docs[0].positions[0]
    assert row.sectors[0].text.endswith("seconda linea")
    assert [s.primary for s in row.sectors] == ["01/12/2026", "02/12/2026"]
    out = report(fields, docs)
    assert out["uniform_dates"] == "review"
    assert out["sector_text"] == out["sector_dates"] == out["raw_position"] == "checked"


def test_expiry_optional_without_imputation(fields):
    items = [(x, y, t) for x, y, t in content("listed") if not (y == 178 and x == 715)]
    docs = readings(fields, first=items)
    assert [s.expiry for s in docs[0].positions[0].sectors] == ["01/12/2027", ""]
    out = report(fields, docs)
    assert out["expiry"] == "checked" and out["uniform_dates"] == "review"


@pytest.mark.parametrize("role,day", [("listed", "31/02/2026"), ("listed", "01-12-2026"),
                                     ("applicant", "15/12/2026"), ("applicant", "29-02-2026")])
def test_role_specific_day_and_calendar_are_mandatory(fields, role, day):
    bad = [(x, y, day if v in ("01/12/2026", "15-12-2026") else v) for x, y, v in content(role)]
    docs = readings(fields, role, bad)
    assert docs[0].positions[0].sectors[0].primary == day
    out = report(fields, docs, role)
    assert out["uniform_dates"] == out["sector_dates"] == out["raw_position"] == "review"


@pytest.mark.parametrize("role", ("listed", "applicant"))
def test_orphan_sector_held_without_ordinal_carry_across_pages(fields, role):
    docs = readings(fields, role)
    for doc in docs:
        items = sorted((x, 43 if y == 140 else y, v) for x, y, v in content(role))
        fields._page(doc, words(items), 842, 595)
    out = report(fields, docs, role)
    assert len(docs[0].positions) == 2 and len(docs[0].starts) == 4
    assert [len(row.sectors) for row in docs[0].positions] == [2, 1]
    assert out["partition"] == "partial" and out["ownership"] == out["date_census"] == "review"
    assert out["sectors"] is out["positions"] is None


def test_repeated_nonunique_anchor_is_not_linked_twice(fields):
    a = fields.Line(1, tuple(words([(30, 60, "test")])))
    b = fields.Line(1, tuple(words([(30, 62, "test")])))
    assert not fields._matching([a, b], [a])
    assert not fields._matching([a], [b, a])
    assert not fields._matching([a], [replace(a, page=2)])
    assert fields._matching([a], [b]) == [(0, 0)]


def test_word_shift_inside_same_sector_is_detected_even_if_rectangles_match(fields):
    moved = [(x+8 if v == "01/12/2026" else x, y, v) for x, y, v in content("listed")]
    out = report(fields, readings(fields, second=moved))
    assert out["sector_anchors"] == "checked"
    assert out["date_census"] == out["sector_dates"] == out["raw_position"] == "review"


def test_identifier_exchange_with_equal_page_counters_is_held(fields):
    def two(first, second):
        items = content("listed", code=first)
        return items + [(x, y+195, v) for x, y, v in content("listed", code=second) if 70 < y < 200]
    a, b = CODES.values()
    docs = readings(fields, first=two(a, b), second=two(b, a))
    assert docs[0].codes == docs[1].codes
    out = report(fields, docs)
    assert out["identifier_census"] == out["name_code"] == out["raw_position"] == "review"


def test_unsupported_numeric_word_outside_the_identity_band_held(fields):
    docs = readings(fields, first=content("listed") + [(120, 97, "00011122233")])
    assert report(fields, docs)["identifier_census"] == "review"


@pytest.mark.parametrize("items", [[], [(30, 12, "elenco")], content("applicant")])
def test_missing_or_foreign_headers_cannot_balance_a_document(fields, items):
    out = report(fields, readings(fields, first=items))
    assert out["partition"] == "unread"
    assert out["headers"] == out["identifier_census"] == "review"
    assert out["positions"] is None


def test_unreadable_secondary_blocks_pair(fields):
    left, right = readings(fields, second=[])
    assert report(fields, (left, right))["partition"] == "unread"
    wrong = replace(right, original="B")
    with pytest.raises(ValueError):
        report(fields, (left, wrong))


def test_small_groups_and_complements_stay_on_hold(fields):
    good = fields._field_results(*(s.positions[0] for s in readings(fields)))
    for n, m, expected in ((10, 0, "checked"), (10, 9, "review"), (9, 10, "review"), (10, 10, "partial")):
        assert fields._measurements([good]*n, n+m)["name_code"] == expected


def compare(api, fields, docs=None, page=None):
    if docs is None:
        docs = {role: readings(fields, role) for role in api.ROLES}
    return api._validate(fields.compare(docs, html(api) if page is None else page, api.urls, SELECTED, OBSERVED))


@pytest.mark.parametrize("kind", ("opposite", "missing", "hidden", "previous", "ambiguous", "aria", "duplicate"))
def test_role_requires_one_exact_visible_new_link(api, fields, kind):
    page = html(api)
    if kind == "opposite":
        page = html(api, dict(LABELS, listed=LABELS["applicant"]))
    elif kind == "missing":
        page = html(api, {"applicant": LABELS["applicant"]})
    elif kind == "hidden":
        page = page.replace(b"<a ", b"<a hidden ", 1)
    elif kind == "previous":
        page = page.replace(api.urls("listed")[2].encode(), api.urls("listed")[1].encode())
    elif kind == "ambiguous":
        page = html(api, dict(LABELS, listed="Elenco iscritti e richiedenti White List"))
    elif kind == "aria":
        page = page.replace(b"<a ", b'<a aria-label="Elenco richiedenti White List" ', 1)
    elif kind == "duplicate":
        page += page
    out = compare(api, fields, page=page)
    assert out["listed"]["anchor"] == out["role_separation"] == "review"
    assert out["listed"]["title"] == "matching"


def test_title_alone_cannot_override_the_other_role(api, fields):
    docs = {r: readings(fields, r, content(r, title=TITLES["applicant"])) for r in api.ROLES}
    out = compare(api, fields, docs)
    assert out["listed"]["title"] == "conflict" and out["role_separation"] == "review"


def test_different_print_days_and_small_role_overlap_never_merge_positions(api, fields):
    a = compare(api, fields)
    assert a["role_dates"] == "agree" and a["role_separation"] == "disjoint"
    alt = content("applicant", code=CODES["listed"], marker="martedì 22 dicembre 2026")
    b = compare(api, fields, dict(listed=readings(fields), applicant=readings(fields, "applicant", alt)))
    assert b["role_dates"] == "different" and b["role_separation"] == "review"
    assert b["listed"]["name_code"] == b["applicant"]["name_code"] == "checked"


def test_repeated_fiscal_occurrences_preserve_both_locators(api, fields):
    docs = {r: readings(fields, r) for r in api.ROLES}
    for doc in docs["listed"]:
        fields._page(doc, words(content("listed")), 842, 595)
        assert len({p.locator for p in doc.positions}) == 2
    out = compare(api, fields, docs)
    assert out["listed"]["name_code"] == "checked" and out["listed"]["distinct"] == "review"
    assert out["role_separation"] == "review"


@pytest.mark.parametrize("bad", ("scope", "state_revision", "dates_assigned", "archive_writes",
                                 "approvals", "publications", "quarantine_changes", "unexpected"))
def test_closed_envelope_has_no_side_effects(api, monkeypatch, bad):
    monkeypatch.setattr(api, "frozen_inputs", lambda: (_ for _ in ()).throw(ValueError()))
    proof = api.run(None)
    assert not api._complete(proof)
    proof[bad] = False
    with pytest.raises(ValueError):
        api._complete(proof)


@pytest.mark.parametrize("bad", ("new_field", "value", "applicant_status", "small", "complement", "boolean",
                                 "dates", "unbalanced", "unknown", "bad_relation"))
def test_no_free_text_or_unverified_counts_can_escape(api, fields, bad):
    result = compare(api, fields)
    row = result["listed"]
    if bad == "new_field":
        row["debug"] = NAME
    elif bad == "value":
        row["title"] = OFFICE
    elif bad == "applicant_status":
        result["applicant"]["status"] = "checked"
    elif bad == "small":
        row.update(positions=9, sectors=29)
    elif bad == "complement":
        row.update(positions=19, sectors=24)
    elif bad == "boolean":
        row.update(positions=True, sectors=20)
    elif bad == "dates":
        row["margin"] = "absent"
    elif bad == "unbalanced":
        row.update(partition="partial", positions=19, sectors=29)
    elif bad == "unknown":
        result["role_dates"] = "ambiguous"
    elif bad == "bad_relation":
        row["distinct"] = "review"
    with pytest.raises(ValueError):
        api._validate(result)


def fake_inputs(api, monkeypatch):
    docs = dict(landing=html(api), listed=b"%PDF-listed", applicant=b"%PDF-applicant")
    bind(api, monkeypatch, docs)
    entries = {}
    for key in docs:
        state = dict(source_key=key, captured_at="fixed", reference_date=None, http_status=200,
                     capture_id="id-" + key, content_type="type", byte_size=len(docs[key]), sha256=api.BLOBS[key][1])
        entries[key] = dict(url=key, state=state)
    monkeypatch.setattr(api, "frozen_inputs", lambda: deepcopy(entries))
    return docs


@pytest.mark.parametrize("fault", ("ok", "manifest", "receipt", "bytes", "reader", "grid", "exception", "report"))
def test_three_checks_once_fail_closed_and_never_repeat_or_log(api, fields, monkeypatch, capsys, fault):
    from white_list_archive.acquisition import auto_transform

    docs = fake_inputs(api, monkeypatch)
    calls = []

    def read(store, entry):
        key = entry["url"]
        calls.append(key)
        manifest = dict(entry["state"], resolved_url=key, resource_url=key)
        receipt, raw = dict(entry["state"]), docs[key]
        if key == "listed":
            if fault == "manifest":
                manifest["reference_date"] = OBSERVED
            if fault == "receipt":
                receipt["capture_id"] = "id-applicant"
            if fault == "bytes":
                raw = docs["applicant"]
            if fault == "exception":
                print(NAME)
                raise RuntimeError("private value")
        return manifest, receipt, raw

    def run(blobs):
        assert docs == blobs
        if fault == "reader":
            print(OFFICE)
            raise SystemExit(1)
        if fault == "grid":
            return "grid_drift"
        return dict(debug=NAME) if fault == "report" else compare(api, fields)

    before = logging.root.manager.disable
    monkeypatch.setattr(auto_transform, "_verified_capture", read)
    monkeypatch.setattr(api, "_compare", run)
    out = api.run(None)
    assert api._complete(out) is (fault == "ok")
    if fault != "ok":
        assert out["results"] == ("grid_drift" if fault == "grid" else
                                   "reader_hold" if fault in {"reader", "report"} else "receipt_hold")
    assert calls == list(docs)[:len(calls)] and (len(calls) == 3 if fault == "ok" else True)
    assert logging.root.manager.disable == before
    assert_discreet(json.dumps(out))
    assert capsys.readouterr() == ("", "")


def test_child_isolated_secret_free_and_typed(api, fields, monkeypatch):
    blobs = fake_inputs(api, monkeypatch)
    approved = compare(api, fields)
    monkeypatch.setenv("ARCHIVE_SECRET", "private value")
    def child(argv, **kwargs):
        assert argv[1] == "-I" and argv[-1] == "--read"
        assert kwargs["env"] == {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        assert kwargs["input"] == b"".join(blobs.values())
        assert kwargs["stderr"] == subprocess.DEVNULL and kwargs["check"] is True and kwargs["timeout"] <= 215
        return SimpleNamespace(stdout=json.dumps(approved).encode())
    monkeypatch.setattr(subprocess, "run", child)
    assert api._compare(blobs) == approved
    approved["listed"]["debug"] = OFFICE
    with pytest.raises(ValueError):
        api._compare(blobs)
    with pytest.raises(ValueError):
        api._compare(dict(blobs, applicant=blobs["listed"]))


def test_grid_and_byte_pins_are_independent(api, fields, monkeypatch):
    blobs = fake_inputs(api, monkeypatch)
    calls = []
    def extract(raw, role, count):
        calls.append((role, count))
        return (), [[1] * count, {"2": count}]
    monkeypatch.setattr(fields, "extract", extract)
    assert api._measure(blobs) == "grid_drift" and calls == [("listed", 146)]
    for key in blobs:
        with pytest.raises(ValueError):
            api._measure(dict(blobs, **{key: blobs[key][:-1] + b"!"}))
    assert calls == [("listed", 146)]


def snapshot(api):
    from uuid import UUID

    checked = "2026-12-28T13:00:00+00:00"
    report = dict(checked_at=checked, last_successful_check_at=checked, authority_key="cuneo", status="changed",
                  mode="capture", errors=[], pending_urls=[], pending_queue=[], population_mapping_reviewed=True,
                  discovered_documents=[], captured_urls=[], resources={}, document_observations={})
    pins, prior = [], []
    for i, (name, (size, sha)) in enumerate(api.BLOBS.items(), 1):
        page = name == "landing"
        url = api.PAGE if page else api.urls(name)[2]
        entry = dict(byte_size=size, sha256=sha, source_key="cuneo-robot-discovery", captured_at=checked,
                     capture_id=str(UUID(int=3*i)), reference_date=None, http_status=200,
                     content_type="text/html" if page else "application/pdf")
        target = dict(role="landing" if page else "candidate", last_checked_at=checked, resolved_url=url,
                      byte_size=size, sha256=sha, archived_sha256=sha, source_keys=[], capture_history=[entry],
                      capture_ids=[entry["capture_id"]])
        report["resources"][url] = target
        report["captured_urls"].append(url)
        if page:
            continue
        _, old, new = api.urls(name)
        key = "cuneo-listed" if name == "listed" else "cuneo-applicants"
        base = dict(authority_key="cuneo", source_key=key, population_scope=name)
        prior.append(dict(base, register_key="cuneo-ordinary", source_page_url=api.PAGE, resource_url=old,
                          sha256="d"*64, reference_date=SELECTED))
        pins.append(dict(base, url=new, byte_size=size, sha256=sha, landing_url=api.PAGE, replaces_sha256="d"*64))
        report["discovered_documents"].append(new)
        report["document_observations"][new] = dict(landing_page=api.PAGE, last_seen_at=checked)
        target["capture_history"].append(dict(entry, captured_at="2026-12-23T12:00:00+00:00", capture_id=str(UUID(int=3*i+1))))
        target["reviewed_capture_history"] = [dict(entry, source_key=key, population_scope=name,
                                                   checked_at=checked, capture_id=str(UUID(int=3*i+2)))]
    return [pins, prior, report]


@pytest.mark.parametrize("drift", ("none", "first", "capture", "duplicate", "source", "identity",
                                   "role", "previous", "label", "index", "pending"))
def test_documents_require_independent_landing_discovery_and_series(api, monkeypatch, drift):
    links, old, report = args = snapshot(api)
    resource = report["resources"][links[0]["url"]]
    if drift == "first":
        resource["capture_history"].pop()
    if drift == "capture":
        resource["capture_ids"] = []
    if drift == "duplicate":
        resource["reviewed_capture_history"] *= 2
    if drift == "source":
        resource["reviewed_capture_history"] = []
    if drift == "identity":
        resource["reviewed_capture_history"][0]["capture_id"] = resource["capture_ids"][0]
    if drift == "role":
        links[0]["population_scope"] = "applicant"
    if drift == "previous":
        old[1]["sha256"] = "e"*64
    if drift == "label":
        links[1]["landing_url"] += "/other"
    if drift == "pending":
        report["pending_queue"].append("pending")
    monkeypatch.setattr(api, "INDEX", api.digest(args))
    if drift == "index":
        report["unreviewed"] = True
    if drift == "none":
        result = api._entries(*args)
        assert [x["state"]["source_key"] for x in result.values()] == [
            "cuneo-robot-discovery", "cuneo-listed", "cuneo-applicants"]
    else:
        with pytest.raises(ValueError):
            api._entries(*args)


@POPPLER
def test_true_isolated_process_has_only_the_closed_pair_report(api, monkeypatch):
    docs = dict(landing=html(api), listed=pdf(content("listed")), applicant=pdf(content("applicant")))
    bind(api, monkeypatch, docs)
    grids = {r: (1, api.digest([[2], {"2": 2}])) for r in api.ROLES}
    original = subprocess.run
    folder = Path(api.__file__).resolve().parent

    def launch(argv, **kwargs):
        pin = (f"import sys; sys.path[:0] = [{str(folder)!r}, {str(folder.parent / 'src')!r}]; "
               f"import fiscal_cuneo_roles as m; m.BLOBS = {api.BLOBS!r}; m.GRIDS = {grids!r}; m._child()")
        return original([argv[0], argv[1], "-c", pin], **kwargs)

    monkeypatch.setattr(subprocess, "run", launch)
    result = api._compare(docs)
    assert result["role_separation"] == "disjoint" and result["role_dates"] == "agree"
    assert_discreet(json.dumps(result))


@pytest.mark.parametrize("mode", ("no_marker", "suffix", "twice", "repository", "branch", "job", "revision", "event", "ok"))
def test_guard_before_provider_configuration(api, fields, monkeypatch, tmp_path, capsys, mode):
    from white_list_archive.storage import evidence

    revision = "a"*40
    message = {"no_marker": "", "suffix": api.MARKER+"suffix", "twice": f"{api.MARKER} {api.MARKER}"}.get(mode, api.MARKER)
    payload = dict(repository=dict(full_name=api.REPOSITORY), ref="refs/heads/main", after=revision,
                   head_commit=dict(id=revision, message=message))
    if mode == "event":
        payload["after"] = "c"*40
    path = tmp_path / "event.json"
    path.write_text(json.dumps(payload))
    for k, v in dict(REPOSITORY=api.REPOSITORY, REF="refs/heads/main", JOB="review-914", EVENT_NAME="push",
                     EVENT_PATH=str(path), SHA=revision).items():
        monkeypatch.setenv("GITHUB_" + k, v)
    key = dict(repository="REPOSITORY", branch="REF", job="JOB").get(mode)
    if key:
        monkeypatch.setenv("GITHUB_" + key, "unknown")
    head = "b"*40 if mode == "revision" else revision
    monkeypatch.setattr(subprocess, "check_output", lambda *args, **kwargs: head.encode())
    calls = []
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: calls.append("setup"))
    monkeypatch.setattr(evidence, "client_for", lambda cfg: None)
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: None)
    monkeypatch.setattr(api, "run", lambda store: dict(scope="cuneo_162065571803", state_revision=api.STATE,
                        results=compare(api, fields), dates_assigned=0, approvals=0, publications=0,
                        archive_writes=0, quarantine_changes=0))
    assert api.main() == int(mode != "ok")
    assert calls == (["setup"] if mode == "ok" else [])
    out, err = capsys.readouterr()
    assert not err and out.startswith("cuneo_roles_review ") == (mode == "ok")
    assert_discreet(out)


def test_applicant_caption_is_independent_of_identity_on_the_same_line(api, fields):
    docs = {r: readings(fields, r) for r in api.ROLES}
    docs["applicant"] = readings(fields, "applicant", second=content("applicant", code=CODES["listed"]))
    out = compare(api, fields, docs)["applicant"]
    assert out["headers"] == out["sector_heading"] == out["name"] == "checked"
    assert out["name_code"] == out["verified_position"] == out["all_fields"] == "review"
    assert out["residue"] == "identifier_locator"


@pytest.mark.parametrize("role,missing", (("listed", "Iscritta"), ("applicant", "15-12-2026")))
def test_headers_do_not_prove_row_content(api, fields, role, missing):
    docs = {r: readings(fields, r) for r in api.ROLES}
    docs[role] = readings(fields, role, first=[v for v in content(role) if v[-1] != missing])
    out = compare(api, fields, docs)[role]
    assert out["headers"] == out["sector_heading"] == "checked"
    assert out["raw_position"] == out["verified_position"] == "review"


@pytest.mark.parametrize("marker", ("SEZ. III - duplicata", "SEZ. (cid:9)IV", "SEZ. XI - da verificare"))
def test_uncertain_or_repeated_sector_notation_never_repairs_authority_text(api, fields, marker):
    items = [(x, y, marker if t.startswith("SEZ. IV") else t) for x, y, t in content("listed")]
    docs = readings(fields, first=items)
    assert docs[0].positions[0].sectors[1].text == marker
    out = report(fields, docs)
    assert out["sector_dates"] == out["sector_text"] == "checked"
    assert out["notation"] == out["raw_position"] == out["verified_position"] == "review"


def test_changes_in_title_text_are_distinct_from_the_same_declared_role(api, fields):
    items = content("listed", title=TITLES["listed"] + " rettifica")
    out = report(fields, readings(fields, second=items))
    assert out["raw_position"] == "checked"
    assert out["title"] == "conflict" and out["verified_position"] == "review"
