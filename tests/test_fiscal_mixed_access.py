"""Private and public rows in this suite are synthetic. Only public series metadata is real."""
from collections import Counter, defaultdict
from copy import deepcopy
import json
import logging
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from white_list_archive.publishing import companies, presences
from white_list_archive.semantic.fiscal_audit import key

sys.path.insert(0, str(Path("scripts").resolve()))
import fiscal_mixed_access as audit


def number(i):
    stem = f"0123{i:06d}"
    return next(stem+c for c in "0123456789" if companies.valid_number(stem+c))


def row(i, **changes):
    code = number(i)
    item = dict(identifier_field_raw=code, identifiers=[code], name=f"Fixture {i} Srl",
                source_status="listed", requested_activities=[], observed_listing_date="",
                observed_expiry_date="", application_date="", authority_key="venezia")
    item.update(changes)
    return item


def card(r):
    return dict(name=r["name"], identifier=r["identifier_field_raw"], form="SRL", status=r["source_status"],
                listed="", expiry="", application="", sections=companies._sections(r["requested_activities"]))


def test_link_preserves_occurrences_and_uses_source_name_and_section():
    a = row(8, requested_activities=["Sezione I"])
    b = row(8, requested_activities=["Sezione II"])
    c = row(9)
    d = row(10, name="Fixture Srl in liquidazione")
    public = [card(a), card(b), card(c), card(c), dict(card(d), name="Fixture Srl", source_name=d["name"])]
    held = row(9, source_status="other_or_unknown")
    private = [held, d, b, c, deepcopy(c), a]
    assert audit._partition(private, public) == (3, 2, [held])
    assert audit._partition(private[::-1], public[::-1]) == (3, 2, [held])
    for altered in ([card(a), card(a)], [dict(card(a), sections=["III"])], [dict(card(a), status="pending")],
                    [dict(card(a), name="fixture 8 Srl")], [dict(card(a), identifier=number(10))],
                    [dict(card(a), application="2026-01-01")], [dict(card(a), name="")]):
        with pytest.raises(ValueError):
            audit._partition([a, b], altered)
    with pytest.raises(ValueError):
        audit._partition([c, deepcopy(c)], [card(c)])


@pytest.mark.parametrize("changes", [
    {"reader_review": True}, {"source_status": "other_or_unknown"}, {"identifiers": []},
    {"identifiers": [number(1), number(2)]}, {"identifier_field_raw": number(1).lstrip("0")},
    {"identifier_field_raw": "CF "+number(1)}, {"identifier_field_raw": number(1)+" "+number(1)},
])
def test_never_link_on_a_name_or_an_uncertain_number(changes):
    with pytest.raises(ValueError):
        audit._partition([row(1, **changes)], [card(row(1))])


def test_cross_series_signals_can_only_block_and_do_not_create_a_link():
    private = [row(i) for i in range(10)]
    private[0]["reader_review"] = True
    private[1]["identifier_field_raw"] = "  "+number(1)
    private[2]["name"] = "Fixture Srl LEGALE RAPPRESENTANTE Persona"
    private[3]["source_status"] = "other_or_unknown"
    others = [dict(name="Fixture-4 S.R.L."), dict(identifier_field_raw=number(5).lstrip("0")),
              dict(identifiers=[{"raw_value": number(6)}]), row(7), row(8, name="Other")]
    result = audit._classify(private, {"target": private, "other": others})
    assert result == dict(reader_review=1, field_review=1, name_review=1, ambiguous=4,
                          repeated=1, source_hold=1, single_pair=1)
    assert result.total() == 10


def test_small_cells_and_complements_have_secondary_suppression():
    for values in ((1, 100, 0), (3, 6, 90), (9, 100, 30), (99, 1, 0), (60, 35, 5)):
        counts = Counter(dict(zip(audit.OUTCOMES, values)))
        result = audit._summary(counts)
        hidden = {k for k, v in result.items() if v is None}
        assert len(hidden) >= 2
        assert all(not n or min(n, counts.total()-n) >= 10 for n in result.values())
        assert sum(counts[k] for k in hidden) >= 10
    visible = audit._summary(Counter(single_pair=10, repeated=10))
    assert visible["single_pair"] == visible["repeated"] == 10


