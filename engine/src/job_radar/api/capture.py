"""Rotas do modo captura (telinha que analisa a vaga copiada, sem salvar até o usuário pedir)."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from job_radar.assisted.importer import ImportError_
from job_radar.capture.service import CaptureError, CaptureService


class CaptureTextIn(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)


class CaptureEditIn(BaseModel):
    title: str = Field(default="", max_length=300)
    company: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=200)


class CaptureSaveIn(CaptureEditIn):
    url: str | None = Field(default=None, max_length=2000)


def _err(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"detail": message}, status_code=status)


def capture_router(capture: CaptureService,
                   open_window: Callable[[Callable[[], None]], None] | None) -> APIRouter:
    r = APIRouter()

    @r.get("/capture/state")
    def capture_state() -> dict:
        return capture.state()

    @r.post("/capture/start")
    def capture_start() -> dict:
        return capture.start()

    @r.post("/capture/stop")
    def capture_stop() -> dict:
        return capture.stop()

    @r.post("/capture/window")
    def capture_window():
        """Abre a telinha (janela pequena, sempre por cima). Só existe no app de verdade, não no navegador."""
        if open_window is None:
            return _err("A telinha só abre pelo app instalado. No navegador, abra esta mesma página com ?view=capture.",
                        409)
        open_window(capture.stop)
        return {"opened": True}

    @r.post("/capture/text")
    def capture_text(body: CaptureTextIn):
        """Mesmo efeito de copiar: útil se a leitura automática da área de transferência não estiver disponível."""
        if not capture.active:
            capture.start()
        if not capture.handle_text(body.text):
            return _err("Não parece um anúncio de vaga. Copie a página inteira da vaga (Ctrl+A, Ctrl+C).")
        return capture.state()

    @r.post("/capture/edit")
    def capture_edit(body: CaptureEditIn):
        try:
            return capture.edit(body.title, body.company, body.location)
        except CaptureError as e:
            return _err(str(e))

    @r.post("/capture/ignore")
    def capture_ignore() -> dict:
        return capture.ignore()

    @r.post("/capture/save")
    def capture_save(body: CaptureSaveIn):
        try:
            return capture.save(body.title, body.company, body.location, body.url)
        except CaptureError as e:
            return _err(str(e))
        except ImportError_ as e:
            return _err(e.message)

    return r
