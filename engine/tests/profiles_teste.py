"""Perfil FICTÍCIO (TESTE) usado nos testes de nota e busca.

O perfil padrão do app começa em branco; os testes precisam de preferências preenchidas.
"""

from __future__ import annotations

from job_radar.settings.models import SUGGESTED_SEARCH_TERMS, Location, Profile


def filled_profile(**overrides) -> Profile:
    base = dict(
        locations=[Location(city="Barueri"), Location(city="Osasco"), Location(city="São Paulo")],
        accept_remote_brazil=True,
        modalities=["presencial", "hibrido", "remoto"],
        contract_types=["estagio", "clt", "trainee"],
        seniorities=["estagio", "trainee", "junior", "sem_senioridade"],
        priority_categories=["backend", "software", "python", "apis_integracoes", "fullstack", "qa",
                             "rpa_automacao", "frontend_estagio"],
        avoid_categories=["infraestrutura", "redes", "suporte", "devops_sre", "servidores",
                          "ambientes_corporativos"],
        search_terms=list(SUGGESTED_SEARCH_TERMS),
    )
    base.update(overrides)
    return Profile(**base)