def test_public_files_are_bound_to_exact_size_and_digest(tmp_path, monkeypatch):
    file = tmp_path / "companies.json"
    raw = b'{"a":42}'
    monkeypatch.setitem(audit.FILES, file.name, (len(raw), companies.digest(raw)))
    file.write_bytes(raw)
    assert audit._load(file) == {"a": 42}
    for bad in (b'{"a":43}', raw+b" ", raw[:-1]):
        file.write_bytes(bad)
        with pytest.raises(ValueError):
            audit._load(file)
    link = tmp_path / "minime.json"
    file.write_bytes(raw)
    link.symlink_to(file)
    monkeypatch.setitem(audit.FILES, link.name, audit.FILES[file.name])
    with pytest.raises(ValueError):
        audit._load(link)


def test_six_series_use_the_complete_access_partition_and_physical_totals(monkeypatch):
    selection = json.loads(presences.exports(Path("data/publication"))["presenze.json"])
    index = dict(schema_version=1, series=[])
    minimal = dict(series={}, minimal=5360, corporate=79728)
    for item in selection["series"]:
        authority, register, source, role, day = key(item)
        total = item["presences"]
        documentary = item.get("coverage") == "documentary_only"
        table = None
        if source in audit.CARDS:
            cfg = audit.selective.config(authority, role, day)
            table = dict(key=source, date=day, label=item["authority_name"], authority=authority,
                         register=register, population=role, url=item["source_url"], total=cfg["expected_source_rows"],
                         rows=[card(row(i, name="Fixture Srl", source_status="pending" if role == "applicant" else "listed"))
                               for i in range(audit.CARDS[source])])
        elif not documentary:
            table = dict(key=source, date=day, authority=authority, register=register, population=role,
                         total=total, rows=[{}]*total)
        elif source in audit.depth.PDF_SERIES or source in audit.depth.SALERNO_ROWS:
            n = audit.depth.PDF_SERIES[source][2] if source in audit.depth.PDF_SERIES else audit.depth.SALERNO_ROWS[source]
            status = "documented_request" if role == "applicant" else "documented_listing"
            table = dict(key=source, date=day, authority=authority, register=register, population=role,
                         url=item["source_url"], total=total, rows=[dict(status=status)]*n)
        if table:
            index["series"].append(table)
        cells = audit.depth.source_cells(item, table) if documentary else {}
        minimal["series"][source] = dict(cells=cells, date=day)
    products = {"companies.json": index, "presenze.json": selection, "minime.json": minimal}
    monkeypatch.setattr(audit, "_load", lambda path: products[path.name])
    targets, cards = audit._products("registry.json", selection["series"])
    assert len(targets) == 6 and {k: len(v) for k, v in cards.items()} == audit.CARDS
    with pytest.raises(ValueError):
        audit._products("registry.json", selection["series"][::-1])
    minimal["series"]["savona-listed"]["cells"] = {"withheld": 302}
    with pytest.raises(ValueError):
        audit._products("registry.json", selection["series"])


def test_oristano_uses_sheet_coordinates_and_excludes_unheaded_rows(monkeypatch):
    body = b"synthetic"
    digest = companies.digest(body)
    cfg = dict(population_scope="listed", sha256=digest)
    item = dict(presences=2, source_key="oristano-listed")
    records, cells = [], []
    for i, section in enumerate(("I", "II", "III"), 1):
        active = i != 2
        c = SimpleNamespace(slot=SimpleNamespace(sheet=i, row=5), name="Fixture Srl",
                            raw_identifier=number(5), header_bound=active, section=section)
        cells.append(c)
        records.append(row(5, name=c.name if active else "", record_locator=f"record-{i}",
                           source_fields={"physical_locator": f"sheet-{i}!5"},
                           source_status="listed" if active else "other_or_unknown",
                           requested_activities=["Sezione "+section] if active else []))
    change = dict(count=3, records_sha256=audit.records_digest(records))
    intake = audit.oristano_ods.intake
    monkeypatch.setattr(intake, "_read_book", lambda *args: SimpleNamespace(records=list(reversed(cells))))
    monkeypatch.setitem(intake.ods.SUCCESSOR_PINS, "listed", ("", digest, len(body)))
    monkeypatch.setattr(audit.selective, "read", lambda *args: (records, {}))
    store = SimpleNamespace(read_digest_verified=lambda sha: body)
    supplied = [dict(item, name=c.name, identifier_field_raw=c.raw_identifier) for c in cells if c.header_bound]
    found = audit._oristano(store, cfg, change, item, supplied)
    assert [r["requested_activities"] for r in found] == [["Sezione III"], ["Sezione I"]]
    with pytest.raises(ValueError):
        audit._oristano(store, cfg, change, item, supplied[:-1])
    cells[0].section = "V"
    with pytest.raises(ValueError):
        audit._oristano(store, cfg, change, item, supplied)
    cells[0].section = "I"
    records[0]["name"] = "altered"
    with pytest.raises(ValueError):
        audit._oristano(store, cfg, change, item, supplied)


