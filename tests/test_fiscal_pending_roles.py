"""Synthetic, in-memory HTML only. No acquisition, personal data or archive access."""
import csv
from hashlib import sha256
import json
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_pending_roles
    return fiscal_pending_roles


def test_frozen_scope_matches_public_review_and_never_asks_for_pdf(audit):
    with Path("data/source_registry/pending_source_reviews.csv").open(encoding="utf-8") as handle:
        rows = {r["authority_key"]: r for r in csv.DictReader(handle)}
    assert set(audit._PAGES) == set(audit._DOCUMENTS) == {"isernia", "nuoro", "rimini", "vercelli"}
    for key, (path, digest) in audit._DOCUMENTS.items():
        if key in rows and rows[key]["checked_on"] == "2026-12-26":
            assert (audit._directory(key) + path, digest) == (rows[key]["document_url"], rows[key]["sha256"])
    calls = []
    report = audit.run(SimpleNamespace(read_digest_verified=calls.append))
    pins = [(d, page[1]) for pages in audit._PAGES.values() for page in pages for d in page[2:]]
    assert len(calls) == len(set(calls)) == len(pins) == 14
    assert set(calls) == {d for d, _ in pins}
    assert set(calls).isdisjoint(d for _, d in audit._DOCUMENTS.values())
    assert sum(size for _, size in pins) == 1498350
    for key, item in report["authorities"].items():
        assert item["changes"] is None and item["comparison"]["targets"] is None
        assert item["baseline"]["historical_only"]
        assert item["comparison"]["historical_only"] == (key == "nuoro")
        assert item["applicant_population"] == "unresolved"
    with pytest.raises(ValueError, match="Unexpected capture index"):
        audit.verify_index(audit._CHECK, b"{}")


@pytest.mark.parametrize("defect", ["none", "alias", "stale", "digest", "missing_pdf", "forbidden"])
def test_offline_preflight_requires_exact_alias_receipt_and_distinct_denials(audit, monkeypatch, defect):
    from white_list_archive.acquisition import rotating_coverage as rotation
    stamp = "2026-12-29T00:00:00+00:00"
    key = "vercelli"
    pages = audit._PAGES[key]
    monkeypatch.setattr(audit, "_PAGES", {k: audit._PAGES[k] for k in (key, "nuoro")})
    path, size, _, digest = pages[0]
    destination = audit._base(key) + path
    pdf, pdf_digest = audit._DOCUMENTS[key]
    document = audit._directory(key) + pdf
    alias = dict(resolved_url="other" if defect == "alias" else destination,
                 sha256=digest, last_checked_at=stamp)
    landing = dict(sha256=digest if defect != "digest" else "0" * 64, byte_size=size)
    report = dict(authority_key=key, status="changed", checked_at=stamp, pending_urls=[], errors=[],
                  last_successful_check_at=None if defect == "stale" else stamp,
                  discovered_documents=[] if defect == "missing_pdf" else [document],
                  resources={audit._base(key) + "evidenza/white-list": alias,
                             destination: landing, document: dict(sha256=pdf_digest)})
    denied = [dict(url=audit._base("nuoro") + p[0], http_status=403) for p in audit._PAGES["nuoro"]]
    if defect == "forbidden":
        denied[0] = denied[1]
    other = dict(checked_at=stamp, status="partial", errors=denied)
    body = json.dumps({"robots": {key: report, "nuoro": other}}).encode()
    monkeypatch.setitem(audit._INDICES, audit._CHECK, sha256(body).hexdigest())
    monkeypatch.setattr(rotation, "_entry", lambda r, url, *_: {"state": r["resources"][url]})
    if defect == "none":
        assert audit.verify_index(audit._CHECK, body) == {
            "vercelli": dict(receipts=1, pdf_receipts=1, forbidden=0),
            "nuoro": dict(receipts=0, pdf_receipts=0, forbidden=2)}
    else:
        with pytest.raises(ValueError):
            audit.verify_index(audit._CHECK, body)


