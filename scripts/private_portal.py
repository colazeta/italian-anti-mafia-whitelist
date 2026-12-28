"""Private WSGI entry point. Never run this service inside the Pages build."""
import base64
import gzip
import hashlib
import hmac
import html
import json
import mimetypes
import os
from pathlib import Path
import re
from wsgiref.util import FileWrapper

ROOT = Path(__file__).resolve().parents[1] / "public-site"
PIN = "476ae762f587f6bc6e29cc6d6ae8e08d124cafc2767afb6b8d5de4eb89c67fa9"
SIZE = 2652
HEADERS = [
    ("Cache-Control", "private, no-store, max-age=0"),
    ("Vary", "Authorization"),
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    ("X-Robots-Tag", "noindex, nofollow, noarchive"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
     "connect-src 'self' https://raw.githubusercontent.com; img-src 'self' data:; "
     "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"),
]


def read_series():
    path = Path(os.environ.get("WL_SERIES_FILE", "/etc/secrets/la-spezia.json.gz")).resolve()
    if path.is_relative_to(ROOT.resolve()):
        raise ValueError("Invalid source")
    with gzip.open(path, "rb") as stream:
        body = stream.read(SIZE + 1)
    if len(body) != SIZE or hashlib.sha256(body).hexdigest() != PIN:
        raise ValueError("Unverified receipt")
    return body


def table(body):
    data = json.loads(body)
    rows = data["domande"]
    if data["schema_version"] != 2 or len(rows) != 13:
        raise ValueError("Unexpected series")
    parts = ['''<!doctype html><html lang="it"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>La Spezia · Domande di iscrizione</title>
    <style>body{font:16px/1.5 system-ui;color:#162739;margin:4vw}a{color:#075b60}
    table{width:100%;border-collapse:collapse}td,th{padding:12px;text-align:left;border-bottom:1px solid #ccd8d9}
    th{background:#e8f4f2}section{overflow:auto}td:last-child{font-family:monospace}</style>
    <main><a href="/">← Registro nazionale</a><h1>La Spezia · 13 domande di iscrizione</h1>
    <p>Archivio di ricerca riservato · Osservazione del 26 dicembre 2026</p>
    <p>La domanda non attesta l’iscrizione. La colonna fiscale riproduce il testo della fonte.
    Verificare tipo e titolarità prima di collegare i dati economici.</p>
    <p><a download href="/research/la-spezia.json">Scarica i dati di ricerca (JSON)</a></p>
    <section><table><thead><tr><th>Denominazione</th><th>Data della domanda</th>
    <th>Codice fiscale / Partita IVA</th></tr></thead><tbody>''']
    for row in rows:
        parts.append("<tr>" + "".join("<td>" + html.escape(row[k]) + "</td>"
                     for k in ("denominazione", "data_domanda", "campo_originale")) + "</tr>")
    return ("".join(parts) + "</tbody></table></section></main></html>").encode()


def application(env, start):
    def respond(status, body=b"", kind="text/plain", extra=()):
        start(status, HEADERS + [("Content-Type", kind), ("Content-Length", str(len(body)))] + list(extra))
        return [b"" if env.get("REQUEST_METHOD") == "HEAD" else body]

    path = env.get("PATH_INFO", "")
    if path == "/healthz":
        return respond("200 OK", b"up")
    if env.get("wsgi.url_scheme") != "https" and env.get("REMOTE_ADDR") not in ("127.0.0.1", "::1"):
        return respond("403 Forbidden")
    key = os.environ.get("WL_ACCESS_KEY", "")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", key):
        return respond("503 Service Unavailable")
    expected = b"Basic " + base64.b64encode(("ricerca:" + key).encode())
    if not hmac.compare_digest(env.get("HTTP_AUTHORIZATION", "").encode(), expected):
        return respond("401 Unauthorized", extra=[("WWW-Authenticate", 'Basic realm="Ricerca White List"')])
    if env.get("REQUEST_METHOD") not in ("GET", "HEAD"):
        return respond("405 Method Not Allowed")
    if path in ("/research/la-spezia", "/research/la-spezia.json"):
        try:
            body = read_series()
            if path.endswith(".json"):
                return respond("200 OK", body, "application/json",
                               [("Content-Disposition", 'attachment; filename="la-spezia.json"')])
            return respond("200 OK", table(body), "text/html; charset=utf-8")
        except (OSError, EOFError, ValueError, KeyError, TypeError):
            return respond("503 Service Unavailable", b"Serie riservata non disponibile")
    name = "index.html" if path == "/" else path.removeprefix("/")
    if name not in {"index.html", "styles.css", "summary.js", "history.js", "electoral.js",
                    "robots.js", "companies.js", "app.js", "archivio-192.png", "archivio-512.png",
                    "manifest.webmanifest"} and not re.fullmatch(
            r"data/(?:(?:presenze|prefectures|registry)\.(?:json|csv)|"
            r"(?:site|robots|electoral|history|companies|minime)\.json)", name):
        return respond("404 Not Found")
    asset = (ROOT / name).resolve()
    if not asset.is_relative_to(ROOT.resolve()) or not asset.is_file() or asset.suffix == ".gz":
        return respond("404 Not Found")
    if name == "index.html":
        page = asset.read_text(encoding="utf-8").replace("</header>", '</header><a href="/research/la-spezia">Ricerca riservata · La Spezia</a>', 1)
        return respond("200 OK", page.encode(), "text/html; charset=utf-8")
    start("200 OK", HEADERS + [("Content-Type", mimetypes.guess_type(name)[0] or "application/octet-stream"),
                               ("Content-Length", str(asset.stat().st_size))])
    return [] if env["REQUEST_METHOD"] == "HEAD" else FileWrapper(asset.open("rb"))
