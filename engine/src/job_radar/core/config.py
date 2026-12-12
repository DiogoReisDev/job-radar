"""Variáveis de ambiente (.env). Só chaves opcionais — o app funciona sem nenhuma."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


def load_env(data_root: Path, extra: list[Path] | None = None) -> None:
    """Carrega .env da pasta de dados e, em desenvolvimento, da raiz do repositório.

    Variáveis já definidas no ambiente têm prioridade (override=False).
    """
    candidates = [data_root / ".env", *(extra or [])]
    for path in candidates:
        if path.is_file():
            load_dotenv(path, override=False)


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()