@pytest.mark.parametrize(("label", "kind"), [
    ("elenco imprese richiedenti iscrizione", "applicant_hint"),
    ("elenco imprese che hanno richiesto l’iscrizione", "applicant_hint"),
    ("elenco imprese in attesa di prima iscrizione", "applicant_hint"),
    ("lista delle domande di prima iscrizione", "applicant_hint"),
    ("elenco imprese iscritte", "listing_hint"),
    ("elenco delle richiedenti iscrizione e delle iscritte", "ambiguous"),
    ("richiesta relativa al settore di attività", "ambiguous"),
    ("elenco richiedenti servizi", "ambiguous"),
    ("elenco richiedenti iscrizione per rinnovo", "ambiguous"),
    ("elenco richiedenti iscrizione - nessuna domanda", "ambiguous"),
    ("non disponibile elenco imprese richiedenti iscrizione", "ambiguous"),
    ("elenco richiedenti iscrizione.pdf", "ambiguous"),
    ("elenco domande di aggiornamento", "ambiguous"),
    ("modello richiesta di iscrizione", "procedure"),
    ("portale per presentare domande", "procedure"),
    ("sezione x", "section"),
    ("aggiornamento in corso", "other"),
    ("elenco_richiedenti_iscrizione.pdf", "other"),
    ("", "unlabelled"),
])
def test_no_population_inference(audit, label, kind):
    assert audit._label("rimini", label) == kind


def anchor(url, text):
    return f'<a href="{url}">{text}</a>'


def fixture(monkeypatch, audit, before, after, key="isernia"):
    size = 3000
    bodies = [(value + "<!--private-test-->").encode().ljust(size) for value in (before, after)]
    raw = {sha256(value).hexdigest(): value for value in bodies}
    assert len(raw) == 2 and all(len(value) == size for value in raw.values())
    monkeypatch.setattr(audit, "_PAGES", {key: (("evidenza/white-list", size, *raw),)})
    return raw


def test_changed_labels_missing_discovery_and_ambiguous_destinations(audit, monkeypatch):
    base = audit._base("isernia")
    title = "Lista delle <span>domande</span> di prima iscrizione"
    only = anchor(base + "test", title)
    held = anchor(base + "both", title) + anchor(base + "both", "Elenco iscritte")
    pdf = anchor(audit._directory("isernia") + audit._DOCUMENTS["isernia"][0], "Elenco iscritte")
    old = anchor(next(iter(audit._LEGACY)), "Archivio")
    route = anchor(audit._REFUSED, "")
    before = pdf + old + anchor(base + "test", "Informazioni")
    after = pdf + only + only + route + held + anchor(base + "form", "Modello domanda")
    data = fixture(monkeypatch, audit, before, after)
    result = audit.run(SimpleNamespace(read_digest_verified=data.get))
    item = result["authorities"]["isernia"]
    assert item["baseline"]["legacy_links"] == 1
    current = item["comparison"]
    assert current["denied_route_linked"] and current["path_clues_without_label"] == 1
    assert current["reviewed_pdf_linked"] and current["outside_discovery"] == 1
    assert current["categories"] == dict(listing_hint=1, applicant_hint=1, ambiguous=1, unlabelled=1, procedure=1)
    assert item["changes"] == dict(added_targets=3, removed_targets=0, relabelled_targets=1,
                                    new_applicant_hints=1, missing_applicant_hints=0)
    assert not any(token in json.dumps(result) for token in ("http:", "https:", "private-test", title, "domande"))


