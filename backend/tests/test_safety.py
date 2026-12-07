import pytest
from app.config import settings

def test_allowed_production_host():
    assert settings.assert_production_read_only_target("https://valkenburgverhalen.nl")=="valkenburgverhalen.nl"

def test_unapproved_host_rejected():
    with pytest.raises(ValueError):
        settings.assert_production_read_only_target("https://example.com")

def test_http_rejected():
    with pytest.raises(ValueError):
        settings.assert_production_read_only_target("http://valkenburgverhalen.nl")