@pytest.fixture()
def selected(monkeypatch):
    current = json.loads(presences.exports(Path("data/publication"))["presenze.json"])["series"]
    series = {key(s): s for s in current}
    base, supplement, cards, projected = {}, [], {}, {}
    targets = {s["source_key"]: s for s in current if s["source_key"] in audit.CARDS}
    for k, item in series.items():
        area, _, source, role, day = k
        if source in audit.national.TARGETS:
            supplement.extend([dict(item, name="Outside", identifier_field_raw="")]*item["presences"])
            continue
        if source not in targets:
            base[k] = [dict(name="Outside")]*item["presences"]
            continue
        cfg = audit.selective.config(area, role, day)
        projected[source], cards[source] = [], []
        for i in range(item["presences"]):
            position = len(supplement)
            if source == "venezia-listed" and i < 412:
                position = position-i+i % 125
            loc = {"oristano": f"sheet-1!{i+1}", "venezia": f"page-1!group-{i+1}",
                   "savona": f"page-1!{i+1}"}[area]
            r = row(position, authority_key=area, register_key=item["register_key"], source_key=source,
                    population_scope=role, reference_date=day, source_status="listed" if role == "listed" else "pending",
                    source_row_ordinal=i+1, record_locator=f"{source}:{i}", source_fields={"physical_locator": loc},
                    capture_sha256=cfg["sha256"], parser_name=cfg["parser"], parser_version=audit.selective.version(cfg),
                    requested_activities=["Sezione I"] if area == "oristano" else [])
            if source == "savona-applicants":
                r["source_status"] = "other_or_unknown"
            projected[source].append(r)
            if i < audit.CARDS[source]:
                cards[source].append(card(r))
            supplement.append(r)

    def products(path, live):
        assert current == live
        return targets, cards

    def snapshot(area, records):
        payload = dict(schema_version=1, trial=audit.TRIALS[area], records=records, publication_approved=False)
        if area == "venezia":
            payload["proof"] = audit.depth.VENEZIA_PROOF_SHA
        return companies.digest(companies.encode(payload))

    for area in ("venezia", "savona"):
        records = projected[area+"-listed"] + projected[area+"-applicants"]
        monkeypatch.setitem(audit.SNAPSHOTS, area, snapshot(area, records))
    monkeypatch.setattr(audit, "_oristano", lambda store, cfg, ch, s, rows: list(rows))
    monkeypatch.setattr(audit.national.prior, "selected", lambda path: (series, defaultdict(list, base)))
    monkeypatch.setattr(audit, "_products", products)
    return current, supplement, cards, projected


def test_six_series_complete_without_changing_inputs_or_exposing_rows(selected, capsys):
    current, supplement, cards, rows = selected
    original = companies.encode(supplement)
    result = audit.run(None, "synthetic", current, supplement)
    assert result["status"] == "compared"
    assert result == audit.run(None, "synthetic", current, list(reversed(supplement)))
    assert result["one_to_one"] == 509 and result["equal_multiplicity"] == 412 and result["cards"] == 921
    assert result["selected"] == 2518 and result["minimal"] == 1597 and result["series"] == 6
    assert result["outcomes"]["single_pair"] == 1568 and result["outcomes"]["source_hold"] == 29
    assert result["detailed"] == 85088
    assert not result["publication_approved"] and result["recoverable_cards"] is None and not result["writes"]
    assert original == companies.encode(supplement)
    message = json.dumps(result)
    assert not any(token in message for token in ("Fixture", "page-", "record_locator", "identifier", "sheet-"))
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("drift,stage", [
    ("missing", "selection"), ("sha", "evidence"), ("role", "selection"), ("ordinal", "evidence"),
    ("location", "evidence"), ("cell", "evidence"), ("name", "multiplicity"), ("swap", "multiplicity"),
])
def test_drift_never_credits_an_incomplete_partition(selected, drift, stage):
    current, supplement, cards, rows = selected
    r = rows["savona-listed"][0]
    if drift == "missing":
        supplement.pop()
    elif drift == "sha":
        r["capture_sha256"] = "0"*64
    elif drift == "role":
        r["population_scope"] = "applicant"
    elif drift == "ordinal":
        r["source_row_ordinal"] = 0
    elif drift == "location":
        r["source_fields"] = rows["savona-listed"][1]["source_fields"]
    elif drift == "cell":
        r["name"] = "Altered"
    elif drift == "name":
        cards["venezia-listed"][4]["name"] = "Altered"
    else:
        a, b = cards["oristano-listed"], cards["oristano-applicants"]
        a[0], b[0] = b[0], a[0]
    result = audit.run(None, "synthetic", current, supplement)
    assert result["status"] == "held_"+stage and "outcomes" not in result and "cards" not in result


