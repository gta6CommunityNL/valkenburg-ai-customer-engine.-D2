from pathlib import Path

import pytest

from app.services import storage


class FakeResponse:
    def __init__(self, content=b"", headers=None, status_code=200):
        self.content = content
        self.headers = headers or {}
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("HTTP failure")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_bytes(self):
        yield self.content


class FakeClient:
    calls = []

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url, headers, content):
        self.calls.append((url, headers, content))
        return FakeResponse()

    def stream(self, method, url, headers):
        self.calls.append((method, url, headers))
        return FakeResponse(b"<html>safe</html>", {"content-type": "text/html; charset=utf-8"})


def configure(monkeypatch):
    monkeypatch.setattr(storage.settings, "supabase_url", "https://project.supabase.co")
    monkeypatch.setattr(storage.settings, "supabase_service_role_key", "server-only-test-key")
    monkeypatch.setattr(storage.settings, "snapshot_storage_bucket", "vv-private-snapshots")
    FakeClient.calls = []
    monkeypatch.setattr(storage.httpx, "Client", FakeClient)


def test_upload_uses_private_bucket_and_server_credentials(tmp_path, monkeypatch):
    configure(monkeypatch)
    (tmp_path / "pages").mkdir()
    (tmp_path / "pages" / "index.html").write_text("<html>safe</html>")
    count = storage.upload_snapshot_directory(tmp_path, "workspace/import/snapshot")
    assert count == 1
    url, headers, body = FakeClient.calls[0]
    assert "/storage/v1/object/vv-private-snapshots/workspace/import/snapshot/pages/index.html" in url
    assert headers["Authorization"] == "Bearer server-only-test-key"
    assert headers["x-upsert"] == "false"
    assert b"<html>safe</html>" == body


def test_download_returns_content_and_mime_type(monkeypatch):
    configure(monkeypatch)
    body, mime = storage.download_snapshot_object(
        "workspace/import/snapshot", "pages/index.html", max_bytes=1024
    )
    assert body == b"<html>safe</html>"
    assert mime == "text/html"


@pytest.mark.parametrize("key", ["../secret", "/absolute", "a//b", "a/../b", "a\\\\b"])
def test_object_url_rejects_traversal(monkeypatch, key):
    configure(monkeypatch)
    with pytest.raises(ValueError):
        storage._object_url(key)


def test_storage_fails_closed_without_service_role_key(monkeypatch):
    monkeypatch.setattr(storage.settings, "supabase_url", "https://project.supabase.co")
    monkeypatch.setattr(storage.settings, "supabase_service_role_key", None)
    with pytest.raises(storage.StorageConfigurationError):
        storage._storage_headers()
