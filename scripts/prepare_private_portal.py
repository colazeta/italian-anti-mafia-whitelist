"""Populate the private service's disposable checkout with public data only."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from urllib.request import urlopen

PUBLIC = "https://colazeta.github.io/italian-anti-mafia-whitelist/data/"
FILES = ("site.json", "history.json", "prefectures.csv", "prefectures.json",
         "registry.csv", "registry.json", "presenze.csv", "presenze.json",
         "minime.json", "companies.json", "robots.json", "electoral.json")


def main():
    target = Path(__file__).resolve().parents[1] / "public-site/data"
    pins = json.loads((target.parents[1] / "data/publication/public_snapshot.json").read_text())["files"]
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target) as tmp:
        for name in FILES:
            path = Path(tmp) / name
            with urlopen(PUBLIC + name, timeout=120) as response, path.open("wb") as stream:
                if response.url != PUBLIC + name:
                    raise ValueError("Unexpected destination")
                shutil.copyfileobj(response, stream)
            with path.open("rb") as stream:
                if name in pins:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != pins[name]["sha256"]:
                        raise ValueError("Public edition changed")
                    stream.seek(0)
                if not stream.peek(64).strip() or stream.peek(64).lstrip().startswith(b"<"):
                    raise ValueError("Unexpected asset")
        for name in FILES:
            (Path(tmp) / name).replace(target / name)


if __name__ == "__main__":
    main()
