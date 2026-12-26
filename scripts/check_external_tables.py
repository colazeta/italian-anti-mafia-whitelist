"""Private, read-only survey. Never import these tables into a public release."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
from http.client import HTTPSConnection
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
import time
from urllib.parse import urljoin, urlsplit


LANDING = "https://prefettura.interno.gov.it/it/prefetture/{}/evidenza/white-list"
# Pins of the two reviewed edit links, without fragments. Do not follow arbitrary Sheets links.
SHEETS = ("36c3b72c0d3004eed827ceb5880d59a8d753bbcd3f6adb7241831e3e9059e3b4",
          "fb9aa347bf3ea98b1d28c683e1e2e6eaf20a09252025c5a4566894338cf5d1b9")
VA = "https://prefetturavareseit.serversicuro.it/whitelist/"
SA = "https://www.utgsa.it/whitelist/"
ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X")
LIMIT = 8 * 1024 * 1024


def _check(condition):
    if not condition:
        raise ValueError()


def _hash(raw):
    return sha256(raw).hexdigest()


def _normal(value):
    return "".join((value or "").split())


def _tree(raw):
    from lxml import html

    return html.fromstring(raw.decode("utf-8-sig"), parser=html.HTMLParser(no_network=True))


def _links(url, raw):
    return {urljoin(url, link).split("#")[0] for link in _tree(raw).xpath("//a/@href")}


class Table(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        if tag in ("td", "th"):
            _check(self.cell is None)
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.rows[-1].append(_normal("".join(self.cell)))
            self.cell = None


def _grid(raw, width):
    reader = Table()
    reader.feed(raw.decode("utf-8-sig"))
    reader.close()
    table, = _tree(raw).xpath("//table")
    rows = [[_normal(cell.text_content()) for cell in row.xpath("./th|./td")] for row in table.xpath(".//tr")]
    _check(rows == reader.rows and len(rows) >= 2 and all(len(r) == width for r in rows))
    return rows


def _sondrio(get, landing):
    links = _links(landing, get(landing))
    results = []
    for i, pin in enumerate(SHEETS):
        target, = [url for url in links if _hash(url.encode()) == pin]
        root, gid = target.split("/edit?gid=")
        _check(gid.isascii() and gid.isdecimal())
        raw = get(root + "/gviz/tq?tqx=out:html&gid=" + gid)
        header, *rows = _grid(raw, (30, 40)[i])
        title = ("elencoimpreserichiedentiaccessowhitelistprefetturasondrio",
                 "elencoditteiscritteallawhitelistdellaprefetturadisondrio")[i]
        _check(title in header[1].casefold() and header[1].casefold().endswith("ragionesociale"))
        _check(header[2].casefold() == "sedelegale" and header[4-i].casefold() == "codicefiscale/partitaiva")
        _check(header[5].casefold() == ("datapresentazioneistanza", "datascadenza")[i])
        _check(not i or header[4].casefold() == "datarichiestaiscrizione/rinnovo")
        _check(all(any(r[1:8]) for r in rows))
        results.append(rows)
    return results


def _section(raw, number):
    import fitz
    import pdfplumber

    table = []
    header = ["numero", "Ragionesociale", "SedeLegale", "SedeSecondaria",
              "Cod.fisc", "iscrizione", "scadenza", "iscrizione"]
    with fitz.open(stream=raw, filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
        _check(1 <= len(doc) == len(other.pages) <= 100)
        for i, page in enumerate(other.pages):
            a, = page.find_tables()
            b, = doc[i].find_tables().tables
            text = doc[i].get_text(clip=fitz.Rect(0, 0, page.width, a.bbox[1]))
            _check("provincia di Varese" in text and f"Sezione {ROMAN[number-1]} -" in text)
            for j, (one, two) in enumerate(zip(a.extract(), b.extract(), strict=True)):
                u, v = list(map(_normal, one)), list(map(_normal, two))
                _check(len(u) == len(v) == 8)
                if j == 0:
                    _check(u == v == header)
                else:
                    # Keep differences in quarantine. Repeated downloads must agree in BOTH readers.
                    table.append((u, v))
            page.close()
    _check(bool(table))
    return table


def _varese(get, landing):
    url = VA + "wl_consulta.php"
    _check(url in _links(landing, get(landing)))
    index = get(url)
    links = _links(url, index)
    sections = [VA + f"wl_sezioniPdf.php?sez={i}" for i in range(1, 11)]
    _check({u for u in links if "wl_sezioniPdf.php" in u} == set(sections))
    notice = "serviziomomentaneamentesospeso" in _normal(_tree(index).text_content()).casefold()
    return notice, [_section(get(u, pdf=True), i) for i, u in enumerate(sections, 1)]


def _salerno_table(raw, applicants):
    header, *rows = _grid(raw, 7)
    expected = (["P.IVAoCod.Fisc.", "Ragionesociale", "Sedelegale", "Sedesecondaria",
                 "Dataprimaistanza", "Statoattuale", "Attività"] if applicants else
                ["Ragionesociale", "Sedelegale", "Sedesecondaria", "P.IVAoCod.Fisc.",
                 "Dataiscrizione", "Datascadenza", "InAgg."])
    _check(header == expected)
    n, = re.findall(r"elenco\s+contiene\s+(\d+)\s+righe", _tree(raw).text_content(), re.I)
    return int(n), rows


def _salerno(get, landing):
    first, index = SA + "elencorichiedenti.php", SA + "elencosettori.php"
    _check({first, index} <= _links(landing, get(landing)))
    links = _links(index, get(index))
    sectors = [SA + f"elencoditteiscritte.php?action=getfirms&settore={i}" for i in range(3, 13)]
    _check({u for u in links if "elencoditteiscritte.php" in u} == set(sectors))
    raw = get(first)
    total, rows = _salerno_table(raw, True)
    pages = (total + 39) // 40
    _check(2 <= pages <= 60 and len(rows) == 40)
    expected = [first + f"?action=getfirms&page={i}" for i in range(1, pages + 1)]
    _check({u for u in _links(first, raw) if "page=" in u} == set(expected))
    seen = {tuple(map(tuple, rows))}
    for i, url in enumerate(expected[1:], 2):
        data = get(url)
        n, page = _salerno_table(data, True)
        _check(n == total and len(page) == min(40, total - len(rows)))
        _check({u for u in _links(first, data) if "page=" in u} == set(expected))
        fingerprint = tuple(map(tuple, page))
        _check(fingerprint not in seen)
        seen.add(fingerprint)
        rows.extend(page)
    _check(len(rows) == total)
    for url in sectors:
        count, section = _salerno_table(get(url), False)
        _check(count == len(section))
        # Never combine sectors into a count of firms.
    _check(_salerno_table(get(first), True) == (total, rows[:40]))
    _check(_salerno_table(get(expected[-1]), True) == (total, rows[(pages-1)*40:]))
    _check({u for u in _links(index, get(index)) if "elencoditteiscritte.php" in u} == set(sectors))
    return pages


def survey(key, get):
    landing = LANDING.format(key)
    if key == "salerno":
        return {"applicant_pages": _salerno(get, landing), "sectors": 10}
    read = {"sondrio": _sondrio, "varese": _varese}[key]
    first = read(get, landing)
    second = read(get, landing)
    _check(first == second)
    if key == "sondrio":
        return {"distinct_role_tables": len(first),
                "outside_header": any(r[0] or any(r[8:]) for grid in first for r in grid)}
    notice, sections = first
    return {"sections": len(sections), "suspension_notice": notice,
            "reader_disagreement": any(a != b for section in sections for a, b in section)}


def _download(url, pdf):
    # All callers construct literal endpoint paths. No redirects, cookies or credentials.
    address = urlsplit(url)
    _check(address.scheme == "https" and address.netloc in {
        "prefettura.interno.gov.it", "docs.google.com",
        "prefetturavareseit.serversicuro.it", "www.utgsa.it"})
    conn = HTTPSConnection(address.netloc, timeout=30)
    try:
        conn.request("GET", address.path + ("?" + address.query if address.query else ""),
                     headers={"User-Agent": "Italian-White-List-Archive/1.0"})
        response = conn.getresponse()
        _check(response.status == 200 and not response.getheader("Content-Encoding"))
        _check(response.headers.get_content_type() == ("application/pdf" if pdf else "text/html"))
        data = response.read(LIMIT + 1)
        _check(0 < len(data) <= LIMIT)
        if response.getheader("Content-Length"):
            _check(len(data) == int(response.getheader("Content-Length")))
        return data
    finally:
        conn.close()


def _read(path, limit):
    _check(not path.is_symlink() and path.is_file())
    with path.open("rb") as file:
        raw = file.read(limit + 1)
    _check(0 < len(raw) <= limit)
    return raw


def _save(path, raw):
    with path.open("xb") as file:
        file.write(raw)
    _check(_read(path, LIMIT) == raw)


def _run(key, folder, receipt):
    manifest = folder / "manifest.json"
    if receipt is None:
        folder.mkdir(mode=0o700)
        entries = []
    else:
        raw = _read(manifest, 65536)
        _check(_hash(raw) == receipt)
        doc = json.loads(raw)
        _check(doc["authority"] == key and doc["schema"] == 1)
        entries = doc["entries"]
    offset = total = 0
    start = time.monotonic()

    def get(url, pdf=False):
        nonlocal offset, total
        _check(offset < {"sondrio": 6, "varese": 24, "salerno": 75}[key])
        path = folder / f"{offset:03d}.bin"
        if receipt is None:
            _check(time.monotonic() - start < 900)
            if offset:
                time.sleep(1)
            raw = _download(url, pdf)
            _save(path, raw)
        else:
            raw = _read(path, LIMIT)
        total += len(raw)
        _check(total <= 128 * 1024 * 1024)
        checks = {"url_sha256": _hash(url.encode()), "sha256": _hash(raw),
                  "bytes": len(raw), "pdf": pdf}
        if receipt is None:
            entries.append({**checks, "utc": datetime.now(timezone.utc).isoformat()})
        else:
            entry = entries[offset]
            _check(all(entry[k] == v for k, v in checks.items()))
        offset += 1
        return raw

    result = survey(key, get)
    _check(offset == len(entries))
    if receipt is None:
        raw = json.dumps({"schema": 1, "authority": key, "entries": entries}, sort_keys=True).encode()
        _save(manifest, raw)
        receipt = _hash(raw)
    return {"authority": key, "receipt": receipt, "files": offset, "status": "diagnostic_only", **result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("authority", choices=("sondrio", "varese", "salerno"))
    parser.add_argument("folder", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--acquire", action="store_true", help="Collect into a new private directory")
    mode.add_argument("--replay", metavar="RECEIPT", help="Verify a saved receipt offline")
    args = parser.parse_args(argv)
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            result = _run(args.authority, args.folder, args.replay)
    except Exception:
        print(json.dumps({"authority": args.authority, "status": "unverified"}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