def test_no_old_nuoro_credit_and_no_unscoped_or_hidden_links(audit, monkeypatch):
    base = audit._base("nuoro")
    label = "Elenco richiedenti iscrizione"
    good = anchor(base + "prima", label)
    offsite = "".join(anchor(u, label) for u in (
        "https://example.test/other", audit._base("rimini") + "other", base + "other?q=private-test",
        audit._directory("isernia") + "other.pdf"))
    hidden = "".join(f"<{tag}>{good}</{tag}>" for tag in ("script", "template", "noscript", "style"))
    hidden += f'<div aria-hidden="true"><div>{good}</div></div><div hidden>{good}</div>'
    data = fixture(monkeypatch, audit, good + offsite, offsite + hidden + anchor(base + "moduli", "Moduli"), "nuoro")
    result = audit.run(SimpleNamespace(read_digest_verified=data.get))
    item = result["authorities"]["nuoro"]
    assert item["check_29_december"] == "two_http_403"
    assert item["comparison"]["revision"] == audit._HISTORY and item["comparison"]["historical_only"]
    assert item["comparison"]["categories"] == {"procedure": 1}
    assert item["comparison"]["outside_scope_labels"] == 4
    assert item["changes"]["missing_applicant_hints"] == 1
    assert item["applicant_population"] == "unresolved" and result["approvals"] == result["publications"] == 0


@pytest.mark.parametrize("bad", [
    '<a href="x">unclosed', '<a href="x"><a href="y">Nested</a></a>',
    '<a href="x" href="y">Repeated</a>', '<base href="other"><a href="x">Base</a>',
    '<a href="x">' + "x" * 2001 + "</a>", "<html>Missing anchors</html>",
])
def test_malformed_page_cannot_certify_zero_or_unchanged(audit, monkeypatch, bad):
    data = fixture(monkeypatch, audit, anchor("test", "Iscritte"), bad)
    item = audit.run(SimpleNamespace(read_digest_verified=data.get))["authorities"]["isernia"]
    assert item["comparison"]["verified"] == 1 and item["comparison"]["parsed"] == 0
    assert item["comparison"]["targets"] is None and item["changes"] is None


@pytest.mark.parametrize("problem", ["wrong_size", "same_size", "provider", "exit"])
def test_rereads_are_fail_closed_and_redacted(audit, monkeypatch, problem, capsys, caplog):
    data = fixture(monkeypatch, audit, anchor("good", "Iscritte"), anchor("bad", "Test"))
    first, _ = data

    def read(digest):
        if digest == first:
            return data[digest]
        print("private-test")
        logging.critical("private-test")
        if problem == "provider":
            raise RuntimeError("private-test")
        if problem == "exit":
            raise SystemExit("private-test")
        return data[first] if problem == "same_size" else b"short"

    prior = logging.root.manager.disable
    result = audit.run(SimpleNamespace(read_digest_verified=read))
    assert logging.root.manager.disable == prior
    item = result["authorities"]["isernia"]
    assert item["baseline"]["verified"] == 1 and item["comparison"]["verified"] == 0
    assert item["comparison"]["targets"] is None and item["changes"] is None
    assert "private-test" not in json.dumps(result) + str(capsys.readouterr()) + caplog.text


def _complete_case(audit):
    areas = {}
    for area, pages in audit._PAGES.items():
        n = len(pages)

        def sample(rev):
            return dict(revision=rev, historical_only=rev != audit._CHECK, targets=0, verified=n, parsed=n, pages=n)

        areas[area] = dict(baseline=sample(audit._BASE), changes={}, applicant_population="unresolved",
                           comparison=sample(audit._HISTORY if area == "nuoro" else audit._CHECK))
    return dict(authorities=areas, check_revision=audit._CHECK, approvals=0, publications=0, archive_writes=0)


def _negative_parma():
    def pair(field):
        return dict(landing_verified=True, comparison={field: False},
                    listed=dict(pdf_verified=True, inspected=True), applicant=dict(pdf_verified=True, inspected=True))
    return dict(population_complete=False, source_edition_approved=False, publications=0,
                postgresql_writes=0, archive_writes=0, selected=pair("selected_pair_crosschecked"),
                candidate=pair("separate_column_profiles"))


@pytest.mark.parametrize("drift", ["none", "labels", "publication", "historical", "current", "target", "unread",
                                   "missing", "posts", "doc", "decision", "empty"])
