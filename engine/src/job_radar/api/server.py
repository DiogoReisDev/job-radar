"""API local (FastAPI). Só traduz HTTP <-> núcleo; nenhuma regra de negócio aqui.

Segurança: escuta só em 127.0.0.1 e exige o token da sessão no cabeçalho X-JobRadar-Token
em todas as rotas /api (exceto /api/health).
"""

from __future__ import annotations

import base64
import binascii
import hmac
import logging
import sqlite3
from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from job_radar import __version__
from job_radar.assisted.importer import ImportService
from job_radar.capture.service import CaptureService
from job_radar.connectors.discovery import BoardDiscovery, DiscoveryError
from job_radar.connectors.queries import keyword_queries, search_terms
from job_radar.core.crypto import CryptoError
from job_radar.core.shell import show_in_folder
from job_radar.db.repositories import NotFound
from job_radar.pipeline.engine import EngineError, SearchEngine, default_http
from job_radar.settings import resume_files, resume_import
from job_radar.settings.defaults import SUGGESTED_BOARDS
from job_radar.settings.models import (
    SUGGESTED_SEARCH_TERMS,
    AppSettings,
    CompanyIn,
    CompanyOut,
    Profile,
    ResumeIn,
    ResumeOut,
    SourceOut,
)
from job_radar.settings.service import ConfigService
from job_radar.tracking.service import TrackingBusy, TrackingError, TrackingService

from .assisted import assisted_router
from .capture import capture_router
from .search import SSE_PATH, search_router
from .tracking import opportunities_router, tracking_router

log = logging.getLogger(__name__)
TOKEN_HEADER = "X-JobRadar-Token"


class ProfileOut(BaseModel):
    profile: Profile
    updated_at: str | None


class SavedAt(BaseModel):
    updated_at: str


class SearchTermsOut(BaseModel):
    terms: list[str]
    from_keywords: list[str]


