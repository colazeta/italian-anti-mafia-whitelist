"""Private, read-only comparison of four exact current Novara XLSX/PDF originals."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from hashlib import sha256
from io import BytesIO, StringIO
import json
import logging
from urllib.parse import urljoin

from depth_novara import _grid, _header, _LISTING, _APPLICATION, _date
from coverage_census import classify
from successor_review import link_clues, _visible_hub_node
from white_list_archive.storage.capture_catalogue import CaptureCatalogue
from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

HOST = "https://prefettura.interno.gov.it"
SOURCE = "novara-robot-discovery"
# Exact 28 December robot-state 82bd96a6e05a731057e0704d8095c5672abf5c04.
LANDING = (HOST + "/it/prefetture/novara/evidenza/white-list",
           "58570782-0fd7-4dab-b52f-f08e37864e4b",
           "27db97e543f99af855a29c5a497a98c3dff437f9961c789ed958d7e884669071",
           105006, "2026-12-28T13:34:59.139794+00:00", "text/html")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PINS = {
    "listed": {
        "xlsx": (HOST + "/sites/default/files/0/2026-12/imprese-iscritte-white-list_0.xlsx",
                 "540cfd51-a759-4dc2-b040-4a1f4a20a8e4",
                 "d3b2decb03a5ee578b380fed33dcea7820250669525557ff36ac17c2b92c260f",
                 36976, "2026-12-28T13:35:07.918416+00:00", XLSX),
        "pdf": (HOST + "/sites/default/files/0/2026-12/imprese-iscritte-white-list_0.pdf",
                "f3664a85-c3c6-4473-9c07-b8d03cb21be3",
                "5ba6b9647a14b24645fb74c15c6eba047615fc30315bca266723474b8a92ba4a",
                1072909, "2026-12-28T13:35:10.686720+00:00", "application/pdf"),
    },
    "applicant": {
        "xlsx": (HOST + "/sites/default/files/8/2026-12/richiesta_di_iscrizione_white_list.xlsx",
                 "53c274da-bd3d-4fee-a192-58a5731af4e5",
                 "34b7996473522dfddc9b7f5008a0817347720abe4c3ac6b24113f5dcbf351a92",
                 32566, "2026-12-28T13:35:01.801590+00:00", XLSX),
        "pdf": (HOST + "/sites/default/files/0/2026-12/richiesta_di_iscrizione_white_list_0.pdf",
                "fb6b10aa-b198-40ef-9b6d-90c45a8966a1",
                "7cc118452c932eff3b86c88e7f275dd999214ba455c89f0d03e301e98668a2a6",
                887985, "2026-12-28T13:35:04.752664+00:00", "application/pdf"),
    },
}


def require(ok):
    if not ok:
        raise ValueError("Unverified current Novara comparison")


def checked(raw, pin):
    require(type(raw) is bytes and 0 < len(raw) == pin[3] <= 2_000_000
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


def role_evidence(raw):
    """Both parsers must agree on exact current links; never use filename as role evidence."""
    require(0 < len(raw) <= 300_000)
    raw.decode("utf-8", errors="strict")
    from lxml import etree, html
    parser = html.HTMLParser(encoding="utf-8", no_network=True, recover=False, collect_ids=False)
    try:
        root = html.fromstring(raw, parser=parser)
        mode = "strict"
    except etree.XMLSyntaxError:
        root = html.fromstring(raw, parser=html.HTMLParser(encoding="utf-8", no_network=True, recover=True))
        mode = "recovered_diagnostic_only"
    require(not root.xpath("//base[@href]") and len(root.xpath("//a[@href]")) <= 10_000)
    reports = {}
    for role, formats in PINS.items():
        reports[role] = {}
        for fmt, pin in formats.items():
            url = pin[0]
            primary = link_clues(raw, LANDING[0], url, role, None, "novara")
            nodes = [a for a in root.xpath("//a[@href]") if urljoin(LANDING[0], a.get("href")) == url]
            def visible(node):
                return (_visible_hub_node(node) and not any(
                    isinstance(child.tag, str) and not _visible_hub_node(child)
                    and child.text_content().strip() for child in node.iterdescendants()))
            reports[role][fmt] = dict(primary_exact=primary["exact_links"],
                primary_matching=primary["matching_role_labels"],
                primary_conflicting=primary["conflicting_role_labels"],
                independent_exact=len(nodes), independent_visible=sum(visible(n) for n in nodes),
                independent_matching=sum(visible(n) and classify(
                    " ".join(" ".join(n.itertext()).split()).casefold(), "novara") == role for n in nodes))
    return dict(mode=mode, links=reports, certified=False)


def norm(value, *, date_cell=False):
    """Canonical whitespace and literal date presentation only, no identifier repair."""
    if value is None:
        return ""
    if date_cell and (parsed := _date(value)) is not None:
        return parsed.isoformat()
    if isinstance(value, datetime):
        return value.isoformat()
    return " ".join(str(value).split())


def row_key(row, fields, mapping):
    # Preserve all seven cells, including notes, secondary address and IDs;
    # normalize only explicit date fields; require the mapping itself.
    date_slots = {mapping[j] for j, field in enumerate(fields) if field.endswith("_date")}
    return (mapping, tuple(norm(v, date_cell=i in date_slots) for i, v in enumerate(row)))


def bound_rows(grids, role):
    """Counts physical rows and full seven-cell multisets under explicit headers."""
    fields = _LISTING if role == "listed" else _APPLICATION
    counts = Counter()
    keys = Counter()
    for rows, blocked in grids:
        mapping = None
        for i, row in enumerate(rows, 1):
            counts["physical_rows"] += 1
            require(counts["physical_rows"] <= 20_000)
            values = tuple(norm(v) for v in row)
            if sum(bool(v) for v in values) < 2:
                counts["empty_or_caption"] += 1
                continue
            if len(row) != 7:
                counts["other_width"] += 1
                mapping = None
                continue
            header = _header(values, fields)
            if header is not None:
                counts["verified_headers"] += 1
                mapping = None if i in blocked else header
                continue
            if mapping is None or i in blocked:
                counts["unbound_or_masked"] += 1
                continue
            if not all(values[mapping[k]] for k in (0, 1, 2)):
                counts["missing_identity_cells"] += 1
                continue
            keys[row_key(row, fields, mapping)] += 1
            counts["bound_rows"] += 1
    return keys, dict(counts)


def pdf_rows(raw):
    import pdfplumber
    grids = []
    with pdfplumber.open(BytesIO(raw)) as doc:
        require(0 < len(doc.pages) <= 120)
        rows_total = columns_total = 0
        for page in doc.pages:
            require(0 < page.width <= 5000 and 0 < page.height <= 5000)
            for table in page.find_tables():
                rows = table.extract()
                rows_total += len(rows)
                columns_total += sum(map(len, rows))
                require(rows_total <= 20_000 and columns_total <= 200_000)
                require(all(len(str(value or "")) <= 10_000 for row in rows for value in row))
                grids.append((rows, set()))
            page.close()
        pages = len(doc.pages)
    return grids, pages


def compare(role, spreadsheet, pdf):
    # Keep one reader's safe physical results if the other format or header
    # fails. Only their complete bounded comparison can produce matched rows.
    result = {"full_population_verified": False}
    xkeys = pkeys = None
    try:
        rows, masked, formulas, _ = _grid(spreadsheet, role, current=True)
        require(not any(len(str(value or "")) > 10_000 for row in rows for value in row))
        result.update(xlsx_physical_rows=len(rows), xlsx_formula_rows=len(formulas), xlsx_masked_rows=len(masked))
        try:
            xkeys, xmetric = bound_rows([(rows, masked | formulas)], role)
            result["xlsx"] = xmetric
        except Exception:
            result["xlsx_binding"] = "unverified"
    except Exception:
        result["xlsx_grid"] = "unverified"
    try:
        grids, pages = pdf_rows(pdf)
        result.update(pdf_pages=pages, pdf_tables=len(grids),
                      pdf_physical_rows=sum(len(rows) for rows, _ in grids))
        try:
            pkeys, pmetric = bound_rows(grids, role)
            result["pdf"] = pmetric
        except Exception:
            result["pdf_binding"] = "unverified"
    except Exception:
        result["pdf_grid"] = "unverified"
    if xkeys is None or pkeys is None:
        result["comparison"] = "unverified"
        return result
    common = xkeys & pkeys
    result.update(matching_full_rows=sum(common.values()),
                  xlsx_only_bound_rows=sum((xkeys-common).values()), pdf_only_bound_rows=sum((pkeys-common).values()),
                  all_bound_rows_agree=bool(xkeys and xkeys == pkeys),
                  no_unresolved_multicell_rows=not (
                      xmetric.get("unbound_or_masked", 0) or pmetric.get("unbound_or_masked", 0)
                      or xmetric.get("other_width", 0) or pmetric.get("other_width", 0)
                      or xmetric.get("missing_identity_cells", 0) or pmetric.get("missing_identity_cells", 0)))
    return result


def run(loader, progress=None):
    if progress is None:
        progress = {}
    progress["stage"] = "landing_receipt"
    landing, receipt = loader(LANDING)
    checked(landing, LANDING)
    progress["stage"] = "landing_links"
    try:
        links = role_evidence(landing)
    except Exception:
        links = {"mode":"unverified", "certified":False}
    originals, receipts = {}, {}
    for role, formats in PINS.items():
        originals[role], receipts[role] = {}, {}
        for fmt, pin in formats.items():
            progress["stage"] = role + "_" + fmt + "_receipt"
            raw, digest = loader(pin)
            originals[role][fmt] = checked(raw, pin)
            receipts[role][fmt] = dict(source_sha256=pin[2], catalogue_sha256=digest, observed_at=pin[4])
    result = dict(authority="novara", diagnostic_only=True, population_binding_approved=False,
                  official_edition_date_approved=False, publications=0,
                  landing_catalogue_sha256=receipt, landing_evidence=links, receipts=receipts, roles={})
    # Read all five exact receipts before screening either population.
    for role, files in originals.items():
        progress["stage"] = role + "_cross_format"
        try:
            result["roles"][role] = compare(role, files["xlsx"], files["pdf"])
        except Exception:
            result["roles"][role] = {"comparison":"unverified"}
    return result


def main():
    logging.disable(logging.CRITICAL)
    progress = {"stage":"store_setup"}
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            cfg = StoreConfig.from_env()
            store = EvidenceStore(client_for(cfg), cfg)
            result = run(lambda pin: load(store, pin), progress)
    except Exception:
        print(json.dumps(dict(authority="novara", diagnostic_only=True, status="blocked", publications=0, **progress)))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
