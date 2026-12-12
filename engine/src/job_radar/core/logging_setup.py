"""Logs com filtro de dados pessoais.

Todo registro passa por `redact()` antes de ir para o arquivo: e-mails, telefones, CPF
e os termos sensíveis do perfil (nome, links pessoais) são substituídos.
"""

from __future__ import annotations

import logging
import re
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
_PHONE = re.compile(r"(\+?55\s?)?\(?\b\d{2}\)?[\s-]?9?\d{4}[\s-]?\d{4}\b")

_lock = threading.Lock()
_sensitive_terms: set[str] = set()


def set_sensitive_terms(terms: list[str]) -> None:
    """Define termos que nunca podem aparecer em log (ex.: nome completo, URL do LinkedIn)."""
    cleaned = {t.strip() for t in terms if t and len(t.strip()) >= 3}
    with _lock:
        _sensitive_terms.clear()
        _sensitive_terms.update(cleaned)


def redact(text: str) -> str:
    text = _EMAIL.sub("[email]", text)
    text = _CPF.sub("[cpf]", text)
    text = _PHONE.sub("[telefone]", text)
    with _lock:
        terms = sorted(_sensitive_terms, key=len, reverse=True)
    for term in terms:
        text = re.sub(re.escape(term), "[pessoal]", text, flags=re.IGNORECASE)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = None
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = redact(record.exc_text)
        return True


def setup_logging(logs_dir: Path, level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(level.upper() if level else "INFO")
    for h in list(root.handlers):
        if getattr(h, "_jobradar", False):
            root.removeHandler(h)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handlers: list[logging.Handler] = [
        RotatingFileHandler(logs_dir / "jobradar.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"),
    ]
    if sys.stderr is not None:  # no .exe sem console não existe stderr
        handlers.append(logging.StreamHandler())
    for h in handlers:
        h.setFormatter(fmt)
        h.addFilter(RedactingFilter())
        h._jobradar = True  # type: ignore[attr-defined]
        root.addHandler(h)
