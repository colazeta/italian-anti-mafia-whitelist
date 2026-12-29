"""Fictitious ruled and positioned candidate originals. No provider or real company data."""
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
    import fiscal_dated_candidates
    return fiscal_dated_candidates


@pytest.fixture
def reader(api):
    import fiscal_dated_positions
    return fiscal_dated_positions


LABELS = {
    "benevento": ("Elenco delle imprese iscritte al giorno 11 dicembre 2026",
                  "Elenco delle imprese richiedenti iscrizione al giorno 11 dicembre 2026"),
    "roma": ("Elenco imprese iscritte", "Elenco imprese richiedenti"),
}
NAME, TOKEN = "Esempio fittizio", "01234567897"
BASE = "https://prefettura.interno.gov.it"
NEED_POPPLER = pytest.mark.skipif(not shutil.which("pdftotext"), reason="Poppler on protected runner")


def pdf(owner, role, pages=1, footer="11/12/2026", clock="09:25:00", extra=False):
    """Two printed positions, including one merged data band in Benevento."""
    commands = []
    listed = role == "listed"

    def label(x, y, value):
        if value:
            commands.append(f"BT /F1 6 Tf {x} {600-y} Td ({value}) Tj ET")

    if owner == "roma":
        fields = [(15, NAME), (181, "Comune"), (335, TOKEN), (430, "10/10/2026")]
        fields += [(501, "Prot."), (590, "10/10/2027"), (651, "III")] if listed else [(500, "III")]
        label(630, 572, footer)
        label(686, 572, clock)
    else:
        if listed:
            columns = [25, 146, 287, 350, 437, 491, 545, 639, 773]
            fields = [(31, NAME), (150, "Comune"), (355, TOKEN), (440, "10/10/2026"),
                      (494, "10/10/2027"), (645, "III")]
        else:
            columns = [17, 233, 406, 477, 724, 778, 820]
            fields = [(25, NAME), (237, "Comune"), (410, TOKEN), (490, "III"), (728, "10/10/2026")]
        for x in columns:
            commands.append(f"{x} 500 m {x} 420 l S")
        for y in (500, 480, 420):
            commands.append(f"{columns[0]} {y} m {columns[-1]} {y} l S")
        label(35, 112, "Ragione Sociale")
        label(440 if listed else 728, 112, "Data")
    for line in (135, 165):
        for x, v in fields:
            label(x, line, v)
    if extra:
        label(15, 196, TOKEN)
    stream = "\n".join(commands).encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count %d /Kids [" % pages +
        b" ".join(b"%d 0 R" % (i+5) for i in range(pages)) + b"] >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
    ]
    objects.extend([b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 850 600] "
                    b"/Resources << /Font << /F1 3 0 R >> >> /Contents 4 0 R >>"] * pages)
    raw = b"%PDF-1.4\n"
    offsets = []
    for i, record in enumerate(objects, 1):
        offsets.append(len(raw))
        raw += b"%d 0 obj\n%s\nendobj\n" % (i, record)
    start, size = len(raw), len(objects)+1
    raw += b"xref\n0 %d\n0000000000 65535 f \n" % size
    raw += b"".join(b"%010d 00000 n \n" % n for n in offsets)
    return raw + b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, start)


def example(owner, role, **kwargs):
    label = LABELS[owner][int(role == "applicant")]
    url = BASE + "/sites/default/files/0/2026-12/" + owner + "-" + role + ".pdf"
    old = BASE + "/sites/default/files/0/2026-09/" + owner + "-" + role + ".pdf"
    page = BASE + "/it/prefetture/" + owner + "/evidenza/white-list-" + role
    html = f'<a href="{url}">{label}</a>'.encode()
    current = pdf(owner, role, **kwargs)
    triples = [[u, len(b), sha256(b).hexdigest()] for u, b in
               ((page, html), (old, b"prior"), (url, current))]
    return triples, html, current


