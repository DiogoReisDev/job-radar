"""Motor de busca: fila persistente, fontes concorrentes, pausa/retomada/interrupção.

Roda num event loop asyncio próprio, numa thread separada da API e da janela.
Os métodos públicos são síncronos e seguros para chamar de qualquer thread.

Regras:
- Cada fonte tem seu laço e seu estado; exceção numa fonte nunca derruba as outras.
- Toda tarefa é persistida antes de rodar e é idempotente; pausar devolve as tarefas em
  andamento à fila, e continuar retoma de onde parou, sem refazer o que já foi concluído.
- Bloqueio (401/403/CAPTCHA/robots) para a fonte na hora, sem novas tentativas.
- Depois de cada página coletada, as vagas passam pela inteligência (deduplicação + notas);
  as que podem entrar na lista principal ganham uma tarefa de validação na fila da mesma fonte.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import sqlite3
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from job_radar.connectors.base import Connector, ConnectorError, Query, RawPosting
from job_radar.connectors.registry import available_connectors, demo_enabled
from job_radar.db import intel_repo, notify_repo, run_repo
from job_radar.db.connection import Database
from job_radar.intel import alerts
from job_radar.intel.service import IntelService, ValidationJob
from job_radar.net.errors import FetchError, RateLimited, RobotsDisallowed, SourceBlocked
from job_radar.net.http import HttpClient, HttpSettings
from job_radar.settings.models import AppSettings
from job_radar.settings.service import ConfigService

log = logging.getLogger(__name__)

FINAL_SOURCE_STATES = ("concluida", "erro", "bloqueada")


class EngineError(Exception):
    """Comando inválido para o estado atual. A mensagem vai direto para o usuário."""


def default_http(settings: AppSettings) -> HttpClient:
    return HttpClient(HttpSettings(
        requests_per_second_per_host=settings.requests_per_second_per_host,
        max_connections=settings.max_connections,
    ))


def _task_key(source_id: str, query: Query, page: int) -> str:
    """Identidade da tarefa dentro da execução (fonte + consulta + página)."""
    return f"{source_id}|{query.key()}|{page}"


def _validation_tasks(jobs: list[ValidationJob]) -> list[tuple[dict, str]]:
    return [({"opportunity_id": j.opportunity_id, "url": j.url, "title": j.title}, f"validate|{j.opportunity_id}")
            for j in jobs]


def _posting_row(p: RawPosting) -> dict[str, Any]:
    return {
        "source_job_id": p.source_job_id, "url": p.url, "apply_url": p.apply_url, "title": p.title,
        "company": p.company, "location": p.location, "description": p.description, "posted_at": p.posted_at,
        "raw": json.dumps(p.raw, ensure_ascii=False), "is_test": int(p.is_test),
    }


class SearchEngine:
    def __init__(self, db: Database, config: ConfigService,
                 connectors: Callable[[], list[Connector]] | None = None,
                 http_factory: Callable[[AppSettings], HttpClient] = default_http,
                 pause_grace_s: float = 5.0, max_consecutive_failures: int = 3, intel: IntelService | None = None):
        self.db = db
        self.config = config
        self.intel = intel or IntelService(db, config)
        self._connectors_provider = connectors or (lambda: available_connectors(config))
        self._http_factory = http_factory
        self.pause_grace_s = pause_grace_s
        self.max_consecutive_failures = max_consecutive_failures
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._run_task: asyncio.Task | None = None
        self._workers: dict[int, asyncio.Task] = {}
        self._auto_task: asyncio.Task | None = None
        # Busca automática (Preferências → auto_search_hours): 1ª checagem pouco depois de abrir, depois a cada 10 min.
        self.auto_first_delay_s = 90.0
        self.auto_check_every_s = 600.0
        self._halt: str | None = None  # None | "pause" | "stop"
        self._version = 0

    # ------------------------------------------------------------------ ciclo de vida
    def start_background(self) -> None:
        recovered = run_repo.recover_interrupted(self.db)
        if recovered:
            log.info("Busca interrompida no último fechamento foi marcada como pausada.")
        try:
            self.intel.http_cache.prune()
        except Exception:  # noqa: BLE001 - limpeza de cache nunca impede o app de abrir
            log.exception("Falha ao limpar caches antigos.")
        ready = threading.Event()

        def run() -> None:
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            ready.set()
            self._loop.run_forever()

        self._thread = threading.Thread(target=run, name="search-engine", daemon=True)
        self._thread.start()
        ready.wait(5)
        if self._loop:
            self._loop.call_soon_threadsafe(self._start_auto_loop)

    def _start_auto_loop(self) -> None:
        self._auto_task = asyncio.get_running_loop().create_task(self._auto_loop())

    async def _auto_loop(self) -> None:
        await asyncio.sleep(self.auto_first_delay_s)
        while True:
            try:
                await self.maybe_auto_start()
            except Exception:  # noqa: BLE001 - a checagem automática nunca derruba o motor
                log.exception("Falha na checagem da busca automática.")
            await asyncio.sleep(self.auto_check_every_s)

    async def maybe_auto_start(self, now: datetime | None = None) -> int | None:
        """Inicia uma busca se a automática estiver ligada e a última tiver começado há mais de N horas.

        Só depois da 1ª busca manual (para não buscar antes de o perfil estar configurado) e nunca por cima de
        uma busca em andamento ou pausada.
        """
        hours = self.config.get_settings().auto_search_hours
        if hours <= 0 or self.is_running() or run_repo.active_run(self.db):
            return None
        last = run_repo.latest_run(self.db)
        if last is None:
            return None
        started = datetime.fromisoformat(last["started_at"])
        if (now or datetime.now(UTC)) - started < timedelta(hours=hours):
            return None
        try:
            run_id = await self._start()
        except EngineError as exc:
            log.info("Busca automática não iniciada: %s", exc)
            return None
        log.info("Busca automática %s iniciada (intervalo de %s h).", run_id, hours)
        return run_id

    def shutdown(self, timeout: float = 10.0) -> None:
        """Fecha o motor. Busca em andamento é pausada (fica salva para continuar depois)."""
        if not self._loop:
            return
        if self.is_running():
            try:
                self._call(self._pause(grace_s=1.0), timeout)
            except Exception:  # noqa: BLE001 - fechar o app nunca pode travar
                log.exception("Falha ao pausar a busca no fechamento.")
        if self._auto_task:
            try:
                self._call(self._cancel_auto(), timeout=5)
            except Exception:  # noqa: BLE001 - fechar o app nunca pode travar
                log.exception("Falha ao encerrar a checagem da busca automática.")
        self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread:
            self._thread.join(timeout)

    async def _cancel_auto(self) -> None:
        task, self._auto_task = self._auto_task, None
        if task and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    def _call(self, coro, timeout: float = 30.0):
        if not self._loop:
            raise RuntimeError("Motor de busca não iniciado.")
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout)

    # ------------------------------------------------------------------ estado
    @property
    def version(self) -> int:
        return self._version

    def notify_changed(self) -> None:
        """Avisa a tela (via SSE) que algo mudou fora da busca, ex.: status de uma vaga."""
        self._bump()

    def _bump(self) -> None:
        self._version += 1

    def is_running(self) -> bool:
        return self._run_task is not None and not self._run_task.done()

    def snapshot(self) -> dict[str, Any]:
        run = run_repo.latest_run(self.db)
        base: dict[str, Any] = {
            "version": self._version, "demo": demo_enabled(), "engine_busy": self.is_running(),
            "available_sources": len(self._available_for_new_run()),
            "notifications_unread": notify_repo.unread_count(self.db),
        }
        if run is None:
            return {**base, "run": None, "sources": [], "totals": None}
        settings = self.config.get_settings()
        stats = intel_repo.run_source_stats(self.db, run["id"], settings.min_fit_score, self.intel.demo_mode())
        sources = []
        for r in run_repo.source_rows(self.db, run["id"]):
            st = stats.get(r["source_id"], {})
            percent = None
            if r["status"] == "concluida":
                percent = 100
            elif r["status"] in ("erro", "bloqueada", "interrompida"):
                percent = None  # encerrada sem completar: porcentagem não teria significado
            elif r["total_known"] and r["tasks_total"] > 0:
                percent = min(99, round(100 * r["tasks_done"] / r["tasks_total"]))
            sources.append({
                "id": r["source_id"], "name": r["source_name"], "is_test": bool(r["is_test"]), "status": r["status"],
                "percent": percent, "tasks_done": r["tasks_done"], "tasks_total": r["tasks_total"],
                "total_known": bool(r["total_known"]), "collected": r["collected"], "unique": st.get("unique", 0),
                "validated": st.get("validated", 0), "approved": min(st.get("approved", 0), settings.per_platform_limit),
                "discarded": st.get("discarded", 0), "errors": r["errors"],
                "last_error": r["last_error"],
            })
        finished = sum(1 for s in sources if s["status"] in FINAL_SOURCE_STATES)
        totals = {
            "collected": sum(s["collected"] for s in sources),
            "unique": len(intel_repo.opportunities_in_run_or_recent(self.db, run["id"])),
            "validated": sum(s["validated"] for s in sources),
            "discarded": sum(s["discarded"] for s in sources),
            "errors": sum(s["errors"] for s in sources),
            "sources_finished": finished,
            "sources_total": len(sources),
        }
        return {**base, "run": dict(run) | {"settings_snapshot": None}, "sources": sources, "totals": totals}

    def postings(self, run_id: int, source_id: str | None = None, limit: int = 50, offset: int = 0) -> list[dict]:
        return [dict(r) for r in run_repo.run_postings(self.db, run_id, source_id, limit, offset)]

    def source_names(self, run_id: int | None = None) -> dict[str, str]:
        names = {s.id: s.name for s in self.config.list_sources()}
        names.update({c.id: c.name for c in self._connectors_provider()})
        if run_id is not None:
            names.update({r["source_id"]: r["source_name"] for r in run_repo.source_rows(self.db, run_id)})
        return names

    def opportunities(self, run_id: int) -> dict:
        if run_repo.get_run(self.db, run_id) is None:
            raise EngineError("Execução não encontrada.")
        return self.intel.run_view(run_id, self.source_names(run_id))

    def opportunity(self, opp_id: int) -> dict:
        return self.intel.detail(opp_id, self.source_names())

    def revalidate(self, opp_id: int) -> dict:
        """Ignora o cache e confere a vaga agora (botão "Revalidar")."""
        self._call(self._revalidate(opp_id), timeout=120)
        self._bump()
        return self.opportunity(opp_id)

    # ------------------------------------------------------------------ comandos
    def start(self) -> int:
        return self._call(self._start())

    def pause(self) -> None:
        self._call(self._pause(self.pause_grace_s), timeout=self.pause_grace_s + 30)

    def resume(self) -> None:
        self._call(self._resume())

    def stop(self) -> None:
        self._call(self._stop())

    def clear(self, run_id: int) -> None:
        self._call(self._clear(run_id))

    def _available_for_new_run(self) -> list[Connector]:
        enabled = {s.id for s in self.config.list_sources() if s.enabled}
        return [c for c in self._connectors_provider() if c.is_test or c.id in enabled]

    async def _start(self) -> int:
        if self.is_running():
            raise EngineError("Já existe uma busca em andamento.")
        if run_repo.active_run(self.db):
            raise EngineError("Há uma busca pausada. Continue ou interrompa essa busca antes de iniciar outra.")
        connectors = self._available_for_new_run()
        if not connectors:
            raise EngineError("Nenhuma fonte automática está ativa e integrada. Confira a tela Fontes.")
        profile, _ = self.config.get_profile()
        settings = self.config.get_settings()
        tasks: list[tuple[str, dict, str]] = []
        with_work: list[Connector] = []
        for conn in connectors:
            queries = conn.build_queries(profile, settings)
            if queries:  # ex.: Greenhouse sem nenhuma empresa cadastrada nele fica de fora
                with_work.append(conn)
            for q in queries:
                tasks.append((conn.id, {"query": q.to_dict(), "page": 1, "total_pages": None}, _task_key(conn.id, q, 1)))
        if not with_work:
            raise EngineError("Nenhuma fonte ativa tem o que buscar. Para Greenhouse, Lever e Ashby, informe o quadro "
                              "das empresas na tela Empresas (botão Descobrir).")
        connectors = with_work
        run_id = run_repo.create_run(
            self.db, json.loads(settings.model_dump_json()),
            [{"id": c.id, "name": c.name, "is_test": c.is_test} for c in connectors], tasks,
        )
        log.info("Busca %s iniciada com %s fontes e %s tarefas.", run_id, len(connectors), len(tasks))
        self._launch(run_id, connectors, settings)
        return run_id

    async def _resume(self) -> None:
        if self.is_running():
            raise EngineError("A busca já está em andamento.")
        run = run_repo.active_run(self.db)
        if run is None or run["status"] != "paused":
            raise EngineError("Não há busca pausada para continuar.")
        stored = json.loads(run["settings_snapshot"] or "{}")
        settings = AppSettings.model_validate({k: v for k, v in stored.items() if k in AppSettings.model_fields})
        available = {c.id: c for c in self._connectors_provider()}
        to_run: list[Connector] = []
        for r in run_repo.source_rows(self.db, run["id"]):
            if r["status"] in FINAL_SOURCE_STATES:
                continue
            conn = available.get(r["source_id"])
            if conn is None:
                run_repo.skip_pending(self.db, run["id"], r["source_id"])
                run_repo.set_source_status(self.db, run["id"], r["source_id"], "erro",
                                           "Esta fonte não está disponível nesta versão do app.")
                continue
            to_run.append(conn)
        run_repo.recover_interrupted(self.db)  # garante tarefas 'running' órfãs de volta à fila
        # Vagas gravadas mas não processadas (app fechou entre a coleta e a inteligência).
        kinds = {c.id: c.kind for c in to_run}
        for sid, jobs in self.intel.ingest_pending(run["id"], kinds).items():
            if sid in kinds:
                run_repo.enqueue_validations(self.db, run["id"], sid, _validation_tasks(jobs))
        run_repo.set_run_status(self.db, run["id"], "running")
        log.info("Busca %s retomada (%s fontes pendentes).", run["id"], len(to_run))
        self._launch(run["id"], to_run, settings)

    async def _pause(self, grace_s: float) -> None:
        if not self.is_running():
            raise EngineError("Não há busca em andamento para pausar.")
        self._halt = "pause"
        self._bump()
        workers = list(self._workers.values())
        if workers:
            _done, pending = await asyncio.wait(workers, timeout=grace_s)
            for t in pending:
                t.cancel()
        assert self._run_task is not None
        await asyncio.wait({self._run_task})

    async def _stop(self) -> None:
        if self.is_running():
            self._halt = "stop"
            self._bump()
            for t in list(self._workers.values()):
                t.cancel()
            assert self._run_task is not None
            await asyncio.wait({self._run_task})
            return
        run = run_repo.active_run(self.db)
        if run is None:
            raise EngineError("Não há busca em andamento ou pausada.")
        self._finish_stopped(run["id"])

    async def _revalidate(self, opp_id: int) -> None:
        job = self.intel.prepare_revalidation(opp_id)
        opp = intel_repo.get_opportunity(self.db, opp_id)
        source = next((s for s in self.config.list_sources() if opp and s.id == opp["best_source_id"]), None)
        if source is not None and source.mode == "assisted":
            # Modo assistido: o app não acessa a plataforma, nem para conferir uma vaga.
            self.intel.mark_not_checked(opp_id, [
                f"O app não acessa {source.name} (modo assistido). Abra o link para conferir se ainda está aberta."])
            return
        conns = {c.id: c for c in self._connectors_provider()}
        conn = conns.get(opp["best_source_id"]) if opp else None
        http = self._http_factory(self.config.get_settings())
        if http.cache is None:
            http.cache = self.intel.http_cache
        try:
            if conn is not None:
                verdict = await conn.validate(job.url, job.title, http)
            else:
                from job_radar.intel import liveness

                verdict = await liveness.check(job.url, job.title, http)
        finally:
            await http.aclose()
        self.intel.apply_validation(opp_id, job.url, verdict)

    def fetch_board(self, source_id: str, company: str, board: str, max_pages: int = 20) -> list[RawPosting]:
        """Lista o quadro oficial de uma empresa (Greenhouse/Lever/Ashby) fora de uma busca: usado ao importar
        uma vaga para achar a versão oficial."""
        return self._call(self._fetch_board(source_id, company, board, max_pages), timeout=120)

    async def _fetch_board(self, source_id: str, company: str, board: str, max_pages: int) -> list[RawPosting]:
        conn = next((c for c in self._connectors_provider() if c.id == source_id), None)
        if conn is None:
            raise EngineError("Esta fonte não está integrada.")
        http = self._http_factory(self.config.get_settings())
        if http.cache is None:
            http.cache = self.intel.http_cache
        out: list[RawPosting] = []
        try:
            for page in range(1, max_pages + 1):
                res = await conn.collect(Query(term=company, extra={"board": board}), page, http)
                out += res.postings
                if not res.has_more:
                    break
        finally:
            await http.aclose()
        return out

    async def _clear(self, run_id: int) -> None:
        run = run_repo.get_run(self.db, run_id)
        if run is None:
            raise EngineError("Execução não encontrada.")
        if run["status"] in run_repo.ACTIVE_RUN:
            raise EngineError("Interrompa a busca antes de limpar os resultados.")
        run_repo.delete_run(self.db, run_id)
        log.info("Execução %s limpa (histórico permanente preservado).", run_id)
        self._bump()

    def _finish_stopped(self, run_id: int) -> None:
        run_repo.skip_pending(self.db, run_id)
        self.intel.mark_unvalidated(run_id)
        run_repo.set_unfinished_sources(self.db, run_id, "interrompida")
        run_repo.set_run_status(self.db, run_id, "stopped")
        log.info("Busca %s interrompida.", run_id)
        self._create_alerts(run_id)  # o que foi achado até interromper também vale
        self._bump()

    def _create_alerts(self, run_id: int) -> None:
        try:
            n = alerts.create_alerts(self.db, self.config, run_id, include_test=self.intel.demo_mode())
            if n:
                log.info("Busca %s: %s aviso(s) de empresas seguidas.", run_id, n)
        except Exception:  # noqa: BLE001 - aviso nunca pode estragar o fim da busca
            log.exception("Falha ao criar avisos das empresas seguidas.")

    # ------------------------------------------------------------------ execução
    def _launch(self, run_id: int, connectors: list[Connector], settings: AppSettings) -> None:
        self._halt = None
        self._run_task = asyncio.get_running_loop().create_task(self._run(run_id, connectors, settings))
        self._bump()

    async def _run(self, run_id: int, connectors: list[Connector], settings: AppSettings) -> None:
        http = self._http_factory(settings)
        if http.cache is None:
            http.cache = self.intel.http_cache
        try:
            results = await asyncio.gather(
                *(self._source_loop(run_id, c, settings, http) for c in connectors), return_exceptions=True
            )
            for conn, res in zip(connectors, results, strict=True):
                if isinstance(res, BaseException) and not isinstance(res, asyncio.CancelledError):
                    log.error("Falha interna na fonte %s: %r", conn.id, res)
                    run_repo.skip_pending(self.db, run_id, conn.id)
                    run_repo.set_source_status(self.db, run_id, conn.id, "erro",
                                               f"Erro interno do Job Radar nesta fonte ({type(res).__name__}).")
        finally:
            await http.aclose()
        if self._halt == "stop":
            self._finish_stopped(run_id)
        elif self._halt == "pause":
            run_repo.set_unfinished_sources(self.db, run_id, "pausada")
            run_repo.set_run_status(self.db, run_id, "paused")
            log.info("Busca %s pausada.", run_id)
        else:
            self.intel.mark_unvalidated(run_id, "A validação não rodou: a fonte foi encerrada por erro ou bloqueio. "
                                                "Use \"Revalidar agora\" para conferir.")
            run_repo.set_run_status(self.db, run_id, "done")
            log.info("Busca %s concluída.", run_id)
            self._create_alerts(run_id)
        self._bump()

    async def _source_loop(self, run_id: int, conn: Connector, settings: AppSettings, http: HttpClient) -> None:
        sid = conn.id
        run_repo.set_source_status(self.db, run_id, sid, "coletando")
        self._bump()
        sem = asyncio.Semaphore(settings.max_concurrency_per_source)
        inflight: set[asyncio.Task] = set()
        state: dict[str, Any] = {"consecutive": 0, "fatal": None}

        while self._halt is None and state["fatal"] is None:
            await sem.acquire()
            if self._halt is not None or state["fatal"] is not None:
                sem.release()
                break
            task = run_repo.claim_task(self.db, run_id, sid)
            if task is None:
                sem.release()
                if inflight:
                    await asyncio.wait(inflight, return_when=asyncio.FIRST_COMPLETED)
                    continue
                break
            worker = asyncio.create_task(self._work(task, conn, http, state))
            self._workers[task["id"]] = worker
            inflight.add(worker)

            def _done(t: asyncio.Task, tid: int = task["id"]) -> None:
                inflight.discard(t)
                self._workers.pop(tid, None)
                sem.release()

            worker.add_done_callback(_done)

        if inflight:
            await asyncio.gather(*inflight, return_exceptions=True)
        if self._halt is not None:
            return  # status final definido em _run
        run_repo.reconcile_source_counts(self.db, run_id, sid)
        if state["fatal"] is None:
            run_repo.set_source_status(self.db, run_id, sid, "concluida")
        self._bump()

    async def _work(self, task: sqlite3.Row, conn: Connector, http: HttpClient, state: dict[str, Any]) -> None:
        if task["kind"] == "validate":
            await self._validate(task, conn, http)
            return
        payload = json.loads(task["payload"])
        query = Query.from_dict(payload["query"])
        page = int(payload["page"])
        try:
            result = await conn.collect(query, page, http)
        except asyncio.CancelledError:
            run_repo.reset_task(self.db, task["id"])
            raise
        except (SourceBlocked, RobotsDisallowed) as exc:
            run_repo.fail_task(self.db, task, exc.message)
            state["fatal"] = "blocked"
            run_repo.skip_pending(self.db, task["run_id"], conn.id)
            run_repo.set_source_status(self.db, task["run_id"], conn.id, "bloqueada", exc.message)
            log.warning("Fonte %s bloqueada: %s", conn.id, exc.message)
            self._bump()
            return
        except RateLimited as exc:
            run_repo.fail_task(self.db, task, exc.message)
            state["fatal"] = "error"
            run_repo.skip_pending(self.db, task["run_id"], conn.id)
            run_repo.set_source_status(self.db, task["run_id"], conn.id, "erro", exc.message)
            log.warning("Fonte %s sem cota: %s", conn.id, exc.message)
            self._bump()
            return
        except (FetchError, ConnectorError) as exc:
            message = exc.message
        except Exception as exc:  # noqa: BLE001 - bug no conector não pode derrubar o motor
            log.exception("Erro inesperado no conector %s", conn.id)
            message = f"Erro inesperado no conector ({type(exc).__name__})."
        else:
            total = result.total_pages if result.total_pages is not None else payload.get("total_pages")
            nxt = None
            if result.has_more:
                nxt = ({"query": payload["query"], "page": page + 1, "total_pages": total},
                       _task_key(conn.id, query, page + 1))
            _linked, ids = run_repo.complete_task(self.db, task, [_posting_row(p) for p in result.postings], nxt)
            try:
                jobs = self.intel.ingest(task["run_id"], conn.id, conn.kind, ids, source_name=conn.name,
                                         listing_confirms_active=conn.listing_confirms_active)
                run_repo.enqueue_validations(self.db, task["run_id"], conn.id, _validation_tasks(jobs))
            except Exception:  # noqa: BLE001 - erro na análise não perde as vagas (são reprocessadas ao continuar)
                log.exception("Falha ao analisar vagas da fonte %s", conn.id)
            state["consecutive"] = 0
            self._bump()
            return

        run_repo.fail_task(self.db, task, message)
        state["consecutive"] += 1
        log.warning("Tarefa %s da fonte %s falhou: %s", task["id"], conn.id, message)
        if state["consecutive"] >= self.max_consecutive_failures and state["fatal"] is None:
            state["fatal"] = "error"
            run_repo.skip_pending(self.db, task["run_id"], conn.id)
            run_repo.set_source_status(
                self.db, task["run_id"], conn.id, "erro",
                f"{message} Fonte encerrada após {self.max_consecutive_failures} falhas seguidas.",
            )
        self._bump()

    async def _validate(self, task: sqlite3.Row, conn: Connector, http: HttpClient) -> None:
        payload = json.loads(task["payload"])
        try:
            verdict = await conn.validate(payload["url"], payload["title"], http)
        except asyncio.CancelledError:
            run_repo.reset_task(self.db, task["id"])
            raise
        except Exception as exc:  # noqa: BLE001 - validar uma vaga nunca derruba a fonte
            log.exception("Falha ao validar vaga %s", payload.get("opportunity_id"))
            run_repo.fail_task(self.db, task, f"Não foi possível validar uma vaga ({type(exc).__name__}).")
            self._bump()
            return
        self.intel.apply_validation(int(payload["opportunity_id"]), payload["url"], verdict)
        run_repo.finish_task(self.db, task)
        self._bump()
