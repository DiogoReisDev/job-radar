"""Rotas da gestão de candidaturas e da ficha da vaga."""

from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.concurrency import run_in_threadpool

from job_radar.db.tracking_repo import Filters
from job_radar.pipeline.engine import SearchEngine
from job_radar.tracking.models import BulkIn, Status, TrackingUpdate
from job_radar.tracking.service import TrackingService


def opportunities_router(engine: SearchEngine, tracking: TrackingService) -> APIRouter:
    r = APIRouter(prefix="/opportunities")

    @r.get("/{opp_id}")
    async def detail(opp_id: int) -> dict:
        """Ficha completa: dados da vaga, notas com motivos, atividade, acompanhamento e histórico de status."""
        return await run_in_threadpool(tracking.detail, opp_id)

    @r.post("/{opp_id}/revalidate")
    async def revalidate(opp_id: int) -> dict:
        await run_in_threadpool(engine.revalidate, opp_id)
        return await run_in_threadpool(tracking.detail, opp_id)

    @r.put("/{opp_id}/tracking")
    async def update(opp_id: int, body: TrackingUpdate) -> dict:
        result = await run_in_threadpool(tracking.update, opp_id, body)
        engine.notify_changed()
        return result

    @r.delete("/{opp_id}")
    async def delete(opp_id: int, block_future: bool = True) -> dict:
        result = await run_in_threadpool(tracking.delete, [opp_id], block_future)
        engine.notify_changed()
        return result

    @r.post("/bulk")
    async def bulk(body: BulkIn) -> dict:
        result = await run_in_threadpool(tracking.bulk, body)
        engine.notify_changed()
        return result

    return r


def tracking_router(tracking: TrackingService) -> APIRouter:
    r = APIRouter(prefix="/tracking")

    @r.get("/summary")
    async def summary() -> dict:
        """Contadores (nova, enviar, enviada, sem interesse, arquivada, total) e candidaturas por plataforma."""
        return await run_in_threadpool(tracking.summary)

    @r.get("/options")
    async def options() -> dict:
        return await run_in_threadpool(tracking.options)

    @r.get("/opportunities")
    async def search(status: Status | None = None, source: str | None = None, category: str | None = None,
                     company: str = Query("", max_length=200), title: str = Query("", max_length=200),
                     q: str = Query("", max_length=200), date_from: str | None = None, date_to: str | None = None,
                     limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)) -> dict:
        """Histórico permanente com filtros (plataforma, empresa, cargo, data, status, categoria) e busca por texto."""
        f = Filters(status=status, source=source or None, category=category or None, company=company, title=title,
                    q=q, date_from=date_from or None, date_to=date_to or None)
        return await run_in_threadpool(tracking.search, f, limit, offset)

    @r.delete("/orphan-blocks")
    async def clear_orphans() -> dict:
        return await run_in_threadpool(tracking.clear_orphan_blocks)

    return r