@NEED_POPPLER
@pytest.mark.parametrize("owner", ("benevento", "roma"))
@pytest.mark.parametrize("role", ("listed", "applicant"))
def test_double_extraction_and_paired_date(api, reader, owner, role):
    meta, html, blob = example(owner, role, pages=2)
    rows, flags, footer = reader._scan(owner, role, blob, 2)
    assert not flags
    assert [r.location for r in rows] == [(1, 1, 1), (1, 1, 2), (2, 1, 1), (2, 1, 2)]
    assert all(r.values["name"] == NAME and r.identifiers == (TOKEN,) for r in rows)
    assert footer == ("2026-12-11" if owner == "roma" else None)
    day, report = reader.compare(owner, role, meta, html, blob, 2, api.SOURCES[owner].baseline)
    assert day == "2026-12-11"
    assert report["counts"]["positions"] is None and report["counts"]["repeated_fiscal_cell"] is None
    assert report["counts"]["primary_date"] == 0
    assert not any(v in json.dumps(report) for v in (NAME, TOKEN, meta[2][0], "10/10/2026"))


@NEED_POPPLER
@pytest.mark.parametrize("owner", ("benevento", "roma"))
def test_independent_identifier_census_includes_off_grid_tokens(reader, owner):
    rows, flags, _ = reader._scan(owner, "listed", pdf(owner, "listed", extra=True), 1)
    assert len(rows) == 2 and "token_census" in flags


@NEED_POPPLER
@pytest.mark.parametrize("footer,clock", [("", "09:25:00"), ("31/02/2026", "09:25:00"),
                                         ("11/12/2026", ""), ("11/12/2026", "09:25:00 09:26:00")])
def test_roma_requires_one_calendar_date_and_one_clock_on_every_page(reader, footer, clock):
    data = pdf("roma", "applicant", footer=footer, clock=clock)
    assert reader._scan("roma", "applicant", data, 1)[2] is None


@NEED_POPPLER
def test_benevento_role_conflict_or_missing_qualifier(reader):
    meta, html, data = example("benevento", "listed")
    with pytest.raises(ValueError):
        reader.compare("benevento", "listed", meta, html.replace(b"iscritte", b"richiedenti"), data, 1, ())
    day, _ = reader.compare("benevento", "listed", meta, html.replace(b" al giorno", b" al"), data, 1, ())
    assert day is None


def position(reader, y, n=1, **values):
    return reader.Position((1, 1, n), y, (y-3, y+20),
                           dict(dict(name=NAME, office="Comune", identifier=TOKEN, listing_date="10/10/2026",
                                     expiry="10/10/2027", notes="", activities="III"), **values), "10/10/2026")


@pytest.mark.parametrize("kind,expected", [("missing", "alignment"), ("reused", "alignment"),
                                           ("multiple", "alignment"), ("shifted", "alignment"),
                                           ("swapped", "identity"), ("date", "dates"),
                                           ("note", "other"), ("section", "activities")])
def test_correspondence_is_reciprocal_and_field_specific(reader, kind, expected):
    a = [position(reader, 100), position(reader, 120, 2, identifier="98765432109")]
    b = deepcopy(a)
    if kind == "missing":
        b.pop()
    elif kind == "reused":
        a[1].anchor = 101
        b.pop()
    elif kind == "multiple":
        b.append(position(reader, 100, 3))
    elif kind == "shifted":
        b[0].anchor = 103
    elif kind == "swapped":
        b[0].values["identifier"], b[1].values["identifier"] = b[1].values["identifier"], b[0].values["identifier"]
    elif kind == "date":
        b[0].raw_day = "11/10/2026"
    elif kind == "note":
        b[0].values["notes"] = "Dicitura"
    elif kind == "section":
        b[0].values["activities"] = "I"
    flags = set()
    reader._match(a, b, flags)
    assert flags == {expected}


def test_calendar_is_stricter_than_legacy_format_without_repair(reader):
    assert reader.bn._iso_date("31/02/2026") and not reader._calendar("31/02/2026")
    assert reader._calendar("29/02/2024") and not reader._calendar("29/02/2025")
    assert not reader._calendar("10/12/215")


