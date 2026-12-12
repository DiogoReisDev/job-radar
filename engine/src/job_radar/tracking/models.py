"""Entradas da API de candidaturas. Tipos da UI (ui/src/api/types.ts) espelham estes — mudou um, muda o outro."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["nova", "enviar", "enviada", "sem_interesse", "arquivada"]
BulkAction = Literal["archive", "discard", "delete"]

MAX_NOTES = 5000
MAX_URL = 2000
MAX_BULK = 1000


class TrackingUpdate(BaseModel):
    """Mudança de status e/ou dos dados da candidatura.

    Campos None mantêm o valor atual; texto vazio apaga (vale para o link de acompanhamento e as observações).
    `nova` = reconsiderar (volta para a lista e libera o bloqueio de "não mostrar de novo").
    """

    status: Status
    applied_at: str | None = None            # data e hora da candidatura (ISO; sem fuso = horário local)
    applied_via_source: str | None = None    # plataforma onde se candidatou (id da fonte)
    followup_url: str | None = Field(default=None, max_length=MAX_URL)
    notes: str | None = Field(default=None, max_length=MAX_NOTES)


class BulkIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=MAX_BULK)
    action: BulkAction
    block_future: bool = True                # só para "delete": não mostrar de novo se for republicada
