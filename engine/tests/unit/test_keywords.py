"""Palavras-chave e termos de busca. Dados FICTÍCIOS."""

from job_radar.connectors.queries import keyword_queries, search_terms
from job_radar.intel.keywords import canonical, contains, dedupe, same
from job_radar.settings.models import Profile


def test_synonyms_are_unified():
    assert canonical("js") == "JavaScript"
    assert canonical("java script") == "JavaScript"
    assert canonical("NodeJS") == "Node.js"
    assert canonical("Pandas") == "Pandas"  # desconhecido volta como foi escrito
    assert same("JS", "JavaScript") and not same("Java", "JavaScript")
    assert dedupe(["JS", "javascript", "TypeScript", "ts", "Python"]) == ["JavaScript", "TypeScript", "Python"]


def test_contains_respects_word_boundaries():
    text = "Requisitos: JavaScript, NodeJS e C#. Desejável Postgres. Avaliação técnica."
    assert contains(text, "JS")              # sinônimo
    assert contains(text, "node.js")
    assert contains(text, "C#")
    assert contains(text, "PostgreSQL")
    assert not contains(text, "Java")        # Java ≠ JavaScript
    assert not contains(text, "Go")
    assert contains("Estágio em automação", "automacao")  # sem acento
    assert not contains("qualquer coisa", "  ")


def test_keywords_become_queries_with_selected_seniorities():
    p = Profile(search_terms=["QA Júnior"], positive_keywords=["js", "JavaScript", "Pandas"],
                seniorities=["estagio", "junior"])
    assert keyword_queries(p) == ["Estágio JavaScript", "JavaScript Júnior", "Estágio Pandas", "Pandas Júnior"]
    assert search_terms(p)[0] == "QA Júnior" and len(search_terms(p)) == 5

    only_trainee = Profile(search_terms=[], positive_keywords=["Python"], seniorities=["trainee"])
    assert keyword_queries(only_trainee) == ["Python"]


def test_search_terms_drop_duplicates_from_keywords():
    p = Profile(search_terms=["Estágio Python"], positive_keywords=["python"], seniorities=["estagio"])
    assert search_terms(p) == ["Estágio Python"]
