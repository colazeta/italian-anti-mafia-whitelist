"""No document or individual observation leaves the runner."""

import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

import pdfplumber
from white_list_archive.parsers.ferrara_tables import parse_ferrara_ordinary

from white_list_archive.semantic.ferrara_sections import (
    HEADINGS,
    KEY,
    REFERENCE,
    SHA,
    section_link,
    verify_links,
)

URL = "https://prefettura.interno.gov.it/sites/default/files/0/2026-08/white-list-provinciali-elenco-imprese-iscritte-agg11112024_0.pdf"

SIZE = 1344441


def original():
    if len(sys.argv) == 2:
        body = Path(sys.argv[1]).read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=60) as response:
            body = response.read(SIZE + 1)
    if len(body) != SIZE or hashlib.sha256(body).hexdigest() != SHA:
        raise ValueError("Unverified PDF")
    return body


def review():
    body = original()
    headers = []
    with pdfplumber.open(io.BytesIO(body)) as pdf:
        page=pdf.pages[74]
        layout, = page.find_tables()
        title, = page.search(r"(?i)\bSEZIONE\s+X\b")
        print("Heading bounds",round(title["top"]),round(title["bottom"]),"table geometry",[
              [j+1,round(box.bbox[1]),round(box.bbox[3]),bool(row[3] and row[5] and re.search(r"\d",row[3])),
               any("SEZIONE" in (v or "").upper() for v in row)]
              for j,(box,row) in enumerate(zip(layout.rows,layout.extract(), strict=True))])
        if title['top'] >= layout.bbox[1]:
            raise ValueError('Check boundary against header')
        for i, page in enumerate(pdf.pages, 1):
            (layout,) = page.find_tables()
            table = layout.extract()
            if i == 75:
                title = page.search(r"(?i)\bSEZIONE\s+X\b")
                if len(title) != 1 or len(table) != 10 or title[0]["top"] <= layout.bbox[3]:
                    raise ValueError("Unverified detached title")
                tail=page.crop((0,title[0]["bottom"],page.width,page.height)).extract_text()
                if re.search(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{11}",tail):
                    raise ValueError("Possible rows outside the table")
                headers.append([i, len(table)+1, "X"])
            for j, row in enumerate(table, 1):
                cell = (row[0] or "").strip().upper()
                if cell.startswith("SEZIONE "):
                    code = re.match(r"SEZIONE\s+([IVXLCDM]+|[0-9]{1,2})\b", cell)
                    headers.append([i, j, code[1] if code else None])
    if tuple(map(tuple, headers)) != HEADINGS:
        raise ValueError("Section sequence mismatch")
    # Independently validate the start pages from text outside the table parser.
    text = subprocess.run(
        ["pdftotext", "-layout", "-", "-"], input=body, capture_output=True, check=True
    )
    titles = [
        (i, m[1])
        for i, page in enumerate(text.stdout.decode().upper().split("\f"), 1)
        for m in re.finditer(r"(?m)^\s*SEZIONE\s+([IVXLCDM]+)\b", page)
    ]
    print("Independent section starts", json.dumps(titles))
    if titles != [(p, code) for p, _, code in HEADINGS]:
        raise ValueError("Independent header mismatch")
    cfg = {
        "authority_key": "ferrara",
        "authority_name": "Prefettura di Ferrara",
        "source_key": KEY,
        "reference_date": REFERENCE,
        "sha256": SHA,
        "source_page_url": "",
        "resource_url": URL,
        "population_scope": "listed",
        "register_key": "ferrara-ordinary",
        "register_name": "White List ordinaria",
        "parser": KEY,
    }
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / "source.pdf"
        source.write_bytes(body)
        batch = parse_ferrara_ordinary(source, cfg)
    edges = [section_link(dict(r, capture_sha256=SHA)) for r in batch.records]
    audit = verify_links(edges)
    print("Verified Ferrara coverage", json.dumps(audit, sort_keys=True))


if __name__ == "__main__":
    try:
        review()
    except Exception as exc:  # noqa: BLE001 - prevent parser messages leaking source cells
        print(
            "Evidence unavailable or unverified",
            type(exc).__name__,
            getattr(exc, "code", None),
        )
        sys.exit(1)        for i, page in enumerate(pdf.pages, 1):
            (layout,) = page.find_tables()
            table = layout.extract()
            if i == 75:
                title = page.search(r"(?i)\bSEZIONE\s+X\b")
                first = next(
                    j
                    for j, r in enumerate(table)
                    if r[3] and r[5] and re.search(r"\d", r[3])
                )
                before = (
                    len(title) == 1 and title[0]["bottom"] < layout.rows[first].bbox[1]
                )
                print("Detached section X heading before data", len(title), before)
                if not before:
                    raise ValueError("Unverified page boundary")
                headers.append([i, 0, "X"])
            for j, row in enumerate(table, 1):
                cell = (row[0] or "").strip().upper()
                if cell.startswith("SEZIONE "):
                    code = re.match(r"SEZIONE\s+([IVXLCDM]+|[0-9]{1,2})\b", cell)
                    headers.append([i, j, code[1] if code else None])
    if tuple(map(tuple, headers)) != HEADINGS:
        raise ValueError("Section sequence mismatch")
    # Independently validate the start pages from text outside the table parser.
    text = subprocess.run(
        ["pdftotext", "-layout", "-", "-"], input=body, capture_output=True, check=True
    )
    titles = [
        (i, m[1])
        for i, page in enumerate(text.stdout.decode().upper().split("\f"), 1)
        for m in re.finditer(r"(?m)^\s*SEZIONE\s+([IVXLCDM]+)\b", page)
    ]
    print("Independent section starts", json.dumps(titles))
    if titles != [(p, code) for p, _, code in HEADINGS]:
        raise ValueError("Independent header mismatch")
    cfg = {
        "authority_key": "ferrara",
        "authority_name": "Prefettura di Ferrara",
        "source_key": KEY,
        "reference_date": REFERENCE,
        "sha256": SHA,
        "source_page_url": "",
        "resource_url": URL,
        "population_scope": "listed",
        "register_key": "ferrara-ordinary",
        "register_name": "White List ordinaria",
        "parser": KEY,
    }
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / "source.pdf"
        source.write_bytes(body)
        batch = parse_ferrara_ordinary(source, cfg)
    edges = [section_link(dict(r, capture_sha256=SHA)) for r in batch.records]
    audit = verify_links(edges)
    print("Verified Ferrara coverage", json.dumps(audit, sort_keys=True))


if __name__ == "__main__":
    try:
        review()
    except Exception as exc:  # noqa: BLE001 - prevent parser messages leaking source cells
        print(
            "Evidence unavailable or unverified",
            type(exc).__name__,
            getattr(exc, "code", None),
        )
        sys.exit(1)