def test_benevento_split_dates_require_an_unambiguous_contiguous_band(reader):
    def w(text, x):
        return dict(text=text, x0=x, x1=x+9, top=130, bottom=136)
    words = [w("11/", 441), w("12/", 450), w("2026", 460)]
    hits = reader._independent_dates(words, reader.bn._LISTED)
    assert len(hits) == 1 and hits[0]["value"] == "11/12/2026"
    words[2]["x0"] = 469
    assert not reader._independent_dates(words, reader.bn._LISTED)
    words[2]["x0"] = 460
    flags = set()
    tables = [((0, 100, 800, 200), 100)]*2
    assert not reader._benevento(words, 1, True, True, tables, flags)
    assert flags == {"unanchored"}


def test_unanchored_name_date_is_not_promoted_to_a_position(reader):
    flags = set()
    words = [dict(x0=15, top=140, text=NAME), dict(x0=430, top=140, text="10/12/2026")]
    assert not reader._rome(words, 1, True, False, flags) and flags == {"unanchored"}


def test_counts_hide_both_sides_of_small_differences(reader):
    totals = dict.fromkeys(reader.COUNTS, 0)
    totals.update(positions=1000, primary_date=2, expiry_date=42, unconfirmed_fiscal_cell=43,
                  incomplete_identity=10, unreviewed_note=997)
    masked = reader._protected(totals, (734, 204), ())
    assert masked["positions"] is None and masked["unreviewed_note"] is None
    assert masked["primary_date"] is None and masked["expiry_date"] is None
    assert masked["unconfirmed_fiscal_cell"] is None and masked["incomplete_identity"] is None
    assert masked["unrecognised_activity"] == 0
    totals.update(primary_date=0, expiry_date=0, unconfirmed_fiscal_cell=0, unreviewed_note=0)
    assert reader._protected(totals, (734, 204), ())["incomplete_identity"] == 10
    assert reader._protected(totals, (999,), ())["positions"] is None
    assert reader._protected(totals, (), (1003,))["positions"] is None
    with pytest.raises(ValueError):
        reader._protected(dict(totals, primary_date=-2), (), ())


@pytest.mark.parametrize("a,b,status", [
    ("2026-12-11", "2026-12-11", "concordant"), ("2026-12-11", None, "missing"),
    ("2026-12-11", "2026-12-12", "conflicting"), ("2026-12-20", "2026-12-20", "after_observation"),
    ("2026-08-31", "2026-08-31", "not_later"),
])
def test_date_chronology_requires_both_roles_and_earliest_observation(api, a, b, status):
    outcome, day = api._candidate_day("benevento", dict(listed=a, applicant=b))
    assert outcome == status and day == (a if status == "concordant" else None)


def test_pinned_prior_proof_does_not_accept_a_similar_or_incomplete_job(api):
    assert api._prior().STATE == "506e681e4b7ac85ac57ede4c2845612c982216d1"
    with pytest.raises(ValueError):
        api.verify_date_review({"scope": "pdf_dates_52421045221_1"})


@pytest.fixture
def case(api, monkeypatch):
    prior = api._prior()

    def build(owner):
        meta, chunks, inputs = {}, {}, {}
        monkeypatch.setitem(api.SOURCES, owner, api.SOURCES[owner]._replace(pages=(2, 2)))
        for role in api.ROLES:
            triple, page, body = example(owner, role, pages=2)
            meta[role], chunks[role] = triple, (page, body)
            inputs[role] = tuple(dict(url=triple[i][0], raw=raw) for i, raw in zip((0, 2), (page, body)))
            monkeypatch.setitem(prior.PINS, api._key(owner, role), ("2026-09-10", 2, prior._pin(triple)))
        return SimpleNamespace(owner=owner, meta=meta, chunks=chunks, inputs=inputs)
    return build


@NEED_POPPLER
@pytest.mark.parametrize("owner", ("roma", "benevento"))
def test_role_failure_preserves_other_reader_without_disclosing_a_date(api, reader, case, monkeypatch, owner):
    data = case(owner)
    actual = reader.compare

    def fail_one(area, role, *args):
        if role == "listed":
            raise RuntimeError(TOKEN)
        return actual(area, role, *args)

    monkeypatch.setattr(reader, "compare", fail_one)
    result = api._measure(owner, data.meta, data.chunks)
    assert result["date_check"] == "missing" and result["day"] is None
    assert result["roles"]["listed"]["checks"] == ["reader_hold"]
    assert result["roles"]["applicant"]["checks"] == []
    assert TOKEN not in json.dumps(result)


