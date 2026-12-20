"""Projects, RFP & scope, activities (stage control), activity files, excess register."""
import shutil
import uuid
from datetime import date, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import STORAGE_DIR
from ..db import get_db
from ..deps import get_or_404
from ..models import (ACTIVITY_STATUSES, ActivityFile, ExcessItem, InboxItem, LibraryActivity, Project,
                      ProjectActivity, Report, RfpDocument, Role, ScopeItem, Stage, User)
from ..security import at_least, current_user, require
from ..services import (create_activities_from_scope, enqueue, holder_of, recompute_due_dates, roles_of)

router = APIRouter(prefix="/api")

PROJECT_FIELDS = ["name", "short_name", "job_no", "road_no", "client", "client_office", "division", "state", "districts",
                  "start_point", "end_point", "start_ch", "end_ch", "configuration", "mode", "terrain_hint", "loa_date",
                  "agreement_date", "start_date", "duration_days", "site_office", "design_office", "pm_user_id"]
DATE_FIELDS = {"loa_date", "agreement_date", "start_date"}


def save_upload(upload: UploadFile, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    name = Path(upload.filename or "file").name
    dest = folder / f"{uuid.uuid4().hex[:8]}_{name}"
    with dest.open("wb") as f:
        shutil.copyfileobj(upload.file, f)
    return dest


def project_out(p: Project, db: Session, full=False):
    out = {c: getattr(p, c) for c in PROJECT_FIELDS}
    for k in DATE_FIELDS:
        out[k] = out[k].isoformat() if out[k] else None
    out.update({"id": p.id, "status": p.status, "length_km": p.length_km,
                "created_at": p.created_at.isoformat() if p.created_at else None})
    acts = db.query(ProjectActivity).filter_by(project_id=p.id).all()
    live = [a for a in acts if a.scope != "not_in_scope"]
    out["counts"] = {"activities": len(live), "submitted": sum(1 for a in live if a.status == "submitted"),
                     "overdue": sum(1 for a in live if a.due_date and a.due_date < date.today() and a.status not in ("submitted", "na"))}
    if full:
        out["extra"] = p.extra or {}
        out["pm"] = db.get(User, p.pm_user_id).name if p.pm_user_id else None
    return out


def parse_fields(body: dict):
    out = {}
    for k, v in body.items():
        if k not in PROJECT_FIELDS:
            continue
        if v == "":
            v = None
        if k in DATE_FIELDS and v:
            v = date.fromisoformat(str(v)[:10])
        if k in ("start_ch", "end_ch") and v is not None:
            from ..agent.forms import parse_km
            v = parse_km(v)
        if k in ("duration_days", "pm_user_id") and v is not None:
            v = int(v)
        if k in ("name", "short_name", "job_no", "road_no", "client", "client_office", "division", "state", "districts",
                 "start_point", "end_point", "configuration", "mode", "terrain_hint", "site_office", "design_office") and v is None:
            v = ""
        out[k] = v
    return out


@router.get("/projects")
def list_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [project_out(p, db) for p in db.query(Project).order_by(Project.id.desc())]


@router.post("/projects")
def create_project(body: dict, user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    fields = parse_fields(body)
    if not fields.get("name"):
        raise HTTPException(400, "Name of work is required")
    p = Project(**fields, created_by=user.id)
    if not p.pm_user_id:
        p.pm_user_id = user.id
    db.add(p)
    db.flush()
    audit(db, user.id, "project_create", "project", p.id, project_id=p.id, name=p.name)
    db.commit()
    return project_out(p, db, True)


@router.get("/projects/{pid}")
def get_project(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return project_out(get_or_404(db, Project, pid, "project"), db, True)


@router.patch("/projects/{pid}")
def update_project(pid: int, body: dict, user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    p = get_or_404(db, Project, pid, "project")
    fields = parse_fields(body)
    for k, v in fields.items():
        setattr(p, k, v)
    if {"start_date", "duration_days"} & fields.keys():
        recompute_due_dates(db, p)
    audit(db, user.id, "project_update", "project", pid, project_id=pid, fields=list(fields))
    db.commit()
    return project_out(p, db, True)


# ---------------- RFP & scope ----------------

@router.post("/projects/{pid}/rfp")
def upload_rfp(pid: int, file: UploadFile = File(...), user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    p = get_or_404(db, Project, pid, "project")
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "Upload the RFP as a PDF")
    dest = save_upload(file, STORAGE_DIR / "projects" / str(pid) / "rfp")
    doc = RfpDocument(project_id=pid, filename=file.filename, path=str(dest), uploaded_by=user.id)
    db.add(doc)
    db.flush()
    job = enqueue(db, "rfp_scope", project_id=pid, user_id=user.id, rfp_id=doc.id)
    audit(db, user.id, "rfp_upload", "project", pid, project_id=pid, file=file.filename)
    db.commit()
    return {"rfp_id": doc.id, "job_id": job.id}


@router.post("/projects/{pid}/scope/standard")
def scope_without_rfp(pid: int, user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    """No RFP yet: start from the full standard list, all in scope (the PM can untick)."""
    p = get_or_404(db, Project, pid, "project")
    db.query(ScopeItem).filter_by(project_id=pid).delete()
    for a in db.query(LibraryActivity).order_by(LibraryActivity.sort):
        db.add(ScopeItem(project_id=pid, library_id=a.id, code=a.code, name=a.name, stage_no=a.stage_no,
                         status="in_scope", role_code=a.role_code, reason="Standard list (no RFP read)"))
    p.status = "scope_review"
    db.commit()
    return {"ok": True}


@router.get("/projects/{pid}/scope")
def get_scope(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = get_or_404(db, Project, pid, "project")
    rfps = db.query(RfpDocument).filter_by(project_id=pid).order_by(RfpDocument.id.desc()).all()
    items = db.query(ScopeItem).filter_by(project_id=pid).order_by(ScopeItem.stage_no, ScopeItem.id).all()
    return {"status": p.status, "rfp_stages": (p.extra or {}).get("rfp_stages", {}), "notes": (p.extra or {}).get("rfp_notes", []),
            "rfps": [{"id": r.id, "filename": r.filename, "pages": r.pages, "uploaded_at": r.uploaded_at.isoformat() if r.uploaded_at else None} for r in rfps],
            "items": [{"id": i.id, "code": i.code, "name": i.name, "stage_no": i.stage_no, "status": i.status, "reason": i.reason,
                       "rfp_reference": i.rfp_reference, "role_code": i.role_code, "confirmed": i.confirmed, "standard": i.library_id is not None}
                      for i in items]}


class ScopePatch(BaseModel):
    status: str | None = None
    role_code: str | None = None
    name: str | None = None


@router.patch("/projects/{pid}/scope/{sid}")
def patch_scope(pid: int, sid: int, body: ScopePatch, user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    it = get_or_404(db, ScopeItem, sid, "scope item")
    if body.status:
        if body.status not in ("in_scope", "added", "not_in_scope"):
            raise HTTPException(400, "Bad status")
        it.status = body.status
    if body.role_code is not None:
        it.role_code = body.role_code or None
    if body.name:
        it.name = body.name
    db.commit()
    return {"ok": True}


class ScopeAdd(BaseModel):
    name: str
    stage_no: int
    role_code: str | None = None
    rfp_reference: str = ""


@router.post("/projects/{pid}/scope")
def add_scope(pid: int, body: ScopeAdd, user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    n = db.query(ScopeItem).filter(ScopeItem.project_id == pid, ScopeItem.library_id.is_(None), ScopeItem.stage_no == body.stage_no).count()
    it = ScopeItem(project_id=pid, code=f"{body.stage_no}.A{n + 1}", name=body.name, stage_no=body.stage_no, status="added",
                   role_code=body.role_code, rfp_reference=body.rfp_reference, reason="Added by PM from the RFP")
    db.add(it)
    db.commit()
    return {"id": it.id}


@router.post("/projects/{pid}/scope/confirm")
def confirm_scope(pid: int, user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    p = get_or_404(db, Project, pid, "project")
    if not db.query(ScopeItem).filter_by(project_id=pid).count():
        raise HTTPException(400, "No scope to confirm. Upload the RFP or start from the standard list.")
    n = create_activities_from_scope(db, p)
    audit(db, user.id, "scope_confirm", "project", pid, project_id=pid, activities_created=n)
    enqueue(db, "role_bots", project_id=pid, user_id=user.id)
    db.commit()
    return {"created": n}


@router.post("/projects/{pid}/promote/{sid}")
def promote(pid: int, sid: int, user: User = Depends(require("dgm")), db: Session = Depends(get_db)):
    """An RFP-added activity that recurs on projects becomes part of the standard list."""
    it = get_or_404(db, ScopeItem, sid, "scope item")
    if it.library_id:
        raise HTTPException(400, "Already in the standard list")
    n = db.query(LibraryActivity).filter(LibraryActivity.stage_no == it.stage_no).count()
    code = f"{it.stage_no}.S{n + 1}"
    lib = LibraryActivity(code=code, stage_no=it.stage_no, name=it.name, role_code=it.role_code, sort=10_000 + it.id,
                          promoted_from_project=pid, inputs=[{"type": "file", "key": "inputs", "label": "Input files / data for this activity"}])
    db.add(lib)
    db.flush()
    it.library_id = lib.id
    audit(db, user.id, "activity_promote", "library", lib.id, project_id=pid, name=it.name)
    db.commit()
    return {"code": code}


# ---------------- activities ----------------

def activity_out(a: ProjectActivity, db, holders):
    h = holders.get(a.role_code)
    return {"id": a.id, "code": a.code, "name": a.name, "stage_no": a.stage_no, "group": a.group, "role_code": a.role_code,
            "holder": h.name if h else None, "holder_id": h.id if h else None, "scope": a.scope, "status": a.status,
            "clerical": a.clerical, "report_type": a.report_type, "inputs": a.inputs,
            "due_date": a.due_date.isoformat() if a.due_date else None,
            "submitted_date": a.submitted_date.isoformat() if a.submitted_date else None,
            "started_date": a.started_date.isoformat() if a.started_date else None,
            "pending_with": a.pending_with, "remark": a.remark,
            "overdue": bool(a.due_date and a.due_date < date.today() and a.status not in ("submitted", "na")),
            "files": [{"id": f.id, "kind": f.kind, "input_key": f.input_key, "filename": f.filename}
                      for f in db.query(ActivityFile).filter_by(activity_id=a.id)]}


@router.get("/projects/{pid}/activities")
def list_activities(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    acts = db.query(ProjectActivity).filter_by(project_id=pid).order_by(ProjectActivity.stage_no, ProjectActivity.sort).all()
    holders = {r.code: holder_of(db, r.code, pid) for r in db.query(Role)}
    stages = [{"no": s.no, "name": s.name, "draft_day": s.draft_day, "final_day": s.final_day, "payment_pct": s.payment_pct,
               "payment_note": s.payment_note} for s in db.query(Stage).order_by(Stage.no)]
    return {"stages": stages, "activities": [activity_out(a, db, holders) for a in acts]}


class ActivityPatch(BaseModel):
    status: str | None = None
    due_date: str | None = None
    submitted_date: str | None = None
    pending_with: str | None = None
    remark: str | None = None
    role_code: str | None = None


@router.patch("/activities/{aid}")
def patch_activity(aid: int, body: ActivityPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = get_or_404(db, ProjectActivity, aid, "activity")
    holder = holder_of(db, a.role_code, a.project_id)
    if not at_least(user, "pm") and not (holder and holder.id == user.id):
        raise HTTPException(403, "Only the role holder or a PM can update this activity")
    ch = body.model_dump(exclude_none=True)
    if "status" in ch:
        if ch["status"] not in ACTIVITY_STATUSES:
            raise HTTPException(400, "Bad status")
        if ch["status"] == "in_progress" and not a.started_date:
            a.started_date = date.today()
        if ch["status"] == "submitted" and not a.submitted_date and "submitted_date" not in ch:
            a.submitted_date = date.today()
    for k in ("due_date", "submitted_date"):
        if k in ch:
            ch[k] = date.fromisoformat(ch[k]) if ch[k] else None
    if "role_code" in ch and not at_least(user, "pm"):
        raise HTTPException(403, "Only a PM can reassign an activity")
    for k, v in ch.items():
        setattr(a, k, v or None if k == "role_code" else v)
    audit(db, user.id, "activity_update", "activity", aid, project_id=a.project_id, **{k: str(v) for k, v in ch.items()})
    db.commit()
    return {"ok": True}


@router.post("/activities/{aid}/files")
def upload_activity_file(aid: int, input_key: str = Form(""), kind: str = Form("input"), file: UploadFile = File(...),
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = get_or_404(db, ProjectActivity, aid, "activity")
    dest = save_upload(file, STORAGE_DIR / "projects" / str(a.project_id) / "activities" / str(aid))
    f = ActivityFile(activity_id=aid, kind=kind, input_key=input_key, filename=file.filename, path=str(dest), uploaded_by=user.id)
    db.add(f)
    # the bot's request for this input is answered
    for it in db.query(InboxItem).filter_by(dedupe_key=f"in:{aid}:{input_key}", status="open"):
        it.status, it.done_at = "done", datetime.now()
    audit(db, user.id, "file_upload", "activity", aid, project_id=a.project_id, file=file.filename, input_key=input_key)
    db.commit()
    return {"id": f.id}


@router.get("/files/{fid}")
def download_activity_file(fid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = get_or_404(db, ActivityFile, fid, "file")
    return FileResponse(f.path, filename=f.filename)


@router.delete("/files/{fid}")
def delete_activity_file(fid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = get_or_404(db, ActivityFile, fid, "file")
    if f.uploaded_by != user.id and not at_least(user, "pm"):
        raise HTTPException(403, "Only the uploader or a PM can remove a file")
    audit(db, user.id, "file_delete", "activity", f.activity_id, file=f.filename)
    db.delete(f)
    db.commit()
    return {"ok": True}


# ---------------- excess register ----------------

class ExcessIn(BaseModel):
    title: str
    request_letter: str = ""
    request_date: str | None = None
    decision: str = "pending"
    work_done: str = ""
    claim_amount: float | None = None
    claim_status: str = ""


def excess_out(e: ExcessItem):
    return {"id": e.id, "title": e.title, "request_letter": e.request_letter,
            "request_date": e.request_date.isoformat() if e.request_date else None, "decision": e.decision,
            "work_done": e.work_done, "claim_amount": e.claim_amount, "claim_status": e.claim_status, "activity_id": e.activity_id}


@router.get("/projects/{pid}/excess")
def list_excess(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [excess_out(e) for e in db.query(ExcessItem).filter_by(project_id=pid).order_by(ExcessItem.id)]


@router.post("/projects/{pid}/excess")
def add_excess(pid: int, body: ExcessIn, user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    e = ExcessItem(project_id=pid, created_by=user.id, **{**body.model_dump(), "request_date": date.fromisoformat(body.request_date) if body.request_date else None})
    db.add(e)
    db.flush()
    _sync_excess_activity(db, e)
    audit(db, user.id, "excess_add", "excess", e.id, project_id=pid, title=e.title)
    db.commit()
    return excess_out(e)


@router.patch("/excess/{eid}")
def patch_excess(eid: int, body: ExcessIn, user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    e = get_or_404(db, ExcessItem, eid, "excess item")
    for k, v in body.model_dump().items():
        setattr(e, k, date.fromisoformat(v) if k == "request_date" and v else v)
    _sync_excess_activity(db, e)
    audit(db, user.id, "excess_update", "excess", eid, project_id=e.project_id, decision=e.decision)
    db.commit()
    return excess_out(e)


def _sync_excess_activity(db, e: ExcessItem):
    """Accepted excess work becomes a tracked activity, tagged excess."""
    if e.decision == "accepted" and not e.activity_id:
        a = ProjectActivity(project_id=e.project_id, code=f"X.{e.id}", name=e.title, stage_no=0, scope="excess",
                            role_code="PC", inputs=[{"type": "file", "key": "request_letter", "label": "Client's request letter"}],
                            remark=f"Excess: {e.request_letter}", sort=99_000 + e.id)
        db.add(a)
        db.flush()
        e.activity_id = a.id
    elif e.decision != "accepted" and e.activity_id:
        a = db.get(ProjectActivity, e.activity_id)
        if a:
            a.status = "na"


# ---------------- my work ----------------

@router.get("/my/activities")
def my_activities(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Every open activity of the roles this person holds, across all projects."""
    roles = roles_of(db, user.id)
    from ..models import ProjectRoleOverride
    ov = db.query(ProjectRoleOverride).filter_by(user_id=user.id).all()
    out = []
    projects = {p.id: p for p in db.query(Project).filter(Project.status == "active")}
    for a in db.query(ProjectActivity).filter(ProjectActivity.project_id.in_(projects.keys()),
                                              ProjectActivity.status.in_(("not_started", "in_progress", "review", "compliance")),
                                              ProjectActivity.scope != "not_in_scope").order_by(ProjectActivity.due_date):
        h = holder_of(db, a.role_code, a.project_id)
        if h and h.id == user.id:
            p = projects[a.project_id]
            out.append({"id": a.id, "code": a.code, "name": a.name, "status": a.status, "role_code": a.role_code,
                        "due_date": a.due_date.isoformat() if a.due_date else None, "project_id": p.id,
                        "project": p.short_name or p.name[:60],
                        "overdue": bool(a.due_date and a.due_date < date.today())})
    return {"roles": roles, "overrides": [o.role_code for o in ov], "activities": out}
