"""Nube (nube.com.br): vagas de estágio do Núcleo Brasileiro de Estágios.

A "Política de Uso e Privacidade de Dados do Portal" (lida em 07/12/2026) não proíbe acesso automatizado nem
cópia das vagas; o robots.txt só bloqueia as áreas de gestor. O painel público de vagas (/estudantes/vagas) é
montado pelo navegador a partir de dois endereços JSON do próprio portal, sem login:
- `/api/portal/buscar_listagem_vagas?offset=0&limite=N` — a lista inteira (~2.900 vagas, ~3 MB, 1 requisição);
- `/api/portal/buscar-detalhes-vaga/json?id_vaga=…&titulo=…` — o detalhe, com dados estruturados JobPosting.
Não são APIs documentadas: se o formato mudar, a fonte termina com erro explicando isso.

Só vagas de estágio de áreas de tecnologia viram requisição de detalhe (~40); vagas de aprendiz ficam de fora
(contrato de aprendizagem, fora dos contratos do perfil).
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

from job_radar.intel import liveness
from job_radar.intel.keywords import fold
from job_radar.intel.normalize import parse_date
from job_radar.net.errors import NotFoundError, SourceUnavailable
from job_radar.net.http import HttpClient
from job_radar.settings.models import AppSettings, Profile

from .base import CollectResult, Connector, ConnectorError, Query, RawPosting

BASE = "https://www.nube.com.br"
LIST_LIMIT = 10_000
# Área da vaga (2º campo do "regex_filtro" da lista, sem acento): o que conta como tecnologia.
IT_AREA = re.compile(r"tecnologia|informa[tc]|sistemas|computa|software|desenvolvimento|programa|dados|"
                     r"\bti\b|redes|ciberseguranca|seguranca da informacao", re.I)
_ID_SUFFIX = re.compile(r"\s*-\s*\d+\s*$")
_URL = re.compile(r"/detalhes-vaga/(\d+)/([\w-]+)")


def _records(data: object) -> list[dict]:
    try:
        table = data["param"]["dict_por_id_vaga"]  # type: ignore[index]
    except (KeyError, TypeError) as exc:
        raise ConnectorError("O Nube respondeu num formato inesperado (lista de vagas sem 'dict_por_id_vaga').") \
            from exc
    return [v for v in table.values() if isinstance(v, dict) and isinstance(v.get("vaga"), dict) and v.get("view")]


def wanted(rec: dict) -> bool:
    """Estágio em área de tecnologia."""
    view = rec["view"]
    if "estagio" not in fold(view.get("tipo_vaga") or ""):
        return False
    parts = (rec["vaga"].get("regex_filtro") or "").split("|")
    area = parts[1] if len(parts) > 1 else ""
    return bool(IT_AREA.search(fold(area)))


def job_posting(detail: object) -> dict | None:
    """JobPosting (schema.org) que o portal manda pronto dentro do detalhe."""
    try:
        sch = detail["param"]["_jobposting_sch"]  # type: ignore[index]
    except (KeyError, TypeError):
        return None
    m = re.search(r"<script[^>]*>(.*?)</script>", sch or "", re.S)
    try:
        jp = json.loads(m.group(1)) if m else None
    except ValueError:
        return None
    return jp if isinstance(jp, dict) else None


def to_posting(rec: dict, detail: object | None) -> RawPosting:
    view = rec["view"]
    job_id = str(view.get("id_vaga") or rec["vaga"]["id_vaga"])
    name = _ID_SUFFIX.sub("", view.get("titulo") or "").strip()
    # Vaga "em destaque" mostra a empresa no título e a área no subtítulo; as demais escondem a empresa.
    if view.get("destaque") and view.get("subtitulo"):
        company, area = name, view["subtitulo"].strip()
    else:
        company, area = "", name
    kind = (view.get("tipo_vaga") or "Vaga de Estágio").replace("Vaga de ", "").strip()
    # "São Caetano do Sul | SP<br>Híbrido": a modalidade vem do detalhe (vaga_home_office / vaga_hibrida)
    location = re.split(r"<br\s*/?>", view.get("local") or "", maxsplit=1)[0].replace(" | ", ", ").strip()
    param = detail.get("param") if isinstance(detail, dict) else None
    if isinstance(param, dict):
        if param.get("vaga_home_office"):
            location = f"{location} (Remoto)" if location else "Remoto"
        elif param.get("vaga_hibrida"):
            location = f"{location} (Híbrido)"
    jp = job_posting(detail) if detail is not None else None
    facts = [f"Bolsa-auxílio: {view['bolsa_valor']}"] if view.get("bolsa_valor") else []
    parts = (rec["vaga"].get("regex_filtro") or "").split("|")
    if len(parts) > 2 and parts[2].strip():
        facts.append(f"Subárea informada pelo Nube: {parts[2].strip()}")
    description = "\n".join(facts)
    posted = None
    if jp:
        description = f"{jp.get('description') or ''}\n\n{description}".strip()
        posted = jp.get("datePosted")
        org = ((jp.get("hiringOrganization") or {}).get("name") or "").strip()
        if org and "nube" not in fold(org):
            company = company or org
    return RawPosting(
        source_job_id=job_id,
        title=f"{kind} em {area} (cód. {job_id})",
        url=BASE + (view.get("url") or f"/detalhes-vaga/{job_id}"),
        company=company,
        location=location,
        description=description,
        posted_at=posted,
        raw={"area": area, "valid_through": (jp or {}).get("validThrough"), "detail": jp is not None},
    )


def _detail_params(url: str) -> dict | None:
    m = _URL.search(urlsplit(url).path)
    return {"id_vaga": m.group(1), "titulo": m.group(2)} if m else None


class NubeConnector(Connector):
    id, name, tier, mode, kind = "nube", "Nube", 2, "auto", "board"
    # A lista do painel público só traz vagas abertas para candidatura.
    listing_confirms_active = True

    def build_queries(self, profile: Profile, settings: AppSettings) -> list[Query]:
        return [Query(term="estágios de tecnologia")]

    async def collect(self, query: Query, page: int, http: HttpClient) -> CollectResult:
        data = await http.get_json(f"{BASE}/api/portal/buscar_listagem_vagas",
                                   params={"offset": 0, "limite": LIST_LIMIT})
        postings = []
        for rec in _records(data):
            if not wanted(rec):
                continue
            params = _detail_params(rec["view"].get("url") or "")
            detail = None
            if params:
                try:
                    detail = await http.get_json(f"{BASE}/api/portal/buscar-detalhes-vaga/json", params=params)
                except NotFoundError:
                    continue
                except SourceUnavailable:
                    detail = None  # fica com os dados da lista
            postings.append(to_posting(rec, detail))
        return CollectResult(postings, has_more=False, total_pages=1)

    async def validate(self, url: str, title: str, http: HttpClient) -> liveness.Verdict:
        params = _detail_params(url)
        if not params:
            return await liveness.check(url, title, http)
        try:
            detail = await http.get_json(f"{BASE}/api/portal/buscar-detalhes-vaga/json", params=params)
        except NotFoundError:
            return liveness.Verdict("link_invalido", ["O Nube não encontrou mais esta vaga."])
        except SourceUnavailable as exc:
            # O portal responde erro 500 para código de vaga inexistente (conferido em 07/12/2026), mas 500 também
            # pode ser falha passageira: sem outra evidência, fica não confirmada.
            return liveness.Verdict("nao_confirmada", [
                "O Nube respondeu com erro ao abrir esta vaga (acontece quando ela sai do ar, mas também em falha "
                f"passageira): {exc.message}"])
        jp = job_posting(detail)
        if not jp:
            return liveness.Verdict("nao_confirmada", ["O Nube respondeu, mas sem os dados da vaga."])
        until = parse_date(str(jp.get("validThrough") or ""))
        if until and until < datetime.now(UTC):
            return liveness.Verdict("expirada", [f"Os dados da vaga dizem que ela vale até {until.date().isoformat()}."])
        evidence = ["Detalhe da vaga disponível agora no Nube"]
        if until:
            evidence.append(f"válida até {until.date().isoformat()}")
        return liveness.Verdict("ativa_confirmada", evidence)
