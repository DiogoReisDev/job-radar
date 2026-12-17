"""Arquivos de currículo prontos para enviar (PDF/Word), na pasta `curriculos` dos dados do app.

Ficam SEM cifra, de propósito: o usuário precisa achar o arquivo e anexar no site da vaga. O resto do currículo
(texto, tecnologias) continua cifrado no banco. Nome e conteúdo nunca vão para o log.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

DIR_NAME = "curriculos"
MAX_BYTES = 5 * 1024 * 1024
MAX_STEM = 100
# extensão -> começo esperado do arquivo (assinatura)
SIGNATURES = {".pdf": b"%PDF", ".docx": b"PK\x03\x04", ".odt": b"PK\x03\x04", ".doc": b"\xd0\xcf\x11\xe0"}
_RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)$", re.I)


class ResumeFileError(ValueError):
    """Arquivo ou nome recusado — mensagem pronta para a tela."""


def attachable(filename: str) -> bool:
    return Path(filename).suffix.lower() in SIGNATURES


def check_content(filename: str, content: bytes) -> str:
    """Confere tipo e tamanho; devolve a extensão."""
    ext = Path(filename).suffix.lower()
    if ext not in SIGNATURES:
        raise ResumeFileError("Use um arquivo PDF ou Word (.docx, .doc ou .odt): é o que os sites de vagas aceitam.")
    if not content:
        raise ResumeFileError("Arquivo vazio.")
    if len(content) > MAX_BYTES:
        raise ResumeFileError("Arquivo maior que 5 MB.")
    if not content.startswith(SIGNATURES[ext]):
        raise ResumeFileError(f"O conteúdo não parece ser um arquivo {ext} de verdade.")
    return ext


def safe_name(name: str, ext: str) -> str:
    """Nome válido no Windows, sem pasta no meio e com a extensão certa."""
    base = re.split(r"[\\/]", name.strip())[-1]
    if base.lower().endswith(ext):
        base = base[: -len(ext)]
    base = re.sub(r'[<>:"|?*\x00-\x1f]+', " ", base)
    base = re.sub(r"\s+", " ", base).strip(" .")[:MAX_STEM].strip(" .")
    if not base:
        raise ResumeFileError("Dê um nome para o arquivo.")
    if _RESERVED.match(base):
        raise ResumeFileError("Esse nome é reservado pelo Windows. Escolha outro.")
    return base + ext


class ResumeFiles:
    def __init__(self, directory: Path):
        self.dir = Path(directory)

    def path(self, name: str) -> Path:
        p = self.dir / name
        if not name or p.parent != self.dir or Path(name).name != name:
            raise ResumeFileError("Nome de arquivo inválido.")
        return p

    def _free_name(self, name: str, current: str) -> str:
        stem, ext = Path(name).stem, Path(name).suffix
        candidate, n = name, 2
        while (self.dir / candidate).exists() and candidate.lower() != current.lower():
            candidate = f"{stem} ({n}){ext}"
            n += 1
        return candidate

    def save(self, name: str, content: bytes, current: str = "") -> str:
        """Grava (trocando o arquivo `current` do mesmo currículo) e devolve o nome usado."""
        ext = check_content(name, content)
        final = self._free_name(safe_name(name, ext), current)
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / f".{os.getpid()}.tmp"
        try:
            tmp.write_bytes(content)
            os.replace(tmp, self.path(final))
        except OSError as exc:
            tmp.unlink(missing_ok=True)
            raise ResumeFileError("Não consegui gravar o arquivo. Se ele estiver aberto em outro programa, "
                                  "feche e tente de novo.") from exc
        if current and current.lower() != final.lower():
            self.delete(current)
        return final

    def rename(self, current: str, new: str) -> str:
        src = self.path(current)
        if not src.is_file():
            raise ResumeFileError("O arquivo não está mais na pasta. Anexe de novo.")
        final = self._free_name(safe_name(new, src.suffix.lower()), current)
        try:
            os.replace(src, self.path(final))
        except OSError as exc:
            raise ResumeFileError("Não consegui renomear. Se o arquivo estiver aberto, feche e tente de novo.") from exc
        return final

    def delete(self, name: str) -> None:
        if not name:
            return
        try:
            self.path(name).unlink(missing_ok=True)
        except OSError as exc:
            raise ResumeFileError("Não consegui apagar o arquivo. Se ele estiver aberto, feche e tente de novo.") from exc
