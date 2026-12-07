from app.services.snapshot import _origin, _same_origin, SnapshotError

def test_only_https_and_default_port():
    assert _origin("https://example.com/")[1] == "example.com"
    for url in ("http://example.com", "https://example.com:8443", "https://user:pass@example.com"):
        try:
            _origin(url)
            assert False, url
        except SnapshotError:
            pass

def test_same_origin_only():
    origin = _origin("https://example.com")
    assert _same_origin("https://example.com/about", origin)
    assert not _same_origin("https://other.example/about", origin)
    assert not _same_origin("http://example.com/about", origin)
    assert not _same_origin("https://example.com/wp-admin/", origin)
