"""Cliente HTTP central. TODO acesso de rede dos conectores passa por aqui.

- Limite por site (token bucket simples) e respeito ao Crawl-delay do robots.txt.
- robots.txt consultado e guardado em memória por site.
- Novas tentativas só para falhas temporárias (timeout, conexão, 5xx, 429 com Retry-After).
- 401/403/CAPTCHA => SourceBlocked, sem nova tentativa e sem contorno.
- User-Agent honesto, sem cookies de conta.
- Cache HTTP opcional: requisições condicionais (ETag / Last-Modified); 304 devolve o corpo guardado.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from job_radar import __version__

from .errors import NotFoundError, RateLimited, RobotsDisallowed, SourceBlocked, SourceUnavailable

log = logging.getLogger(__name__)

USER_AGENT = f"JobRadar/{__version__} (uso pessoal; busca de vagas)"
ROBOTS_TTL_S = 24 * 3600
# APIs oficiais e documentadas como públicas cujo robots.txt responde 401/403 porque o resto do host exige login.
# Pela RFC 9309 (4xx = sem regras) isso não proíbe nada; mesmo assim a exceção é explícita e só para estes hosts.
# - api.ashbyhq.com: https://developers.ashbyhq.com/docs/public-job-posting-api (conferido em 07/12/2026)
# - api.github.com: API REST oficial (https://docs.github.com/rest); o robots.txt responde 403 quando a cota
#   sem token acaba (conferido em 07/12/2026), o que não é uma regra de robots.
OFFICIAL_PUBLIC_API_HOSTS = frozenset({"api.ashbyhq.com", "api.github.com"})
_CHALLENGE_MARKERS = ("captcha", "cf-chl", "just a moment", "attention required", "access denied")


class HttpCache(Protocol):
    def lookup(self, url: str) -> dict | None: ...
    def store(self, url: str, etag: str | None, last_modified: str | None, headers: dict, body: bytes) -> None: ...


_DROP_HEADERS = {"content-encoding", "content-length", "transfer-encoding", "set-cookie"}


@dataclass(frozen=True)
class HttpSettings:
    requests_per_second_per_host: float = 1.0
    max_connections: int = 8
    max_attempts: int = 3
    backoff_base_s: float = 1.0
    max_retry_after_s: float = 60.0
    timeout_s: float = 20.0
    respect_robots: bool = True


class _HostLimiter:
    def __init__(self) -> None:
        self._next_at: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def wait(self, host: str, interval_s: float, clock: Callable[[], float],
                   sleep: Callable[[float], Awaitable[None]]) -> None:
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            now = clock()
            at = self._next_at.get(host, now)
            if at > now:
                await sleep(at - now)
                now = clock()
            self._next_at[host] = now + interval_s


@dataclass
class _Robots:
    parser: RobotFileParser | None  # None = tudo permitido
    deny_all: bool
    fetched_at: float


class HttpClient:
    def __init__(self, settings: HttpSettings | None = None, transport: httpx.AsyncBaseTransport | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep, cache: HttpCache | None = None):
        self.settings = settings or HttpSettings()
        self.cache = cache
        self.cache_hits = 0
        self._client = httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.5"},
            timeout=self.settings.timeout_s, follow_redirects=True, transport=transport,
        )
        self._sem = asyncio.Semaphore(self.settings.max_connections)
        self._limiter = _HostLimiter()
        self._robots: dict[str, _Robots] = {}
        self._robots_locks: dict[str, asyncio.Lock] = {}
        self._clock = clock
        self._sleep = sleep
        self.requests_made = 0

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> HttpClient:
        return self

    async def __aexit__(self, *exc) -> None:
        await self.aclose()

    # ---------- robots.txt ----------
    async def _robots_for(self, scheme: str, host: str) -> _Robots:
        key = f"{scheme}://{host}"
        cached = self._robots.get(key)
        if cached and self._clock() - cached.fetched_at < ROBOTS_TTL_S:
            return cached
        lock = self._robots_locks.setdefault(key, asyncio.Lock())
        async with lock:
            cached = self._robots.get(key)
            if cached and self._clock() - cached.fetched_at < ROBOTS_TTL_S:
                return cached
            entry = await self._fetch_robots(key, host)
            self._robots[key] = entry
            return entry

    async def _fetch_robots(self, base: str, host: str) -> _Robots:
        try:
            resp = await self._raw_get(base + "/robots.txt", host)
        except (httpx.HTTPError, SourceUnavailable):
            # Sem conseguir ler o robots.txt, não arriscamos: bloqueia por ora (rechecado no TTL).
            return _Robots(None, True, self._clock())
        if resp.status_code in (401, 403):
            return _Robots(None, host not in OFFICIAL_PUBLIC_API_HOSTS, self._clock())
        if resp.status_code >= 400:  # 404 etc.: sem regras
            return _Robots(None, False, self._clock())
        parser = RobotFileParser()
        parser.parse(resp.text.splitlines())
        return _Robots(parser, False, self._clock())

    async def allowed(self, url: str) -> bool:
        if not self.settings.respect_robots:
            return True
        parts = urlsplit(url)
        robots = await self._robots_for(parts.scheme, parts.netloc)
        if robots.deny_all:
            return False
        return robots.parser is None or robots.parser.can_fetch(USER_AGENT, url)

    def _interval_for(self, scheme: str, host: str) -> float:
        interval = 1.0 / self.settings.requests_per_second_per_host
        robots = self._robots.get(f"{scheme}://{host}")
        if robots and robots.parser:
            delay = robots.parser.crawl_delay(USER_AGENT)
            if delay:
                interval = max(interval, float(delay))
        return interval

    # ---------- requisições ----------
    async def _raw_get(self, url: str, host: str, **kw) -> httpx.Response:
        scheme = urlsplit(url).scheme
        await self._limiter.wait(host, self._interval_for(scheme, host), self._clock, self._sleep)
        async with self._sem:
            self.requests_made += 1
            return await self._client.get(url, **kw)

    async def get(self, url: str, *, params: dict | None = None, headers: dict | None = None) -> httpx.Response:
        """GET com robots, limite, novas tentativas e detecção de bloqueio."""
        parts = urlsplit(url)
        host = parts.netloc
        if not await self.allowed(url):
            raise RobotsDisallowed(f"O robots.txt de {host} não permite acessar este endereço.")

        key = str(httpx.URL(url, params=params)) if params else url
        cached = self.cache.lookup(key) if self.cache else None
        headers = dict(headers or {})
        if cached:
            if cached.get("etag"):
                headers["If-None-Match"] = cached["etag"]
            if cached.get("last_modified"):
                headers["If-Modified-Since"] = cached["last_modified"]

        last_problem = ""
        for attempt in range(1, self.settings.max_attempts + 1):
            wait_s = self.settings.backoff_base_s * (2 ** (attempt - 1))
            try:
                resp = await self._raw_get(url, host, params=params, headers=headers)
            except httpx.TimeoutException:
                last_problem = f"{host} não respondeu a tempo"
            except httpx.TransportError as exc:
                last_problem = f"falha de conexão com {host} ({type(exc).__name__})"
            else:
                status = resp.status_code
                if status in (403, 429) and _rate_limited(resp):
                    raise RateLimited(_rate_limit_message(host, resp))
                # 429 com desafio anti-robô (ex.: Cloudflare "Security Check", visto no Workday em 08/12/2026) é
                # bloqueio, não pedido de calma: não adianta esperar e não será contornado.
                if status in (401, 403, 407) or (status in (403, 429, 503) and _looks_like_challenge(resp)):
                    raise SourceBlocked(
                        f"{host} recusou o acesso automático (HTTP {status}). A fonte foi pausada e não será contornada."
                    )
                if status in (404, 410):
                    raise NotFoundError(f"Endereço não encontrado em {host} (HTTP {status}).")
                if status == 429:
                    retry_after = _retry_after_s(resp)
                    last_problem = f"{host} pediu para diminuir o ritmo (HTTP 429)"
                    if retry_after is not None:
                        if retry_after > self.settings.max_retry_after_s:
                            break
                        wait_s = max(wait_s, retry_after)
                elif status >= 500:
                    last_problem = f"{host} está com erro interno (HTTP {status})"
                elif status == 304 and cached:
                    self.cache_hits += 1
                    return httpx.Response(200, headers=cached["headers"], content=cached["body"], request=resp.request)
                else:
                    if self.cache and status == 200:
                        etag, modified = resp.headers.get("ETag"), resp.headers.get("Last-Modified")
                        if etag or modified:
                            kept = {k: v for k, v in resp.headers.items() if k.lower() not in _DROP_HEADERS}
                            self.cache.store(key, etag, modified, kept, resp.content)
                    return resp
            if attempt < self.settings.max_attempts:
                log.info("Nova tentativa %s/%s em %.1fs: %s", attempt + 1, self.settings.max_attempts, wait_s,
                         last_problem)
                await self._sleep(wait_s)
        raise SourceUnavailable(f"{last_problem.capitalize()}; desisti após {self.settings.max_attempts} tentativas.")

    async def get_json(self, url: str, **kw) -> object:
        resp = await self.get(url, **kw)
        try:
            return resp.json()
        except ValueError as exc:
            raise SourceUnavailable(f"Resposta inesperada de {urlsplit(url).netloc} (não é JSON).") from exc


def _rate_limited(resp: httpx.Response) -> bool:
    """Cota esgotada avisada pela API (cabeçalhos do GitHub e de outras APIs REST)."""
    return resp.headers.get("x-ratelimit-remaining", "").strip() == "0"


def _rate_limit_message(host: str, resp: httpx.Response) -> str:
    reset = resp.headers.get("x-ratelimit-reset", "").strip()
    when = ""
    if reset.isdigit():
        when = f" Libera às {time.strftime('%H:%M', time.localtime(int(reset)))}."
    hint = " Com um GITHUB_TOKEN (só leitura) no arquivo .env a cota sobe para 5.000 por hora." \
        if host == "api.github.com" else ""
    return f"{host} avisou que a cota de consultas acabou.{when}{hint}"


def _retry_after_s(resp: httpx.Response) -> float | None:
    value = resp.headers.get("Retry-After", "").strip()
    if value.isdigit():
        return float(value)
    return None


def _looks_like_challenge(resp: httpx.Response) -> bool:
    if "cf-mitigated" in resp.headers:
        return True
    head = resp.text[:4000].lower()
    return any(m in head for m in _CHALLENGE_MARKERS)
