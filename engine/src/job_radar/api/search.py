"""Rotas da busca + progresso ao vivo (Server-Sent Events)."""

from __future__ import annotations

import asyncio
import json
import time

from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from job_radar.pipeline.engine import SearchEngine

SSE_PATH = "/api/search/events"
SSE_POLL_S = 0.3
SSE_HEARTBEAT_S = 15.0


def search_router(engine: SearchEngine) -> APIRouter:
    r = APIRouter(prefix="/search")

    @r.get("/state")
    async def state() -> dict:
        return await run_in_threadpool(engine.snapshot)

    @r.post("/start")
    async def start() -> dict:
        await run_in_threadpool(engine.start)
        return await run_in_threadpool(engine.snapshot)

    @r.post("/pause")
    async def pause() -> dict:
        await run_in_threadpool(engine.pause)
        return await run_in_threadpool(engine.snapshot)

    @r.post("/resume")
    async def resume() -> dict:
        await run_in_threadpool(engine.resume)
        return await run_in_threadpool(engine.snapshot)

    @r.post("/stop")
    async def stop() -> dict:
        await run_in_threadpool(engine.stop)
        return await run_in_threadpool(engine.snapshot)

    @r.delete("/runs/{run_id}")
    async def clear(run_id: int) -> dict:
        await run_in_threadpool(engine.clear, run_id)
        return await run_in_threadpool(engine.snapshot)

    @r.get("/runs/{run_id}/postings")
    async def postings(run_id: int, source: str | None = None, limit: int = Query(50, ge=1, le=200),
                       offset: int = Query(0, ge=0)) -> list[dict]:
        return await run_in_threadpool(engine.postings, run_id, source, limit, offset)

    @r.get("/runs/{run_id}/opportunities")
    async def opportunities(run_id: int) -> dict:
        """Vagas deduplicadas e pontuadas: principais (até N por plataforma), fila secundária e descartadas."""
        return await run_in_threadpool(engine.opportunities, run_id)

    @r.get("/events")
    async def events(request: Request) -> StreamingResponse:
        async def stream():
            last = -1
            last_sent = time.monotonic()
            while not await request.is_disconnected():
                if engine.version != last:
                    last = engine.version
                    snap = await run_in_threadpool(engine.snapshot)
                    yield f"data: {json.dumps(snap, ensure_ascii=False)}\n\n"
                    last_sent = time.monotonic()
                elif time.monotonic() - last_sent > SSE_HEARTBEAT_S:
                    yield ": ok\n\n"
                    last_sent = time.monotonic()
                await asyncio.sleep(SSE_POLL_S)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return r

