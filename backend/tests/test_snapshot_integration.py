import asyncio
from pathlib import Path

import httpx

from app.services import snapshot


def _public_dns(monkeypatch):
    monkeypatch.setattr(
        snapshot.socket,
        "getaddrinfo",
        lambda *args, **kwargs: [(None, None, None, None, ("93.184.216.34", 443))],
    )


def test_local_name_preserves_paths_and_separates_query_variants():
    first = snapshot._local_name("https://example.com/products?id=1")
    second = snapshot._local_name("https://example.com/products?id=2")
    assert first.startswith("products-") and first.endswith(".html")
    assert second.startswith("products-") and second.endswith(".html")
    assert first != second
    assert snapshot._local_name("https://example.com/") == "index.html"


def test_public_dns_rejects_private_addresses(monkeypatch):
    monkeypatch.setattr(
        snapshot.socket,
        "getaddrinfo",
        lambda *args, **kwargs: [(None, None, None, None, ("127.0.0.1", 443))],
    )
    try:
        snapshot._assert_public_dns("example.com")
        assert False, "private IP must be rejected"
    except snapshot.SnapshotError:
        pass


def test_snapshot_is_static_and_stays_same_origin(tmp_path, monkeypatch):
    _public_dns(monkeypatch)
    # Isolate the HTTPX MockTransport from the production egress proxy.
    monkeypatch.setattr(snapshot.settings, "snapshot_egress_proxy_url", None)

    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(snapshot.asyncio, "sleep", no_wait)

    pages = {
        "https://example.com/": (
            "text/html",
            """<!doctype html><html><head><title>Home</title>
            <link rel="stylesheet" href="/style.css">
            <script>window.bad = true</script></head><body>
            <a href="/about">About</a>
            <a href="https://outside.example/path">External</a>
            <form action="https://example.com/submit"><input name="email">
            <button>Send</button></form></body></html>""",
        ),
        "https://example.com/about": (
            "text/html",
            "<html><head><title>About</title></head><body>About page</body></html>",
        ),
        "https://example.com/style.css": ("text/css", "body { color: black; }"),
    }

    def handler(request):
        item = pages.get(str(request.url))
        if item is None:
            return httpx.Response(404, request=request)
        content_type, body = item
        return httpx.Response(200, headers={"content-type": content_type}, text=body, request=request)

    original_client = httpx.AsyncClient

    def mocked_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return original_client(*args, **kwargs)

    monkeypatch.setattr(snapshot.httpx, "AsyncClient", mocked_client)

    report = asyncio.run(
        snapshot.build_static_snapshot(
            "https://example.com/",
            str(tmp_path / "snapshot"),
            max_pages=10,
            max_assets=10,
            max_bytes=1_000_000,
            delay_seconds=1,
            preview_prefix="/s/workspace/import/snapshot",
        )
    )

    home = (tmp_path / "snapshot" / "pages" / "index.html").read_text()
    about = (tmp_path / "snapshot" / "pages" / "about.html").read_text()
    assert report["pages_captured"] == 2
    assert "window.bad" not in home
    assert "<script" not in home
    assert 'action="https://example.com/submit"' not in home
    assert 'disabled="disabled"' in home
    assert 'href="#external-link-disabled"' in home
    assert "/s/workspace/import/snapshot/pages/about.html" in home
    assert "About page" in about
    assert (tmp_path / "snapshot" / "assets" / "style.css").exists()


def test_streaming_body_limit_is_enforced_without_content_length(tmp_path, monkeypatch):
    _public_dns(monkeypatch)
    # Isolate the HTTPX MockTransport from the production egress proxy.
    monkeypatch.setattr(snapshot.settings, "snapshot_egress_proxy_url", None)

    class OversizedStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"x" * 3_000_000
            yield b"y" * 3_000_000

    def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            stream=OversizedStream(),
            request=request,
        )

    original_client = httpx.AsyncClient

    def mocked_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return original_client(*args, **kwargs)

    monkeypatch.setattr(snapshot.httpx, "AsyncClient", mocked_client)

    report = asyncio.run(
        snapshot.build_static_snapshot(
            "https://example.com/",
            str(tmp_path / "oversized"),
            max_pages=1,
            max_assets=0,
            max_bytes=10_000_000,
            delay_seconds=1,
        )
    )
    assert report["pages_captured"] == 0
    assert any("byte-limiet bereikt tijdens stream" in item["reason"] for item in report["errors"])
