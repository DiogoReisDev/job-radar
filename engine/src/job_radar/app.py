"""Inicialização: dados, banco, API local e janela."""

from __future__ import annotations

import logging
import secrets
import socket
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import uvicorn

from job_radar.api.server import create_app
from job_radar.core.config import env, load_env
from job_radar.core.logging_setup import setup_logging
from job_radar.core.paths import AppPaths, bundle_dir, get_paths, is_frozen, ui_dist_dir
from job_radar.db.connection import Database
from job_radar.db.migrate import migrate
from job_radar.pipeline.engine import SearchEngine
from job_radar.settings.service import ConfigService

log = logging.getLogger("job_radar")


@dataclass
class Context:
    paths: AppPaths
    db: Database
    config: ConfigService
    engine: SearchEngine


def bootstrap(data_root: Path | None = None) -> Context:
    paths = get_paths(data_root)
    load_env(paths.root, extra=[] if is_frozen() else [bundle_dir() / ".env"])
    setup_logging(paths.logs, env("JOBRADAR_LOG_LEVEL", "INFO"))
    db = Database(paths.db)
    applied = migrate(db, paths.backups)
    if applied:
        log.info("Banco atualizado para a versão %s", applied[-1])
    config = ConfigService(db)
    config.seed()
    return Context(paths=paths, db=db, config=config, engine=SearchEngine(db, config))


class _ThreadServer(uvicorn.Server):
    def install_signal_handlers(self) -> None:  # roda fora da thread principal
        pass


def _bind_free_port() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    return sock


def start_server(ctx: Context, token: str, port: int | None = None,
                 open_capture_window=None) -> tuple[_ThreadServer, str]:
    app = create_app(ctx.config, token, ui_dist_dir(), engine=ctx.engine, open_capture_window=open_capture_window)
    sock = _bind_free_port() if port is None else None
    cfg = uvicorn.Config(app, host="127.0.0.1", port=port or 0, log_config=None, access_log=False,
                         timeout_graceful_shutdown=2)
    server = _ThreadServer(cfg)
    actual_port = sock.getsockname()[1] if sock else port
    thread = threading.Thread(
        target=server.run, kwargs={"sockets": [sock]} if sock else {}, daemon=True, name="api"
    )
    thread.start()
    base = f"http://127.0.0.1:{actual_port}"
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(base + "/api/health", timeout=1) as r:
                if r.status == 200:
                    return server, base
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("A API local não iniciou a tempo.")


class Bridge:
    """Exposto ao JavaScript da janela (window.pywebview.api)."""

    def __init__(self, token: str):
        self._token = token
        self.ready = threading.Event()

    def get_token(self) -> str:
        return self._token

    def ui_ready(self) -> bool:
        self.ready.set()
        return True


def run_desktop(smoke_test: bool = False, data_root: Path | None = None) -> int:
    import webview

    ctx = bootstrap(data_root)
    ctx.engine.start_background()
    token = secrets.token_urlsafe(32)
    bridge = Bridge(token)
    capture_win: dict = {}

    def open_capture_window(on_closed) -> None:
        """Telinha do modo captura: pequena, sempre por cima, no canto. Fechar desliga a captura."""
        win = capture_win.get("w")
        if win is not None:
            try:
                win.restore()
                win.show()
                return
            except Exception:  # noqa: BLE001 - janela já fechada: cria outra
                capture_win.pop("w", None)
        win = webview.create_window("Job Radar — captura", base + "/?view=capture", js_api=bridge, width=380,
                                    height=600, min_size=(340, 420), on_top=True, x=40, y=60)

        def closed() -> None:
            capture_win.pop("w", None)
            on_closed()

        win.events.closed += closed
        capture_win["w"] = win

    server, base = start_server(ctx, token, open_capture_window=open_capture_window)
    window = webview.create_window(
        "Job Radar", base + "/", js_api=bridge, width=1240, height=820, min_size=(960, 640)
    )
    result = {"code": 0}

    def smoke() -> None:
        ok = bridge.ready.wait(timeout=60)
        result["code"] = 0 if ok else 1
        log.info("Teste de fumaça: %s", "interface carregou" if ok else "interface NÃO carregou")
        window.destroy()

    try:
        webview.start(smoke if smoke_test else None, private_mode=True)
    finally:
        ctx.engine.shutdown()  # busca em andamento fica pausada e salva
        server.should_exit = True
        time.sleep(0.3)
        ctx.db.close()
    return result["code"]


def run_dev_server(port: int, token: str, data_root: Path | None = None) -> None:
    """API sem janela, para desenvolver a UI no navegador (npm run dev)."""
    ctx = bootstrap(data_root)
    ctx.engine.start_background()
    app = create_app(ctx.config, token, ui_dist_dir(), engine=ctx.engine)
    log.info("API de desenvolvimento em http://127.0.0.1:%s", port)
    try:
        uvicorn.run(app, host="127.0.0.1", port=port, log_config=None, timeout_graceful_shutdown=2)
    finally:
        ctx.engine.shutdown()
