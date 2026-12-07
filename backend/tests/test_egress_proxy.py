import importlib.util
import socket
from pathlib import Path

import pytest

_proxy_path = Path(__file__).resolve().parents[2] / "egress-proxy" / "proxy.py"
_spec = importlib.util.spec_from_file_location("vv_egress_proxy", _proxy_path)
_proxy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_proxy)
validate_host_port = _proxy.validate_host_port
validate_resolved_addresses = _proxy.validate_resolved_addresses


def _record(address):
    return (socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))


def test_connect_only_accepts_dns_names_on_tls_port():
    assert validate_host_port("example.com:443") == ("example.com", 443)
    for value in ("127.0.0.1:443", "localhost:443", "example.com:80",
                  "example.com:8443", "user@example.com:443", "example.com/path:443"):
        with pytest.raises(ValueError):
            validate_host_port(value)


def test_dns_validation_accepts_public_and_rejects_private_or_mixed_answers():
    assert validate_resolved_addresses([_record("8.8.8.8")]) == ["8.8.8.8"]
    for answers in (
        [_record("127.0.0.1")],
        [_record("169.254.169.254")],
        [_record("8.8.8.8"), _record("10.0.0.1")],
    ):
        with pytest.raises(ValueError):
            validate_resolved_addresses(answers)


def test_dns_validation_rejects_empty_answer_set():
    with pytest.raises(ValueError):
        validate_resolved_addresses([])