@NEED_POPPLER
def test_position_failure_preserves_concordant_calendar_and_no_partial_counts(api, reader, case, monkeypatch):
    data = case("roma")

    def fail(*args):
        raise ValueError(NAME)

    monkeypatch.setattr(reader, "_rome", fail)
    result = api._measure("roma", data.meta, data.chunks)
    assert result["date_check"] == "concordant" and result["day"] == "2026-12-11"
    assert result["roles"]["listed"]["checks"] == ["position_geometry"]
    assert all(v is None for v in result["roles"]["listed"]["counts"].values())
    assert api._route(result) == "review_readers" and NAME not in json.dumps(result)


def sample(api, reader):
    roles = {key: dict(checks=[], counts=dict(dict.fromkeys(reader.COUNTS, 0), positions=120)) for key in api.ROLES}
    return dict(day="2026-12-11", date_check="concordant", roles=roles)


@pytest.mark.parametrize("drift", ["role", "swap", "selected", "page", "pdf"])
def test_inputs_are_bound_to_page_selected_identity_and_candidate(api, case, monkeypatch, drift):
    data = case("roma")
    if drift == "role":
        del data.meta["applicant"]
    elif drift == "swap":
        data.chunks["applicant"], data.chunks["listed"] = data.chunks["listed"], data.chunks["applicant"]
    elif drift == "selected":
        data.meta["listed"][1][1] += 1
    elif drift == "page":
        data.chunks["listed"] = b"other", data.chunks["listed"][1]
    elif drift == "pdf":
        data.chunks["listed"] = data.chunks["listed"][0], data.chunks["listed"][1] + b"!"
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("No unbound document reaches a reader"))
    with pytest.raises(ValueError):
        api._compare(data.owner, data.meta, data.chunks)


@pytest.mark.parametrize("drift", ["extra", "name", "negative", "small", "nearby", "previous",
                                   "wrong_date", "unpaired", "mixed", "unknown", "masked"])
def test_closed_role_schema_blocks_private_text_and_small_numbers(api, reader, drift):
    result = sample(api, reader)
    role = result["roles"]["listed"]
    counts = role["counts"]
    if drift == "extra":
        role["extra"] = TOKEN
    elif drift == "name":
        counts["primary_date"] = NAME
    elif drift == "negative":
        counts["primary_date"] = -1
    elif drift == "small":
        counts["primary_date"] = 1
    elif drift == "nearby":
        counts["primary_date"] = 112
    elif drift == "previous":
        counts["positions"] = 218
        counts["expiry_date"] = 205
    elif drift == "wrong_date":
        result["day"] = "2026-12-21"
    elif drift == "unpaired":
        result["date_check"] = "missing"
    elif drift == "mixed":
        role["checks"] = ["reader_hold"]
    elif drift == "unknown":
        role["checks"] = [TOKEN]
    elif drift == "masked":
        role["checks"] = ["position_geometry"]
    with pytest.raises((TypeError, ValueError)):
        api._validate("benevento", result)


