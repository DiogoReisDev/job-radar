"""Contrato que toda fonte de vagas implementa.

Um conector só sabe falar com a sua fonte e devolver `RawPosting`s. Ele não grava nada,
não pontua e não deduplica — isso é do pipeline. Toda rede passa pelo `HttpClient` recebido.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Literal

from job_radar.intel import liveness
from job_radar.net.http import HttpClient
from job_radar.settings.models import AppSettings, Profile

Mode = Literal["auto", "assisted", "manual"]
SourceKind = Literal["ats", "company", "platform", "board", "aggregator", "community", "test"]


@dataclass(frozen=True)
class Query:
    """Uma consulta de busca. Vira o payload de uma tarefa `collect`."""

    term: str
    location: str = ""
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Query:
        return cls(term=d["term"], location=d.get("location", ""), extra=d.get("extra", {}))

    def key(self) -> str:
        extra = ",".join(f"{k}={v}" for k, v in sorted(self.extra.items()))
        return f"{self.term}|{self.location}|{extra}"


@dataclass
class RawPosting:
    """Vaga como veio da fonte, antes de normalizar."""

    source_job_id: str
    title: str
    url: str
    company: str = ""
    location: str = ""
    description: str = ""
    posted_at: str | None = None  # ISO 8601 quando a fonte informar
    apply_url: str | None = None
    raw: dict = field(default_factory=dict)
    is_test: bool = False


@dataclass
class CollectResult:
    postings: list[RawPosting]
    has_more: bool = False
    total_pages: int | None = None  # só quando a fonte informa; None = progresso não mensurável


class Connector(ABC):
    id: str
    name: str
    tier: int
    mode: Mode = "auto"
    kind: SourceKind = "board"
    is_test: bool = False
    # True quando a listagem vem da API oficial do ATS/empresa: aparecer nela já confirma que está aberta.
    listing_confirms_active: bool = False

    @abstractmethod
    def build_queries(self, profile: Profile, settings: AppSettings) -> list[Query]:
        """Consultas iniciais desta fonte para o perfil."""

    @abstractmethod
    async def collect(self, query: Query, page: int, http: HttpClient) -> CollectResult:
        """Busca uma página de resultados. Lança FetchError (job_radar.net.errors) em falha."""

    async def validate(self, url: str, title: str, http: HttpClient) -> liveness.Verdict:
        """A vaga ainda está aberta? Padrão: abre a página e procura evidências. Fontes podem especializar."""
        return await liveness.check(url, title, http)


class ConnectorError(Exception):
    """Erro de interpretação da resposta da fonte (formato mudou, campo faltando)."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message
