"""Erros de rede com mensagens para o usuário."""

from __future__ import annotations


class FetchError(Exception):
    """Base. `message` é legível pelo usuário."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class SourceBlocked(FetchError):
    """O site recusou o acesso (401/403, CAPTCHA, desafio anti-robô). Nunca tentamos contornar."""


class RobotsDisallowed(FetchError):
    """O robots.txt do site não permite acessar este endereço."""


class SourceUnavailable(FetchError):
    """Falha temporária que persistiu após as novas tentativas (timeout, 5xx, 429)."""


class NotFoundError(FetchError):
    """404/410."""


class RateLimited(FetchError):
    """A API avisou que a cota de consultas acabou (ex.: GitHub sem token: 60 por hora). Não é bloqueio:
    a fonte é encerrada nesta busca e volta a funcionar quando a cota renovar."""
