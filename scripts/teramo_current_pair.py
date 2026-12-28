"""Finite read-only review of the exact 28 December Teramo discovery pair."""
from contextlib import closing, redirect_stderr, redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
import json
import logging
from urllib.parse import urljoin

from coverage_census import classify
from successor_review import link_clues, document_clues, _visible_hub_node, _verona_labelled_margin_dates
from white_list_archive.acquisition.single_pdf_intake import TERAMO_CURRENT, profile_teramo_current
from white_list_archive.acquisition.late_november_pdf_preflight import scan_pdf
from white_list_archive.storage.capture_catalogue import CaptureCatalogue
from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

HOST = "https://prefettura.interno.gov.it"
SOURCE = "teramo-robot-discovery"
# Exact robot-state 7e1e65672697d4ff6f20585d880abe6c689f4689.
LANDING = (HOST + "/it/prefetture/teramo/evidenza/white-list",
           "8c8d5f63-d19f-458d-9daf-d4541358cb2e",
           "5ded56c7e1ad135c17431efa5b7c8c6c806db4f108c071ab84a7ce199962e411",
           115177, "2026-12-28T13:28:18.522936+00:00", "text/html")
PATHS = {
    "listed": ("/sites/default/files/83/2026-12/elenco-dei-fornitori_2.pdf",
               "8ed848da-66fa-417e-99c4-3e3421ce2c44", "2a800a24-05d5-4c1a-b19a-35b2146039bd",
               "2026-12-28T13:28:30.042938+00:00"),
    "applicant": ("/sites/default/files/83/2026-12/elenco-delle-imprese-richiedenti-l-iscriz-nelle-white-list_2.pdf",
                  "469716b3-01c6-4234-9654-12d870d93702", "12c1ed23-7a96-4799-858c-83e248f25aa0",
                  "2026-12-28T13:28:25.904142+00:00"),
}


def require(ok):
    if not ok:
        raise ValueError("Unverified current Teramo pair")


def pins(role):
    path, first_id, current_id, captured = PATHS[role]
    digest, size, first = TERAMO_CURRENT[role]
    return (HOST + path, first_id, digest, size, first, "application/pdf"), (
        HOST + path, current_id, digest, size, captured, "application/pdf")


def checked(raw, pin):
    require(type(raw) is bytes and 0 < len(raw) == pin[3] <= 3_000_000
            and sha256(raw).hexdigest() == pin[2])
    return raw


def load(store, pin):
    url, cid, digest, size, captured, mime = pin
    manifest, receipt = load_catalogued_capture(CaptureCatalogue(store), source_key=SOURCE, capture_id=cid)
    require(manifest["resource_url"] == manifest["resolved_url"] == url
            and manifest["sha256"] == digest and manifest["byte_size"] == size
            and manifest["captured_at"] == captured and manifest["http_status"] == 200
            and manifest["content_type"].split(";")[0].strip().lower() == mime
            and manifest.get("reference_date") is None)
    return checked(store.read_verified(manifest), pin), receipt["catalogue_record_sha256"]


def role_links(raw, evidence=None):
    if evidence is None:
        evidence = {}
    evidence["role_checks"] = {}
    from lxml import etree, html
    # Recovery is only a way to screen the exact archived originals; it
    # cannot certify the current role binding or establish an edition.
    require(0 < len(raw) <= 300_000)
    raw.decode("utf-8", errors="strict")
    strict = html.HTMLParser(encoding="utf-8", no_network=True, recover=False)
    try:
        root = html.fromstring(raw, parser=strict)
        evidence["independent_html"] = "parsed"
    except etree.XMLSyntaxError:
        # Fixed parser enum names/counts only, never raw HTML/error text.
        from collections import Counter
        evidence["strict_html_error_types"] = dict(Counter(e.type_name for e in strict.error_log))
        evidence["independent_html"] = "unverified"
        root = html.fromstring(raw, parser=html.HTMLParser(encoding="utf-8", no_network=True, recover=True))
        evidence["independent_html"] = "recovered_diagnostic_only"
    require(not root.xpath("//base[@href]") and len(root.xpath("//a[@href]")) <= 10_000)
    result = {}
    for role in PATHS:
        url = pins(role)[0][0]
        clue = link_clues(raw, LANDING[0], url, role, None, "teramo")
        matches = [a for a in root.xpath("//a[@href]") if urljoin(LANDING[0], a.get("href")) == url]
        def visible_label(node):
            return (_visible_hub_node(node) and not any(
                isinstance(child.tag, str) and not _visible_hub_node(child)
                and child.text_content().strip() for child in node.iterdescendants()))
        visible = sum(visible_label(node) for node in matches)
        role_agree = sum(visible_label(node) and
                         classify(" ".join(" ".join(node.itertext()).split()).casefold(), "teramo") == role
                         for node in matches)
        evidence["role_checks"][role] = dict(primary_exact=clue["exact_links"],
            primary_matching=clue["matching_role_labels"], primary_conflicting=clue["conflicting_role_labels"],
            independent_exact=len(matches), independent_visible=visible, independent_matching=role_agree)
        accepted = (clue["exact_links"] == clue["matching_role_labels"] == 1
                    and not clue["conflicting_role_labels"] and len(matches) == visible == role_agree == 1)
        result[role] = bool(accepted)
    return result


