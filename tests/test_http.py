import time

import httpx
import pytest
import respx

from citescout import http as http_mod
from citescout.cache import Cache
from citescout.http import HttpClient
from citescout.sources.base import SourceError

URL = "https://example.org/api"


@pytest.fixture(autouse=True)
def fast_backoff(monkeypatch):
    monkeypatch.setattr(http_mod, "BACKOFF_BASE", 0.0)


@pytest.fixture
def make_client(tmp_path):
    clients = []

    def make(**kw):
        c = HttpClient(Cache(tmp_path / "c.db"), "me@example.com", **kw)
        clients.append(c)
        return c

    yield make


@respx.mock
async def test_get_json_uses_cache(make_client):
    route = respx.get(URL).mock(return_value=httpx.Response(200, json={"x": 1}))
    c = make_client()
    assert await c.get_json(URL, params={"q": "a"}) == {"x": 1}
    assert await c.get_json(URL, params={"q": "a"}) == {"x": 1}
    assert route.call_count == 1
    await c.aclose()


@respx.mock
async def test_user_agent(make_client):
    route = respx.get(URL).mock(return_value=httpx.Response(200, json={}))
    c = make_client()
    await c.get_json(URL)
    assert (
        route.calls[0].request.headers["user-agent"]
        == "citescout/0.1 (mailto:me@example.com)"
    )
    assert c.contact_email == "me@example.com"
    await c.aclose()


@respx.mock
async def test_retries_on_429_then_succeeds(make_client):
    route = respx.get(URL).mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "0"}),
            httpx.Response(200, json={"ok": True}),
        ]
    )
    c = make_client()
    assert await c.get_json(URL) == {"ok": True}
    assert route.call_count == 2
    await c.aclose()


@respx.mock
async def test_raises_source_error_after_retries(make_client):
    route = respx.get(URL).mock(return_value=httpx.Response(503))
    c = make_client(max_retries=2)
    with pytest.raises(SourceError) as ei:
        await c.get_json(URL)
    assert ei.value.status == 503
    assert ei.value.source == "example.org"
    assert route.call_count == 3
    await c.aclose()


@respx.mock
async def test_min_interval_enforced(make_client):
    respx.get(URL).mock(return_value=httpx.Response(200, json={}))
    c = make_client(min_interval={"example.org": 0.2})
    start = time.monotonic()
    await c.get_json(URL, params={"n": 1})
    await c.get_json(URL, params={"n": 2})
    assert time.monotonic() - start >= 0.2
    await c.aclose()


@respx.mock
async def test_errors_not_cached(make_client):
    respx.get(URL).mock(
        side_effect=[httpx.Response(503), httpx.Response(200, json={"ok": 1})]
    )
    c = make_client(max_retries=0)
    with pytest.raises(SourceError):
        await c.get_json(URL)
    assert await c.get_json(URL) == {"ok": 1}
    await c.aclose()


@respx.mock
async def test_get_text(make_client):
    respx.get(URL).mock(return_value=httpx.Response(200, text="<xml/>"))
    c = make_client()
    assert await c.get_text(URL) == "<xml/>"
    await c.aclose()


@respx.mock
async def test_backoff_shared_across_concurrent_callers(make_client):
    import asyncio

    times: list[float] = []

    def handler(request):
        times.append(time.monotonic())
        if len(times) == 1:
            return httpx.Response(429, headers={"Retry-After": "0.3"})
        return httpx.Response(200, json={})

    respx.get(URL).mock(side_effect=handler)
    c = make_client()
    await asyncio.gather(
        c.get_json(URL, params={"n": 1}), c.get_json(URL, params={"n": 2})
    )
    assert len(times) == 3
    assert times[1] - times[0] >= 0.29  # other caller also waited out the 429
    await c.aclose()


@respx.mock
async def test_redirect_followed(make_client):
    respx.get(URL).mock(
        return_value=httpx.Response(
            301, headers={"Location": "https://example.org/new"}
        )
    )
    respx.get("https://example.org/new").mock(
        return_value=httpx.Response(200, json={"r": 1})
    )
    c = make_client()
    assert await c.get_json(URL) == {"r": 1}
    await c.aclose()


@respx.mock
async def test_bad_json_raises_source_error_not_cached(make_client):
    respx.get(URL).mock(
        side_effect=[
            httpx.Response(200, text="<html>oops</html>"),
            httpx.Response(200, json={"ok": 1}),
        ]
    )
    c = make_client()
    with pytest.raises(SourceError) as ei:
        await c.get_json(URL)
    assert ei.value.status == 200
    assert await c.get_json(URL) == {"ok": 1}
    await c.aclose()


