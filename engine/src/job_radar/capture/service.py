"""Estado do modo captura e análise sem gravar.

Ligado: uma thread olha `clipboard.sequence_number()` a cada 0,4 s. Link copiado vira o link da vaga; texto com
cara de anúncio vira um rascunho analisado (nota, motivos, se já está no app ou foi descartada). Nada vai para o
banco até `save()`. O texto copiado nunca é registrado no log (só contagens).
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from typing import TYPE_CHECKING

from job_radar.assisted.importer import ImportIn, detect_source
from job_radar.db import assisted_repo, intel_repo, tracking_repo
from job_radar.intel import dedupe, fit
from job_radar.intel.normalize import normalize
from job_radar.intel.service import IntelService, facts

from . import clipboard
from .parse import Draft, extract, is_url, looks_like_job

if TYPE_CHECKING:
    from job_radar.assisted.importer import ImportService

log = logging.getLogger(__name__)

STATUS_LABEL = {None: "nova", "enviar": "marcada para enviar", "enviada": "candidatura enviada",
                "sem_interesse": "sem interesse", "arquivada": "arquivada"}


def _day(iso: str) -> str:
    """'2026-12-12T15:04:00+00:00' → '12/12' no horário local."""
    try:
        return datetime.fromisoformat(iso).astimezone().strftime("%d/%m")
    except ValueError:
        return iso[:10]


class CaptureError(ValueError):
    pass


class CaptureService:
    poll_every_s = 0.4

    def __init__(self, importer: ImportService,
                 reader: tuple[Callable[[], int], Callable[[], str | None]] | None = None):
        self.importer = importer
        self.intel: IntelService = importer.intel
        self._seq, self._read = reader or (clipboard.sequence_number, clipboard.read_text)
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.active = False
        self.link: str | None = None
        self.draft: Draft | None = None
        self.preview: dict | None = None
        self.counts = {"analisadas": 0, "salvas": 0, "ignoradas": 0}
        self.version = 0
        self._last_seq = 0

    # ------------------------------------------------------------------ liga/desliga
    def start(self) -> dict:
        with self._lock:
            if not self.active:
                self.active = True
                self._last_seq = self._seq()  # o que já estava copiado antes de ligar não conta
                self._stop.clear()
                if self._read is clipboard.read_text and clipboard.available():
                    self._thread = threading.Thread(target=self._loop, daemon=True, name="captura")
                    self._thread.start()
                self._bump()
            return self.state()

    def stop(self) -> dict:
        with self._lock:
            self.active = False
            self._stop.set()
            self.link, self.draft, self.preview = None, None, None
            self._bump()
            return self.state()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.poll_once()
            except Exception:  # noqa: BLE001 - a captura nunca derruba o app
                log.exception("Falha ao ler a área de transferência.")
            time.sleep(self.poll_every_s)

    def poll_once(self) -> bool:
        """Lê a área de transferência se ela mudou. True = algo novo foi aproveitado."""
        with self._lock:
            if not self.active:
                return False
            seq = self._seq()
            if seq == self._last_seq:
                return False
            self._last_seq = seq
        text = self._read()
        return self.handle_text(text) if text else False

    # ------------------------------------------------------------------ entrada
    def handle_text(self, text: str) -> bool:
        with self._lock:
            if is_url(text):
                self.link = text.strip()
                if self.draft:
                    self.preview = self._analyze(self.draft)
                self._bump()
                return True
            if not looks_like_job(text):
                return False
            self.draft = extract(text)
            self.preview = self._analyze(self.draft)
            self.counts["analisadas"] += 1
            log.info("Captura: vaga analisada (%d caracteres)", len(text))
            self._bump()
            return True

    def edit(self, title: str, company: str, location: str) -> dict:
        with self._lock:
            if not self.draft:
                raise CaptureError("Nenhuma vaga na tela. Copie uma vaga (Ctrl+A, Ctrl+C).")
            self.draft = Draft(title=title.strip(), company=company.strip(), location=location.strip(),
                               description=self.draft.description)
            self.preview = self._analyze(self.draft)
            self._bump()
            return self.state()

    def ignore(self) -> dict:
        """Descarta a vaga da tela e lembra dela (link e empresa|cargo|cidade) para avisar se voltar."""
        with self._lock:
            if self.draft:
                n = self._normalized(self.draft)
                assisted_repo.add_ignored(self.intel.db, n.title[:300], n.company[:200], n.fingerprint,
                                          n.canonical_url if self.link else "")
                self.counts["ignoradas"] += 1
            self.link, self.draft, self.preview = None, None, None
            self._bump()
            return self.state()

    def save(self, title: str, company: str, location: str, url: str | None = None) -> dict:
        with self._lock:
            if not self.draft:
                raise CaptureError("Nenhuma vaga na tela. Copie uma vaga (Ctrl+A, Ctrl+C).")
            link = (url or self.link or "").strip()
            if not link:
                raise CaptureError("Falta o link da vaga: clique na barra de endereço, Ctrl+L e Ctrl+C.")
            try:
                data = ImportIn(url=link, title=title or self.draft.title, company=company, location=location,
                                description=self.draft.description)
            except ValueError as e:
                raise CaptureError("Confira o cargo e o link (o link precisa começar com https://).") from e
            result = self.importer.import_job(data)
            self.counts["salvas"] += 1
            self.link, self.draft, self.preview = None, None, None
            self._bump()
            return {**self.state(), "saved": result}

    # ------------------------------------------------------------------ análise sem gravar
    def _normalized(self, d: Draft):
        return normalize(title=d.title, company=d.company, location=d.location, description=d.description,
                         url=self.link or "")

    def _analyze(self, d: Draft) -> dict:
        n = self._normalized(d)
        ctx, _ = self.intel.context()
        columns = IntelService._columns(n)
        details = fit.score(facts(columns), ctx)
        db = self.intel.db
        known = None
        if match := dedupe.find_match(db, n, None):
            opp = intel_repo.get_opportunity(db, match.opportunity_id)
            tr = tracking_repo.get_tracking(db, match.opportunity_id)
            status = tr["status"] if tr else None
            known = {"opportunity_id": match.opportunity_id, "status": STATUS_LABEL.get(status, status),
                     "reason": match.reason, "score": opp["fit_score"] if opp else None}
        rejected = None
        if not known and (rej := dedupe.find_rejection(db, n)):
            rejected = f"Você já descartou esta vaga ({rej[1]})."
        ignored = None
        url_key = n.canonical_url if self.link else ""
        if not known and not rejected and (ig := assisted_repo.find_ignored(db, n.fingerprint, url_key)):
            ignored = f"Você já ignorou esta vaga em {_day(ig['ignored_at'])}."
        notes = []
        for c in sorted(details["components"], key=lambda c: c["weight"] - c["points"], reverse=True):
            notes.extend(c["notes"][:1])
        source = detect_source(self.link) if self.link else None
        return {
            "score": details["score"], "band": details["band"], "blocked": details["blocked"],
            "blocks": details["blocks"], "category": details["category"]["label"],
            "required": details["required"], "attention": details.get("attention", []),
            "reasons": notes[:4], "known": known, "rejected": rejected, "ignored": ignored, "source": source,
            "seniority": n.seniority, "contract": n.contract, "modality": n.place.modality, "city": n.place.city,
            "resume": self.intel.pick_resume(columns, details),
        }

    # ------------------------------------------------------------------ estado
    def _bump(self) -> None:
        self.version += 1

    def state(self) -> dict:
        with self._lock:
            return {"active": self.active, "version": self.version, "link": self.link,
                    "draft": None if not self.draft else {k: v for k, v in asdict(self.draft).items()
                                                            if k != "description"} | {
                        "chars": len(self.draft.description)},
                    "preview": self.preview, "counts": dict(self.counts),
                    "clipboard": clipboard.available()}