def test_unavailable_private_evidence_discloses_no_text(selected, monkeypatch, capsys):
    current, supplement, _, _ = selected
    prior = logging.root.manager.disable

    def stop(*args):
        print("private")
        logging.error("private")
        raise SystemExit("private")

    monkeypatch.setattr(audit, "_oristano", stop)
    result = audit.run(None, "synthetic", current, supplement)
    assert result["status"] == "held_evidence"
    assert "private" not in json.dumps(result) and capsys.readouterr() == ("", "")
    assert logging.root.manager.disable == prior


@pytest.mark.parametrize("drift", ["none", "registry", "index", "length", "presences", "minimal", "target"])
def test_products_staged_only_if_every_public_input_is_bound(tmp_path, monkeypatch, drift):
    from white_list_archive.publishing import public_snapshot, minimal_positions

    registry = tmp_path / "registry.json"
    registry.write_bytes(b"TEST" if drift == "registry" else b"test")
    manifest = json.loads(Path("data/publication/public_snapshot.json").read_bytes())
    manifest["files"][registry.name] = {"bytes": 4, "sha256": companies.digest(b"test")}
    (tmp_path / "public_snapshot.json").write_text(json.dumps(manifest))
    data = {"companies.json": b"{}", "presenze.json": b"one", "minime.json": b"two"}
    monkeypatch.setattr(audit, "FILES", {k: (len(v), companies.digest(v)) for k, v in data.items()})
    calls = []

    def download(url, limit):
        calls.append((url, limit))
        return {"index": b"[]", "length": b"{} "}.get(drift, b"{}")

    monkeypatch.setattr(public_snapshot, "download", download)
    monkeypatch.setattr(presences, "exports", lambda *a: {"presenze.json": b"One" if drift == "presences" else b"one"})
    monkeypatch.setattr(minimal_positions, "render", lambda *a: b"Two" if drift == "minimal" else b"two")
    if drift == "target":
        (tmp_path / "minime.json").write_bytes(b"retained")
    if drift == "none":
        audit.prepare(registry, tmp_path)
        assert all((tmp_path / k).read_bytes() == v for k, v in data.items())
    else:
        with pytest.raises(ValueError):
            audit.prepare(registry, tmp_path)
        for k in data:
            if k == "minime.json" and drift == "target":
                assert (tmp_path / k).read_bytes() == b"retained"
            else:
                assert not (tmp_path / k).exists()
    assert calls == ([] if drift in {"registry", "target"} else [(public_snapshot.PAGES_URL+"data/companies.json", 2)])


@pytest.mark.parametrize("message,drift,blocked", [
    ("", "", []), ("[mixed-access]", "", []), ("[access-residue]", "", []),
    ("[access-residue] [mixed-access]", "mixed", ["mixed-access"]),
    ("[access-residue] [mixed-access]", "residue", ["access-residue"]),
    ("[access-residue] [mixed-access]", "approval", ["access-residue", "mixed-access"]),
])
def test_gates_keep_other_aggregate_results_and_never_approve(monkeypatch, capsys, message, drift, blocked):
    import fiscal_access_residue
    from white_list_archive.semantic.brescia_replay import _selected_diagnostics

    common = dict(status="compared", detailed=85088, writes=0, recoverable_cards=None, outcomes={},
                  publication_approved=drift == "approval")
    mixed = dict(common, series=6, selected=2518, cards=921, one_to_one=509,
                 equal_multiplicity=412, minimal=1597-(drift == "mixed"))
    residue = dict(common, rows=2401, series=18, authorities=14, listed=1183, applicant=1218,
                   receipt_rows=266-(drift == "residue"), national_series=188, decision_only_cards=None)
    monkeypatch.setattr(audit, "run", lambda *a: mixed)
    monkeypatch.setattr(fiscal_access_residue, "review", lambda *a: residue)
    assert _selected_diagnostics(message, None, None, [], [], []) == blocked
    out = capsys.readouterr().out
    assert ("Access residue" in out) == ("[access-residue]" in message)
    assert ("Mixed access" in out) == ("[mixed-access]" in message)


