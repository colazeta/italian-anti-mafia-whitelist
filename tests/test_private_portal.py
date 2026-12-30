import base64
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("private_portal", Path(__file__).parents[1] / "scripts/private_portal.py")
portal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(portal)
launcher_spec = importlib.util.spec_from_file_location(
    "start_private_image", Path(__file__).parents[1] / "scripts/start_private_image.py"
)
launcher = importlib.util.module_from_spec(launcher_spec)
launcher_spec.loader.exec_module(launcher)


class PrivatePortal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        root = base / "site"
        root.mkdir()
        (root / "index.html").write_text("<header></header>")
        (root / "data").mkdir()
        (root / "data/registry.csv").write_text("private")
        self.series = base / "series.gz"
        (root / "robots.js").symlink_to(self.series)
        self.key = os.urandom(24).hex()
        self.enterContext(patch.object(portal, "ROOT", root))
        self.enterContext(patch.dict(os.environ, WL_ACCESS_KEY=self.key, WL_SERIES_FILE=str(self.series)))
        row = dict(denominazione="<script>test</script>", data_domanda="2026-01-01", campo_originale="0001")
        self.body = json.dumps(dict(schema_version=2, domande=[row]*13)).encode()
        self.series.write_bytes(gzip.compress(self.body))
        self.enterContext(patch.object(portal, "PIN", hashlib.sha256(self.body).hexdigest()))
        self.enterContext(patch.object(portal, "SIZE", len(self.body)))

    def request(self, path, key=None, method="GET", scheme="https"):
        env = dict(PATH_INFO=path, REQUEST_METHOD=method)
        env["wsgi.url_scheme"] = scheme
        if key:
            env["HTTP_AUTHORIZATION"] = "Basic " + base64.b64encode(("ricerca:" + key).encode()).decode()
        result = []
        response = portal.application(env, lambda status, headers: result.extend([int(status[:3]), dict(headers)]))
        try:
            body = b"".join(response)
        finally:
            if hasattr(response, "close"):
                response.close()
        self.assertIn("no-store", result[1]["Cache-Control"])
        return result[0], body

    def test_denied(self):
        for path in ("/", "/data/registry.csv", "/research/la-spezia", "/research/la-spezia.json", "/app.js"):
            for key in (None, "wrong"):
                for method in ("GET", "HEAD"):
                    self.assertEqual(self.request(path, key, method), (401, b""))
        self.assertEqual(self.request("/", self.key, scheme="http")[0], 403)
        del os.environ["WL_ACCESS_KEY"]
        self.assertEqual(self.request("/", self.key)[0], 503)

    def test_documentary_view_remains_on_public_origin(self):
        path = "/data/consultazione/sample-key.html"
        self.assertEqual(self.request(path, self.key), (404, b""))
        proof = dict(sha256="b"*64, counts={"sample-key": 43})
        (portal.ROOT / "data/minime.json").write_text(json.dumps(dict(consultation=proof)))
        self.assertEqual(self.request(path), (401, b""))
        self.assertEqual(self.request(path, self.key), (303, b""))
        self.assertEqual(self.request(path.replace("sample-key", "unknown"), self.key), (404, b""))
        self.assertEqual(self.request(path.replace("sample-key", "../sample-key"), self.key), (404, b""))

    def test_allowed(self):
        self.assertIn(b"/research/la-spezia", self.request("/", self.key)[1])
        self.assertEqual(self.request("/data/registry.csv", self.key), (200, b"private"))
        for path in ("/robots.js", "/../series.gz", "//series.gz", "/.env"):
            self.assertEqual(self.request(path, self.key)[0], 404)
        view = self.request("/research/la-spezia", self.key)[1]
        self.assertEqual(view.count(b"&lt;script&gt;"), 13)
        self.assertEqual(self.request("/research/la-spezia.json", self.key), (200, self.body))
        self.series.write_bytes(gzip.compress(self.body.replace(b"0001", b"0002")))
        self.assertEqual(self.request("/research/la-spezia", self.key)[0], 503)

    def test_render_generated_key_passes_startup_checks(self):
        # Exercise the documented 256-bit Base64 format, including both symbols.
        key = base64.b64encode(b"\xfb\xff" + os.urandom(30)).decode("ascii")
        os.environ["WL_ACCESS_KEY"] = key
        self.assertEqual(self.request("/healthz"), (200, b"up"))
        self.assertEqual(self.request("/", key[:-1]), (401, b""))
        self.assertEqual(self.request("/", key, scheme="http")[0], 403)
        launcher.check(portal, key, mounted=True)
        self.series.unlink()
        launcher.check(portal, key, mounted=False)

    def test_malformed_generated_keys_fail_closed(self):
        key = base64.b64encode(bytes(32)).decode("ascii")
        for bad in (key + "\n", key + "=", key[:-2] + "B=", key[:10] + ":" + key[11:],
                    base64.b64encode(bytes(31)).decode("ascii"), "x" * 31, "x" * 129):
            os.environ["WL_ACCESS_KEY"] = bad
            self.assertEqual(self.request("/", bad), (503, b""))
            self.assertEqual(self.request("/research/la-spezia.json"), (503, b""))


if __name__ == "__main__":
    unittest.main()


def test_render_launcher_is_executable_when_command_tail_is_literal():
    """A quoted Python program after -c can be a docstring and exit successfully."""
    import ast
    import hashlib
    import re
    from unittest.mock import patch
    root = Path(__file__).resolve().parents[1]
    spec = (root / "render.private.yaml").read_text()
    block = spec.split("dockerCommand: >-\n", 1)[1].split("\n    envVars:", 1)[0]
    argv = " ".join(line.strip() for line in block.splitlines()).split(" ", 2)
    assert argv[:2] == ["/usr/local/bin/python3", "-c"]
    program = argv[2]
    tree = ast.parse(program)
    assert ast.get_docstring(tree) is None
    assert re.search(r"/[0-9a-f]{40}/scripts/start_private_image\.py", program)
    launcher = (root / "scripts/start_private_image.py").read_bytes()
    assert hashlib.sha256(launcher).hexdigest() in program
    with patch("urllib.request.urlopen") as get, patch("pathlib.Path.write_bytes") as save, \
            patch("runpy.run_path") as run:
        get.return_value.read.return_value = launcher
        exec(compile(tree, "render.private.yaml", "exec"), {})
        save.assert_called_once_with(launcher)
        run.assert_called_once_with("/tmp/private_entry.py", run_name="__main__")
