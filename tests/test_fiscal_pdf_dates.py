"""Only synthetic, generated pages and reports. No live archive or robot branch."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
from uuid import UUID

import pytest

from test_reviewed_publication_isolation import script
from white_list_archive.acquisition import auto_transform, replacement_evidence as reader

q = script("fiscal_pdf_dates")
WHEN = "2026-12-29T00:45:00+00:00"
HOST = "https://prefettura.interno.gov.it/"
LABEL = "Elenco imprese iscritte"
WAIT = "Elenco imprese richiedenti iscrizione"
NOTE = "Aggiornamento in corso 01/09/2026"
TITLES = {"listed": LABEL, "applicant": WAIT}
poppler = pytest.mark.skipif(not shutil.which("pdftotext"), reason="Poppler is required for bilateral PDF tests")


@pytest.fixture(autouse=True)
def scripts(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(q.__file__).parent))


def pdf(title=LABEL, lines=(), footers=("", ""), left=40, first=100, blank=None):
    """Two genuine PDF pages by default, with synthetic numeric tokens in the centre."""
    kids = " ".join(f"{4+i*2} 0 R" for i in range(len(footers)))
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Count {len(footers)} /Kids [{kids}] >>".encode(),
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, footer in enumerate(footers):
        positions = [(40, 807, title)] + [(40, 780 - j * 15, s) for j, s in enumerate(lines)]
        positions += [(40, 600 - j * 15, f"{first+j:011d}") for j in range(12)] + [(left, 24, footer)]
        body = b"\n".join(f"BT /F1 10 Tf {x} {y} Td ({s}) Tj ET".encode()
                          for x, y, s in positions if s and blank != i)
        objects.extend([(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {5+2*i} 0 R "
                         "/Resources << /Font << /F1 3 0 R >> >> >>").encode(),
                        b"<< /Length %d >>\nstream\n" % len(body) + body + b"\nendstream"])
    raw = bytearray(b"%PDF-1.4\n")
    xref = f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n"
    for i, obj in enumerate(objects, 1):
        xref += f"{len(raw):010d} 00000 n \n"
        raw.extend(b"%d 0 obj\n" % i + obj + b"\nendobj\n")
    return bytes(raw) + (xref+f"trailer << /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{len(raw)}\n%%EOF\n").encode()


def urls_for(owner, role):
    base = HOST + f"sites/default/files/10/{owner}/"
    path = "roll" if owner in ("asti", "laquila") else role
    return [HOST + f"it/prefetture/{owner}/white-list-{path}",
            base + f"2026-09/{role}.pdf", base + f"2026-12/{role}.pdf"]


def html(url, label):
    return f'<a href="{url}">{label}</a><p>Ultimo aggiornamento: 19 dicembre 2026</p>'.encode()


def pin(monkeypatch, key, urls, blobs):
    digest = q._pin([[u, len(b), sha256(b).hexdigest()] for u, b in zip(urls, blobs, strict=True)])
    monkeypatch.setitem(q.PINS, key, (q.PINS[key][0], 2, digest))


def case(monkeypatch, key="laquila-listed", *, label=LABEL, selected=None, candidate=None):
    owner, suffix = key.split("-")
    urls = urls_for(owner, "listed" if suffix == "listed" else "applicant")
    blobs = [html(urls[2], label), selected or pdf(), candidate or pdf(lines=(NOTE,), first=300)]
    pin(monkeypatch, key, urls, blobs)
    return key, urls, blobs, WHEN


def measure(*args):
    return q._validate(args[0], q._measure(*args)[0])


@poppler
def test_previous_status_at_both_top_and_bottom_never_turns_into_a_document_day(monkeypatch):
    old = pdf(lines=(NOTE,))
    new = pdf(first=200, footers=(NOTE, NOTE))
    report = measure(*case(monkeypatch, selected=old, candidate=new))
    assert report["comparison"] == "different_tokens" and report["original_signal"] == "margin_ambiguous"
    assert report["page_update"] == "separate" and report["relation"] == "no_document_day"
    assert report["evidence"] == "none"
    for slot in ("selected", "candidate"):
        assert report[slot]["ambiguous_lines"] == report[slot]["status_lines"] == report[slot]["pages"] == 2
        assert report[slot]["role_titles"] == 2 and report[slot]["dated_margins"] == 0
    assert "2026" not in json.dumps(report)


@poppler
@pytest.mark.parametrize("role,label,origin", [
    ("listed", "Elenco delle imprese iscritte al giorno 19 dicembre 2026", "label_ambiguous"),
    ("applicants", WAIT + " al giorno 19 dicembre 2026", "none"),
])
def test_benevento_role_formula_reproduces_legacy_reading_then_requires_the_whole_exact_label(
        monkeypatch, role, label, origin):
    title = LABEL if role == "listed" else WAIT
    report = measure(*case(monkeypatch, "benevento-" + role, label=label, selected=pdf(title), candidate=pdf(title, first=300)))
    assert report["original_signal"] == origin and report["label_reading"] == "al_giorno"
    assert report["relation"] == "later" and report["page_update"] == "same"
    assert report["evidence"] == "label" and report["candidate"]["dated_margins"] == 0
    population = "listed" if role == "listed" else "applicant"
    for altered in [label + " invio", label + " 18/12/2026", label.replace("19", "32")]:
        assert q._label_day(altered.lower(), "benevento", population)[1] is None
    assert q._label_day(label.lower(), "asti", population)[1] is None


@poppler
@pytest.mark.parametrize("lines,relation", [
    (("Aggiornato al", "15/12/2026", NOTE), "later"),
    (("Aggiornato al 16/12/2026", NOTE), "conflict"),
    (("Aggiornato al 31/02/2026", NOTE), "conflict"),
    ((NOTE, "In aggiornamento 10/11/2026 aggiornato al 15/12/2026"), "unresolved_margin"),
    (("Aggiornato al 31/02/2026 in istruttoria",), "unresolved_margin"),
    ((NOTE + " 18/12/2026",), "unresolved_margin"),
    (("Aggiornato al 15/12/2026 richiesta",), "conflict"),
    (("Scadenza 10/11/2026", "Aggiornato al 16/12/2026 protocollo"), "conflict"),
    (("Scadenza 10/11/2026", NOTE), "later"),
])
def test_asti_preserves_conflicts_and_does_not_transfer_row_dates(monkeypatch, lines, relation):
    report = measure(*case(monkeypatch, "asti-listed", label=LABEL + " Aggiornato al 15/12/2026",
                           candidate=pdf(lines=lines, first=300)))
    assert report["relation"] == relation
    if relation == "later" and len(lines) == 3:
        assert report["evidence"] == "both" and report["candidate"]["dated_margins"] == 2


OLD_FOOT = "14/09/2026 16:28:58"
NEW_FOOT = "22/12/2026 15:10:01"


@poppler
@pytest.mark.parametrize("change,state,relation", [
    ({}, "same_position", "later"),
    (dict(left=75), "unconfirmed", "no_document_day"),
    (dict(footers=(NEW_FOOT, "")), "unconfirmed", "no_document_day"),
    (dict(footers=(NEW_FOOT, OLD_FOOT)), "conflicting", "conflict"),
    (dict(footers=(NEW_FOOT, NEW_FOOT + " 15:10:02")), "unconfirmed", "no_document_day"),
    (dict(footers=(NEW_FOOT, NEW_FOOT.replace("2026", "2027"))), "conflicting", "conflict"),
    (dict(footers=(NEW_FOOT.replace("2026", "2027"),) * 2), "same_position", "future"),
    (dict(footers=(OLD_FOOT,) * 2), "same_position", "not_later"),
    (dict(title=WAIT), "same_position", "role_hold"),
    (dict(blank=1), "unconfirmed", "reader_hold"),
])
def test_roma_requires_the_selected_day_and_all_page_clock_positions(monkeypatch, change, state, relation):
    old = pdf(footers=(OLD_FOOT,) * 2)
    new = pdf(**(dict(first=300, lines=(NOTE,), footers=(NEW_FOOT,) * 2) | change))
    result = measure(*case(monkeypatch, "roma-listed", selected=old, candidate=new))
    assert result["footer"] == state and result["relation"] == relation
    if state == "same_position":
        assert result["selected_reference"] == "agrees"
        assert result["candidate"]["clock_dates"] == 2


@pytest.mark.parametrize("problem", ["hidden", "duplicate", "wrong", "ambiguous", "other", "attribute", "base"])
def test_visible_link_is_exact_and_unique(problem):
    urls = urls_for("asti", "listed")
    link = html(urls[-1], LABEL)
    bad = {
        "hidden": b"<div hidden>" + link + b"</div>",
        "duplicate": link + link,
        "wrong": html(urls[-1], WAIT),
        "ambiguous": link + html(urls[1], LABEL),
        "other": html(urls[1], LABEL),
        "attribute": link.replace(b"<a ", b'<a href="other" '),
        "base": b'<base href="other">' + link,
    }
    assert q._link(link, urls, "asti", "listed") == LABEL.lower()
    with pytest.raises(ValueError):
        q._link(bad[problem], urls, "asti", "listed")


def sample(monkeypatch, owner, raw):
    from edition_pipeline import edition_key

    pair, entries, targets = [], {}, {}
    register = owner + "-ordinary"
    snapshot = dict(authority_key=owner, status="changed", population_mapping_reviewed=True,
                    checked_at=WHEN, last_successful_check_at=WHEN, captured_urls=[], discovered_documents=[],
                    resources=entries, document_observations={}, mode="capture", errors=[], pending_urls=[], pending_queue=[])

    def add(url, role, content, key=None):
        if url in entries:
            assert raw[url] == content and role == "landing"
            return
        raw[url] = content
        item = dict(source_key=key or owner + "-robot-discovery", sha256=sha256(content).hexdigest(),
                    byte_size=len(content), http_status=200, captured_at=WHEN, capture_id=str(UUID(int=len(raw))),
                    reference_date=None, content_type="text/html" if role == "landing" else "application/pdf")
        entries[url] = dict(role=role, source_keys=[key] if key else [], resolved_url=url, last_checked_at=WHEN,
                            sha256=item["sha256"], byte_size=len(content), archived_sha256=item["sha256"],
                            capture_history=[item], capture_ids=[item["capture_id"]])
        snapshot["captured_urls"].append(url)
        if role == "candidate":
            snapshot["discovered_documents"].append(url)
        return item["sha256"]

    pages = {}
    for role, title in TITLES.items():
        page, old, target = urls_for(owner, role)
        label = title + {"asti": " Aggiornato al 15/12/2026", "benevento": " al giorno 19 dicembre 2026"}.get(owner, "")
        pages[page] = pages.get(page, b"") + html(target, label)
    for role, key in zip(TITLES, q._keys(owner), strict=True):
        page, old, target = urls = urls_for(owner, role)
        add(page, "landing", pages[page])
        prior = pdf(TITLES[role], footers=(OLD_FOOT if owner == "roma" else "",) * 2)
        current = pdf(TITLES[role], lines=(NOTE,) if role == "listed" and owner != "benevento" else (),
                      footers=(NEW_FOOT if owner == "roma" else "",) * 2, first=300)
        digest = add(old, "source", prior, key)
        targets[role] = add(target, "candidate", current)
        snapshot["document_observations"][target] = dict(landing_page=page, last_seen_at=WHEN)
        pin(monkeypatch, key, urls, [pages[page], prior, current])
        pair.append(dict(authority_key=owner, population_scope=role, source_key=key, register_key=register,
                         source_page_url=page, resource_url=old, reference_date=q.PINS[key][0], sha256=digest))
    version = edition_key(owner, register, targets)
    monkeypatch.setitem(q.PAIRS, owner, (q.PAIRS[owner][0], version))
    return owner, pair, snapshot, dict(editions=[dict(authority=owner, register=register, originals=targets)])


def archive(monkeypatch):
    import review_quarantines_914 as frozen
    raw, records, seen = {}, {(q.CODE, "data/publication/multi_prefecture_pilot.json"): dict(sources=[]),
                              (q.STATE, "state.json"): dict(schema_version=1, robots={})}, []
    for owner in q.PAIRS:
        _, pair, snapshot, batch = sample(monkeypatch, owner, raw)
        records[q.CODE, "data/publication/multi_prefecture_pilot.json"]["sources"].extend(pair)
        records[q.STATE, "state.json"]["robots"][owner] = snapshot
        key = (q.CODE, f"docs/operations/edition-cohorts/{q.PAIRS[owner][0]}.json")
        records.setdefault(key, dict(editions=[]))["editions"].extend(batch["editions"])

    def read(store, entry):
        assert store is None
        seen.append(entry["url"])
        manifest = dict(entry["state"], resource_url=entry["url"], resolved_url=entry["url"])
        return manifest, entry["state"], raw[entry["url"]]

    monkeypatch.setattr(frozen, "read", lambda revision, name: records[revision, name])
    monkeypatch.setattr(auto_transform, "_verified_capture", read)
    monkeypatch.setattr(q, "compare", q._group)
    return raw, records, seen


@poppler
def test_eight_series_22_unique_receipts_no_values_no_changes(monkeypatch, capsys):
    raw, records, seen = archive(monkeypatch)
    previous = deepcopy(records)
    result = q.run(None)
    assert q._complete(result) and records == previous
    assert len(set(seen)) == len(seen) == len(raw) == result["verified"] == 22
    assert result["role_dates"] == {"laquila": "neither", "asti": "same", "benevento": "same", "roma": "same"}
    output = json.dumps(result)
    assert not any(token in output for token in ("2026", HOST, "00000000300", "Aggiornamento", "iscritte"))
    assert capsys.readouterr() == ("", "")
    for flag in ("approvals", "dates_assigned", "publications", "archive_writes", "quarantine_changes"):
        assert not q._complete(result | {flag: 1})
    result["results"]["benevento-listed"]["original_signal"] = "label_only"
    assert not q._complete(result)


@pytest.mark.parametrize("bad", [
    "partial", "wrong_day", "pending", "receipt", "landing", "observation", "wrong_scope", "drift",
    "wrong_version", "same_id", "absent_link", "wrong_type", "wrong_source", "host", "candidate", "selected",
])
def test_one_missing_or_different_role_invalidates_the_pair_index(monkeypatch, bad):
    args = sample(monkeypatch, "asti", {})
    _, pair, snapshot, batch = args
    page, old, new = urls_for("asti", "applicant")
    prior, current = [snapshot["resources"][url] for url in (old, new)]
    if bad == "partial":
        snapshot["status"] = "partial"
    elif bad == "wrong_day":
        snapshot["checked_at"] = snapshot["last_successful_check_at"] = WHEN.replace("-29", "-28")
    elif bad == "pending":
        snapshot["pending_queue"].append(new)
    elif bad == "receipt":
        current["capture_history"][0]["captured_at"] = "2026-12-29T01:10:00+00:00"
    elif bad == "landing":
        snapshot["document_observations"][new]["landing_page"] = old
    elif bad == "observation":
        snapshot["document_observations"][new]["last_seen_at"] = None
    elif bad == "wrong_scope":
        pair[1]["population_scope"] = "listed"
    elif bad == "drift":
        snapshot["resources"][page]["archived_sha256"] = "a" * 64
    elif bad == "wrong_version":
        batch["editions"][0]["originals"]["listed"] = "a" * 64
    elif bad == "same_id":
        current["capture_history"][0]["capture_id"] = current["capture_ids"][0] = prior["capture_ids"][0]
    elif bad == "absent_link":
        snapshot["discovered_documents"].remove(new)
    elif bad == "wrong_type":
        current["capture_history"][0]["content_type"] = "text/plain"
    elif bad == "wrong_source":
        prior["source_keys"] = ["asti-listed"]
    elif bad == "host":
        prior["resolved_url"] = "https://example.org/other"
    elif bad == "candidate":
        monkeypatch.setitem(q.PINS, "asti-applicants", (q.PINS["asti-applicants"][0], 2, "f" * 64))
    elif bad == "selected":
        pair[1]["reference_date"] = "2026-12-29"
    with pytest.raises(ValueError):
        q._inputs(*args)


@poppler
def test_shared_readback_failure_once_and_unrelated_pair_survives(monkeypatch, capsys):
    raw, records, seen = archive(monkeypatch)
    page, _, _ = urls_for("laquila", "applicant")
    raw[page] = b"invalid"
    old = auto_transform._verified_capture

    def read(store, entry):
        if entry["url"] == urls_for("benevento", "listed")[1]:
            print("sensitive provider message")
            raise SystemExit("sensitive provider failure")
        return old(store, entry)

    monkeypatch.setattr(auto_transform, "_verified_capture", read)
    records[q.STATE, "state.json"]["robots"]["asti"]["status"] = "partial"
    result = q.run(None)
    assert not q._complete(result) and result["measured"] == 3
    assert seen.count(page) == 1 and result["role_dates"]["roma"] == "same"
    for key in q._keys("laquila"):
        assert result["results"][key] == {"blocked": "page"}
    for key in q._keys("asti"):
        assert result["results"][key] == {"blocked": "index"}
    assert result["results"]["benevento-listed"] == {"blocked": "selected"}
    assert result["role_dates"]["benevento"] == "partial"
    assert "sensitive" not in json.dumps(result) and capsys.readouterr() == ("", "")


@pytest.mark.parametrize("bad", ["resolved_url", "resource_url", "content_type", "http_status", "captured_at", "capture_id",
                                   "byte_size", "sha256", "reference_date", "source_key", "receipt", "raw"])
def test_verify_readback_checks_every_receipt_field(monkeypatch, bad):
    archive(monkeypatch)
    entry = q.frozen_inputs()["asti-listed"][2]
    manifest, receipt, raw = auto_transform._verified_capture(None, entry)
    if bad == "receipt":
        receipt = dict(receipt, capture_id="wrong")
    elif bad == "raw":
        raw = raw[:-1] + b"!"
    else:
        manifest[bad] = "different"
    monkeypatch.setattr(auto_transform, "_verified_capture", lambda store, job: (manifest, receipt, raw))
    with pytest.raises(ValueError):
        q._read(None, entry)


def cases_for(monkeypatch, listed, applicants):
    cases = {}
    for key, title, day in zip(q._keys("asti"), (LABEL, WAIT), (listed, applicants), strict=True):
        label = title + (f" Aggiornato al {day}/12/2026" if day else "")
        _, urls, blobs, captured = case(monkeypatch, key, label=label, selected=pdf(title), candidate=pdf(title, first=300))
        cases[key] = (urls, blobs, captured)
    return cases


@poppler
@pytest.mark.parametrize("listed,applicants,expected", [
    (15, 16, "different"), (15, None, "listed_only"), (None, 15, "applicants_only"), (None, None, "neither"),
])
def test_role_comparison_never_copies_peer_day(monkeypatch, listed, applicants, expected):
    cases = cases_for(monkeypatch, listed, applicants)
    out = q._validate_group("asti", cases, q._group("asti", cases))
    assert out["role_dates"] == expected
    for key, day in zip(q._keys("asti"), (listed, applicants), strict=True):
        assert out["results"][key]["relation"] == ("later" if day else "no_document_day")
    if applicants:
        expected_signal = "label_only" if applicants == 15 else "label_changed"
        assert out["results"]["asti-applicants"]["original_signal"] == expected_signal


@poppler
def test_positioned_reader_disagreement_blocks_even_a_valid_label(monkeypatch):
    import recover_current_holds as second
    original = second._poppler

    def disagree(raw, n):
        output = original(raw, n)
        output[1].words[:] = [w for w in output[1].words if w["text"].lower() != "iscritte"]
        return output

    monkeypatch.setattr(second, "_poppler", disagree)
    result = measure(*case(monkeypatch, "asti-listed", label=LABEL + " Aggiornato al 15/12/2026"))
    assert result["relation"] == "reader_hold" and result["candidate"]["reader_holds"] == 1


@poppler
def test_isolated_worker_rereads_synthetic_pins_with_empty_environment(monkeypatch):
    cases = cases_for(monkeypatch, 15, 15)
    pins = {k: q.PINS[k] for k in cases}
    launch = subprocess.run
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "never_passed")

    def isolated(command, **kwargs):
        assert command == [sys.executable, "-I", q.__file__, "--read", "asti"]
        assert kwargs["env"] == {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        assert kwargs["stderr"] == subprocess.DEVNULL and kwargs["check"] is True
        # The production child accepts no pin overrides. Inject synthetic pins in this test interpreter only.
        bootstrap = (f"import sys; sys.path.insert(0, {str(Path(q.__file__).parent)!r}); "
                     f"import fiscal_pdf_dates as d; d.PINS.update({pins!r}); d._child('asti')")
        return launch(command[:2] + ["-c", bootstrap], **kwargs)

    monkeypatch.setattr(subprocess, "run", isolated)
    result = q.compare("asti", cases)
    assert result["role_dates"] == "same"
    for private in ("2026", "00000000300", "Aggiornato", HOST, "never_passed"):
        assert private not in json.dumps(result)


def test_production_worker_cannot_accept_unpinned_or_truncated_inputs():
    payload = json.dumps([["asti-listed", urls_for("asti", "listed"), [1, 5, 5], WHEN]]).encode()
    for data in (payload + b"\nx%PDF-%PDF-", payload + b"\nx", b"x" * 8193 + b"\n", b"[]\n"):
        done = subprocess.run([sys.executable, "-I", q.__file__, "--read", "asti"], input=data,
                              capture_output=True, timeout=10, env=q.SAFE_ENV)
        assert done.returncode == 1 and done.stdout == done.stderr == b""


@pytest.mark.parametrize("bad", ["key", "payload", "slot", "extra", "type", "pages", "selected", "role",
                                   "clock", "counters", "peer", "reader", "size"])
def test_worker_output_is_a_closed_projection(monkeypatch, bad):
    cases = cases_for(monkeypatch, 15, 15)
    numbers = {field: 0 for field in q._PAGES}
    numbers.update(pages=2, ambiguous_lines=0, status_lines=0)
    item = dict(selected=numbers.copy(), candidate=numbers, comparison="different_tokens", original_signal="label_only",
                label_reading="explicit", selected_reference="none", footer="not_applicable", evidence="label",
                relation="later", page_update="separate")
    result = dict(results={k: deepcopy(item) for k in cases}, role_dates="same")
    assert q._validate_group("asti", cases, result) == result
    slot = result["results"]["asti-listed"]
    if bad == "key":
        result["results"]["unreviewed"] = result["results"].pop("asti-listed")
    elif bad == "payload":
        result["data"] = "private"
    elif bad == "extra":
        slot["selected"]["rows"] = []
    elif bad == "slot":
        slot["relation"] = "approved"
    elif bad == "type":
        slot["candidate"]["empty"] = False
    elif bad == "pages":
        slot["candidate"]["pages"] = 181
    elif bad == "selected":
        slot["selected"]["pages"] = 3
    elif bad == "role":
        slot["candidate"]["other_titles"] = 1
    elif bad == "clock":
        slot["selected"]["clock_dates"] = 2
    elif bad == "counters":
        slot["candidate"]["status_lines"] = 1
    elif bad == "reader":
        slot["candidate"]["reader_holds"] = 1
    elif bad == "peer":
        result["role_dates"] = "partial"
    raw = json.dumps(result).encode() if bad != "size" else b" " * 4097
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=raw))
    with pytest.raises(ValueError):
        q.compare("asti", cases)


@pytest.mark.parametrize("bad", ["repo", "job", "ref", "event", "message", "repeat", "sha", "after",
                                   "event_ref", "event_repo", "missing", None])
def test_store_requires_exact_main_push_marker_and_job(monkeypatch, tmp_path, capsys, bad):
    from white_list_archive.storage import evidence

    path = tmp_path / "event.json"
    revision = "f" * 40
    env = dict(GITHUB_REPOSITORY=q.REPOSITORY, GITHUB_JOB="review-914", GITHUB_REF="refs/heads/main",
               GITHUB_EVENT_NAME="push", GITHUB_SHA=revision, GITHUB_EVENT_PATH=str(path))
    event = dict(repository=dict(full_name=q.REPOSITORY), ref=env["GITHUB_REF"], after=revision,
                 head_commit=dict(id=revision, message="test " + q.MARKER))
    if bad == "repo":
        env["GITHUB_REPOSITORY"] = "fork/archive"
    elif bad == "job":
        env["GITHUB_JOB"] = "build"
    elif bad == "ref":
        env["GITHUB_REF"] = "refs/heads/topic"
    elif bad == "event":
        env["GITHUB_EVENT_NAME"] = "pull_request"
    elif bad == "message":
        event["head_commit"]["message"] = "other" + q.MARKER
    elif bad == "repeat":
        event["head_commit"]["message"] += " " + q.MARKER
    elif bad == "sha":
        event["head_commit"]["id"] = "a" * 40
    elif bad == "after":
        event["after"] = "a" * 40
    elif bad == "event_ref":
        event["ref"] = "refs/heads/topic"
    elif bad == "event_repo":
        event["repository"]["full_name"] = "fork/archive"
    if bad != "missing":
        path.write_text(json.dumps(event))
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    opened = []

    def config():
        opened.append("called")
        print("private")
        raise RuntimeError("private")

    monkeypatch.setattr(evidence.StoreConfig, "from_env", config)
    assert q.main() == 1 and opened == ([] if bad else ["called"])
    out, err = capsys.readouterr()
    assert "private" not in out and err == ""
