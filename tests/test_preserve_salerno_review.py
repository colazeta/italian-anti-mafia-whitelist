"""Synthetic fixtures for the protected Salerno acquisition; no real records."""
from collections import Counter
from hashlib import sha256
from html import escape
from pathlib import Path
import sys
from types import SimpleNamespace
from uuid import uuid4

import pytest


@pytest.fixture
def capture(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import preserve_salerno_review as m
    monkeypatch.setattr(m.tables.time, "sleep", lambda _: None)
    return m


def links(*urls):
    return "".join(f'<a href="{escape(url)}">link</a>' for url in urls).encode()


def table(rows):
    return ("<table>" + "".join("<tr>" + "".join(f"<td>{escape(c)}</td>" for c in row) + "</tr>"
                                for row in rows) + "</table>").encode()


@pytest.fixture
def sample(capture, monkeypatch):
    m = capture
    page_urls = [m.FIRST + f"?action=getfirms&page={i}" for i in (1, 2)]
    sectors = sorted(m.SECTORS)
    pages = {m.LANDING: links(m.FIRST, m.INDEX), m.INDEX: links(*sectors)}
    listed = ["Ragione sociale", "Sede legale", "Sede secondaria", "P.IVA o Cod. Fisc.",
              "Data iscrizione", "Data scadenza", "In Agg."]
    applicant = [listed[3], *listed[:3], "Data prima istanza", "Stato attuale", "Attività"]
    rows = [[f"PRIVATE-{i}"] * 7 for i in range(41)]
    for url in sectors:
        pages[url] = b"elenco contiene 1 righe" + table([listed, rows[0]])
    pages[m.FIRST] = b"elenco contiene 41 righe" + table([applicant, *rows[:40]]) + links(*page_urls)
    pages[page_urls[-1]] = b"elenco contiene 41 righe" + table([applicant, rows[-1]]) + links(*page_urls)

    class Store:
        def __init__(self):
            self.objects = {}
            self.corrupt = False

        def read_verified(self, manifest):
            data = self.objects[manifest["capture_id"]]
            return data + b"!" if self.corrupt else data

    store = Store()

    def archive(**kw):
        raw = kw["data"]
        cid = str(uuid4())
        mfest = dict(capture_id=cid, source_key=kw["source_key"], resource_url=kw["resource_url"],
                     captured_at=kw["captured_at"].isoformat(), reference_date=kw["reference_date"],
                     sha256=sha256(raw).hexdigest(), byte_size=len(raw))
        store.objects[cid] = raw
        return SimpleNamespace(manifest=mfest,
                               catalogue_receipt={"catalogue_record_sha256": sha256(cid.encode()).hexdigest()})

    class Catalogue:
        def __init__(self, source):
            assert source is store

        def verify_receipt(self, manifest, receipt):
            assert manifest["capture_id"] in store.objects
            assert receipt["catalogue_record_sha256"] == sha256(manifest["capture_id"].encode()).hexdigest()

    monkeypatch.setattr(m, "archive_payload", archive)
    monkeypatch.setattr(m, "CaptureCatalogue", Catalogue)
    return pages, page_urls, store


def test_independent_receipts_and_archive_replay(capture, sample, monkeypatch, tmp_path):
    pages, _, store = sample
    monkeypatch.setattr(capture.tables, "_download", lambda url, pdf: pages[url])
    ledger = []
    result = capture.preserve(store, tmp_path, ledger)
    assert result["archive_readback_verified"] and result["matching_bytes"]
    assert result["complete_role_pairs"] and not result["approved"]
    assert result["reference_date"] is None and result["publications"] == 0
    assert len(ledger) == len(store.objects) == 2 * result["discovery_files"]
    assert all(x["source_key"] == capture.DISCOVERY for x in ledger if x["pass"] == "discovery")
    assert all(x["source_key"] == capture.KEYS[x["role"]]
               for x in ledger if x["pass"] == "series" and x["role"] in capture.KEYS)
    assert all("resource_url" not in x and "PRIVATE" not in str(x) for x in ledger)
    assert len({x["capture_id"] for x in ledger}) == len(ledger)


def test_different_wrapper_is_distinct_unbound_discovery(capture, sample, monkeypatch, tmp_path):
    pages, urls, store = sample
    calls = Counter()

    def download(url, pdf):
        calls[url] += 1
        raw = pages[url]
        # The second independently downloaded version has the same grid but
        # different bytes on both reads. It may not inherit the source binding.
        return raw + b"<!-- different wrapper -->" if url == urls[-1] and calls[url] > 2 else raw

    monkeypatch.setattr(capture.tables, "_download", download)
    ledger = []
    result = capture.preserve(store, tmp_path, ledger)
    assert result["same_layout"] and not result["matching_bytes"]
    assert not result["complete_role_pairs"] and result["different_members"] == 2
    assert result["required_role_members"] - result["paired_role_members"] == 2
    altered = [x for x in ledger if x["pass"] == "series" and
               x["url_sha256"] == sha256(urls[-1].encode()).hexdigest()]
    assert len(altered) == 2 and all(x["source_key"] == capture.DISCOVERY for x in altered)
    assert result["publications"] == 0


def test_archive_mismatch_stops_before_series(capture, sample, monkeypatch, tmp_path):
    pages, _, store = sample
    store.corrupt = True
    monkeypatch.setattr(capture.tables, "_download", lambda url, pdf: pages[url])
    ledger = []
    with pytest.raises(ValueError):
        capture.preserve(store, tmp_path, ledger)
    assert ledger and all(x["pass"] == "discovery" for x in ledger)


def test_role_boundary(capture):
    assert capture.role(capture.FIRST) == "applicant"
    assert capture.role(capture.INDEX) == "discovery"
    assert capture.role(capture.tables.SA + "elencoditteiscritte.php?action=getfirms&settore=12") == "listed"
    for url in ("https://example.invalid/", capture.FIRST + "?action=getfirms&page=61",
                capture.tables.SA + "elencoditteiscritte.php?action=getfirms&settore=13",
                capture.FIRST + "?action=getfirms&page=2&extra=1"):
        with pytest.raises(ValueError):
            capture.role(url)
