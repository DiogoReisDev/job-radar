"""Palavras-chave: sinônimos, comparação tolerante e busca em texto.

Usado na montagem das consultas (busca) e, na Etapa 4, na compatibilidade.
Uma palavra-chave NÃO é uma competência declarada: só o currículo diz o que o usuário sabe.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

# Cada grupo: nome canônico primeiro, depois as formas equivalentes.
ALIAS_GROUPS: list[list[str]] = [
    ["JavaScript", "JS", "Java Script", "ECMAScript"],
    ["TypeScript", "TS", "Type Script"],
    ["Node.js", "Node", "NodeJS", "Node JS"],
    ["React", "ReactJS", "React.js", "React JS"],
    ["React Native", "ReactNative"],  # "RN" ficaria ambíguo com Rio Grande do Norte
    ["Next.js", "NextJS", "Next JS"],  # "Next" sozinho casaria com "next steps"
    ["Vue.js", "Vue", "VueJS"],
    ["Angular", "AngularJS"],
    ["Python", "Py"],
    ["C#", "CSharp", "C Sharp"],
    [".NET", "dotnet", "dot net", "ASP.NET"],
    ["C++", "CPP"],
    ["Go", "Golang"],
    ["PostgreSQL", "Postgres", "PSQL"],
    ["SQL Server", "MSSQL", "MS SQL", "SQLServer"],
    ["MongoDB", "Mongo"],
    ["Kubernetes", "K8s"],
    ["APIs REST", "API REST", "REST API", "RESTful", "REST"],
    ["QA", "Quality Assurance", "Garantia de Qualidade"],
    ["RPA", "Robotic Process Automation", "Automação Robótica de Processos"],
    ["CI/CD", "CI", "Integração Contínua"],
    ["HTML", "HTML5"],
    ["CSS", "CSS3"],
]


def fold(text: str) -> str:
    """Minúsculas, sem acento e com espaços simples — para comparar, nunca para exibir."""
    t = unicodedata.normalize("NFKD", text)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().lower()


@lru_cache(maxsize=1)
def _index() -> dict[str, int]:
    idx: dict[str, int] = {}
    for i, group in enumerate(ALIAS_GROUPS):
        for name in group:
            idx.setdefault(fold(name), i)
    return idx


def canonical(term: str) -> str:
    """Nome de exibição: 'js' -> 'JavaScript'. Termo desconhecido volta como foi escrito."""
    i = _index().get(fold(term))
    return ALIAS_GROUPS[i][0] if i is not None else term.strip()


def variants(term: str) -> set[str]:
    """Todas as formas (já em `fold`) que contam como o mesmo termo."""
    i = _index().get(fold(term))
    return {fold(n) for n in ALIAS_GROUPS[i]} if i is not None else {fold(term)}


def same(a: str, b: str) -> bool:
    return fold(b) in variants(a)


@lru_cache(maxsize=512)
def _pattern(term: str) -> re.Pattern[str]:
    # Fronteira = não ser letra/dígito, para que "Java" não case com "JavaScript" e "C#" funcione.
    alts = sorted((re.escape(v) for v in variants(term)), key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(alts) + r")(?![a-z0-9])")


def contains(text: str, term: str) -> bool:
    """O texto cita o termo (ou um sinônimo dele)?"""
    return bool(term.strip()) and _pattern(term).search(fold(text)) is not None


def dedupe(terms: list[str]) -> list[str]:
    """Remove repetidos considerando sinônimos; mantém o canônico e a ordem."""
    seen: set[str] = set()
    out: list[str] = []
    for t in terms:
        if not t.strip():
            continue
        key = fold(canonical(t))
        if key not in seen:
            seen.add(key)
            out.append(canonical(t))
    return out
