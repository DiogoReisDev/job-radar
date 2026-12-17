"""Modelos de perfil, currículo e preferências. Validados com pydantic.

Regra: nada aqui presume competência. Tecnologias só valem com o nível que o usuário declarou.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Modality = Literal["presencial", "hibrido", "remoto"]
ContractType = Literal["estagio", "clt", "pj", "trainee", "temporario"]
Seniority = Literal["estagio", "trainee", "junior", "sem_senioridade"]
Category = Literal[
    "backend", "software", "python", "apis_integracoes", "fullstack",
    "qa", "rpa_automacao", "frontend_estagio",
]
AvoidCategory = Literal["infraestrutura", "redes", "suporte", "devops_sre", "servidores", "ambientes_corporativos"]
TechLevel = Literal["basico", "intermediario", "avancado"]
LangLevel = Literal["basico", "intermediario", "avancado", "fluente", "nativo"]
# Áreas que um currículo destaca (mesmas chaves do classificador de vagas): servem para indicar qual enviar.
ResumeFocus = Literal["software_geral", "backend", "fullstack", "frontend", "mobile", "qa", "rpa_automacao", "dados"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _clean_list(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for v in values:
        v = v.strip()
        if v and v.lower() not in seen:
            seen.add(v.lower())
            out.append(v)
    return out


# ---------------- perfil ----------------

class PersonalData(_Model):
    full_name: str = ""
    email: str = ""
    phone: str = ""
    city: str = ""
    linkedin_url: str = ""
    github_url: str = ""
    portfolio_url: str = ""


class Location(_Model):
    city: str = Field(min_length=1)
    state: str = Field(default="SP", min_length=2, max_length=2)


# Sugestões oferecidas na tela Perfil (botão "Usar sugestões"); o perfil novo começa vazio.
SUGGESTED_SEARCH_TERMS = [
    "Desenvolvedor Backend Júnior", "Desenvolvedor de Software Júnior", "Desenvolvedor Python Júnior",
    "Estágio Backend", "Estágio Engenharia de Software", "Desenvolvedor de APIs e Integrações",
    "Desenvolvedor de Sistemas", "Desenvolvedor Full Stack Júnior", "Estágio Full Stack",
    "Estágio Desenvolvimento de Software", "QA Júnior", "Analista de Testes Júnior",
    "Automação de Testes", "Estágio QA", "Estágio Engenharia de Qualidade", "Desenvolvedor RPA Júnior",
    "Analista de Automação Júnior", "Estágio RPA", "Estágio Automação", "Desenvolvedor de Automação Python",
    "Estágio Frontend", "Estágio React", "Estágio Desenvolvimento Web",
]


class Profile(_Model):
    """Perfil novo começa EM BRANCO: cada usuário preenche (a tela guia). Lista vazia = sem preferência ainda
    (não filtra nem tira pontos), nunca "recusa tudo"."""

    personal: PersonalData = PersonalData()
    headline: str = ""
    locations: list[Location] = Field(default_factory=list)
    accept_remote_brazil: bool = True
    allow_region_expansion: bool = False
    modalities: list[Modality] = Field(default_factory=list)
    contract_types: list[ContractType] = Field(default_factory=list)
    seniorities: list[Seniority] = Field(default_factory=list)
    max_years_required: int = Field(default=2, ge=0, le=10)
    min_salary: float | None = Field(default=None, ge=0)
    priority_categories: list[Category] = Field(default_factory=list)
    avoid_categories: list[AvoidCategory] = Field(default_factory=list)
    search_terms: list[str] = Field(default_factory=list)
    positive_keywords: list[str] = Field(default_factory=list)
    negative_keywords: list[str] = Field(default_factory=list)

    @field_validator("search_terms", "positive_keywords", "negative_keywords")
    @classmethod
    def _dedupe(cls, v: list[str]) -> list[str]:
        return _clean_list(v)

    def sensitive_terms(self) -> list[str]:
        p = self.personal
        return [p.full_name, p.email, p.phone, p.linkedin_url, p.github_url, p.portfolio_url]


# ---------------- currículo ----------------

class Experience(_Model):
    company: str = ""
    role: str = ""
    start: str = Field(default="", description="AAAA-MM")
    end: str = Field(default="", description="AAAA-MM; vazio = emprego atual")
    description: str = ""
    technologies: list[str] = Field(default_factory=list)


class Education(_Model):
    institution: str = ""
    course: str = ""
    degree: Literal["tecnico", "graduacao", "tecnologo", "bacharelado", "licenciatura", "pos", "outro"] = "graduacao"
    status: Literal["a_iniciar", "cursando", "concluido", "trancado", "nao_concluido"] = "cursando"
    start: str = ""
    end_expected: str = ""


class Project(_Model):
    name: str = ""
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    url: str = ""


class Technology(_Model):
    name: str = Field(min_length=1)
    level: TechLevel = "basico"


class Language(_Model):
    name: str = Field(min_length=1)
    level: LangLevel = "basico"


class ResumeData(_Model):
    summary: str = ""
    experiences: list[Experience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    technologies: list[Technology] = Field(default_factory=list)
    languages: list[Language] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    focus: list[ResumeFocus] = Field(default_factory=list)  # vazio = o app deduz pelo texto
    doc_language: Literal["pt", "en"] = "pt"                 # idioma em que o arquivo está escrito

    @field_validator("focus")
    @classmethod
    def _unique_focus(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))

    @field_validator("skills", "certifications")
    @classmethod
    def _dedupe(cls, v: list[str]) -> list[str]:
        return _clean_list(v)


class ResumeIn(_Model):
    name: str = Field(min_length=1, max_length=80)
    data: ResumeData = ResumeData()


class ResumeFile(BaseModel):
    """Arquivo pronto para enviar, na pasta `curriculos` dos dados do app."""

    name: str
    path: str
    size: int
    added_at: str | None
    missing: bool  # o usuário apagou ou moveu o arquivo por fora do app


class ResumeOut(ResumeIn):
    id: int
    is_primary: bool
    created_at: str
    updated_at: str
    file: ResumeFile | None = None
    inferred_focus: list[ResumeFocus] = Field(default_factory=list)  # usado na indicação quando `focus` está vazio


# ---------------- preferências do app ----------------

class FitBands(_Model):
    excellent: int = Field(default=85, ge=0, le=100)
    good: int = Field(default=70, ge=0, le=100)
    intermediate: int = Field(default=55, ge=0, le=100)

    @model_validator(mode="after")
    def _order(self) -> FitBands:
        if not (self.excellent > self.good > self.intermediate):
            raise ValueError("As faixas precisam ser decrescentes: excelente > boa > intermediária.")
        return self


class AppSettings(_Model):
    per_platform_limit: int = Field(default=10, ge=1, le=50)
    min_fit_score: int = Field(default=55, ge=0, le=100)
    fit_bands: FitBands = FitBands()
    rank_weight_fit: float = Field(default=0.7, ge=0, le=1)
    ttl_confirmed_hours: int = Field(default=24, ge=1, le=720)
    ttl_probable_hours: int = Field(default=12, ge=1, le=720)
    ttl_unconfirmed_hours: int = Field(default=6, ge=1, le=720)
    ttl_dead_hours: int = Field(default=168, ge=1, le=2160)
    requests_per_second_per_host: float = Field(default=1.0, gt=0, le=5)
    max_concurrency_per_source: int = Field(default=2, ge=1, le=8)
    max_connections: int = Field(default=8, ge=1, le=32)
    auto_search_hours: int = Field(default=12, ge=0, le=168)  # 0 = desligada; só com o app aberto


class SourceOut(BaseModel):
    id: str
    name: str
    url: str
    tier: int
    mode: Literal["auto", "assisted", "manual"]
    enabled: bool
    implemented: bool
    note: str
    last_ok_at: str | None
    last_error: str | None


class CompanyIn(_Model):
    company: str = Field(min_length=1, max_length=120)
    ats: Literal["desconhecido", "gupy", "greenhouse", "lever", "ashby", "workday", "smartrecruiters",
                 "workable", "site_proprio", "outro"] = "desconhecido"
    board: str = Field(default="", max_length=300)
    enabled: bool = True


class CompanyOut(CompanyIn):
    id: int
    verified_at: str | None
    created_at: str
