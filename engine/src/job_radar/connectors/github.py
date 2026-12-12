"""Repositórios de vagas da comunidade no GitHub (backend-br/vagas e afins), pela API REST oficial.

Cada vaga é uma issue aberta; issue fechada = vaga encerrada (evidência direta). Sem token a API permite
60 consultas por hora; com `GITHUB_TOKEN` (só leitura, no .env) são 5.000. O token só vai no cabeçalho
`Authorization` e nunca é registrado em log.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from job_radar.core.config import env
from job_radar.intel import liveness
from job_radar.intel.normalize import parse_place
from job_radar.net.errors import NotFoundError
from job_radar.net.http import HttpClient
from job_radar.settings.models import AppSettings, Profile

from .ats import is_brazil_or_open
from .base import CollectResult, Connector, ConnectorError, Query, RawPosting

API = "https://api.github.com"
PER_PAGE = 100
MAX_PAGES = 5
# Issues abertas há mais tempo que isso quase sempre são vagas esquecidas (ninguém fecha); não entram.
MAX_AGE_DAYS = 60

# Repositórios conferidos por requisição real em 07/12/2026 (issues abertas criadas nos últimos 60 dias):
# backend-br 19, soujava 10, frontendbr 8, react-brasil 8, dotnetdevbr 3. Ficaram de fora por estarem parados:
# qa-brasil, androiddevbr, phpdevbr (última atividade em 2023) e CocoaHeadsBrasil (1 vaga recente, fora do Brasil).
REPOS: list[tuple[str, str]] = [
    ("backend-br/vagas", "Backend"),
    ("frontendbr/vagas", "Frontend"),
    ("soujava/vagas-java", "Java"),
    ("react-brasil/vagas", "React"),
    ("dotnetdevbr/vagas", ".NET"),
]

ReposProvider = Callable[[], list[str]]

_BRACKET = re.compile(r"\[([^\]]{1,60})\]")
_COMPANY = re.compile(r"\s(?:@\s*|(?:na|no|at|na empresa|para a|para o)\s+)([^\[\]|@]{2,60}?)\s*$", re.I)
_MODALITY_LABEL = re.compile(r"^(remot[oa]|remote|h[íi]brid[oa]|hybrid|presencial|home office)$", re.I)
_SYMBOLS = re.compile(r"[^\w\s/,.'-]", re.U)


def _is_place(text: str) -> bool:
    """Rótulo ou colchete que é local: modalidade ou cidade reconhecível ("Valinhos/SP", "São Paulo")."""
    t = _SYMBOLS.sub(" ", text).strip()
    return bool(t) and (bool(_MODALITY_LABEL.match(t)) or parse_place(t, "", "").city is not None)


def headers() -> dict:
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    token = env("GITHUB_TOKEN")
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def parse_title(title: str) -> tuple[str, str, str]:
    """"[Remoto] Desenvolvedor Python Júnior na Empresa X" → (título limpo, local, empresa).

    Colchetes no começo são local; um colchete no fim que não é local é a empresa ("… [Beyond Soluções]")."""
    company = ""
    tail = re.search(r"\[([^\]]{1,60})\]\s*$", title)
    if tail and title[: tail.start()].strip() and not _is_place(tail.group(1)):
        company = tail.group(1).strip()
        title = title[: tail.start()]
    places = [p.strip() for p in _BRACKET.findall(title)]
    clean = _BRACKET.sub(" ", title)
    if not company and (m := _COMPANY.search(clean)):
        company = m.group(1).strip(" .-")
        clean = clean[: m.start()]
    clean = re.sub(r"\s+", " ", clean).strip(" -|")
    return clean or title.strip(), " · ".join(places), company


def _labels(issue: dict) -> list[str]:
    return [lb.get("name", "") for lb in issue.get("labels") or [] if isinstance(lb, dict) and lb.get("name")]


def to_posting(repo: str, issue: dict) -> RawPosting:
    title, place, company = parse_title(issue.get("title") or "")
    labels = _labels(issue)
    parts: list[str] = []
    for x in [*place.split(" · "), *(_SYMBOLS.sub(" ", lb).strip() for lb in labels if _is_place(lb))]:
        if x and x.lower() not in (y.lower() for y in parts):
            parts.append(x)
    location = " · ".join(parts)
    body = issue.get("body") or ""
    extra = f"\n\nRótulos no GitHub: {', '.join(labels)}" if labels else ""
    return RawPosting(
        source_job_id=f"{repo}#{issue['number']}",
        title=title,
        url=issue.get("html_url") or f"https://github.com/{repo}/issues/{issue['number']}",
        company=company,
        location=location,
        description=f"{body}{extra}",
        posted_at=issue.get("created_at"),
        raw={"repo": repo, "number": issue["number"], "labels": labels, "author": (issue.get("user") or {}).get("login")},
    )


class GitHubConnector(Connector):
    id, name, tier, mode, kind = "github_vagas", "GitHub (repositórios de vagas)", 4, "auto", "community"
    # Issue aberta na lista oficial do repositório = vaga aberta (quem publica fecha a issue ao preencher).
    listing_confirms_active = True

    def __init__(self, repos: ReposProvider | None = None, now: Callable[[], datetime] | None = None):
        self._repos = repos or (lambda: [r for r, _ in REPOS])
        self._now = now or (lambda: datetime.now(UTC))

    def build_queries(self, profile: Profile, settings: AppSettings) -> list[Query]:
        return [Query(term=repo, extra={"repo": repo}) for repo in self._repos()]

    async def collect(self, query: Query, page: int, http: HttpClient) -> CollectResult:
        repo = query.extra.get("repo") or query.term
        data = await http.get_json(f"{API}/repos/{repo}/issues", headers=headers(), params={
            "state": "open", "sort": "created", "direction": "desc", "per_page": PER_PAGE, "page": page})
        if not isinstance(data, list):
            raise ConnectorError(f"GitHub respondeu num formato inesperado para {repo}.")
        cutoff = self._now() - timedelta(days=MAX_AGE_DAYS)
        postings, reached_old = [], False
        for issue in data:
            if not isinstance(issue, dict) or "pull_request" in issue or "number" not in issue:
                continue
            created = _parse_iso(issue.get("created_at"))
            if created and created < cutoff:
                reached_old = True
                continue
            posting = to_posting(repo, issue)
            if not is_brazil_or_open([posting.location]):
                continue  # "[Cidade do México, México]": os repositórios também divulgam vagas de fora
            postings.append(posting)
        has_more = len(data) >= PER_PAGE and not reached_old and page < MAX_PAGES
        return CollectResult(postings, has_more=has_more)

    async def validate(self, url: str, title: str, http: HttpClient) -> liveness.Verdict:
        m = re.search(r"github\.com/([\w.-]+/[\w.-]+)/issues/(\d+)", url)
        if not m:
            return await liveness.check(url, title, http)
        try:
            issue = await http.get_json(f"{API}/repos/{m.group(1)}/issues/{m.group(2)}", headers=headers())
        except NotFoundError:
            return liveness.Verdict("link_invalido", ["A issue não existe mais no GitHub (apagada ou movida)."])
        if isinstance(issue, dict) and issue.get("state") == "closed":
            return liveness.Verdict("expirada", ["A issue da vaga foi fechada no GitHub."])
        return liveness.Verdict("ativa_confirmada", ["Issue aberta agora no GitHub."])


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
