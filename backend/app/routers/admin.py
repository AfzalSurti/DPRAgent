"""Inbox, dashboard, admin settings, model cost, audit log, bots."""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import config
from ..agent.llm import current_model, month_spend
from ..agent.reports_registry import report_title
from ..audit import audit
from ..db import get_db
from ..deps import get_or_404
from ..models import (AuditLog, InboxItem, Job, LlmCall, Project, ProjectActivity, Report, Setting, User)
from ..security import current_user, require
from ..services import enqueue

router = APIRouter(prefix="/api")


def item_out(i: InboxItem, projects):
    p = projects.get(i.project_id)
    return {"id": i.id, "kind": i.kind, "title": i.title, "body": i.body, "link": i.link, "role_code": i.role_code,
            "due_date": i.due_date.isoformat() if i.due_date else None, "status": i.status, "project_id": i.project_id,
            "project": (p.short_name or p.name[:50]) if p else None,
            "overdue": bool(i.due_date and i.due_date < date.today() and i.status == "open"),
            "created_at": i.created_at.isoformat() if i.created_at else None}


@router.get("/inbox")
def inbox(status: str = "open", user: User = Depends(current_user), db: Session = Depends(get_db)):
    projects = {p.id: p for p in db.query(Project)}
    q = db.query(InboxItem).filter(InboxItem.user_id == user.id)
    if status != "all":
        q = q.filter(InboxItem.status == status)
    return [item_out(i, projects) for i in q.order_by(InboxItem.due_date.is_(None), InboxItem.due_date, InboxItem.id.desc()).limit(300)]


@router.post("/inbox/{iid}/done")
def inbox_done(iid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    it = get_or_404(db, InboxItem, iid, "inbox item")
    if it.user_id != user.id:
        raise HTTPException(403, "Not your item")
    it.status, it.done_at = "done", datetime.now()
    db.commit()
    return {"ok": True}


@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    projects = db.query(Project).all()
    acts = db.query(ProjectActivity).filter(ProjectActivity.scope != "not_in_scope").all()
    today = date.today()
    open_items = db.query(InboxItem).filter(InboxItem.user_id == user.id, InboxItem.status == "open").all()
    per_project = []
    for p in projects:
        pa = [a for a in acts if a.project_id == p.id and not a.clerical]
        done = sum(1 for a in pa if a.status == "submitted")
        per_project.append({"id": p.id, "name": p.short_name or p.name[:70], "status": p.status, "road_no": p.road_no,
                            "activities": len(pa), "submitted": done,
                            "overdue": sum(1 for a in pa if a.due_date and a.due_date < today and a.status not in ("submitted", "na")),
                            "next_due": min([a.due_date.isoformat() for a in pa if a.due_date and a.status not in ("submitted", "na") and a.due_date >= today] or [None], key=lambda x: x or "9")})
    reports = db.query(Report).filter(Report.status.in_(("in_review", "dgm_review", "generating"))).all()
    return {"inbox_open": len(open_items), "inbox_overdue": sum(1 for i in open_items if i.due_date and i.due_date < today),
            "projects": per_project, "reports_in_review": [{"id": r.id, "project_id": r.project_id, "type": r.report_type,
                                                              "title": report_title(r.report_type), "revision": r.revision, "status": r.status} for r in reports],
            "month_spend_usd": round(month_spend(db), 4) if user.access in ("admin", "dgm") else None}


@router.get("/review-queue")
def review_queue(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Reports waiting on people: sections in review, and (for the DGM) reports at the DGM gate."""
    from ..models import SectionDraft
    out = []
    for r in db.query(Report).filter(Report.status.in_(("in_review", "dgm_review"))).order_by(Report.id.desc()):
        p = db.get(Project, r.project_id)
        pending = db.query(SectionDraft).filter(SectionDraft.report_id == r.id, SectionDraft.status != "approved").count()
        out.append({"id": r.id, "project_id": p.id, "project": p.short_name or p.name[:70], "type": r.report_type,
                    "title": report_title(r.report_type), "revision": r.revision, "status": r.status, "pending_sections": pending})
    return out


# ---------------- admin ----------------

class SettingsIn(BaseModel):
    model: str | None = None
    monthly_limit_usd: float | None = None


@router.get("/admin/settings")
def get_settings(user: User = Depends(require("dgm")), db: Session = Depends(get_db)):
    lim = db.get(Setting, "monthly_limit_usd")
    by_month = {}
    for c in db.query(LlmCall).filter(LlmCall.ok.is_(True)):
        k = c.created_at.strftime("%Y-%m") if c.created_at else "?"
        by_month[k] = round(by_month.get(k, 0) + (c.cost_usd or 0), 4)
    by_project = {}
    for pid, cost, n in db.query(LlmCall.project_id, func.sum(LlmCall.cost_usd), func.count(LlmCall.id)).group_by(LlmCall.project_id):
        p = db.get(Project, pid) if pid else None
        by_project[(p.short_name or p.name[:40]) if p else "(no project)"] = {"usd": round(cost or 0, 4), "calls": n}
    by_purpose = {}
    for purpose, cost, n in db.query(LlmCall.purpose, func.sum(LlmCall.cost_usd), func.count(LlmCall.id)).group_by(LlmCall.purpose):
        by_purpose[purpose] = {"usd": round(cost or 0, 4), "calls": n}
    fails = db.query(LlmCall).filter(LlmCall.ok.is_(False)).order_by(LlmCall.id.desc()).limit(10).all()
    return {"model": current_model(db), "monthly_limit_usd": lim.value.get("v") if lim else None,
            "api_key_configured": bool(config.OPENROUTER_API_KEY), "month_spend_usd": round(month_spend(db), 4),
            "by_month": by_month, "by_project": by_project, "by_purpose": by_purpose,
            "recent_failures": [{"at": f.created_at.isoformat() if f.created_at else None, "purpose": f.purpose, "error": f.error[:300]} for f in fails],
            "suggested_models": ["openai/gpt-5-mini", "openai/gpt-4o-mini", "openai/gpt-4.1-mini", "openai/gpt-5.4-mini"],
            "bot_hour": config.BOT_HOUR}


@router.put("/admin/settings")
def put_settings(body: SettingsIn, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    for k, v in body.model_dump(exclude_none=True).items():
        s = db.get(Setting, k)
        if s:
            s.value = {"v": v}
        else:
            db.add(Setting(key=k, value={"v": v}))
    audit(db, user.id, "settings_update", "settings", "", **body.model_dump(exclude_none=True))
    db.commit()
    return {"ok": True}


@router.post("/admin/bots/run")
def run_bots_now(role_code: str | None = None, project_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    job = enqueue(db, "role_bots", project_id=project_id, user_id=user.id, role_code=role_code)
    db.commit()
    return {"job_id": job.id}


@router.get("/admin/audit")
def audit_log(project_id: int | None = None, limit: int = 200, user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    q = db.query(AuditLog)
    if project_id:
        q = q.filter(AuditLog.project_id == project_id)
    users = {u.id: u.name for u in db.query(User)}
    return [{"id": a.id, "at": a.at.isoformat() if a.at else None, "user": users.get(a.user_id, "system"), "action": a.action,
             "entity": a.entity, "entity_id": a.entity_id, "project_id": a.project_id, "detail": a.detail}
            for a in q.order_by(AuditLog.id.desc()).limit(min(limit, 1000))]


@router.get("/health")
def health(db: Session = Depends(get_db)):
    queued = db.query(Job).filter(Job.status == "queued").count()
    return {"ok": True, "queued_jobs": queued, "time": datetime.now().isoformat()}
