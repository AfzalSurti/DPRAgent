"""Shared business logic used by the API and the worker."""
from datetime import date, timedelta

from sqlalchemy.orm import Session

from .models import (Job, LibraryActivity, Project, ProjectActivity, ProjectRoleOverride, RoleHolder,
                     ScopeItem, Stage, User)


def holder_of(db: Session, role_code: str | None, project_id: int | None = None) -> User | None:
    """The person doing a role's work on a project: the project override if any, else the company holder."""
    if not role_code:
        return None
    if project_id:
        ov = db.query(ProjectRoleOverride).filter_by(project_id=project_id, role_code=role_code).first()
        if ov:
            return db.get(User, ov.user_id)
    rh = db.query(RoleHolder).filter(RoleHolder.role_code == role_code, RoleHolder.until_date.is_(None)).first()
    return rh.user if rh else None


def roles_of(db: Session, user_id: int) -> list[str]:
    return [r.role_code for r in db.query(RoleHolder).filter(RoleHolder.user_id == user_id, RoleHolder.until_date.is_(None))]


def enqueue(db: Session, kind: str, project_id=None, user_id=None, **payload) -> Job:
    job = Job(kind=kind, project_id=project_id, payload=payload, created_by=user_id)
    db.add(job)
    db.flush()
    return job


def stage_days(db: Session, project: Project) -> dict:
    """Stage due days: the project's RFP overrides the MoRTH standard."""
    out = {}
    over = (project.extra or {}).get("rfp_stages", {})
    for st in db.query(Stage):
        o = over.get(str(st.no), {})
        out[st.no] = {"draft_day": o.get("draft_day") or st.draft_day, "final_day": o.get("final_day") or st.final_day}
    return out


def due_for(project: Project, offset_days, stage_no, name, sdays):
    if not project.start_date:
        return None
    sd = sdays.get(stage_no, {})
    low = (name or "").lower()
    days = offset_days
    if sd.get("final_day") and ("final" in low or "approval" in low):
        days = sd["final_day"]
    elif sd.get("draft_day") and days is not None:
        days = sd["draft_day"] if days == sd.get("draft_day") or "draft" in low else days
    if days is None:
        return None
    try:
        return project.start_date + timedelta(days=int(days))
    except (TypeError, ValueError):
        return None


def create_activities_from_scope(db: Session, project: Project):
    """PM confirmed the scope: create the project's activities (not-in-scope ones stay visible as N/A)."""
    existing = {a.code for a in db.query(ProjectActivity).filter_by(project_id=project.id)}
    sdays = stage_days(db, project)
    items = db.query(ScopeItem).filter_by(project_id=project.id).all()
    libs = {l.id: l for l in db.query(LibraryActivity)}
    n = 0
    for i, it in enumerate(sorted(items, key=lambda x: (x.stage_no, libs[x.library_id].sort if x.library_id else 10_000 + x.id))):
        if it.code in existing:
            continue
        lib = libs.get(it.library_id)
        offset = lib.due_offset_days if lib else sdays.get(it.stage_no, {}).get("draft_day")
        db.add(ProjectActivity(
            project_id=project.id, library_id=it.library_id, code=it.code, name=it.name, stage_no=it.stage_no,
            group=lib.group if lib else None, role_code=it.role_code or (lib.role_code if lib else None),
            scope=it.status, status="na" if it.status == "not_in_scope" else "not_started",
            clerical=lib.clerical if lib else False, report_type=lib.report_type if lib else None,
            inputs=lib.inputs if lib else [{"type": "file", "key": "inputs", "label": "Input files / data for this activity"}],
            due_date=None if (lib and lib.clerical) or it.status == "not_in_scope" else due_for(project, offset, it.stage_no, it.name, sdays),
            remark=("RFP: " + it.rfp_reference) if it.rfp_reference else "", sort=i))
        n += 1
        it.confirmed = True
    project.status = "active"
    return n


def recompute_due_dates(db: Session, project: Project):
    sdays = stage_days(db, project)
    libs = {l.id: l for l in db.query(LibraryActivity)}
    for a in db.query(ProjectActivity).filter_by(project_id=project.id):
        if a.clerical or a.scope == "not_in_scope":
            continue
        lib = libs.get(a.library_id)
        offset = lib.due_offset_days if lib else sdays.get(a.stage_no, {}).get("draft_day")
        a.due_date = due_for(project, offset, a.stage_no, a.name, sdays)


def default_due(days=3):
    return date.today() + timedelta(days=days)
