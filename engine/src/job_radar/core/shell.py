"""Abrir a pasta de um arquivo no Explorador do Windows, com ele já selecionado."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def show_in_folder(path: Path) -> bool:
    if sys.platform != "win32" or not path.is_file():
        return False
    subprocess.Popen(f'explorer /select,"{path}"')  # noqa: S603 - caminho montado pelo app, nome já validado
    return True
