"""Uso:
    python -m job_radar                    abre o app (janela)
    python -m job_radar --smoke-test       abre, espera a interface carregar e fecha (código 0 = ok)
    python -m job_radar serve [--port N]   só a API, para desenvolver a UI (token em JOBRADAR_DEV_TOKEN)
    python -m job_radar info               mostra pastas e versão do banco (sem dados pessoais)
"""

from __future__ import annotations

import argparse
import sys

from job_radar import __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="job_radar")
    parser.add_argument("--smoke-test", action="store_true")
    sub = parser.add_subparsers(dest="cmd")
    serve = sub.add_parser("serve")
    serve.add_argument("--port", type=int, default=8765)
    sub.add_parser("info")
    args = parser.parse_args(argv)

    if args.cmd == "serve":
        from job_radar.app import run_dev_server
        from job_radar.core.config import env

        token = env("JOBRADAR_DEV_TOKEN", "dev-token")
        run_dev_server(args.port, token)
        return 0
    if args.cmd == "info":
        from job_radar.app import bootstrap

        ctx = bootstrap()
        print(f"Job Radar {__version__}")
        print(f"Pasta de dados: {ctx.paths.root}")
        print(f"Banco: {ctx.paths.db} (versão {ctx.db.user_version()})")
        print(f"Currículos cadastrados: {len(ctx.config.list_resumes())}")
        return 0

    from job_radar.app import run_desktop

    return run_desktop(smoke_test=args.smoke_test)


if __name__ == "__main__":
    sys.exit(main())
