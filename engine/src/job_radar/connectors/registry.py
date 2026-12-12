"""Registro dos conectores. Adicionar uma fonte = criar o módulo e incluí-lo em `_real_connectors()`."""

from __future__ import annotations

from typing import TYPE_CHECKING

from job_radar.core.config import env

from .base import Connector

if TYPE_CHECKING:
    from job_radar.settings.service import ConfigService


def _real_connectors(config: ConfigService | None) -> list[Connector]:
    if config is None:
        return []
    from .ats import ATS_CONNECTORS

    def boards_for(ats: str):
        return lambda: [(c.company, c.board) for c in config.list_companies() if c.enabled and c.ats == ats and c.board]

    from .ciee import CieeConnector
    from .github import GitHubConnector
    from .himalayas import HimalayasConnector
    from .nube import NubeConnector
    from .programathor import ProgramathorConnector
    from .search_discovery import SearchDiscoveryConnector, provider_ready

    def known_boards() -> set[tuple[str, str]]:
        return {(c.ats, c.board.strip().lower()) for c in config.list_companies() if c.board}

    out = [*(cls(boards_for(ats)) for ats, cls in ATS_CONNECTORS.items()), GitHubConnector(),
           ProgramathorConnector(), NubeConnector(), CieeConnector(), HimalayasConnector()]
    if provider_ready():  # buscador (D4) só com chave no .env
        out.append(SearchDiscoveryConnector(known_boards))
    return out


def demo_enabled() -> bool:
    return env("JOBRADAR_DEMO") == "1"


def available_connectors(config: ConfigService | None = None) -> list[Connector]:
    """Conectores implementados. Os de demonstração só com JOBRADAR_DEMO=1."""
    connectors = _real_connectors(config)
    if demo_enabled():
        from .demo import demo_connectors

        connectors += demo_connectors()
    return connectors