class ResumeImportIn(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    content_b64: str = Field(min_length=1, max_length=7_200_000)  # ~5 MB em base64


class ResumeImportOut(BaseModel):
    resume: ResumeOut
    warnings: list[str]
    found: dict[str, int]


class ResumeFileNameIn(BaseModel):
    filename: str = Field(min_length=1, max_length=200)


class NotificationsReadIn(BaseModel):
    ids: list[int] | None = None  # vazio/None = marcar todos


class EnabledIn(BaseModel):
    enabled: bool


def _decode_file(body: ResumeImportIn) -> bytes:
    try:
        return base64.b64decode(body.content_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise resume_import.ResumeImportError("Arquivo inválido.") from exc


def create_app(config: ConfigService, token: str, static_dir: Path | None = None,
               engine: SearchEngine | None = None, tracking: TrackingService | None = None,
               open_capture_window: Callable[[Callable[[], None]], None] | None = None,
               show_file: Callable[[Path], bool] = show_in_folder) -> FastAPI:
    app = FastAPI(title="Job Radar", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def require_token(request: Request, call_next):
        path = request.url.path
        if path.startswith("/api/") and path != "/api/health":
            sent = request.headers.get(TOKEN_HEADER, "")
            if path == SSE_PATH:  # EventSource não envia cabeçalhos: token vai na query
                sent = request.query_params.get("token", "")
            if not hmac.compare_digest(sent.encode(), token.encode()):
                return JSONResponse({"detail": "Acesso não autorizado."}, status_code=401)
        return await call_next(request)

    @app.exception_handler(EngineError)
    async def _engine_error(_req: Request, exc: EngineError):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(resume_import.ResumeImportError)
    async def _resume_import(_req: Request, exc: resume_import.ResumeImportError):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(resume_files.ResumeFileError)
    async def _resume_file(_req: Request, exc: resume_files.ResumeFileError):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(NotFound)
    async def _not_found(_req: Request, exc: NotFound):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(DiscoveryError)
    async def _discovery(_req: Request, exc: DiscoveryError):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(TrackingError)
    async def _invalid(_req: Request, exc: TrackingError):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(TrackingBusy)
    async def _busy(_req: Request, exc: TrackingBusy):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(sqlite3.IntegrityError)
    async def _conflict(_req: Request, _exc: sqlite3.IntegrityError):
        return JSONResponse({"detail": "Registro duplicado ou inválido."}, status_code=409)

    @app.exception_handler(CryptoError)
    async def _crypto(_req: Request, exc: CryptoError):
        log.error("Erro de cifragem: %s", exc)
        return JSONResponse({"detail": "Não foi possível ler os dados protegidos deste usuário do Windows."},
                            status_code=500)

    api = APIRouter(prefix="/api")

    @api.get("/health")
    def health() -> dict:
        return {"ok": True, "version": __version__}

    @api.get("/status")
    def status() -> dict:
        return {"version": __version__, "db_version": config.db.user_version()}

    # avisos (sininho): vagas compatíveis nas empresas seguidas
    @api.get("/notifications")
    def notifications() -> dict:
        return config.notifications()

    @api.post("/notifications/read")
    def notifications_read(body: NotificationsReadIn) -> dict:
        unread = config.mark_notifications_read(body.ids)
        if engine is not None:
            engine.notify_changed()
        return {"unread": unread}

    @api.delete("/notifications/read")
    def notifications_clear_read() -> dict:
        return {"deleted": config.delete_read_notifications()}

    # perfil
    @api.get("/profile", response_model=ProfileOut)
    def get_profile() -> ProfileOut:
        profile, updated_at = config.get_profile()
        return ProfileOut(profile=profile, updated_at=updated_at)

    @api.put("/profile", response_model=SavedAt)
    def put_profile(profile: Profile) -> SavedAt:
        return SavedAt(updated_at=config.save_profile(profile))

    @api.get("/profile/suggestions")
    def profile_suggestions() -> dict:
        """Sugestões que a tela oferece (o perfil novo começa em branco)."""
        return {"search_terms": list(SUGGESTED_SEARCH_TERMS)}

    @api.post("/profile/search-terms", response_model=SearchTermsOut)
    def preview_search_terms(profile: Profile) -> SearchTermsOut:
        """Prévia (sem gravar) dos termos que a busca usaria com este perfil."""
        return SearchTermsOut(terms=search_terms(profile), from_keywords=keyword_queries(profile))

    # currículos
    @api.get("/resumes", response_model=list[ResumeOut])
    def list_resumes() -> list[ResumeOut]:
        return config.list_resumes()

    @api.post("/resumes", response_model=ResumeOut, status_code=201)
    def create_resume(data: ResumeIn) -> ResumeOut:
        return config.create_resume(data)

    @api.post("/resumes/import", response_model=ResumeImportOut, status_code=201)
    def import_resume(body: ResumeImportIn) -> ResumeImportOut:
        """Lê o arquivo (só regras locais) e grava como uma versão nova, para o usuário conferir e ajustar.
        PDF e Word também ficam guardados como o arquivo de envio dessa versão."""
        content = _decode_file(body)
        result = resume_import.import_file(body.filename, content)
        name = (Path(body.filename).stem.replace("_", " ").strip() or "Currículo importado")[:80]
        saved = config.create_resume(ResumeIn(name=name, data=result.data))
        if resume_files.attachable(body.filename):
            try:
                saved = config.attach_resume_file(saved.id, body.filename, content)
            except resume_files.ResumeFileError as exc:
                result.warnings.append(f"O currículo foi lido, mas o arquivo não foi guardado para envio: {exc}")
        log.info("Currículo importado de arquivo %s (%s)", Path(body.filename).suffix.lower(),
                 ", ".join(f"{k}={v}" for k, v in result.found.items()))  # só contagens; nunca o conteúdo
        return ResumeImportOut(resume=saved, warnings=result.warnings, found=result.found)

    @api.put("/resumes/{resume_id}", response_model=ResumeOut)
    def update_resume(resume_id: int, data: ResumeIn) -> ResumeOut:
        return config.update_resume(resume_id, data)

    @api.post("/resumes/{resume_id}/primary", status_code=204)
    def set_primary(resume_id: int) -> None:
        config.set_primary_resume(resume_id)

    @api.delete("/resumes/{resume_id}", status_code=204)
    def delete_resume(resume_id: int) -> None:
        config.delete_resume(resume_id)

    @api.put("/resumes/{resume_id}/file", response_model=ResumeOut)
    def attach_file(resume_id: int, body: ResumeImportIn) -> ResumeOut:
        """Guarda (ou troca) o arquivo que o usuário vai enviar com este currículo. Não mexe nos dados cadastrados."""
        return config.attach_resume_file(resume_id, body.filename, _decode_file(body))

    @api.post("/resumes/{resume_id}/file/name", response_model=ResumeOut)
    def rename_file(resume_id: int, body: ResumeFileNameIn) -> ResumeOut:
        return config.rename_resume_file(resume_id, body.filename)

    @api.delete("/resumes/{resume_id}/file", response_model=ResumeOut)
    def remove_file(resume_id: int) -> ResumeOut:
        return config.remove_resume_file(resume_id)

    @api.post("/resumes/{resume_id}/file/show")
    def show_resume_file(resume_id: int) -> dict:
        """Abre a pasta no Explorador com o arquivo selecionado, pronto para arrastar ou anexar."""
        file = config.get_resume(resume_id).file
        if file is None or file.missing:
            raise resume_files.ResumeFileError("O arquivo não está na pasta. Anexe de novo na tela Currículos.")
        return {"shown": show_file(Path(file.path))}

    # preferências
    @api.get("/settings", response_model=AppSettings)
    def get_settings() -> AppSettings:
        return config.get_settings()

    @api.put("/settings", response_model=AppSettings)
    def put_settings(settings: AppSettings) -> AppSettings:
        return config.save_settings(settings)

    # fontes
    @api.get("/sources", response_model=list[SourceOut])
    def list_sources() -> list[SourceOut]:
        return config.list_sources()

    @api.patch("/sources/{source_id}", status_code=204)
    def patch_source(source_id: str, body: EnabledIn) -> None:
        config.set_source_enabled(source_id, body.enabled)

    # empresas
    @api.get("/companies", response_model=list[CompanyOut])
    def list_companies() -> list[CompanyOut]:
        return config.list_companies()

    @api.post("/companies", response_model=CompanyOut, status_code=201)
    def create_company(data: CompanyIn) -> CompanyOut:
        return config.create_company(data)

    @api.put("/companies/{company_id}", response_model=CompanyOut)
    def update_company(company_id: int, data: CompanyIn) -> CompanyOut:
        return config.update_company(company_id, data)

    @api.delete("/companies/{company_id}", status_code=204)
    def delete_company(company_id: int) -> None:
        config.delete_company(company_id)

    boards = BoardDiscovery(config, default_http)

    @api.post("/companies/{company_id}/discover")
    async def discover_board(company_id: int) -> dict:
        """Procura o quadro da empresa nas APIs públicas do Greenhouse, Lever e Ashby (requisições reais)."""
        return await boards.discover(company_id)

    @api.post("/companies/{company_id}/verify")
    async def verify_board(company_id: int) -> dict:
        return await boards.verify(company_id)

    @api.get("/companies/suggestions")
    def board_suggestions() -> list[dict]:
        """Empresas com quadro público verificado que ainda não estão na lista."""
        have = {(c.ats, c.board.lower()) for c in config.list_companies()}
        return [s for s in SUGGESTED_BOARDS if (s["ats"], s["board"]) not in have]

    if engine is not None:
        api.include_router(search_router(engine))
        if tracking is None:
            tracking = TrackingService(engine.db, engine.intel, engine.source_names, engine.is_running)
        api.include_router(opportunities_router(engine, tracking))
        api.include_router(tracking_router(tracking))
        importer = ImportService(config, engine.intel, engine)
        api.include_router(assisted_router(engine, config, importer))
        app.state.capture = CaptureService(importer)
        api.include_router(capture_router(app.state.capture, open_capture_window))

    app.include_router(api)

    if static_dir and (static_dir / "index.html").is_file():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="ui")
    else:
        @app.get("/")
        def no_ui() -> JSONResponse:
            return JSONResponse({"detail": "Interface não compilada. Rode `npm run build` em ui/."}, status_code=503)

    return app
