"""Synthetic successor trials. Never read credentials, private originals or individual public cards."""
from collections import Counter
import json
import logging
from pathlib import Path

import pytest


@pytest.fixture
def t(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import fiscal_successor_trials
    return fiscal_successor_trials


@pytest.fixture
def trial(t):
    request = json.loads(t.REQUEST.read_bytes())
    assert t.digest(request) == t.TRIAL
    return request


def group(source, n):
    return dict(key=source["source_key"], date=source["reference_date"], total=n,
                authority=source["authority_key"], register=source["register_key"],
                population=source["population_scope"], label=source["authority_name"],
                url=source["source_page_url"], rows=[])


def row(g, ordinal=1, **overrides):
    listed = g["population"] == "listed"
    sections = ["Sezione 1", "Sezione 10"] if listed else ["Testo libero"]
    return dict(dict(name="Prova Fittizia SRL", source_key=g["key"], source_row_ordinal=ordinal,
                     population_scope=g["population"], reference_date=g["date"],
                     identifier_field_raw="01234567897", identifiers=["01234567897"],
                     requested_activities=sections, source_fields=dict(sections=sections) if listed else {},
                     source_status="listed" if listed else "pending",
                     observed_listing_date="2026-10-12" if listed else "",
                     observed_expiry_date="2027-10-12" if listed else "",
                     application_date="" if listed else "2026-12-01"), **overrides)


@pytest.fixture
def roles(trial):
    return {s["source_key"]: group(s, 1) for s in trial["config"]["sources"]}


def test_pinned_input_scope_and_sanitised_denials(t, trial, tmp_path, monkeypatch, capsys):
    assert set(trial["changes"]) == {t.LISTED, t.APPLICANTS}
    assert t.digest(t.mixed.FILES) == t.PRODUCTS
    with pytest.raises(ValueError):
        t._replay(None, dict(trial, robot_revision="a"*40))
    path = tmp_path/"registry.json"
    selector = {"files": {path.name: dict(bytes=1, sha256="0"*64)}}
    path.write_bytes(b"x")
    with pytest.raises(ValueError):
        t._products(path, selector)
    monkeypatch.setattr(t, "_trial", lambda: (trial, selector))
    assert t.run(None, path)["status"] == "held_products"

    def failure(*args):
        print("private diagnostic")
        logging.error("private diagnostic")
        raise SystemExit("private diagnostic")

    prior = logging.root.manager.disable
    monkeypatch.setattr(t, "_products", lambda *_: ())
    monkeypatch.setattr(t, "_replay", failure)
    assert t.run(None, path)["status"] == "held_receipt_or_replay"
    monkeypatch.setattr(t, "_replay", lambda *_: ([], [], "a"*40))
    monkeypatch.setattr(t, "_assess", failure)
    assert t.run(None, path) == dict(status="held_comparison", approvals=0, publications=0,
                                     writes=0, publication_approved=False, review_required=True)
    assert logging.root.manager.disable == prior and capsys.readouterr() == ("", "")


def test_old_receipt_and_exact_legacy_projection_are_mandatory(t, trial, monkeypatch):
    store = object()
    events = []
    patch = monkeypatch.setattr
    patch(t.delivery, "_revision", lambda rev, ref: events.append((rev, ref)))
    patch(t.replay_companies, "_tracked", lambda path, rev: events.append((path, rev)))
    patch(t.delivery, "frozen_state", lambda rev: events.append(rev))
    patch(t.delivery, "select_archive_inputs", lambda *_: [])
    patch(t.delivery, "_head_revision", lambda: "a"*40)
    patch(t.delivery, "select_verified_release", lambda *args, **kw: dict(code_revision=kw["code_revision"]))
    patch(t.delivery, "read_archive_commit", lambda req, m, s: dict(original=m["code_revision"]))
    patch(t.delivery, "_read", lambda *_: {})
    with pytest.raises(ValueError, match="complete national"):
        t._replay(store, trial)
    assert events == [(t.REVISION, "HEAD"), (t.REQUEST, t.REVISION),
                      (t.replay_companies.FILTER, t.REVISION), trial["robot_revision"]]

    def closed_read(s, proof):
        assert s is store and proof["code_revision"] == t.REVISION
        assert proof["commit_sha256"] == t.digest(dict(original=t.REVISION))
        return proof

    def rebuild(cfg, work, m, s):
        assert s is store and m["code_revision"] == "a"*40
        for key, change in trial["changes"].items():
            qa = dict(public_records=change["count"], status_counts=change["statuses"],
                      source_rows=845 if key == t.LISTED else 32, dropped_date_rows=0)
            (work/(key+".diagnostics.json")).write_text(json.dumps(qa))
        return {"records": []}

    patch(t.delivery, "_read", closed_read)
    patch(t.frozen_release, "build_registry_from_release", rebuild)
    patch(t.public_national_build, "_restore_declared_parser_revisions", lambda r, *_: r)
    patch(t.frozen_release, "validate_release_runtime", lambda *args, **kw: None)
    patch(t.reuse_evidence, "build_evidence", lambda *_: {})
    patch(t.reuse_evidence, "validate_evidence", lambda *_: None)
    with pytest.raises(ValueError, match="Unverified"):
        t._replay(store, trial)
    patch(t, "REUSE", t.digest({}))
    patch(t.companies, "project", lambda *_: {"series": []})
    patch(t.companies, "summary", lambda _: dict(t.LEGACY, names=198))
    with pytest.raises(ValueError, match="Unverified"):
        t._replay(store, trial)
    patch(t.companies, "summary", lambda _: t.LEGACY)
    assert t._replay(store, trial) == ([], [], "a"*40)


def test_typed_sections_labels_roles_and_hold_reasons(t, roles):
    g = roles[t.LISTED]
    original = row(g, identifier_field_raw="C.F. 01234567897")
    result, flags, sections = t._project(g, [original])
    item, = result["rows"]
    assert item["sections"] == ["I", "X"] and sections == {"I": 1, "X": 1}
    assert item["identifier"] == "01234567897" and item["source_codes"][0]["kind"] == "CF"
    assert flags["literal_review"] == 1 and not g["rows"]
    assert original["requested_activities"] == ["Sezione 1", "Sezione 10"]
    for change in (dict(source_row_ordinal=True), dict(source_row_ordinal=2), dict(source_key=t.APPLICANTS),
                   dict(population_scope="applicant"), dict(reference_date="2026-12-18"), dict(source_status="pending"),
                   dict(requested_activities=["Sezione 1"]), dict(requested_activities=["Sezione 11"],
                   source_fields={"sections": ["Sezione 11"]}), dict(requested_activities=["Sezione 1"]*2,
                   source_fields={"sections": ["Sezione 1"]*2})):
        with pytest.raises(ValueError):
            t._project(g, [dict(original, **change)])
    for name in ("Test PEC prova@example.test", "Prova SRL LEGALE RAPPRESENTANTE Nome Fittizio"):
        candidate, held, _ = t._project(g, [row(g, name=name)])
        assert not candidate["rows"] and held["name_hold"] == 1
    assert t._project(g, [row(g, observed_expiry_date="12-01-2027")])[1]["date_hold"] == 1
    g = roles[t.APPLICANTS]
    result, held, _ = t._project(g, [row(g, requested_activities=["Sezione 1"])])
    assert not result["rows"][0]["sections"] and held["unclassified_activities"] == 1


@pytest.mark.parametrize("raw, ids", [
    ("123456789", []), ("01234567898", ["01234567898"]),
    ("01234567897 / 12345678903", ["01234567897", "12345678903"]),
    ("RSSMRA85T10A562S", ["RSSMRA85T10A562S"]),
    ("TEL 01234567897", ["01234567897"]), ("01234567897 / 12345678903", ["01234567897"]),
])
def test_no_guessing_from_mixed_personal_or_invalid_numbers(t, roles, raw, ids):
    g = roles[t.LISTED]
    proposal, flags, _ = t._project(g, [row(g, identifier_field_raw=raw, identifiers=ids)])
    card, = proposal["rows"]
    assert not card["identifier"] and flags["identifier_review"] == 1
    assert "RSSMRA" not in json.dumps(card)


def test_preservation_is_multiplicity_sensitive_and_never_uses_name_alone(t, roles):
    g = roles[t.LISTED]
    card, = t._project(g, [row(g)])[0]["rows"]
    fields = t._fields(card)
    old = dict(fields, sections=())
    assert t._overlap([old]*2, [fields])["unchanged_fields"] == 1
    assert t._overlap([old]*2, [fields])["without_comparison"] == 1
    for changed in (dict(identifier=""), dict(name="Altra SRL"), dict(identifier="01234567898")):
        assert t._overlap([old], [dict(fields, **changed)])["without_comparison"] == 1
    amended = dict(fields, status="renewal_update_in_progress")
    assert t._overlap([fields], [amended])["changed_with_pair"] == 1
    for altered in (dict(sections=("X",)), dict(expiry=""), dict(codes=(("01234567897", "PIVA", True),))):
        assert t._overlap([fields], [dict(fields, **altered)])["missing_in_pair"] == 1
    assert t._overlap([fields], [amended]*2)["without_comparison"] == 1
    previous = dict(g, rows=[card])
    other = dict(g, key="other", rows=[dict(card, source_name="Altra SRL")])
    audit = t._national_review([previous], dict(series=[previous, other]))[t.LISTED]
    assert audit["external_overlap"] == audit["conflicting_details"] == 1


def test_suppression_protects_complements_and_small_differences(t, roles):
    assert [t._mask(n, 32) for n in (0, 9, 10, 22, 23, 32)] == [0, None, 10, 22, None, 32]
    g = roles[t.APPLICANTS]
    card, = t._project(g, [row(g)])[0]["rows"]
    previous = dict(g, total=30, rows=[card]*30)
    for n in (22, 31):
        outcome = t._compare(previous, dict(g, total=32, rows=[card]*n),
                             Counter(name_hold=32-n, external_overlap=17, conflicting_details=16))
        assert outcome["projected"] is None and outcome["comparable"] is None
        assert outcome["observed_fields"]["name"] is None and not outcome["rows_complete"]
        assert outcome["review"]["external_overlap"] is outcome["review"]["conflicting_details"] is None
    outcome = t._compare(previous, dict(g, total=32, rows=[card]*32), Counter())
    assert outcome["rows_complete"] and outcome["comparable"] is None
    assert outcome["observed_fields"]["name"] is None


def test_no_small_difference_between_public_margins(t, roles):
    g = roles[t.LISTED]
    original = row(g, identifier_field_raw="C.F. 01234567897")
    card, = t._project(g, [original])[0]["rows"]
    previous = dict(g, total=40, rows=[card]*40)
    mixed = dict(card, identifier="")
    excluded = dict(mixed, source_codes=[])
    group = dict(g, total=40, rows=[card]*23+[mixed]+[excluded]*16)
    fields = t._compare(previous, group, Counter())["observed_fields"]
    assert fields["identifier"] is fields["codes"] is None


def test_hypothesis_preserves_186_other_series_and_never_returns_cards(t, trial, monkeypatch):
    from white_list_archive.publishing import documentary_depth

    # These synthetic national series have no special documentary populations.
    monkeypatch.setattr(documentary_depth, "validate", lambda _: None)
    pairs, old, selected, cells, records = [], [], [], {}, []
    for cfg in sorted(trial["config"]["sources"], key=lambda s: s["source_key"]):
        key = cfg["source_key"]
        g = group(cfg, cfg["expected_source_rows"])
        pairs.append(g)
        statuses = list(Counter(trial["changes"][key]["statuses"]).elements())
        for i, status in enumerate(statuses):
            r = row(g, i+1, source_status=status)
            if key == t.LISTED:
                labels = [f"Sezione {(i+j)%10+1}" for j in range(2+(i < 9))]
                r.update(requested_activities=labels, source_fields=dict(sections=labels))
            records.append(r)
        n = 418 if key == t.LISTED else 30
        old_group = dict(g, total=n, date="2026-12-18")
        prior = [row(old_group, j+1, source_status=s) for j, s in enumerate(statuses[:n])]
        approved = t._project(old_group, prior)[0]
        old.append(dict(approved, rows=[dict(r, sections=[]) for r in approved["rows"]]))
        selected.append(dict(cfg, reference_date=old_group["date"], presences=n))
        cells[key] = dict(date=old_group["date"], cells={})
    for i in range(186):
        owner, key, day = f"example-{i%105}", f"example-{i}", "2026-12-01"
        url = f"https://prefettura.interno.gov.it/it/prefetture/{owner}/white-list"
        old.append(dict(key=key, date=day, total=1, authority=owner, label="Esempio", url=url,
                        register="register", population="listed", rows=[]))
        selected.append(dict(source_key=key, authority_key=owner, reference_date=day, source_url=url,
                             sha256="a"*64, register_key="register", population_scope="listed", presences=1))
        cells[key] = dict(date=day, cells={"withheld": 1})
    products = (dict(schema_version=1, series=old),
                dict(series=selected, total=448+186, authorities=106, partial_authorities=0),
                dict(series=cells, corporate=448, minimal=186))
    before = t.digest(products)
    monkeypatch.setattr(t, "_trial", lambda: (trial, None))
    monkeypatch.setattr(t, "_products", lambda *_: products)
    monkeypatch.setattr(t, "_replay", lambda *_: (records, pairs, "a"*40))
    outcome = t.run(None, None)
    assert outcome["status"] == "compared" and not outcome["publication_approved"]
    assert outcome["series_checked"] == 188 and outcome["unchanged_series"] == 186
    assert outcome["source_sections"] == outcome["projected_sections"] == 845
    assert outcome["roles"]["listed"]["observed_fields"]["sections"] == [0, 418]
    assert all(r["rows_complete"] for r in outcome["roles"].values())
    assert len(outcome["pair_sha256"]) == 64 and outcome["pair_bytes"] > 0
    assert "Fittizia" not in json.dumps(outcome) and "01234567897" not in json.dumps(outcome)
    records.reverse()
    assert t.run(None, None) == outcome
    for key in t.ROLES:
        next(r for r in records if r["source_key"] == key)["name"] = "PEC test@example.test"
    partial = t.run(None, None)
    assert partial["status"] == "compared" and partial["projected_sections"] is None
    assert partial["pair_sha256"] is partial["pair_bytes"] is None
    assert all(r["projected"] is None and not r["rows_complete"] for r in partial["roles"].values())
    assert t.digest(products) == before
    broken = next(r for r in records if r["source_key"] == t.LISTED)
    broken.update(requested_activities=["Sezione 1"], source_fields={"sections": ["Sezione 1"]})
    assert t.run(None, None)["status"] == "held_comparison"


@pytest.fixture
def invocation(t, monkeypatch, tmp_path):
    sha = "1" * 40
    hook = tmp_path / "push.json"
    hook.write_text(json.dumps(dict(head_commit=dict(message="Trial\n[brindisi-successor]", id=sha))))
    for k, v in dict(GITHUB_JOB="review-914", GITHUB_REF="refs/heads/main", GITHUB_EVENT_NAME="push",
                     GITHUB_REPOSITORY="colazeta/italian-anti-mafia-whitelist", GITHUB_SHA=sha,
                     RUNNER_TEMP=str(tmp_path), GITHUB_EVENT_PATH=str(hook)).items():
        monkeypatch.setenv(k, v)
    accessed = []
    monkeypatch.setattr(t, "_open_store", lambda: accessed.append("opened") or object())
    result = dict(status="compared", revision=sha, trial_sha256=t.TRIAL, series_checked=188, unchanged_series=186,
                  source_sections=845, writes=0, approvals=0, publications=0, publication_approved=False,
                  review_required=True)

    def simulate(store, path):
        accessed.append(path)
        print("synthetic private trace")
        return result

    monkeypatch.setattr(t, "run", simulate)
    return accessed, hook, result


@pytest.mark.parametrize("variable", [
    "GITHUB_JOB", "GITHUB_REF", "GITHUB_REPOSITORY", "GITHUB_EVENT_NAME", "GITHUB_SHA", "id", "message"])
def test_private_integrator_requires_marker_and_identical_head(t, invocation, monkeypatch, variable, capsys):
    opened, hook, _ = invocation
    if variable.startswith("GITHUB_"):
        monkeypatch.setenv(variable, "0"*40)
    else:
        event = json.loads(hook.read_bytes())
        event["head_commit"][variable] = "test[brindisi-successor]"
        hook.write_text(json.dumps(event))
    assert t.main() == 1
    assert not opened and not capsys.readouterr().out


@pytest.mark.parametrize("drift", ["none", "revision", "trial_sha256", "review_required", "writes",
                                  "publication_approved", "series_checked", "unchanged_series", "source_sections",
                                  "held", "exception"])
def test_aggregate_read_only_trial(t, invocation, drift, capsys, monkeypatch):
    opened, hook, result = invocation
    if drift == "exception":
        def error(*args):
            raise ValueError("synthetic private trace")
        monkeypatch.setattr(t, "run", error)
    elif drift == "held":
        result["status"] = "held_receipt_or_replay"
    elif drift != "none":
        result[drift] = 1
    assert t.main() == int(drift != "none")
    if drift != "exception":
        assert opened == ["opened", hook.parent / "selected" / "registry.json"]
    out = capsys.readouterr()
    assert "synthetic private trace" not in out.out and not out.err
    if drift in {"held", "none"}:
        assert json.loads(out.out.removeprefix("Brindisi trial ")) == result
    else:
        assert out.out == "Brindisi trial unavailable\n"


def test_protected_brindisi_handoff_follows_public_checks_and_is_read_only():
    flow = Path(".github/workflows/national-fiscal-audit.yml").read_text()
    review = flow.split("\n  review-914:", 1)[1].split("\n  replay-916:", 1)[0]
    when = "contains(github.event.head_commit.message, '[brindisi-successor]')"
    assert when in review.split("runs-on:", 1)[0]
    assert "github.event_name == 'push'" in review and "github.ref == 'refs/heads/main'" in review
    assert "environment: evidence-archive" in review
    assert "fetch-depth: 0" in review and "persist-credentials: false" in review
    steps = review.split("\n      - name: ")
    pre, = [s for s in steps if "python scripts/fiscal_mixed_access.py" in s]
    step, = [s for s in steps if "python scripts/fiscal_successor_trials.py" in s]
    hold = "contains(github.event.head_commit.message, '[brindisi-holds]')"
    assert f"\n        if: {when} || {hold}\n" in pre
    assert f"\n        if: {when}\n" in step
    assert "recover_five_cells" not in step + pre
    install, = [s for s in steps if "PyMuPDF==1.26.6" in s]
    assert hold in install and "AWS_ACCESS_KEY_ID" not in install
    assert review.index("PyMuPDF==1.26.6") < review.index("public_snapshot restore")
    assert review.index("scripts/fiscal_mixed_access.py") < review.index("scripts/fiscal_brindisi_holds.py")
    assert "AWS_ACCESS_KEY_ID" in step and "AWS_ACCESS_KEY_ID" not in pre
    assert pre.count("git merge-base --is-ancestor") == 2 and "origin/robot-state" in pre
    assert pre.index("public_snapshot restore") < pre.index("scripts/fiscal_mixed_access.py")
    assert review.index("scripts/fiscal_mixed_access.py") < review.index("AWS_ACCESS_KEY_ID")
    for target in (".github/workflows/reviewed-successors.yml", "scripts/operational_queues.py"):
        assert "scripts/fiscal_successor_trials.py" in Path(target).read_text()