@pytest.mark.parametrize("problem", [None, "passthrough", "missing", "drift", "binding", "role"])
def test_two_pairs_only_eight_reads_no_previous_pdf_and_no_writes(api, reader, case, monkeypatch, capsys, problem):
    inputs = {o: vars(case(o)) for o in api.SOURCES}
    prior = api._prior()
    reads, proposed = [], []
    if problem == "missing":
        del inputs["roma"]

    def read(store, entry):
        assert store is None
        reads.append(entry["url"])
        assert "/2026-09/" not in entry["url"]
        if problem == "drift" and "roma" in entry["url"]:
            return b"other data"
        print(NAME)
        logging.error(TOKEN)
        return entry["raw"]

    def process(args, **kw):
        assert str(args[1]) == "-I" and kw["env"] == {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        assert kw["stderr"] == subprocess.DEVNULL and BASE not in str(args) and TOKEN not in str(args)
        result = sample(api, reader)
        if args[-1] == "roma":
            if problem == "passthrough":
                result["roles"]["applicant"]["checks"] = [NAME]
            if problem == "role":
                result["day"] = None
                result["date_check"] = "conflicting"
        return SimpleNamespace(stdout=json.dumps(result).encode())

    def packet(owner, context, day):
        proposed.append(owner)
        assert day == "2026-12-11"
        return [owner] if problem != "binding" or owner != "roma" else [TOKEN]

    monkeypatch.setattr(api, "frozen_inputs", lambda: inputs)
    monkeypatch.setattr(prior, "_read", read)
    monkeypatch.setattr(api, "_packet", packet)
    monkeypatch.setattr(api, "BINDINGS", {o: api._digest([o]) for o in api.SOURCES})
    monkeypatch.setattr(subprocess, "run", process)
    result = api.run(None)
    assert result["results"]["benevento"]["route"] == "review_pair"
    assert len(set(reads)) == len(reads) == 4*len(inputs)
    assert proposed == (["benevento", "roma"] if problem in (None, "binding") else ["benevento"])
    assert api._complete(result) is (problem in (None, "binding", "role"))
    assert not any(v in json.dumps(result) for v in (TOKEN, NAME, BASE))
    assert capsys.readouterr() == ("", "")
    if problem in ("binding", "role"):
        assert not result["results"]["roma"]["binding_sha256"]
    with pytest.raises(ValueError):
        api._complete(dict(result, archive_writes=1))
    result["results"]["benevento"]["binding_sha256"] = "f"*64
    with pytest.raises(ValueError):
        api._complete(result)


@pytest.mark.parametrize("bad", ["event", "repository", "job", "marker", "after", "duplicate", "head"])
def test_no_provider_without_explicit_event(api, monkeypatch, tmp_path, bad):
    from white_list_archive.storage import evidence

    head = "b" * 40
    path = tmp_path / "event.json"
    values = dict(GITHUB_REPOSITORY=api.REPOSITORY, GITHUB_JOB="review-914", GITHUB_EVENT_NAME="push",
                  GITHUB_REF="refs/heads/main", GITHUB_EVENT_PATH=str(path), GITHUB_SHA=head)
    event = dict(head_commit=dict(id=head, message="test " + api.MARKER),
                 repository=dict(full_name=api.REPOSITORY), ref="refs/heads/main", after=head)
    if bad == "event":
        values["GITHUB_EVENT_NAME"] = "workflow_run"
    elif bad == "repository":
        values["GITHUB_REPOSITORY"] = "other/repository"
    elif bad == "job":
        values["GITHUB_JOB"] = "different"
    elif bad == "marker":
        event["head_commit"]["message"] += "suffix"
    elif bad == "after":
        event["after"] = "c"*40
    elif bad == "duplicate":
        event["head_commit"]["message"] += " " + api.MARKER
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    path.write_text(json.dumps(event))
    monkeypatch.setattr(subprocess, "check_output", lambda *args, **kwargs: b"0"*40)
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: pytest.fail("No store here"))
    assert api.main() == 1


@NEED_POPPLER
@pytest.mark.parametrize("owner", ("benevento", "roma"))
def test_real_isolated_reader_returns_only_allowed_pair_aggregate(api, case, monkeypatch, owner):
    data = case(owner)
    original = subprocess.run
    scripts = str(Path(api.__file__).resolve().parent)

    def launch(args, **kwargs):
        # Synthetic whole-file metadata only. Document contents still travel on standard input.
        pins = {k: v for k, v in api._prior().PINS.items() if k.startswith(owner + "-")}
        bootstrap = (
            f"import sys; sys.path[:0] = [{scripts!r}, {str(Path(scripts).parent / 'src')!r}]; "
            f"import fiscal_dated_candidates as m; m._prior().PINS.update({pins!r}); "
            f"m.SOURCES[{owner!r}] = m.SOURCES[{owner!r}]._replace(pages=(2,2)); "
            f"m._child({owner!r})"
        )
        return original([args[0], args[1], "-c", bootstrap], **kwargs)

    monkeypatch.setattr(subprocess, "run", launch)
    result = api._compare(owner, data.meta, data.chunks)
    assert result["day"] == "2026-12-11" and result["date_check"] == "concordant"
    assert not any(v in json.dumps(result) for v in (NAME, TOKEN, BASE))
    assert api._route(result) == "review_fields"


