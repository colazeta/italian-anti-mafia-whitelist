"""Launch the private viewer from a pinned, public application revision."""
import base64
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen


BASE = "https://raw.githubusercontent.com/colazeta/italian-anti-mafia-whitelist/47ad9956230004138c2e248622d0b94ac69e050f/"
VIEWER = "https://raw.githubusercontent.com/colazeta/italian-anti-mafia-whitelist/52fa782b8448b5c6599bb148eaf0ec13f270f38b/"
ASSETS = ("index.html", "styles.css", "summary.js", "robots.js", "app.js",
          "history.js", "electoral.js", "companies.js", "archivio-192.png",
          "archivio-512.png", "manifest.webmanifest")


def get(name):
    for attempt in range(3):
        try:
            return download(name)
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 + attempt)


def download(name):
    path = Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    url = (VIEWER if name == "scripts/private_portal.py" else BASE) + name
    with urlopen(url, timeout=60) as response:
        if response.url != url:
            raise ValueError("Unexpected origin")
        path.write_bytes(response.read())


def main():
    os.umask(0o077)
    root = Path(tempfile.mkdtemp(prefix="wl-"))
    os.chdir(root)
    series = os.environ.pop("WL_SERIES_GZIP_B64", "")
    password = os.environ.pop("WL_ACCESS_KEY")
    print("Installing application server", flush=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-cache-dir",
                    "--only-binary=:all:", "gunicorn>=23,<27"], check=True)
    print("Retrieving pinned assets", flush=True)
    files = ["public-site/" + name for name in ASSETS]
    files.extend(["scripts/private_portal.py", "scripts/prepare_private_portal.py",
                  "data/publication/public_snapshot.json"])
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(get, files))
    sys.path.insert(0, str(root))
    from scripts import private_portal as portal, prepare_private_portal
    print("Preparing approved national files", flush=True)
    for attempt in range(3):
        try:
            prepare_private_portal.main()
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(3)
    print("Checking protected series", flush=True)
    os.environ["WL_ACCESS_KEY"] = password
    path = root / "research.gz"
    os.environ["WL_SERIES_FILE"] = str(path)
    if series:
        path.write_bytes(base64.b64decode(series, validate=True))
        portal.table(portal.read_series())
    check(portal, password, bool(series))
    print("Starting gateway", flush=True)
    os.execl(sys.executable, sys.executable, "-m", "gunicorn", "--bind",
             "0.0.0.0:" + os.environ["PORT"], "--forwarded-allow-ips=*",
             "--threads=4", "--timeout=120", "scripts.private_portal:application")


def check(portal, password, mounted):
    auth = "Basic " + base64.b64encode(("ricerca:" + password).encode()).decode()
    for path in ("/", "/data/registry.csv", "/research/la-spezia", "/research/la-spezia.json"):
        for logged_in in (False, True):
            env = {"wsgi.url_scheme": "https", "REQUEST_METHOD": "HEAD", "PATH_INFO": path}
            if logged_in:
                env["HTTP_AUTHORIZATION"] = auth
            status = []
            portal.application(env, lambda code, headers: status.append(code[:3]))
            expected = "503" if path.startswith("/research/") and not mounted else "200"
            if status != [expected if logged_in else "401"]:
                raise RuntimeError("Private access check failed")
    print("Private route checks passed. Verified series mounted:", mounted, flush=True)


if __name__ == "__main__":
    main()
