"""CIEE (portal.ciee.org.br): vitrine pública de vagas de estágio.

O link "Termos de uso" do portal leva à Política de Privacidade (lida em 07/12/2026), que não proíbe acesso
automatizado nem cópia das vagas; o robots.txt do portal só bloqueia buscas internas e o de api.ciee.org.br não
existe (404 = sem regras). A página "Quero uma vaga" monta a vitrine a partir do endereço público
`api.ciee.org.br/vagas/vitrine-vaga/publicadas` (sem login), com filtro por área profissional e paginação.
O detalhe por código exige login, mas a mesma lista aceita `codigoVaga=` — é assim que o próprio portal abre
uma vaga, e é assim que a validação confere.

A vitrine não informa cargo nem data de publicação: o título vira "Estágio em <área> (cód. N)" e a descrição
junta ramo da empresa, atividades, requisitos, bolsa e horário.
"""

from __future__ import annotations

import re

from job_radar.intel import liveness
from job_radar.net.errors import FetchError
from job_radar.net.http import HttpClient
from job_radar.settings.models import AppSettings, Profile

from .base import CollectResult, Connector, ConnectorError, Query, RawPosting

API = "https://api.ciee.org.br/vagas/vitrine-vaga/publicadas"
PORTAL_VAGA = "https://portal.ciee.org.br/quero-uma-vaga/?codigoVaga={}"
APPLY = "https://ciee.app/login?codigoVagaPortal={}&acesso=VITRINE_VAGA"
PAGE_SIZE = 100
# Áreas profissionais de tecnologia (api.ciee.org.br/core/professional-area, conferido em 07/12/2026):
# entre as 73 áreas de nível superior e as 39 de nível técnico, só "Informática" é de tecnologia.
AREAS: list[tuple[int, str]] = [(18, "Informática"), (53, "Informática - TÉC.")]

_LEVEL = {"SU": "Ensino superior", "TE": "Ensino técnico", "EM": "Ensino médio"}


def _money(v: object) -> str:
    try:
        return "R$ " + f"{float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return ""


def to_posting(v: dict) -> RawPosting:
    code = str(v["codigoVaga"])
    area_raw = (v.get("areaAtuacao") or v.get("areaProfissional") or "").strip()
    technical = area_raw.upper().endswith("TÉC.") or v.get("nivelEscolar") == "TE"
    area = re.sub(r"\s*-\s*T[ÉE]C\.?$", "", area_raw, flags=re.I).strip() or "área não informada"
    title = f"Estágio{' técnico' if technical else ''} em {area} (cód. {code})"
    local = v.get("local") or {}
    city, uf = (local.get("cidade") or "").strip(), (local.get("uf") or "").strip()
    lines: list[str] = []
    if v.get("descricao"):
        lines.append(f"Ramo da empresa: {v['descricao'].strip()}")
    acts = [a.strip() for a in v.get("atividades") or [] if isinstance(a, str) and a.strip()]
    if acts:
        lines += ["", "Atividades:", *(f"- {a}" for a in acts)]
    req = v.get("requisitos") or {}
    level = _LEVEL.get(v.get("nivelEscolar") or "", "")
    sem = ""
    if req.get("semestreInicio") and req.get("semestreFinal"):
        sem = f", do {req['semestreInicio']}º ao {req['semestreFinal']}º semestre"
    if level or sem:
        lines += ["", "Requisitos:", f"- {level or 'Escolaridade não informada'}{sem}"]
    extra = []
    if (bolsa := _money(v.get("bolsaAuxilio"))) and v.get("bolsaAuxilio"):
        extra.append(f"Bolsa-auxílio: {bolsa} ({(v.get('tipoAuxilioBolsa') or 'mensal').lower()})")
    if v.get("horarioEntrada") and v.get("horarioSaida"):
        extra.append(f"Horário: {v['horarioEntrada'][:5]} às {v['horarioSaida'][:5]}")
    bens = [b.get("beneficio", "").strip() for b in v.get("beneficios") or [] if isinstance(b, dict)]
    if any(bens):
        extra.append("Benefícios: " + ", ".join(b for b in bens if b))
    if extra:
        lines += ["", *extra]
    return RawPosting(
        source_job_id=code,
        title=title,
        url=PORTAL_VAGA.format(code),
        company=(v.get("nomeEmpresa") or "").strip(),
        location=", ".join(x for x in (city, uf) if x),
        description="\n".join(lines).strip(),
        posted_at=None,  # a vitrine não informa
        apply_url=APPLY.format(code),
        raw={"area": area_raw, "nivel": v.get("nivelEscolar"), "tipo": v.get("tipoVaga")},
    )


def _content(data: object) -> list[dict]:
    if not isinstance(data, dict) or not isinstance(data.get("content"), list):
        raise ConnectorError("O CIEE respondeu num formato inesperado (vitrine de vagas sem 'content').")
    return [v for v in data["content"] if isinstance(v, dict) and v.get("codigoVaga")]


class CieeConnector(Connector):
    id, name, tier, mode, kind = "ciee", "CIEE", 2, "auto", "board"
    # A vitrine só lista vagas publicadas (abertas).
    listing_confirms_active = True

    def __init__(self, areas: list[tuple[int, str]] | None = None):
        self._areas = areas or AREAS

    def build_queries(self, profile: Profile, settings: AppSettings) -> list[Query]:
        return [Query(term=name, extra={"area": area_id}) for area_id, name in self._areas]

    async def collect(self, query: Query, page: int, http: HttpClient) -> CollectResult:
        data = await http.get_json(API, params={
            "page": page - 1, "size": PAGE_SIZE, "sort": "codigoVaga,desc",
            "idAreaProfissional": query.extra["area"], "tipoVaga": "ESTAGIO"})
        postings = [to_posting(v) for v in _content(data) if v.get("tipoVaga") in (None, "ESTAGIO")]
        total = data.get("totalPages") if isinstance(data, dict) else None  # type: ignore[union-attr]
        last = data.get("last", True) if isinstance(data, dict) else True  # type: ignore[union-attr]
        return CollectResult(postings, has_more=not last, total_pages=total if isinstance(total, int) else None)

    async def validate(self, url: str, title: str, http: HttpClient) -> liveness.Verdict:
        m = re.search(r"codigoVaga=(\d+)", url)
        if not m:
            return await liveness.check(url, title, http)
        try:
            data = await http.get_json(API, params={"page": 0, "size": 3, "sort": "codigoVaga,desc",
                                                    "codigoVaga": m.group(1)})
        except FetchError as exc:
            return liveness.Verdict("nao_confirmada", [f"Não foi possível consultar o CIEE agora: {exc.message}"])
        if any(str(v["codigoVaga"]) == m.group(1) for v in _content(data)):
            return liveness.Verdict("ativa_confirmada", ["Publicada agora na vitrine de vagas do CIEE."])
        return liveness.Verdict("expirada", ["Não aparece mais na vitrine de vagas do CIEE."])
