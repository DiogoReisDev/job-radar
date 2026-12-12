"""TrackingService: decisões do usuário sobre cada vaga (docs/ROADMAP.md, Etapa 5).

- Status: enviar → enviada / sem interesse / arquivada; "nova" = sem acompanhamento (reconsiderar).
- Tudo é permanente: "Limpar execução" não toca em nada daqui.
- Observações e link de acompanhamento são cifrados (DPAPI): podem ter dados pessoais ou tokens.
- "Não tenho interesse" e "excluir + não mostrar de novo" gravam um bloqueio que reconhece republicações.
- O app nunca se candidata: "enviada" só registra o que o usuário fez fora dele.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from job_radar.core import crypto
from job_radar.db import intel_repo, tracking_repo
from job_radar.db.connection import Database, now_iso
from job_radar.db.repositories import NotFound
from job_radar.intel.service import IntelService

from .models import BulkIn, TrackingUpdate

log = logging.getLogger(__name__)

STATUS_LABEL = {"nova": "Nova", "enviar": "Enviar candidatura", "enviada": "Candidatura enviada",
                "sem_interesse": "Não tenho interesse", "arquivada": "Arquivada"}


class TrackingError(ValueError):
    """Entrada inválida (mensagem pronta para o usuário)."""


class TrackingBusy(RuntimeError):
    """Operação recusada enquanto a busca está rodando."""


def _encrypt(text: str | None) -> bytes | None:
    if text is None:
        return None
    text = text.strip()
    return crypto.protect(text.encode("utf-8")) if text else b""


def _decrypt(blob: bytes | None) -> str:
    return crypto.unprotect(blob).decode("utf-8") if blob else ""


def check_url(url: str | None) -> str | None:
    if url is None:
        return None
    url = url.strip()
    if not url:
        return ""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc or any(ch.isspace() for ch in url):
        raise TrackingError("O link de acompanhamento precisa começar com http:// ou https://.")
    return url


def parse_applied_at(value: str | None) -> str | None:
    """Aceita ISO com ou sem fuso (sem fuso = horário local do Windows). Devolve ISO em UTC."""
    if value is None or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip())
    except ValueError:
        raise TrackingError("Data e hora da candidatura inválidas.") from None
    if dt.tzinfo is None:
        dt = dt.astimezone()  # interpreta como horário local
    dt = dt.astimezone(UTC).replace(microsecond=0)
    if dt > datetime.now(UTC) + timedelta(minutes=5):
        raise TrackingError("A data da candidatura não pode estar no futuro.")
    return dt.isoformat(timespec="seconds")


class TrackingService:
    def __init__(self, db: Database, intel: IntelService, source_names: Callable[[], dict[str, str]],
                 busy: Callable[[], bool] = lambda: False):
        self.db = db
        self.intel = intel
        self._names = source_names
        self._busy = busy
        rebuilt = intel_repo.rebuild_text_index_if_needed(db)
        if rebuilt:
            log.info("Índice de busca do histórico refeito (%s vagas)", rebuilt)

    # ------------------------------------------------------------------ ficha
    def detail(self, opp_id: int) -> dict:
        d = self.intel.detail(opp_id, self._names())
        t = tracking_repo.get_tracking(self.db, opp_id)
        names = self._names()
        tracking = {"status": tracking_repo.NEW, "applied_at": None, "applied_via_source": None,
                    "applied_via_name": None, "original_url": None, "followup_url": "", "notes": "", "updated_at": None}
        if t:
            tracking.update(status=t["status"], applied_at=t["applied_at"], applied_via_source=t["applied_via_source"],
                            applied_via_name=names.get(t["applied_via_source"] or "", t["applied_via_source"]),
                            original_url=t["original_url"], followup_url=_decrypt(t["followup_url"]),
                            notes=_decrypt(t["notes"]), updated_at=t["updated_at"])
        return {**d, "tracking": tracking, "status_history": tracking_repo.history(self.db, opp_id),
                "blocked_future": tracking_repo.has_rejection(self.db, opp_id)}

    # ------------------------------------------------------------------ status
    def update(self, opp_id: int, body: TrackingUpdate) -> dict:
        opp = intel_repo.get_opportunity(self.db, opp_id)
        if opp is None:
            raise NotFound("Vaga não encontrada.")
        prev = tracking_repo.get_tracking(self.db, opp_id)
        prev_status = prev["status"] if prev else tracking_repo.NEW
        followup = check_url(body.followup_url)
        applied_at = parse_applied_at(body.applied_at)
        source = (body.applied_via_source or "").strip() or None
        if body.status == tracking_repo.NEW and (followup or (body.notes or "").strip()):
            raise TrackingError("Para guardar observações ou link, escolha um status para a vaga.")
        original = None
        note = ""
        if body.status == "enviada":
            if prev_status != "enviada":
                applied_at = applied_at or now_iso()
                source = source or opp["best_source_id"]
            original = (prev or {}).get("original_url") or opp["best_url"]  # link original nunca se perde
            if source:
                note = f"Plataforma: {self._names().get(source, source)}."
        elif prev_status == "sem_interesse" and body.status != "sem_interesse":
            note = "Reconsiderada."
        tracking_repo.set_status(
            self.db, opp_id, body.status, applied_at=applied_at, applied_via_source=source, original_url=original,
            followup_url=_encrypt(followup), notes=_encrypt(body.notes), note=note)
        if body.status == "sem_interesse":
            self._block(opp)
        else:
            tracking_repo.remove_rejections(self.db, opp_id)  # reconsiderou: republicações voltam a aparecer
        return self.detail(opp_id)

    def _block(self, opp: dict) -> None:
        if not tracking_repo.has_rejection(self.db, opp["id"]):
            tracking_repo.add_rejection(self.db, opp, tracking_repo.posting_keys(self.db, opp["id"]))

    # ------------------------------------------------------------------ exclusão e ações em massa
    def delete(self, ids: list[int], block_future: bool = True) -> dict:
        """Exclui vagas do histórico. Com block_future, a vaga não volta se for publicada de novo."""
        if self._busy():
            raise TrackingBusy("Pause ou interrompa a busca antes de excluir vagas.")
        ids = tracking_repo.existing_ids(self.db, sorted(set(ids)))
        for oid in ids:
            opp = intel_repo.get_opportunity(self.db, oid)
            if opp is None:
                continue
            if block_future:
                self._block(opp)
            else:
                tracking_repo.remove_rejections(self.db, oid)
        n = tracking_repo.delete_opportunities(self.db, ids)
        log.info("%s vaga(s) excluída(s) do histórico (não mostrar de novo: %s)", n, block_future)
        return {"deleted": n, "block_future": block_future}

    def bulk(self, body: BulkIn) -> dict:
        if body.action == "delete":
            return self.delete(body.ids, body.block_future)
        status = {"archive": "arquivada", "discard": "sem_interesse"}[body.action]
        ids = tracking_repo.existing_ids(self.db, sorted(set(body.ids)))
        for oid in ids:
            self.update(oid, TrackingUpdate(status=status))  # type: ignore[arg-type]
        return {"updated": len(ids), "status": status}

    # ------------------------------------------------------------------ contadores e histórico
    def summary(self) -> dict:
        demo = self.intel.demo_mode()
        names = self._names()
        by_source = [{**r, "name": names.get(r["source_id"], r["source_id"])}
                     for r in tracking_repo.applied_by_source(self.db, demo)]
        return {"counters": tracking_repo.counters(self.db, demo), "applied_by_source": by_source,
                "orphan_blocks": tracking_repo.orphan_rejections(self.db)}

    def options(self) -> dict:
        from job_radar.intel.classify import CATEGORY_LABEL

        demo = self.intel.demo_mode()
        names = self._names()
        opts = tracking_repo.filter_options(self.db, demo)
        return {"sources": [{"id": s, "name": names.get(s, s)} for s in opts["sources"]],
                "categories": [{"id": c, "name": CATEGORY_LABEL.get(c, c)} for c in opts["categories"]],
                "statuses": [{"id": k, "name": v} for k, v in STATUS_LABEL.items()]}

    def search(self, f: tracking_repo.Filters, limit: int, offset: int) -> dict:
        from job_radar.intel.classify import CATEGORY_LABEL

        f.include_test = self.intel.demo_mode()
        for name in ("date_from", "date_to"):
            v = getattr(f, name)
            if v:
                try:
                    datetime.strptime(v, "%Y-%m-%d")
                except ValueError:
                    raise TrackingError("Data do filtro inválida (use AAAA-MM-DD).") from None
        rows, total = tracking_repo.search(self.db, f, limit, offset)
        names = self._names()
        items = [{**r, "is_test": bool(r["is_test"]), "tracking_status": r["tracking_status"] or tracking_repo.NEW,
                  "best_source_name": names.get(r["best_source_id"], r["best_source_id"]),
                  "applied_via_name": names.get(r["applied_via_source"] or "", r["applied_via_source"]),
                  "category_label": CATEGORY_LABEL.get(r["category"] or "", r["category"])} for r in rows]
        return {"items": items, "total": total, "limit": limit, "offset": offset}

    def clear_orphan_blocks(self) -> dict:
        """Esquece bloqueios de vagas já excluídas (elas podem voltar a aparecer se forem publicadas de novo)."""
        return {"cleared": tracking_repo.clear_orphan_rejections(self.db)}
