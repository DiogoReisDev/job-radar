"""Serviço de inteligência: liga normalização, deduplicação, notas e validação ao banco.

Fluxo por vaga coletada: normalizar → achar duplicata (busca atual + histórico) → criar ou
juntar na oportunidade → calcular compatibilidade e confiabilidade → decidir se precisa validar.
Validação só para quem pode entrar na lista principal (economiza requisições).
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from job_radar.db import intel_repo, tracking_repo
from job_radar.db.connection import Database, now_iso
from job_radar.db.repositories import NotFound
from job_radar.settings.service import ConfigService

from . import fit, reliability, resume_pick
from .dedupe import find_match, find_rejection
from .liveness import NOT_CHECKED, PENDING, Verdict, apply_age_rule, listed_in_official_api, ttl_hours
from .normalize import Normalized, normalize, parse_contract, parse_seniority
from .ranking import rank
from .reliability import SOURCE_RANK

log = logging.getLogger(__name__)

# Status do acompanhamento que tiram a vaga das listas da busca ("enviar" continua na lista, com selo).
HANDLED = ("enviada", "sem_interesse", "arquivada")
HANDLED_REASON = {"enviada": "Candidatura enviada.", "sem_interesse": "Você marcou: não tenho interesse.",
                  "arquivada": "Arquivada."}


def _local_date(iso: str | None) -> str:
    try:
        return datetime.fromisoformat(iso or "").astimezone().strftime("%d/%m/%Y")
    except ValueError:
        return "data desconhecida"


@dataclass(frozen=True)
class ValidationJob:
    opportunity_id: int
    url: str
    title: str


def _facts_from_normalized(n: Normalized) -> dict:
    s = n.sections
    return {"responsibilities": s.responsibilities, "requirements": s.requirements, "differentials": s.differentials,
            "other": s.other, "structured": s.structured, "required_techs": n.required_techs,
            "differential_techs": n.differential_techs, "english": n.english}


def facts(opp: dict) -> dict:
    """Fatos usados na nota: o que ficou em `requirements` + colunas da oportunidade."""
    keys = ("title", "description", "city", "modality", "remote_abroad", "seniority", "contract", "years_required",
            "salary_min", "salary_max")
    return {**opp.get("requirements", {}), **{k: opp.get(k) for k in keys}}


class IntelService:
    def __init__(self, db: Database, config: ConfigService, demo: Callable[[], bool] | None = None):
        self.db = db
        self.config = config
        if demo is None:
            from job_radar.connectors.registry import demo_enabled

            demo = demo_enabled
        self._demo = demo
        self.http_cache = intel_repo.SqliteHttpCache(db)

    def demo_mode(self) -> bool:
        """Vagas fictícias [TESTE] só aparecem no modo demonstração."""
        return self._demo()

    # ------------------------------------------------------------------ contexto da nota
    def context(self) -> tuple[fit.FitContext, str]:
        profile, _ = self.config.get_profile()
        resume = self.config.primary_resume()
        settings = self.config.get_settings()
        ctx = fit.FitContext.build(profile, resume.data if resume else None, settings)
        raw = json.dumps([fit.RULES_VERSION, profile.model_dump(mode="json"),
                          resume.data.model_dump(mode="json") if resume else None,
                          settings.model_dump(mode="json")], sort_keys=True, ensure_ascii=False)
        return ctx, hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def pick_resume(self, opp: dict, details: dict, cands: list[resume_pick.Candidate] | None = None) -> dict | None:
        """Currículo indicado para enviar (None = nenhum currículo tem arquivo). Calculado na leitura, nunca gravado."""
        if cands is None:
            cands = self.resume_candidates()
        category = details.get("category")
        return resume_pick.pick(opp.get("requirements") or {}, category, cands) if category else None

    def resume_candidates(self) -> list[resume_pick.Candidate]:
        return resume_pick.candidates(self.config.list_resumes())

    # ------------------------------------------------------------------ entrada
    def ingest(self, run_id: int, source_id: str, source_kind: str, posting_ids: list[int], *,
               source_name: str = "", listing_confirms_active: bool = False) -> list[ValidationJob]:
        ctx, sig = self.context()
        jobs: list[ValidationJob] = []
        for p in intel_repo.postings_by_ids(self.db, posting_ids):
            job = self._ingest_one(run_id, source_id, source_kind, p, ctx, sig, source_name, listing_confirms_active)
            if job:
                jobs.append(job)
        return jobs

    def ingest_pending(self, run_id: int, kinds: dict[str, str]) -> dict[str, list[ValidationJob]]:
        """Recupera vagas gravadas mas não processadas (ex.: o app fechou no meio). Devolve validações por fonte."""
        ctx, sig = self.context()
        out: dict[str, list[ValidationJob]] = {}
        for p in intel_repo.unlinked_run_postings(self.db, run_id):
            sid = p["run_source_id"]
            job = self._ingest_one(run_id, sid, kinds.get(sid, p.get("source_kind") or "board"), p, ctx, sig, "", False)
            if job:
                out.setdefault(sid, []).append(job)
        return out

    def ingest_one(self, posting_id: int, source_id: str, kind: str, *, source_name: str = "",
                   confirms: bool = False) -> tuple[int | None, ValidationJob | None]:
        """Vaga fora de uma busca (importada pelo usuário ou versão oficial achada para ela).

        Devolve (id da oportunidade, validação a fazer). Não liga a vaga a nenhuma execução.
        """
        ctx, sig = self.context()
        rows = intel_repo.postings_by_ids(self.db, [posting_id])
        if not rows:
            return None, None
        job = self._ingest_one(None, source_id, kind, rows[0], ctx, sig, source_name, confirms)
        linked = intel_repo.postings_by_ids(self.db, [posting_id])
        return (linked[0]["opportunity_id"] if linked else None), job

    def mark_not_checked(self, opp_id: int, evidence: list[str]) -> dict | None:
        return self._set_state(opp_id, NOT_CHECKED, evidence, None)

    def _ingest_one(self, run_id: int | None, source_id: str, kind: str, p: dict, ctx: fit.FitContext, sig: str,
                    source_name: str, confirms: bool) -> ValidationJob | None:
        if p["is_test"] and not self._demo():
            return None  # vagas fictícias nunca entram fora do modo demonstração
        n = normalize(title=p["title"], company=p["company"], location=p["location_raw"], description=p["description"],
                      url=p["url"], posted_at=p["posted_at"])
        match = find_match(self.db, n, p.get("opportunity_id"))
        url = p["url"]
        official = p["apply_url"] if kind in ("ats", "company") and p["apply_url"] else None
        rejected = None
        if match is None:
            rejected = find_rejection(self.db, n)  # republicação de algo que o usuário descartou?
            opp_id = intel_repo.insert_opportunity(self.db, {
                **self._columns(n), "best_url": url, "best_source_id": source_id, "official_apply_url": official,
                "is_test": int(bool(p["is_test"])), "activity_state": PENDING,
            })
        else:
            opp_id = match.opportunity_id
            self._merge(opp_id, n, source_id, kind, url, official)
        intel_repo.link_posting(self.db, p["id"], opp_id, n.canonical_url, n.ats_key, kind)
        new_in_run = intel_repo.add_to_run(self.db, run_id, opp_id, source_id) if run_id is not None else True
        if rejected:
            self._auto_reject(opp_id, *rejected)
        opp = self.rescore(opp_id, ctx, sig)
        if opp is None or not new_in_run and opp["activity_state"] != PENDING:
            return None
        return self._plan_validation(opp, source_id, kind, source_name, confirms, ctx)

    def _auto_reject(self, opp_id: int, rejection: dict, reason: str) -> None:
        if rejection["opportunity_id"] is None:
            tracking_repo.adopt_rejection(self.db, rejection["id"], opp_id)
        when = _local_date(rejection["created_at"])
        tracking_repo.set_status(self.db, opp_id, "sem_interesse",
                                 note=f"Republicação de uma vaga que você descartou em {when} ({reason}).")
        log.info("Vaga %s marcada sem interesse automaticamente (republicação, %s)", opp_id, reason)

    @staticmethod
    def _columns(n: Normalized) -> dict:
        return {
            "title": n.title, "company": n.company, "company_norm": n.company_norm, "title_norm": n.title_norm,
            "fingerprint": n.fingerprint, "description": n.description, "description_hash": n.description_hash,
            "simhash": n.simhash, "location_raw": n.location_raw, "city": n.place.city, "state": n.place.state,
            "modality": n.place.modality, "remote_abroad": int(n.place.remote_abroad), "seniority": n.seniority,
            "contract": n.contract, "years_required": n.years_required, "salary_min": n.salary_min,
            "salary_max": n.salary_max, "requirements": _facts_from_normalized(n), "posted_at": n.posted_at,
        }

    def _merge(self, opp_id: int, n: Normalized, source_id: str, kind: str, url: str, official: str | None) -> None:
        opp = intel_repo.get_opportunity(self.db, opp_id)
        if opp is None:
            return
        best_kind = next((s["source_kind"] for s in intel_repo.opportunity_sources(self.db, opp_id)
                          if s["source_id"] == opp["best_source_id"]), "board")
        updates: dict = {}
        better = SOURCE_RANK.get(kind, 3) < SOURCE_RANK.get(best_kind, 3)
        same_source = source_id == opp["best_source_id"]
        if better or same_source:
            if better:
                updates.update(best_url=url, best_source_id=source_id)
            if n.description_hash != opp["description_hash"] and len(n.description) >= len(opp["description"]) * 0.5:
                updates.update(self._columns(n))
                intel_repo.forget_validation(self.db, opp["best_url"])  # conteúdo mudou: revalidar
                updates["activity_state"] = PENDING
        if official and not opp["official_apply_url"]:
            updates["official_apply_url"] = official
        if not opp["posted_at"] and n.posted_at:
            updates["posted_at"] = n.posted_at
        intel_repo.update_opportunity(self.db, opp_id, updates)

    # ------------------------------------------------------------------ notas
    def rescore(self, opp_id: int, ctx: fit.FitContext | None = None, sig: str | None = None) -> dict | None:
        if ctx is None or sig is None:
            ctx, sig = self.context()
        opp = intel_repo.get_opportunity(self.db, opp_id)
        if opp is None:
            return None
        # nível e contrato vêm do texto: reavaliados aqui para valer as regras atuais também no histórico
        sen = parse_seniority(opp["title"], opp["description"])
        con = parse_contract(opp["title"], opp["description"], sen)
        years = opp["years_required"]
        if (sen, con, years) != (opp["seniority"], opp["contract"], opp["years_required"]):
            intel_repo.update_opportunity(self.db, opp_id, {"seniority": sen, "contract": con, "years_required": years})
            opp = {**opp, "seniority": sen, "contract": con, "years_required": years}
        details = fit.score(facts(opp), ctx)
        details["ctx"] = sig
        values = {"fit_score": details["score"], "fit_details": details, "fit_blocked": int(details["blocked"]),
                  "category": details["category"]["main"]}
        values.update(self._reliability(opp))
        intel_repo.update_opportunity(self.db, opp_id, values)
        return {**opp, **values}

    def _reliability(self, opp: dict) -> dict:
        sources = intel_repo.opportunity_sources(self.db, opp["id"])
        kinds = [s["source_kind"] for s in sources]
        best_kind = next((s["source_kind"] for s in sources if s["source_id"] == opp["best_source_id"]),
                         kinds[0] if kinds else "board")
        has_apply = bool(opp.get("official_apply_url")) or any(s["apply_url"] for s in sources)
        rel = reliability.score(best_kind=best_kind, all_kinds=kinds, state=opp["activity_state"],
                                posted_at=opp.get("posted_at"), has_apply_link=has_apply, company=opp["company"],
                                description=opp["description"])
        return {"reliability_score": rel["score"], "reliability_details": rel}

    def refresh_scores(self, opp_ids: list[int]) -> int:
        """Recalcula as notas que foram feitas com outro perfil/currículo/preferências."""
        ctx, sig = self.context()
        n = 0
        for oid in opp_ids:
            opp = intel_repo.get_opportunity(self.db, oid)
            if opp and opp["fit_details"].get("ctx") != sig:
                self.rescore(oid, ctx, sig)
                n += 1
        return n

    # ------------------------------------------------------------------ validação
    def _plan_validation(self, opp: dict, source_id: str, kind: str, source_name: str, confirms: bool,
                         ctx: fit.FitContext) -> ValidationJob | None:
        tracked = tracking_repo.get_tracking(self.db, opp["id"])
        if tracked and tracked["status"] in HANDLED:
            if opp["activity_state"] == PENDING:
                self._set_state(opp["id"], NOT_CHECKED, ["Não verificada: você já tratou esta vaga."], None)
            return None
        if opp["fit_blocked"] or (opp["fit_score"] or 0) < ctx.settings.min_fit_score:
            if opp["activity_state"] == PENDING:
                self._set_state(opp["id"], NOT_CHECKED, ["Não verificada: a vaga não entra na lista principal."], None)
            return None
        if confirms and opp["best_source_id"] == source_id:
            v = listed_in_official_api(source_name or source_id)
            self.apply_validation(opp["id"], opp["best_url"], v)
            return None
        cached = intel_repo.cached_validation(self.db, opp["best_url"])
        if cached:
            self._set_state(opp["id"], cached["state"], cached["evidence"] + ["(resultado em cache)"], cached["checked_at"])
            return None
        if opp["activity_state"] != PENDING:
            self._set_state(opp["id"], PENDING, [], None)
        return ValidationJob(opp["id"], opp["best_url"], opp["title"])

    def apply_validation(self, opp_id: int, url: str, verdict: Verdict) -> dict | None:
        opp = intel_repo.get_opportunity(self.db, opp_id)
        if opp is None:
            return None
        v = apply_age_rule(verdict, opp.get("posted_at"), opp["first_found_at"])
        checked = intel_repo.store_validation(self.db, url, v.state, v.evidence, ttl_hours(v.state, self.config.get_settings()))
        return self._set_state(opp_id, v.state, v.evidence, checked)

    def _set_state(self, opp_id: int, state: str, evidence: list[str], checked_at: str | None) -> dict | None:
        intel_repo.update_opportunity(self.db, opp_id, {"activity_state": state, "activity_evidence": evidence,
                                                        "last_validated_at": checked_at})
        opp = intel_repo.get_opportunity(self.db, opp_id)
        if opp:
            intel_repo.update_opportunity(self.db, opp_id, self._reliability(opp))
        return intel_repo.get_opportunity(self.db, opp_id)

    def mark_unvalidated(self, run_id: int, reason: str = "A busca foi interrompida antes da validação.") -> int:
        """Validações que não vão mais rodar (busca interrompida ou fonte encerrada): ficam 'não verificada'."""
        n = 0
        for oid in intel_repo.opportunities_in_run_or_recent(self.db, run_id):
            opp = intel_repo.get_opportunity(self.db, oid)
            if opp and opp["activity_state"] == PENDING:
                self._set_state(oid, NOT_CHECKED, [reason], None)
                n += 1
        return n

    def prepare_revalidation(self, opp_id: int) -> ValidationJob:
        opp = intel_repo.get_opportunity(self.db, opp_id)
        if opp is None:
            raise NotFound("Vaga não encontrada.")
        intel_repo.forget_validation(self.db, opp["best_url"])
        return ValidationJob(opp_id, opp["best_url"], opp["title"])

    # ------------------------------------------------------------------ consulta
    def run_view(self, run_id: int, source_names: dict[str, str]) -> dict:
        ids = intel_repo.opportunities_in_run_or_recent(self.db, run_id)
        self.refresh_scores(ids)
        settings = self.config.get_settings()
        demo = self._demo()
        opps = [o for o in intel_repo.run_opportunities(self.db, run_id) if demo or not o["is_test"]]
        open_ = [o for o in opps if o.get("tracking_status") not in HANDLED]
        handled = sorted((o for o in opps if o.get("tracking_status") in HANDLED),
                         key=lambda o: o.get("tracking_updated_at") or "", reverse=True)
        ranked = rank(open_, per_platform=settings.per_platform_limit, min_fit=settings.min_fit_score,
                      weight_fit=settings.rank_weight_fit)
        ranked["handled"] = [{**o, "reason": HANDLED_REASON[o["tracking_status"]]} for o in handled]
        cands = self.resume_candidates()
        return {k: [self._summary(o, source_names) | {"resume": self.pick_resume(o, o.get("fit_details") or {}, cands)}
                    for o in v] for k, v in ranked.items()} | {
            "limit": settings.per_platform_limit, "min_fit": settings.min_fit_score}

    @staticmethod
    def _summary(o: dict, names: dict[str, str]) -> dict:
        others = [s for s in (o.get("all_sources") or "").split(",") if s and s != o["best_source_id"]]
        fd = o.get("fit_details") or {}
        return {
            "id": o["id"], "title": o["title"], "company": o["company"], "city": o["city"], "state": o["state"],
            "modality": o["modality"], "location_raw": o["location_raw"], "seniority": o["seniority"],
            "contract": o["contract"], "category": fd.get("category", {}).get("label"),
            "fit_score": o["fit_score"], "fit_band": fd.get("band"), "reliability_score": o["reliability_score"],
            "activity_state": o["activity_state"], "best_url": o["best_url"], "best_source_id": o["best_source_id"],
            "best_source_name": names.get(o["best_source_id"], o["best_source_id"]),
            "also_in": [names.get(s, s) for s in others], "posted_at": o["posted_at"],
            "first_found_at": o["first_found_at"], "is_test": bool(o["is_test"]), "reason": o.get("reason"),
            "summary": fd.get("summary", {}), "attention": fd.get("attention", []),
            "tracking_status": o.get("tracking_status") or tracking_repo.NEW, "applied_at": o.get("applied_at"),
        }

    def detail(self, opp_id: int, source_names: dict[str, str]) -> dict:
        self.refresh_scores([opp_id])
        opp = intel_repo.get_opportunity(self.db, opp_id)
        if opp is None:
            raise NotFound("Vaga não encontrada.")
        sources = intel_repo.opportunity_sources(self.db, opp_id)
        req = opp.get("requirements") or {}
        sections = {k: req.get(k, "") for k in ("responsibilities", "requirements", "differentials")}
        return {**opp, "simhash": None, "requirements": None, "sections": sections,
                "resume": self.pick_resume(opp, opp["fit_details"]),
                "sources": [{**s, "name": source_names.get(s["source_id"], s["source_id"])} for s in sources],
                "checked_now": now_iso()}