@pytest.mark.parametrize("owner", ("benevento", "roma"))
def test_existing_acquisition_packet_requires_the_entire_pair_and_selected_predecessors(
        api, reader, case, monkeypatch, owner):
    from edition_pipeline import edition_key

    data = case(owner)
    prior = api._prior()
    pair, active, resources = [], [], {}
    checked = "2026-12-29T00:02:00+00:00"
    originals = {}
    for role, (page, old, target) in data.meta.items():
        key = api._key(owner, role)
        pair.append(dict(authority_key=owner, source_key=key, population_scope=role, reference_date="2026-09-10",
                         source_page_url=page[0], register_key=owner+"-ordinary", resource_url=old[0], sha256=old[2]))
        active.append(dict(population_scope=role, source_key=key, url=old[0], approved_sha256=old[2]))
        originals[role] = target[2]
        capture = dict(source_key=owner+"-robot-discovery", byte_size=target[1], http_status=200,
                       sha256=target[2], capture_id=role)
        resources[target[0]] = dict(role="candidate", resolved_url=target[0], archived_sha256=target[2],
                                    sha256=target[2], byte_size=target[1], last_checked_at=checked,
                                    source_keys=[], capture_history=[capture], capture_ids=[role])
    robot = dict(authority_key=owner, allowed_hosts=["prefettura.interno.gov.it"],
                 landing_pages=[v["source_page_url"] for v in pair], population_mapping_reviewed=True, sources=active)
    snapshot = dict(authority_key=owner, status="changed", checked_at=checked, last_successful_check_at=checked,
                    resources=resources, discovered_documents=list(resources), captured_urls=list(resources))
    context = dict(meta=data.meta, pair=pair, robot=robot, snapshot=snapshot, current=True)
    version = edition_key(owner, owner+"-ordinary", originals)
    monkeypatch.setitem(prior.PAIRS, owner, ("2026-12-20", version))
    observed = sample(api, reader)
    packet = api._packet(owner, context, observed["day"])
    assert [r["population_scope"] for r in packet] == list(api.ROLES)
    assert all(r["review_url"] == api.DATE_JOB and "reference_date" not in r and "records" not in r for r in packet)
    monkeypatch.setitem(api.BINDINGS, owner, api._digest(packet))
    assert api._review(owner, context, observed)["binding_sha256"] == api._digest(packet)
    assert api._review(owner, dict(context, current=False), observed)["route"] == "review_binding"
    snapshot["captured_urls"].pop()
    assert api._review(owner, context, observed)["route"] == "review_binding"
    snapshot["captured_urls"] = list(resources)
    robot["sources"][0]["approved_sha256"] = "0"*64
    with pytest.raises(ValueError):
        api._packet(owner, context, observed["day"])


def test_multiword_rome_headers_cannot_anchor_a_record(reader):
    words = [dict(x0=x, top=130, text=v) for x, v in ((10, "Intestazione"), (326, "DI"), (349, "LAVORI"))]
    assert reader._independent_rome(words, True) == []


def test_full_omocodia_survives_the_independent_page_check(reader):
    valid, bad = "XXXXXXLLALLXLLLJ", "XXXXXXLLALLXLLLA"
    assert reader.valid_cf(valid) and not reader.valid_cf(bad)
    assert reader._tokens("DOCUMENTAZIONEXX") == ()
    assert reader._tokens(valid + " " + bad) == (valid, bad)
    p = position(reader, 100, identifier=valid)
    assert p.identifiers == (valid,)
    w = dict(text=valid, top=100, bottom=110, x0=330, x1=400)
    assert reader._page_tokens("roma", True, [p], [w])
    assert not reader._page_tokens("roma", True, [p], [dict(w, text=bad)])