def test_min_interval_merges_defaults(make_client):
    c = make_client(min_interval={"example.org": 0.2})
    assert c.min_interval["example.org"] == 0.2
    assert c.min_interval["api.openalex.org"] == 0.1


@respx.mock
async def test_202_is_retried_then_succeeds(make_client):
    route = respx.get(URL).mock(
        side_effect=[
            httpx.Response(202, text="<html>challenge</html>"),
            httpx.Response(200, json={"ok": 1}),
        ]
    )
    c = make_client()
    assert await c.get_json(URL) == {"ok": 1}
    assert route.call_count == 2
    await c.aclose()


@respx.mock
async def test_always_202_raises_and_is_not_cached(make_client):
    route = respx.get(URL).mock(return_value=httpx.Response(202, text="@article{x}"))
    c = make_client(max_retries=1)
    with pytest.raises(SourceError) as ei:
        await c.get_text(URL)
    assert ei.value.status == 202 and route.call_count == 2
    route.mock(return_value=httpx.Response(200, text="@real{}"))
    assert await c.get_text(URL) == "@real{}"
    await c.aclose()


OTHER = "https://other.example.net/api"


@respx.mock
async def test_circuit_opens_after_two_exhausted_requests(make_client):
    route = respx.get(URL).mock(return_value=httpx.Response(503))
    c = make_client(max_retries=0)
    for n in (1, 2):
        with pytest.raises(SourceError) as ei:
            await c.get_json(URL, params={"n": n})
        assert ei.value.status == 503
    with pytest.raises(SourceError) as ei:
        await c.get_json(URL, params={"n": 3})
    assert ei.value.status is None and "circuit open" in str(ei.value)
    assert ei.value.source == "example.org"
    assert route.call_count == 2  # third request failed fast
    await c.aclose()


@respx.mock
async def test_circuit_is_per_host(make_client):
    respx.get(URL).mock(return_value=httpx.Response(503))
    other = respx.get(OTHER).mock(return_value=httpx.Response(200, json={"ok": 1}))
    c = make_client(max_retries=0)
    for n in (1, 2, 3):
        with pytest.raises(SourceError):
            await c.get_json(URL, params={"n": n})
    assert await c.get_json(OTHER) == {"ok": 1}
    assert other.call_count == 1
    await c.aclose()


@respx.mock
async def test_success_resets_circuit_counter(make_client):
    route = respx.get(URL).mock(
        side_effect=[
            httpx.Response(503),
            httpx.Response(200, json={"ok": 1}),
            httpx.Response(503),
            httpx.Response(200, json={"ok": 2}),
        ]
    )
    c = make_client(max_retries=0)
    with pytest.raises(SourceError):
        await c.get_json(URL, params={"n": 1})
    assert await c.get_json(URL, params={"n": 2}) == {"ok": 1}
    with pytest.raises(SourceError):
        await c.get_json(URL, params={"n": 3})
    assert await c.get_json(URL, params={"n": 4}) == {"ok": 2}
    assert route.call_count == 4
    await c.aclose()


@respx.mock
async def test_client_errors_do_not_open_circuit(make_client):
    route = respx.get(URL).mock(return_value=httpx.Response(404))
    c = make_client(max_retries=0)
    for n in (1, 2, 3):
        with pytest.raises(SourceError) as ei:
            await c.get_json(URL, params={"n": n})
        assert ei.value.status == 404
    assert route.call_count == 3
    await c.aclose()


@respx.mock
async def test_cached_values_served_while_circuit_open(make_client):
    respx.get(URL, params={"n": "0"}).mock(
        return_value=httpx.Response(200, json={"c": 1})
    )
    respx.get(URL).mock(return_value=httpx.Response(503))
    c = make_client(max_retries=0)
    assert await c.get_json(URL, params={"n": 0}) == {"c": 1}
    for n in (1, 2):
        with pytest.raises(SourceError):
            await c.get_json(URL, params={"n": n})
    assert await c.get_json(URL, params={"n": 0}) == {"c": 1}
    await c.aclose()


@respx.mock
async def test_per_call_max_retries_override(make_client):
    route = respx.get(URL).mock(return_value=httpx.Response(503))
    c = make_client(max_retries=4)
    with pytest.raises(SourceError):
        await c.get_json(URL, max_retries=0)
    assert route.call_count == 1
    with pytest.raises(SourceError):
        await c.get_text(URL, params={"t": 1}, max_retries=1)
    assert route.call_count == 3
    await c.aclose()


