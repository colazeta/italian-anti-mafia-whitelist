"""One-off Pages verification for #808. Remove before merging."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen


def test_verified_capture():
    root = Path(__file__).resolve().parents[1]
    with TemporaryDirectory() as folder:
        work = Path(folder)
        (work / "scripts").mkdir()
        script = "scripts/authority_gap_table.py"
        shutil.copyfile(root / script, work / script)
        (work / "data/monitoring").mkdir(parents=True)
        for name in ("source_registry", "publication"):
            (work / "data" / name).symlink_to(root / "data" / name, target_is_directory=True)
        for name in ("catalog.csv", "monitoring/source_population_evidence.csv",
                     "monitoring/authority_gap_publication_snapshot.json",
                     "monitoring/authority_gap_2027_01_01.csv"):
            shutil.copyfile(root / "data" / name, work / "data" / name)
        command = [sys.executable, script, "--captured-on", "2027-01-02", "--write-snapshot"]
        for name, expected in {"presenze":"3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09","minime":"d1728cf4cb281845be50550e39a84df061f640f6b8e4455b3c90b7e1790adf7d","companies":"9979542168bc86255434b5813adc9afc1db81d6de8840666e505d1a68847f8fc"}.items():
            with urlopen("https://colazeta.github.io/italian-anti-mafia-whitelist/data/" + name + ".json", timeout=90) as response:
                with (work / name).open("wb") as stream:
                    shutil.copyfileobj(response, stream)
            digest = sha256((work / name).read_bytes()).hexdigest()
            assert digest == expected
            command.extend(["--" + name, name])
        subprocess.run(command, cwd=work, check=True, capture_output=True)
        for path, expected in {"data/catalog.csv":"d8b85c9ffb61f55547740938dbe3bee3c7fc48f3","data/monitoring/authority_gap_2027_01_02.csv":"49fdf91c2a12a831cf0b8dab45bab0b1f0960489","data/monitoring/authority_gap_publication_snapshot.json":"f8f93d9a3c2702a18e7e33806b9b01fe3cfb0953"}.items():
            actual = subprocess.check_output(["git", "hash-object", "--no-filters", str(work / path)], text=True).strip()
            assert actual == expected, path