def margin_dates(raw):
    """Only explicit update labels from independent first/last-page margins."""
    import pdfplumber
    import pypdfium2
    from white_list_archive.acquisition.first_edition import _PDFIUM
    left, right = set(), set()
    with _PDFIUM, pdfplumber.open(BytesIO(raw)) as pdf, closing(pypdfium2.PdfDocument(raw)) as doc:
        require(1 <= len(pdf.pages) == len(doc) <= 120)
        for i in sorted({0, len(pdf.pages)-1, max(0,len(pdf.pages)-2)}):
            page = pdf.pages[i]
            with closing(doc[i]) as rendered, closing(rendered.get_textpage()) as txt:
                width, height = rendered.get_size()
                require(page.rotation == rendered.get_rotation() == 0
                        and tuple(page.bbox) == (0,0,page.width,page.height)
                        and 0 < width <= 5000 and 0 < height <= 5000
                        and abs(width-page.width) <= .25 and abs(height-page.height) <= .25
                        and 0 <= txt.count_chars() <= 250_000)
                for top,bottom in ((0,height/4),(height*.8,height)):
                    left.update(_verona_labelled_margin_dates(page.crop((0,top,page.width,bottom)).extract_text() or ""))
                    right.update(_verona_labelled_margin_dates(txt.get_text_bounded(0,height-bottom,width,height-top,errors="strict")))
            page.close()
    return dict(agreed_labelled_date_clues=sorted(left & right), labelled_dates_disagree=left != right)


def run(loader, progress=None):
    if progress is None:
        progress = {}
    progress["stage"] = "landing_receipt"
    landing, receipt = loader(LANDING)
    checked(landing, LANDING)
    progress["stage"] = "role_links"
    roles = role_links(landing, progress)
    require(roles == {"listed": True, "applicant": True})
    originals, receipts = {}, {}
    for role in PATHS:
        first_pin, current_pin = pins(role)
        progress["stage"] = role + "_first_receipt"
        old, old_receipt = loader(first_pin)
        progress["stage"] = role + "_current_receipt"
        new, new_receipt = loader(current_pin)
        progress["stage"] = role + "_exact_bytes"
        checked(old,first_pin)
        checked(new,current_pin)
        require(old == new and first_pin[4] < current_pin[4])
        originals[role] = new
        receipts[role] = dict(source_sha256=current_pin[2], first_observed_at=first_pin[4],
                              observed_at=current_pin[4], first_catalogue_sha256=old_receipt,
                              current_catalogue_sha256=new_receipt)
    # Both current populations and their first exact original must have been
    # read back before either document is screened.
    result = dict(authority="teramo", diagnostic_only=True, edition_approved=False,
                  status_approved=False, publications=0,
                  both_current_roles_verified=progress.get("independent_html") == "parsed",
                  both_current_role_links_agree=True,
                  landing_role_evidence={k: progress[k] for k in
                      ("independent_html", "strict_html_error_types", "role_checks") if k in progress},
                  landing_catalogue_sha256=receipt, roles={})
    for role, raw in originals.items():
        pin = pins(role)[1]
        progress["stage"] = role + "_physical_census"
        heading = document_clues(raw, PATHS[role][0], role, None)
        require(not heading["conflicting_heading_role"])
        entry = dict(receipts[role], heading=heading, physical=scan_pdf(raw, "teramo", role))
        try:
            entry["independent_full_cell_screen"] = profile_teramo_current(role, raw, pin[2], pin[3], pins(role)[0][4])
        except Exception:
            entry["independent_full_cell_screen"] = {"status": "unverified"}
        try:
            entry["independent_update_date_clues"] = margin_dates(raw)
        except Exception:
            entry["independent_update_date_clues"] = {"status": "unverified"}
        result["roles"][role] = entry
    return result


def main():
    logging.disable(logging.CRITICAL)
    progress = {"stage": "store_setup"}
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            cfg = StoreConfig.from_env()
            store = EvidenceStore(client_for(cfg), cfg)
            result = run(lambda pin: load(store, pin), progress)
    except Exception:
        print(json.dumps(dict(authority="teramo", status="blocked", diagnostic_only=True,
                              publications=0, **progress)))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
