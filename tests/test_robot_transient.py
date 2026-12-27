from http.client import IncompleteRead
from unittest.mock import MagicMock
from urllib.error import HTTPError, URLError

import pytest
from white_list_archive.acquisition import prefecture_robots as robots


@pytest.mark.parametrize("error,wait", [
    (TimeoutError(), 2), (URLError(ConnectionResetError()), 2),
    (IncompleteRead(b"partial"), 2),
    (HTTPError("url", 429, "", {"Retry-After": "6"}, None), 6),
    (HTTPError("url", 503, "", {"Retry-After": "60"}, None), None),
    (HTTPError("url", 403, "", {}, None), None),
    (URLError("certificate"), None),
])
def test_retry_limit(monkeypatch, error, wait):
    opener = MagicMock()
    opener.open.side_effect = [error, TimeoutError()]
    pauses = []
    monkeypatch.setattr(robots, "build_opener", lambda *_: opener)
    monkeypatch.setattr(robots.time, "sleep", pauses.append)
    with pytest.raises(TimeoutError if wait else type(error)):
        robots.fetch_url("https://prefettura.example/white-list", {}, ["prefettura.example"])
    assert pauses == ([wait] if wait else [])
    assert opener.open.call_count == (2 if wait else 1)
