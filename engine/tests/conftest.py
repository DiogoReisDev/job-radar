"""Fixtures. Todos os dados aqui são FICTÍCIOS (TESTE)."""

from __future__ import annotations

import pytest

from job_radar.core.paths import get_paths
from job_radar.db.connection import Database
from job_radar.db.migrate import migrate
from job_radar.settings.service import ConfigService
from profiles_teste import filled_profile


@pytest.fixture
def paths(tmp_path):
    return get_paths(tmp_path / "JobRadarTeste")


@pytest.fixture
def db(paths):
    database = Database(paths.db)
    migrate(database, paths.backups)
    yield database
    database.close()


@pytest.fixture
def config(db):
    """Serviço com um perfil FICTÍCIO preenchido (o perfil padrão do app começa em branco)."""
    svc = ConfigService(db)
    svc.seed()
    svc.save_profile(filled_profile())
    return svc
