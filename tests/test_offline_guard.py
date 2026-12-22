"""The suite's network guard (`conftest._offline`)."""

import socket

import httpx
import pytest


def test_the_guard_refuses_an_outside_address(_offline):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(OSError, match="tried to reach the network"):
            s.connect(("93.184.216.34", 80))
    finally:
        s.close()
    with pytest.raises(OSError, match="tried to reach the network"):
        socket.getaddrinfo("api.deepseek.com", 443)
    # the guard would now fail this very test: it is the guard being tested
    assert len(_offline) == 2
    _offline.clear()


async def test_a_real_http_client_cannot_get_out(_offline):
    async with httpx.AsyncClient(timeout=2) as c:
        with pytest.raises(httpx.HTTPError):
            await c.get("https://api.openalex.org/works?per-page=1")
    assert _offline  # ... and the attempt was recorded although httpx wrapped the error
    _offline.clear()


def test_this_machine_is_still_reachable():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    c = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        c.connect(srv.getsockname())  # loopback: allowed
        assert socket.getaddrinfo("localhost", 80)
    finally:
        c.close()
        srv.close()


def test_proxy_settings_are_gone(monkeypatch):
    import os

    assert not any(
        os.environ.get(v) for v in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY")
    )