def test_only_trusted_main_prepares_the_three_products_before_the_archive():
    workflow = Path(".github/workflows/national-fiscal-audit.yml").read_text()
    job = workflow.split("\n  protected-pairs:", 1)[1].split("\n  review-914:", 1)[0]
    assert "github.event_name != 'pull_request' && github.ref == 'refs/heads/main'" in job
    requested = " || ".join(f"contains(github.event.head_commit.message, '[{tag}]')"
                            for tag in ("mixed-access", "partial-sources", "access-dossier", "access-candidates"))
    assert f"if: github.event_name == 'push' && ({requested})" in job
    assert job.count("python scripts/fiscal_mixed_access.py") == 1
    assert job.index("public_snapshot restore") < job.index("python scripts/fiscal_mixed_access.py") < job.index("AWS_ACCESS_KEY_ID")
    for filename in (".github/workflows/reviewed-successors.yml", "scripts/operational_queues.py"):
        text = Path(filename).read_text()
        for name in ("mixed_access", "access_residue", "partial_sources", "access_dossier", "access_candidates", "activity_groups"):
            assert f"scripts/fiscal_{name}.py" in text


@pytest.mark.parametrize("drift,blocked", [
    ("", []), ("count", ["partial-sources"]), ("receipt", ["access-dossier"]),
    ("decision", ["access-dossier", "partial-sources"]),
    ("missing", ["access-dossier", "partial-sources"]),
])
def test_independent_protected_access_partitions(tmp_path, monkeypatch, capsys, drift, blocked):
    import fiscal_access_dossier as dossier
    import fiscal_partial_sources as partial
    from white_list_archive.semantic.brescia_replay import _selected_diagnostics

    text = "[mixed-access] [partial-sources] [access-dossier]"
    ref, repo, revision = "refs/heads/main", "colazeta/italian-anti-mafia-whitelist", "1" * 40
    event = tmp_path / "push.json"
    event.write_text(json.dumps(dict(ref=ref, repository=dict(full_name=repo), after=revision,
                                     head_commit=dict(id=revision, message=text))))
    for k, v in dict(REPOSITORY=repo, JOB="protected-pairs", EVENT_NAME="push", REF=ref,
                     SHA=revision, EVENT_PATH=str(event)).items():
        monkeypatch.setenv("GITHUB_" + k, v)
    common = dict(status="compared", detailed=85088, writes=0, recoverable_cards=None, decision_only_cards=None,
                  publication_approved=drift == "decision")
    one = dict(common, rows=268, dossier_review=70, source_review=198, selected=2401,
               series=18, receipt_rows=266-(drift == "receipt"), national_series=188,
               outcomes=dict.fromkeys(dossier.OUTCOMES))
    two = dict(common, series=6, selected=2518, cards=921, one_to_one=509, approvals=0,
               equal_multiplicity=412, minimal=1597, single_pair=112, repeated=521-(drift == "count"),
               publications=0, headings=dict.fromkeys(partial.SINGLE), reasons=dict.fromkeys(partial.REPEATED))
    if drift == "missing":
        one.pop("outcomes")
        two.pop("reasons")
    monkeypatch.setattr(audit, "run", lambda *args: pytest.fail("duplicate mixed review"))
    monkeypatch.setattr(dossier, "run", lambda *args: one)
    monkeypatch.setattr(partial, "run", lambda *args: two)
    assert _selected_diagnostics(text, None, None, [], [], []) == blocked
    out = capsys.readouterr().out
    assert out.count("Access dossier") == out.count("Partial sources") == 1
    for env in ("EVENT_NAME", "REF", "SHA", "REPOSITORY", "JOB"):
        with monkeypatch.context() as m:
            m.setenv("GITHUB_" + env, "unexpected")
            with pytest.raises(SystemExit, match="Unverified"):
                _selected_diagnostics(text, None, None, [], [], [])
    with pytest.raises(SystemExit, match="Unverified"):
        _selected_diagnostics(text+" [partial-sources]", None, None, [], [], [])
