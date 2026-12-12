"""Himalayas (himalayas.app): vagas remotas, filtradas pela própria API para as abertas a quem mora no Brasil.

Termos (himalayas.app/terms, lidos em 08/12/2026): a cláusula 30 proíbe robôs e raspagem do **site**, mas a 30A
e a 113 liberam a **API pública** "em integrações pessoais e comerciais", sem pedir autorização, com condições:
(a) a candidatura usa o `applicationLink` da API (não trocar pelo link direto da empresa/ATS);
(b) identificar o Himalayas como fonte, com link para a vaga no Himalayas;
(d) respeitar os limites de requisição e tirar as vagas que expiraram.
Por isso o app só usa a API (nem a validação abre a página da vaga): `GET /jobs/api/search` com `q=<termo>`,
`country=BR` (inclui as vagas "worldwide" abertas ao Brasil), `seniority=Entry-level` e `ai_training=hide`.
Só a 1ª página de cada termo (até 20 vagas, por relevância): o robots.txt do Himalayas bloqueia `/jobs/*?page=` e
`/jobs*&page=`, o que também pega a paginação da API, então o app não pede `page`. Um termo do perfil = 1 requisição.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from job_radar.intel import liveness
from job_radar.intel.keywords import fold
from job_radar.intel.normalize import html_to_text
from job_radar.net.errors import FetchError
from job_radar.net.http import HttpClient
from job_radar.settings.models import AppSettings, Profile

from .base import CollectResult, Connector, ConnectorError, Query, RawPosting
from .queries import search_terms

API = "https://himalayas.app/jobs/api/search"
PAGE_SIZE = 20
BASE_PARAMS = {"country": "BR", "seniority": "Entry-level", "ai_training": "hide"}
# O nível já vai no filtro `seniority`; deixar "Júnior" no texto só atrapalha a relevância.
_LEVEL = re.compile(r"\b(?:j[uú]nior|jr)\b\.?", re.I)
_KIND = {"Intern": "Estágio", "Full Time": "Tempo integral", "Part Time": "Meio período",
         "Contractor": "PJ / prestador de serviço (contractor)", "Temporary": "Temporário",
         "Volunteer": "Voluntário"}


def _jobs(data: object) -> list[dict]:
    jobs = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(jobs, list):
        raise ConnectorError("O Himalayas respondeu num formato inesperado (sem a lista 'jobs').")
    return [j for j in jobs if isinstance(j, dict) and j.get("guid") and j.get("title")]


def _epoch(value: object) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(value), UTC)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def location(job: dict) -> str:
    places = job.get("locationRestrictions") or []
    if not places:
        return "Remoto (qualquer país)"
    if [p for p in places if p != "Brazil"]:
        return "Remoto (Brasil e outros países)"
    return "Remoto (Brasil)"


def to_posting(job: dict) -> RawPosting:
    facts = []
    kind = job.get("employmentType") or ""
    if kind:
        facts.append(f"Tipo de contratação (Himalayas): {_KIND.get(kind, kind)}")
    if job.get("seniority"):
        facts.append("Nível (Himalayas): " + ", ".join(job["seniority"]))
    if job.get("minSalary") or job.get("maxSalary"):
        rng = " – ".join(str(v) for v in (job.get("minSalary"), job.get("maxSalary")) if v)
        facts.append(f"Salário: {rng} {job.get('currency') or ''} ({job.get('salaryPeriod') or 'período não informado'})")
    if job.get("categories"):
        facts.append("Categorias: " + ", ".join(c.replace("-", " ") for c in job["categories"][:6]))
    facts.append("Fonte: Himalayas (vaga remota; candidatura pelo link do Himalayas)")
    text = html_to_text(job.get("description") or "") or (job.get("excerpt") or "")
    posted = _epoch(job.get("pubDate"))
    until = _epoch(job.get("expiryDate"))
    title = job["title"].strip()
    if kind == "Intern" and not any(w in fold(title) for w in ("estag", "intern", "trainee")):
        title = f"{title} (estágio)"
    link = job.get("applicationLink") or job["guid"]
    return RawPosting(
        source_job_id=job["guid"],
        title=title,
        url=job["guid"],
        apply_url=link,
        company=(job.get("companyName") or "").strip(),
        location=location(job),
        description=f"{text}\n\n" + "\n".join(facts),
        posted_at=posted.isoformat() if posted else None,
        raw={"company_slug": job.get("companySlug"), "expires": until.isoformat() if until else None,
             "employment_type": kind},
    )


class HimalayasConnector(Connector):
    id, name, tier, mode, kind = "himalayas", "Himalayas (remotas)", 4, "auto", "board"
    # A busca da API só devolve vagas publicadas e não expiradas.
    listing_confirms_active = True

    def build_queries(self, profile: Profile, settings: AppSettings) -> list[Query]:
        out: list[Query] = []
        seen: set[str] = set()
        for term in search_terms(profile):
            q = " ".join(_LEVEL.sub(" ", term).split())
            if q and q.lower() not in seen:
                seen.add(q.lower())
                out.append(Query(term=q))
        return out

    async def collect(self, query: Query, page: int, http: HttpClient) -> CollectResult:
        data = await http.get_json(API, params={"q": query.term, **BASE_PARAMS})
        return CollectResult([to_posting(j) for j in _jobs(data)], has_more=False, total_pages=1)

    async def validate(self, url: str, title: str, http: HttpClient) -> liveness.Verdict:
        # Sem abrir a página (os Termos só liberam a API): procura a vaga pela empresa na própria busca.
        parts = url.rstrip("/").split("/")
        slug = parts[parts.index("companies") + 1] if "companies" in parts and len(parts) > parts.index("companies") + 1 \
            else ""
        if not slug:
            return liveness.Verdict("nao_confirmada", ["Link do Himalayas em formato desconhecido."])
        try:
            jobs = _jobs(await http.get_json(API, params={"company": slug, "q": title}))
        except (FetchError, ConnectorError) as exc:
            return liveness.Verdict("nao_confirmada", [f"Não foi possível consultar o Himalayas: {exc}"])
        found = next((j for j in jobs if j["guid"] == url), None)
        if not found:
            if len(jobs) >= PAGE_SIZE:  # página cheia: pode estar na seguinte, que o robots.txt não deixa pedir
                return liveness.Verdict("nao_confirmada", ["A vaga não está entre as 20 primeiras dessa empresa."])
            return liveness.Verdict("expirada", ["A vaga não aparece mais na API do Himalayas para essa empresa."])
        until = _epoch(found.get("expiryDate"))
        if until and until < datetime.now(UTC):
            return liveness.Verdict("expirada", [f"O Himalayas diz que ela vale até {until.date().isoformat()}."])
        evidence = ["A vaga aparece agora na API do Himalayas"]
        if until:
            evidence.append(f"válida até {until.date().isoformat()}")
        return liveness.Verdict("ativa_confirmada", evidence)
