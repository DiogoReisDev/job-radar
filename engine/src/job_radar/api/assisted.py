"""Rotas do modo assistido: links de busca e importação de vaga."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from job_radar.assisted import links
from job_radar.assisted.importer import ImportError_, ImportIn, ImportService
from job_radar.connectors.queries import search_terms
from job_radar.pipeline.engine import SearchEngine
from job_radar.settings.service import ConfigService


class OpenedIn(BaseModel):
    key: str = Field(min_length=3, max_length=400)


def assisted_router(engine: SearchEngine, config: ConfigService, importer: ImportService) -> APIRouter:
    r = APIRouter()

    @r.get("/assisted/links")
    def assisted_links() -> dict:
        """Links de busca das plataformas em modo assistido, a partir dos termos e locais do perfil.
        Nenhuma requisição é feita: são só endereços para abrir no navegador."""
        profile, _ = config.get_profile()
        terms = search_terms(profile)
        where = links.places(profile)
        out = []
        sources = {s.id: s for s in config.list_sources()}
        opened = config.assisted_opened()
        for pid, plat in links.PLATFORMS.items():  # ordem de prioridade: LinkedIn, Gupy, Indeed…
            s = sources.get(pid)
            if s is None or s.mode != "assisted":
                continue
            rows = links.build(s.id, terms, where)
            for row in rows:
                for link in row["links"]:
                    link["opened_at"] = opened.get(link["key"])
            fixed_key = links.link_key(s.id, "", "lista") if plat.fixed_url else None
            out.append({"id": s.id, "name": s.name, "enabled": s.enabled, "note": plat.note or s.note,
                        "source_note": s.note, "fixed_url": plat.fixed_url or None, "fixed_key": fixed_key,
                        "fixed_opened_at": opened.get(fixed_key) if fixed_key else None, "rows": rows})
        return {"platforms": out, "terms": len(terms), "places": [p.label for p in where]}

    @r.post("/assisted/opened")
    def assisted_opened(body: OpenedIn) -> dict:
        """Lembra que o usuário abriu este link de busca (a tela mostra "✓ aberta" por 7 dias)."""
        return {"key": body.key, "opened_at": config.mark_assisted_opened(body.key)}

    @r.post("/assisted/import")
    def import_job(body: ImportIn):
        try:
            result = importer.import_job(body)
        except ImportError_ as exc:
            return JSONResponse({"detail": exc.message}, status_code=422)
        engine.notify_changed()
        return {**result, "opportunity": engine.opportunity(result["opportunity_id"])}

    return r