@respx.mock
async def test_a_refusing_host_costs_at_most_the_request_time_then_is_switched_off(
    make_client,
):
    import time as _time

    # the host refuses and asks every caller to wait a minute before the next try
    respx.get(URL).mock(return_value=httpx.Response(429, headers={"Retry-After": "60"}))
    c = make_client(request_seconds=0.2)
    for _ in range(2):
        t = _time.monotonic()
        with pytest.raises(SourceError, match="timed out"):
            await c.get_json(URL)
        assert _time.monotonic() - t < 1.0  # not 4 retries x 60 s
    assert c.switched_off() == ["example.org"]
    t = _time.monotonic()
    with pytest.raises(SourceError, match="circuit open"):  # at once from now on
        await c.get_json(URL)
    assert _time.monotonic() - t < 0.1
    await c.aclose()


@respx.mock
async def test_waiting_in_line_behind_a_slow_request_is_busy_not_a_failure(make_client):
    import asyncio as _asyncio

    async def slow(request):
        await _asyncio.sleep(0.3)
        return httpx.Response(200, json={"ok": True})

    respx.get(URL).mock(side_effect=slow)
    respx.get(URL + "?q=2").mock(side_effect=slow)
    c = make_client(request_seconds=2.0)
    first = _asyncio.create_task(c.get_json(URL, params=None))  # holds the host 0.3 s
    await _asyncio.sleep(0.01)
    c.request_seconds = 0.1  # the next caller has less time than the wait in line
    with pytest.raises(SourceError, match="busy"):  # never reached the host
        await c.get_json(URL, params={"q": 2})
    assert await first == {"ok": True}
    assert c.switched_off() == []  # one slow answer and a caller in line: not cut off
    await c.aclose()


@respx.mock
async def test_a_switched_off_host_is_tried_again_after_a_pause(
    make_client, monkeypatch
):
    route = respx.get(URL).mock(return_value=httpx.Response(500))
    c = make_client(max_retries=0)
    for _ in range(2):
        with pytest.raises(SourceError):
            await c.get_json(URL)
    with pytest.raises(SourceError, match="circuit open"):
        await c.get_json(URL)
    assert c.switched_off() == ["example.org"] and route.call_count == 2
    # after the pause it gets one new try; the host has recovered
    monkeypatch.setattr(http_mod, "CIRCUIT_COOLDOWN", 0.0)
    c._open_until["example.org"] = 0.0
    route.mock(return_value=httpx.Response(200, json={"ok": True}))
    assert await c.get_json(URL) == {"ok": True}
    assert await c.get_json(URL, params={"q": 2}) == {"ok": True}
    assert c.switched_off() == ["example.org"]  # still named in the report
    await c.aclose()


@respx.mock
async def test_post_json_posts_the_body_and_caches_by_url_and_body(make_client):
    import json as _json

    route = respx.post(URL).mock(return_value=httpx.Response(200, json={"n": 1}))
    c = make_client()
    assert await c.post_json(URL, {"query": "a"}, headers={"Authorization": "k1"}) == {
        "n": 1
    }
    sent = route.calls[0].request
    assert (
        _json.loads(sent.content) == {"query": "a"}
        and sent.headers["Authorization"] == "k1"
    )
    # same body: from the cache, whatever the headers; another body: a new request
    assert await c.post_json(URL, {"query": "a"}, headers={"Authorization": "k2"}) == {
        "n": 1
    }
    assert route.call_count == 1
    await c.post_json(URL, {"query": "b"})
    assert route.call_count == 2
    # fresh neither reads nor writes the cache
    route.mock(return_value=httpx.Response(200, json={"n": 2}))
    assert await c.post_json(URL, {"query": "a"}, fresh=True) == {"n": 2}
    assert await c.post_json(URL, {"query": "a"}) == {"n": 1}
    # a GET of the same url and parameters is another entry
    respx.get(URL).mock(return_value=httpx.Response(200, json={"get": True}))
    assert await c.get_json(URL, params={"query": "a"}) == {"get": True}
    await c.aclose()


@respx.mock
async def test_post_json_errors_are_source_errors(make_client):
    respx.post(URL).mock(return_value=httpx.Response(402))
    c = make_client(max_retries=0)
    with pytest.raises(SourceError) as e:
        await c.post_json(URL, {"query": "a"})
    assert e.value.status == 402
    respx.post(URL).mock(return_value=httpx.Response(200, text="not json"))
    with pytest.raises(SourceError, match="invalid JSON"):
        await c.post_json(URL, {"query": "z"})
    await c.aclose()
