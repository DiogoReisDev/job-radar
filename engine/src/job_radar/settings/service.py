"""Regras de leitura/gravação de perfil, currículos, preferências, fontes e empresas."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable

from job_radar.core import crypto
from job_radar.core.logging_setup import set_sensitive_terms
from job_radar.db import assisted_repo, notify_repo
from job_radar.db import repositories as repo
from job_radar.db.connection import Database
from job_radar.intel.resume_pick import infer_focus

from .defaults import DEFAULT_COMPANIES, DEFAULT_SOURCES
from .models import (
    AppSettings,
    CompanyIn,
    CompanyOut,
    Profile,
    ResumeData,
    ResumeFile,
    ResumeIn,
    ResumeOut,
    SourceOut,
)
from .resume_files import DIR_NAME, ResumeFileError, ResumeFiles

Codec = Callable[[bytes], bytes]


class ConfigService:
    def __init__(self, db: Database, encrypt: Codec = crypto.protect, decrypt: Codec = crypto.unprotect):
        self.db = db
        self.files = ResumeFiles(db.path.parent / DIR_NAME)
        self._enc = encrypt
        self._dec = decrypt

    # ----- inicialização -----
    def seed(self) -> None:
        repo.sources_seed(self.db, DEFAULT_SOURCES)
        repo.companies_seed_if_empty(self.db, DEFAULT_COMPANIES)
        set_sensitive_terms(self.get_profile()[0].sensitive_terms())

    # ----- perfil -----
    def get_profile(self) -> tuple[Profile, str | None]:
        row = repo.profile_get(self.db)
        if not row:
            return Profile(), None
        blob, updated_at = row
        return Profile.model_validate_json(self._dec(blob)), updated_at

    def save_profile(self, profile: Profile) -> str:
        ts = repo.profile_put(self.db, self._enc(profile.model_dump_json().encode("utf-8")))
        set_sensitive_terms(profile.sensitive_terms())
        return ts

    # ----- currículos -----
    def _resume_out(self, row: sqlite3.Row) -> ResumeOut:
        data = ResumeData.model_validate_json(self._dec(bytes(row["data"])))
        return ResumeOut(
            id=row["id"], name=row["name"], is_primary=bool(row["is_primary"]), data=data,
            created_at=row["created_at"], updated_at=row["updated_at"], file=self._file_out(row),
            inferred_focus=[] if data.focus else infer_focus(row["name"], data),
        )

    def _file_out(self, row: sqlite3.Row) -> ResumeFile | None:
        if not row["file_name"]:
            return None
        path = self.files.path(row["file_name"])
        exists = path.is_file()
        return ResumeFile(name=row["file_name"], path=str(path), size=path.stat().st_size if exists else 0,
                          added_at=row["file_added_at"], missing=not exists)

    def list_resumes(self) -> list[ResumeOut]:
        return [self._resume_out(r) for r in repo.resumes_list(self.db)]

    def get_resume(self, resume_id: int) -> ResumeOut:
        return self._resume_out(repo.resume_get(self.db, resume_id))

    def primary_resume(self) -> ResumeOut | None:
        return next((r for r in self.list_resumes() if r.is_primary), None)

    def create_resume(self, data: ResumeIn) -> ResumeOut:
        rid = repo.resume_insert(self.db, data.name, self._enc(data.data.model_dump_json().encode("utf-8")))
        return self.get_resume(rid)

    def update_resume(self, resume_id: int, data: ResumeIn) -> ResumeOut:
        repo.resume_update(self.db, resume_id, data.name, self._enc(data.data.model_dump_json().encode("utf-8")))
        return self.get_resume(resume_id)

    def set_primary_resume(self, resume_id: int) -> None:
        repo.resume_set_primary(self.db, resume_id)

    def delete_resume(self, resume_id: int) -> None:
        current = repo.resume_get(self.db, resume_id)["file_name"]
        self.files.delete(current)
        repo.resume_delete(self.db, resume_id)

    # ----- arquivo do currículo (pronto para enviar) -----
    def attach_resume_file(self, resume_id: int, filename: str, content: bytes) -> ResumeOut:
        current = repo.resume_get(self.db, resume_id)["file_name"]
        repo.resume_set_file(self.db, resume_id, self.files.save(filename, content, current))
        return self.get_resume(resume_id)

    def rename_resume_file(self, resume_id: int, filename: str) -> ResumeOut:
        current = repo.resume_get(self.db, resume_id)["file_name"]
        if not current:
            raise ResumeFileError("Este currículo ainda não tem arquivo.")
        repo.resume_set_file(self.db, resume_id, self.files.rename(current, filename))
        return self.get_resume(resume_id)

    def remove_resume_file(self, resume_id: int) -> ResumeOut:
        self.files.delete(repo.resume_get(self.db, resume_id)["file_name"])
        repo.resume_set_file(self.db, resume_id, "")
        return self.get_resume(resume_id)

    # ----- preferências -----
    def get_settings(self) -> AppSettings:
        stored = repo.settings_get_all(self.db)
        known = AppSettings.model_fields.keys()
        # Ignora chaves antigas desconhecidas; campos novos ganham o valor padrão.
        return AppSettings.model_validate({k: v for k, v in stored.items() if k in known})

    def save_settings(self, settings: AppSettings) -> AppSettings:
        repo.settings_put_many(self.db, json.loads(settings.model_dump_json()))
        return self.get_settings()

    # ----- fontes -----
    def list_sources(self) -> list[SourceOut]:
        return [
            SourceOut(**{**dict(r), "enabled": bool(r["enabled"]), "implemented": bool(r["implemented"])})
            for r in repo.sources_list(self.db)
        ]

    def set_source_enabled(self, source_id: str, enabled: bool) -> None:
        repo.source_set_enabled(self.db, source_id, enabled)

    # ----- empresas -----
    def list_companies(self) -> list[CompanyOut]:
        return [CompanyOut(**{**dict(r), "enabled": bool(r["enabled"])}) for r in repo.companies_list(self.db)]

    def create_company(self, data: CompanyIn) -> CompanyOut:
        cid = repo.company_insert(self.db, data.company, data.ats, data.board, data.enabled)
        return next(c for c in self.list_companies() if c.id == cid)

    def update_company(self, company_id: int, data: CompanyIn) -> CompanyOut:
        repo.company_update(self.db, company_id, data.company, data.ats, data.board, data.enabled)
        return next(c for c in self.list_companies() if c.id == company_id)

    def delete_company(self, company_id: int) -> None:
        repo.company_delete(self.db, company_id)

    # ---------- avisos (sininho) ----------
    def notifications(self) -> dict:
        return {"unread": notify_repo.unread_count(self.db), "items": notify_repo.list_recent(self.db)}

    def mark_notifications_read(self, ids: list[int] | None) -> int:
        notify_repo.mark_read(self.db, ids)
        return notify_repo.unread_count(self.db)

    def assisted_opened(self) -> dict[str, str]:
        """Links de busca do modo assistido abertos nos últimos 7 dias ({chave: quando})."""
        return assisted_repo.opened_recent(self.db)

    def mark_assisted_opened(self, link_key: str) -> str:
        return assisted_repo.mark_opened(self.db, link_key)

    def delete_read_notifications(self) -> int:
        return notify_repo.delete_read(self.db)
