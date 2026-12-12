"""Links de busca prontos para as plataformas em modo assistido.

O app NÃO acessa essas plataformas: só monta o endereço da busca pública (termo × local) para o usuário
abrir no navegador dele. Formatos conferidos abrindo cada link no navegador em 07/12/2026 (ver
docs/PLATFORMS.md); o do LinkedIn não pôde ser conferido com resultados (pediu login ao navegador de teste).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import quote, quote_plus, urlencode

from job_radar.settings.models import Profile

STATE_NAME = {"SP": "São Paulo", "RJ": "Rio de Janeiro", "MG": "Minas Gerais", "PR": "Paraná",
              "SC": "Santa Catarina", "RS": "Rio Grande do Sul", "DF": "Distrito Federal", "BA": "Bahia",
              "PE": "Pernambuco", "CE": "Ceará", "GO": "Goiás", "ES": "Espírito Santo"}


@dataclass(frozen=True)
class Place:
    """Um local de busca: cidade (com UF) ou remoto (city vazio)."""

    city: str = ""
    state: str = ""

    @property
    def remote(self) -> bool:
        return not self.city

    @property
    def label(self) -> str:
        return "Remoto" if self.remote else self.city


def slug(text: str, sep: str = "-") -> str:
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", sep, t).strip(sep)


def _linkedin(term: str, p: Place) -> str:
    q = {"keywords": term, "f_E": "1,2", "f_TPR": "r604800"}  # estágio + nível inicial, última semana
    if p.remote:
        q.update(location="Brasil", f_WT="2")
    else:  # distance em milhas: 25 ≈ 40 km, pega as cidades vizinhas
        q.update(location=f"{p.city}, {STATE_NAME.get(p.state, p.state)}, Brasil", distance="25")
    return "https://www.linkedin.com/jobs/search/?" + urlencode(q, quote_via=quote)


def _indeed(term: str, p: Place) -> str:
    q = {"q": term, "l": "Remoto" if p.remote else f"{p.city}, {p.state}", "fromage": "7"}
    if not p.remote:
        q["radius"] = "50"  # km ao redor da cidade
    return "https://br.indeed.com/jobs?" + urlencode(q)


def _gupy(term: str, p: Place) -> str:
    # O portal lê os filtros do próprio caminho: /job-search/term=…&city=…&state=…
    parts = [f"term={quote(term)}"]
    if p.remote:
        parts.append("workplaceTypes[]=remote")
    else:
        parts += [f"city={quote(p.city)}", f"state={quote(STATE_NAME.get(p.state, p.state))}"]
    return "https://portal.gupy.io/job-search/" + "&".join(parts)


def _vagas(term: str, p: Place) -> str:
    where = "home-office" if p.remote else f"em-{slug(p.city)}"
    return f"https://www.vagas.com.br/vagas-de-{slug(term)}-{where}"


def _catho(term: str, p: Place) -> str:
    where = "home-office" if p.remote else f"{slug(p.city)}-{p.state.lower()}"
    return f"https://www.catho.com.br/vagas/{slug(term)}/{where}/"


def _infojobs(term: str, p: Place) -> str:
    what = quote_plus(slug(term, " "))
    if p.remote:
        return f"https://www.infojobs.com.br/vagas-de-emprego-{what}-trabalho-home-office.aspx"
    return f"https://www.infojobs.com.br/vagas-de-emprego-{what}-em-{slug(p.city)},-{p.state.lower()}.aspx"


def _trampos(term: str, p: Place) -> str:
    # tr = termo, lc = local. O filtro "Home office" no lc travou a busca do site no teste: remoto vai sem local.
    q = {"tr": term} if p.remote else {"tr": term, "lc": p.city}
    return "https://trampos.co/oportunidades/?" + urlencode(q, quote_via=quote)


def _coodesh(term: str, p: Place) -> str:
    return "https://coodesh.com/jobs?" + urlencode({"search": term}, quote_via=quote)  # local só pelos filtros da página


def _remotar(term: str, p: Place) -> str | None:
    return "https://remotar.com.br/search/jobs?" + urlencode({"q": term}) if p.remote else None  # só remotas


@dataclass(frozen=True)
class Platform:
    id: str
    build: Callable[[str, Place], str | None] | None
    note: str = ""
    fixed_url: str = ""
    term_only: bool = False  # o link não leva local: um link por termo


PLATFORMS: dict[str, Platform] = {
    "linkedin": Platform("linkedin", _linkedin, "Filtros: estágio e nível inicial, publicadas na última semana. "
                                                "A busca por cidade inclui as vizinhas (raio de uns 40 km)."),
    "gupy": Platform("gupy", _gupy, "Portal Gupy (todas as empresas que usam Gupy)."),
    "indeed": Platform("indeed", _indeed, "Publicadas nos últimos 7 dias. A busca por cidade inclui as vizinhas (raio "
                                       "de 50 km)."),
    "vagas_com": Platform("vagas_com", _vagas),
    "catho": Platform("catho", _catho),
    "infojobs": Platform("infojobs", _infojobs),
    "remotar": Platform("remotar", _remotar, "Só vagas remotas."),
    "geekhunter": Platform("geekhunter", None, "A lista pública não aceita termo no link; use a busca da página.",
                           fixed_url="https://www.geekhunter.com/pt/vagas"),
    "trampos": Platform("trampos", _trampos, "Remoto: o link vai sem local (o filtro de home office do site não "
                                             "funcionou no teste)."),
    "coodesh": Platform("coodesh", _coodesh, "O link leva só o termo; local e nível pelos filtros da página.",
                        term_only=True),
    "cia_estagios": Platform("cia_estagios", None, "A página de vagas não aceita termo no link; os filtros ficam "
                                                   "na própria página.",
                             fixed_url="https://www.ciadeestagios.com.br/vagas-de-estagio/#vagas"),
}


def places(profile: Profile) -> list[Place]:
    out = [Place(loc.city, loc.state.upper()) for loc in profile.locations]
    if profile.accept_remote_brazil and (not profile.modalities or "remoto" in profile.modalities):
        out.append(Place())
    return out


def link_key(platform_id: str, term: str, place: str) -> str:
    """Identifica um link de busca para lembrar que o usuário já o abriu."""
    return f"{platform_id}|{term}|{place}"


def build(platform_id: str, terms: list[str], where: list[Place]) -> list[dict]:
    """[{term, links: [{place, url, key}]}] — termos sem nenhum link (ex.: Remotar sem remoto) ficam de fora."""
    plat = PLATFORMS[platform_id]
    if plat.build is None:
        return []
    rows = []
    for term in terms:
        if plat.term_only:
            url = plat.build(term, Place())
            links = [{"place": "Todos os locais", "url": url}] if url else []
        else:
            links = [{"place": p.label, "url": url} for p in where if (url := plat.build(term, p))]
        for link in links:
            link["key"] = link_key(platform_id, term, link["place"])
        if links:
            rows.append({"term": term, "links": links})
    return rows
