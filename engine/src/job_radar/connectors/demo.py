"""Conectores FICTÍCIOS para testes e demonstração do motor. NÃO são vagas reais.

Só são carregados com JOBRADAR_DEMO=1 (ou injetados nos testes). Toda vaga gerada:
- tem título começando com "[TESTE]";
- aponta para o domínio reservado .invalid (não existe na internet);
- vem marcada com is_test=True.
Nenhum deles faz requisição de rede.
"""

from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime, timedelta

from job_radar.intel.liveness import Verdict
from job_radar.net.errors import SourceBlocked, SourceUnavailable
from job_radar.net.http import HttpClient
from job_radar.settings.models import AppSettings, Profile

from .base import CollectResult, Connector, Query, RawPosting
from .queries import search_terms

# Descrições FICTÍCIAS variadas, para exercitar a nota (área, tecnologias, local, contrato...).
_TEMPLATES = ["\n".join(lines) for lines in [
    ["Responsabilidades", "Desenvolver APIs REST em Python e FastAPI.", "Escrever testes automatizados.",
     "Requisitos", "Python, SQL e Git.", "Diferenciais", "Docker.", "Modelo híbrido. Contratação CLT."],
    ["Responsabilidades", "Criar e executar casos de teste manuais e automatizados.", "Reportar bugs.",
     "Requisitos", "Python, Selenium e SQL.", "Diferenciais", "Cypress.", "Trabalho remoto. CLT."],
    ["Responsabilidades", "Suporte técnico N1 e N2, atendimento de chamados e manutenção de servidores Windows "
     "Server e redes.", "Requisitos", "Windows Server, redes.", "Diferenciais", "Python.", "Presencial. CLT."],
    ["Responsabilidades", "Desenvolver microsserviços em Java e Spring Boot.", "Requisitos",
     "Java, Spring Boot e Kubernetes.", "3 anos de experiência.", "Presencial. CLT."],
    ["Responsabilidades", "Desenvolver e manter robôs RPA com UiPath e Python.", "Requisitos",
     "Python, SQL Server e UiPath.", "Estar cursando ensino superior.", "Bolsa-auxílio de R$ 1.800."],
    ["Responsabilidades", "Desenvolver interfaces web em React e TypeScript.", "Requisitos",
     "React, TypeScript e CSS.", "Inglês avançado.", "Modelo híbrido. CLT."],
]]
_PLACES = ["São Paulo - SP", "Remoto", "Barueri - SP", "Curitiba - PR", "Osasco - SP"]
_FILLER = (" Texto fictício de TESTE para o modo demonstração: não é uma vaga real, nenhuma empresa existe e "
           "nenhum link funciona. Serve só para conferir busca, deduplicação, validação e notas.")


def _h(text: str) -> int:
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


class DemoConnector(Connector):
    kind = "test"
    is_test = True
    tier = 4

    def __init__(self, id: str, name: str, *, pages: int = 3, per_page: int = 4, delay_s: float = 0.4,
                 report_total: bool = True, fail_on_page: int | None = None, blocked: bool = False,
                 terms: int = 2):
        self.id = id
        self.name = name
        self.pages = pages
        self.per_page = per_page
        self.delay_s = delay_s
        self.report_total = report_total
        self.fail_on_page = fail_on_page
        self.blocked = blocked
        self.terms = terms
        self.calls = 0

    def build_queries(self, profile: Profile, settings: AppSettings) -> list[Query]:
        terms = search_terms(profile)[: self.terms] or ["Desenvolvedor Júnior"]
        return [Query(term=t, location="São Paulo") for t in terms]

    async def collect(self, query: Query, page: int, http: HttpClient) -> CollectResult:
        self.calls += 1
        await asyncio.sleep(self.delay_s)
        if self.blocked:
            raise SourceBlocked("exemplo.invalid recusou o acesso automático (HTTP 403). [TESTE]")
        if self.fail_on_page is not None and page >= self.fail_on_page:
            raise SourceUnavailable("Exemplo.invalid está com erro interno (HTTP 503); desisti após 3 tentativas. [TESTE]")
        slug = query.term.lower().replace(" ", "-")
        now = datetime.now(UTC)
        postings = []
        for i in range(self.per_page):
            n = (page - 1) * self.per_page + i + 1
            seed = _h(f"{query.term}#{n}")  # igual em todas as fontes de teste: a mesma vaga aparece em várias
            postings.append(RawPosting(
                source_job_id=f"{self.id}-{slug}-{page}-{i}",
                title=f"[TESTE] {query.term} #{n}",
                company=f"Empresa Fictícia {i + 1}",
                location=_PLACES[seed % len(_PLACES)],
                url=f"https://vagas.exemplo.invalid/{self.id}/{slug}/{page}/{i}",
                description=_TEMPLATES[seed % len(_TEMPLATES)] + _FILLER,
                posted_at=(now - timedelta(days=seed % 70)).isoformat(timespec="seconds"),
                is_test=True,
            ))
        return CollectResult(postings=postings, has_more=page < self.pages,
                             total_pages=self.pages if self.report_total else None)


    async def validate(self, url: str, title: str, http: HttpClient) -> Verdict:
        """Estado SIMULADO (o domínio .invalid não existe); nenhuma página é acessada."""
        await asyncio.sleep(self.delay_s / 3)
        states = (["ativa_confirmada"] * 8 + ["provavelmente_ativa"] * 5 + ["nao_confirmada"] * 4
                  + ["expirada"] * 2 + ["link_invalido"])
        return Verdict(states[_h(url) % len(states)], ["[TESTE] Estado simulado; nenhuma página foi acessada."])


def demo_connectors() -> list[Connector]:
    """Conjunto usado no modo demonstração: mostra progresso medido, não medido, erro e bloqueio."""
    return [
        DemoConnector("demo_rapida", "[TESTE] Fonte rápida", pages=3, delay_s=0.6),
        DemoConnector("demo_sem_total", "[TESTE] Fonte sem total", pages=4, delay_s=0.9, report_total=False),
        DemoConnector("demo_lenta", "[TESTE] Fonte lenta", pages=5, delay_s=1.5),
        DemoConnector("demo_falha", "[TESTE] Fonte com falha", pages=3, delay_s=0.7, fail_on_page=2, terms=3),
        DemoConnector("demo_bloqueada", "[TESTE] Fonte bloqueada", delay_s=0.5, blocked=True, terms=1),
    ]
