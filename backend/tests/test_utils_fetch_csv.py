"""fetch_resource_csv: resolve a resource's file URL, then parse the CSV."""

import httpx

from etl import _utils


def test_resolves_url_and_parses_bom_csv(monkeypatch):
    calls = []

    def fake_get(url, **kw):
        calls.append((url, kw))
        req = httpx.Request("GET", url)
        if url == _utils.CKAN_RESOURCE_SHOW_URL:
            assert kw["params"] == {"id": "abc"}
            return httpx.Response(200, json={"result": {"url": "https://x.test/f.csv"}}, request=req)
        assert kw.get("follow_redirects") is True
        return httpx.Response(200, content="\ufeffA,B\n1,2\n3,\n".encode(), request=req)

    monkeypatch.setattr(_utils, "get_with_retry", fake_get)

    assert _utils.fetch_resource_csv("abc") == [{"A": "1", "B": "2"}, {"A": "3", "B": ""}]
    assert calls[1][0] == "https://x.test/f.csv"
