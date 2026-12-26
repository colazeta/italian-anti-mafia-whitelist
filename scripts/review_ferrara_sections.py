"""No document or individual observation leaves the runner."""
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import urllib.request

import pdfplumber

URL = "https://prefettura.interno.gov.it/sites/default/files/0/2026-08/white-list-provinciali-elenco-imprese-iscritte-agg11112024_0.pdf"
SHA = "0d631e678b7f85bb84d265b09b8de6fcffa09cc4a49b84be37c6c1d7b9dcd6d9"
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
        for i,page in enumerate(pdf.pages,1):
            table, = page.extract_tables()
            for j,row in enumerate(table,1):
                cell = (row[0] or "").strip().upper()
                if cell.startswith("SEZIONE "):
                    code = re.match(r"SEZIONE\s+([IVXLCDM]+|[0-9]{1,2})\b", cell)
                    headers.append([i,j,code[1] if code else None])
    print("verified structural headings",json.dumps(headers))


if __name__ == "__main__":
    try:
        review()
    except Exception as exc:
        print("Evidence unavailable or unverified", type(exc).__name__, getattr(exc,"code",None))
        sys.exit(1)