def test_negative_outcome_is_measured_but_missing_evidence_is_never_zero(audit, drift):
    pages, parma = _complete_case(audit), _negative_parma()
    areas = pages["authorities"]
    if drift == "labels":
        areas["rimini"]["changes"] = None
    if drift == "publication":
        pages["publications"] = 1
    if drift == "historical":
        areas["nuoro"]["comparison"]["historical_only"] = False
    if drift == "current":
        areas["isernia"]["comparison"]["revision"] = audit._HISTORY
    if drift == "target":
        areas["rimini"]["baseline"]["targets"] = None
    if drift == "unread":
        areas["vercelli"]["baseline"]["parsed"] = 0
    if drift == "missing":
        areas.pop("nuoro")
    if drift == "posts":
        parma["postgresql_writes"] = 1
    if drift == "doc":
        parma["candidate"]["listed"]["inspected"] = False
    if drift == "decision":
        parma["population_complete"] = True
    if drift == "empty":
        parma["selected"]["comparison"] = None
    assert (audit._complete(pages) and audit._inspected(parma)) == (drift == "none")


@pytest.mark.parametrize("drift", ["none", "fork", "branch", "event", "job", "revision", "ref", "missing", "duplicate",
                                   "unavailable", "label", "parma", "provider", "overflow"])
def test_push_and_marker_only_run_private_aggregate_checks(audit, monkeypatch, tmp_path, capsys, drift):
    from white_list_archive.storage import evidence as store_api
    import fiscal_parma_population

    revision = "f"*40
    repo = "colazeta/italian-anti-mafia-whitelist"
    message = "[population-links]"
    path = tmp_path / "event.json"
    event = dict(ref="refs/heads/main", repository=dict(full_name=repo), after=revision,
                 head_commit=dict(id=revision, message=message))
    if drift == "revision":
        event["after"] = "e"*40
    if drift == "ref":
        event["ref"] = "refs/heads/another"
    if drift == "missing":
        event["head_commit"]["message"] = ""
    if drift == "duplicate":
        event["head_commit"]["message"] += " " + message
    path.write_text(json.dumps(event))
    env = dict(SHA=revision, REF="refs/heads/main", JOB="review-914", REPOSITORY=repo,
               EVENT_NAME="push", EVENT_PATH=str(path))
    for k, v in {"fork": {"REPOSITORY": "other/repo"}, "branch": {"REF": "refs/heads/test"},
                 "job": {"JOB": "fiscal"}, "event": {"EVENT_NAME": "pull_request"}}.get(drift, {}).items():
        env[k] = v
    for k, v in env.items():
        monkeypatch.setenv("GITHUB_"+k, v)

    calls = []

    def config():
        calls.append("client")
        if drift == "provider":
            raise ValueError("private data")
        return object()

    def pages(_):
        calls.append("pages")
        print("private data")
        if drift == "unavailable":
            raise ValueError("private data")
        item = _complete_case(audit)
        if drift == "label":
            item["authorities"]["nuoro"]["changes"] = None
        if drift == "overflow":
            item["extra"] = "private data"*2000
        return item

    def parma(_):
        calls.append("parma")
        if drift == "parma":
            raise SystemExit("private data")
        return _negative_parma()

    monkeypatch.setattr(store_api.StoreConfig, "from_env", config)
    monkeypatch.setattr(store_api, "client_for", lambda _: None)
    monkeypatch.setattr(store_api, "EvidenceStore", lambda *a: object())
    monkeypatch.setattr(audit, "run", pages)
    monkeypatch.setattr(fiscal_parma_population, "run", parma)
    assert audit.main() == int(drift != "none")
    if drift in {"none", "label", "unavailable", "parma", "overflow"}:
        assert calls == ["client", "pages", "parma"]
    else:
        assert calls == (["client"] if drift == "provider" else [])
    out, err = capsys.readouterr()
    assert "private data" not in out + err
    if drift == "none":
        assert "pending_role_evidence" in out and "parma_population" in out
