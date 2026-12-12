"""Cliente HTTP central. Rede 100% simulada (httpx.MockTransport); hosts .invalid."""

import asyncio

import httpx
import pytest

from job_radar.net.errors import NotFoundError, RobotsDisallowed, SourceBlocked, SourceUnavailable
from job_radar.net.http import USER_AGENT, HttpClient, HttpSettings


class FakeTime:
    def __init__(self):
        self.t = 1000.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.t

    async def sleep(self, d: float) -> None:
        self.sleeps.append(round(d, 3))
        self.t += d


def make_client(handler, **settings) -> tuple[HttpClient, FakeTime, list[httpx.Request]]:
    ft = FakeTime()
    seen: list[httpx.Request] = []

    def wrapped(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return handler(req)

    cfg = HttpSettings(**{"requests_per_second_per_host": 100.0, **settings})
    return HttpClient(cfg, transport=httpx.MockTransport(wrapped), clock=ft.clock, sleep=ft.sleep), ft, seen


def robots(body: str | None, status: int = 200):
    def handler(req: httpx.Request) -> httpx.Response | None:
        if req.url.path == "/robots.txt":
            return httpx.Response(status, text=body or "")
        return None
    return handler


def run(coro):
    return asyncio.run(coro)


def test_sends_honest_user_agent_and_returns_ok():
    def h(req):
        return robots(None, 404)(req) or httpx.Response(200, json={"ok": True})
    client, _, seen = make_client(h)
    assert run(client.get_json("https://vagas.exemplo.invalid/api")) == {"ok": True}
    assert seen[-1].headers["User-Agent"] == USER_AGENT
    assert "cookie" not in seen[-1].headers


def test_robots_disallow_blocks_without_requesting_target():
    def h(req):
        return robots("User-agent: *\nDisallow: /vagas")(req) or httpx.Response(200)
    client, _, seen = make_client(h)
    with pytest.raises(RobotsDisallowed):
        run(client.get("https://vagas.exemplo.invalid/vagas/1"))
    assert [r.url.path for r in seen] == ["/robots.txt"]


def test_robots_is_cached_per_host():
    def h(req):
        return robots("User-agent: *\nAllow: /")(req) or httpx.Response(200)
    client, _, seen = make_client(h)

    async def two():
        await client.get("https://a.exemplo.invalid/1")
        await client.get("https://a.exemplo.invalid/2")
    run(two())
    assert [r.url.path for r in seen].count("/robots.txt") == 1


def test_403_is_blocked_without_retry():
    def h(req):
        return robots(None, 404)(req) or httpx.Response(403, text="forbidden")
    client, ft, seen = make_client(h)
    with pytest.raises(SourceBlocked):
        run(client.get("https://b.exemplo.invalid/x"))
    assert len([r for r in seen if r.url.path == "/x"]) == 1
    assert all(s < 1 for s in ft.sleeps)  # só o intervalo de ritmo, nenhuma espera de nova tentativa


def test_captcha_challenge_on_503_is_blocked():
    def h(req):
        return robots(None, 404)(req) or httpx.Response(503, text="<title>Just a moment...</title> captcha")
    client, _, _ = make_client(h)
    with pytest.raises(SourceBlocked):
        run(client.get("https://c.exemplo.invalid/x"))


def test_cloudflare_challenge_on_429_is_blocked_without_retry():
    seen = []

    def h(req):
        if r := robots(None, 404)(req):
            return r
        seen.append(req)
        return httpx.Response(429, headers={"cf-mitigated": "challenge"}, text="Security Check")
    client, _, _ = make_client(h)
    with pytest.raises(SourceBlocked):
        run(client.get("https://d.exemplo.invalid/x"))
    assert len(seen) == 1  # não insiste


def test_5xx_is_retried_then_succeeds():
    calls = {"n": 0}

    def h(req):
        if r := robots(None, 404)(req):
            return r
        calls["n"] += 1
        return httpx.Response(502) if calls["n"] < 3 else httpx.Response(200, text="ok")
    client, ft, _ = make_client(h, backoff_base_s=1.0)
    assert run(client.get("https://d.exemplo.invalid/x")).text == "ok"
    assert calls["n"] == 3
    assert [s for s in ft.sleeps if s >= 1] == [1.0, 2.0]


def test_429_respects_retry_after():
    calls = {"n": 0}

    def h(req):
        if r := robots(None, 404)(req):
            return r
        calls["n"] += 1
        return httpx.Response(429, headers={"Retry-After": "7"}) if calls["n"] == 1 else httpx.Response(200)
    client, ft, _ = make_client(h)
    run(client.get("https://e.exemplo.invalid/x"))
    assert 7.0 in ft.sleeps


def test_persistent_timeout_becomes_source_unavailable():
    def h(req):
        if r := robots(None, 404)(req):
            return r
        raise httpx.ReadTimeout("lento", request=req)
    client, _, _ = make_client(h, max_attempts=3)
    with pytest.raises(SourceUnavailable, match="3 tentativas"):
        run(client.get("https://f.exemplo.invalid/x"))


def test_404_raises_not_found():
    def h(req):
        return robots(None, 404)(req) or httpx.Response(404)
    client, _, _ = make_client(h)
    with pytest.raises(NotFoundError):
        run(client.get("https://g.exemplo.invalid/x"))


def test_rate_limit_and_crawl_delay_per_host():
    def h(req):
        return robots("User-agent: *\nCrawl-delay: 5\nAllow: /")(req) or httpx.Response(200)
    client, ft, _ = make_client(h, requests_per_second_per_host=1.0)

    async def go():
        await client.get("https://h.exemplo.invalid/1")
        await client.get("https://h.exemplo.invalid/2")
        await client.get("https://outro.exemplo.invalid/1")  # outro site não espera pelo primeiro
    run(go())
    assert 5.0 in ft.sleeps  # crawl-delay maior que 1 req/s vence
