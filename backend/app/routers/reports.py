"""Reports, the Review desk (person -> DGM -> client gates), lessons, jobs."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..agent.checks import run_checks
from ..agent.reports_registry import public_list, report_info, report_title, report_types, submission_code
from ..audit import audit
from ..db import get_db
from ..deps import get_or_404
from ..models import (InboxItem, Job, Lesson, Project, ProjectActivity, Report, Review, SectionDraft, User)
from ..security import at_least, current_user, require
from ..services import enqueue, holder_of
router = APIRouter(prefix="/api")
LOCK_MINUTES = 30


def draft_out(d: SectionDraft, db: Session, full=True):
    out = {"id": d.id, "key": d.section_key, "title": d.title, "kind": d.kind, "status": d.status, "version": d.version,
           "level": int(d.number or 2), "owner_role": d.owner_role, "model": d.model, "validation": d.validation or {},
           "updated_at": d.updated_at.isoformat() if d.updated_at else None,
           "locked_by": None}
    if d.locked_by and d.locked_at and d.locked_at > datetime.now() - timedelta(minutes=LOCK_MINUTES):
        u = db.get(User, d.locked_by)
        out["locked_by"] = {"id": u.id, "name": u.name} if u else None
    if full:
        out.update({"text": d.text, "blocks": d.tables or [], "facts": d.facts or {},
                    "reviews": [{"id": r.id, "gate": r.gate, "decision": r.decision, "comment": r.comment,
                                 "user": db.get(User, r.user_id).name if r.user_id else "", "at": r.created_at.isoformat() if r.created_at else None}
                                for r in db.query(Review).filter_by(draft_id=d.id).order_by(Review.id)]})
    return out


def report_out(r: Report, db: Session, with_drafts=False):
    drafts = db.query(SectionDraft).filter_by(report_id=r.id).order_by(SectionDraft.sort).all()
    counts = {}
    for d in drafts:
        counts[d.status] = counts.get(d.status, 0) + 1
    job = db.query(Job).filter(Job.kind.in_(("generate_report", "build_docx")), Job.status.in_(("queued", "running"))) \
        .filter(Job.payload.isnot(None)).order_by(Job.id.desc()).all()
    running = [j for j in job if (j.payload or {}).get("report_id") == r.id]
    out = {"id": r.id, "project_id": r.project_id, "report_type": r.report_type, "title": report_title(r.report_type),
           "revision": r.revision, "status": r.status,
           "has_docx": bool(r.docx_path), "letter_no": r.letter_no, "letter_date": r.letter_date.isoformat() if r.letter_date else None,
           "created_at": r.created_at.isoformat() if r.created_at else None, "counts": counts, "sections": len(drafts),
           "running_job": running[0].id if running else None}
    if with_drafts:
        out["drafts"] = [draft_out(d, db, full=False) for d in drafts]
        out["gate_reviews"] = [{"gate": v.gate, "decision": v.decision, "comment": v.comment, "user": db.get(User, v.user_id).name if v.user_id else "",
                                "at": v.created_at.isoformat() if v.created_at else None}
                               for v in db.query(Review).filter(Review.report_id == r.id, Review.draft_id.is_(None)).order_by(Review.id)]
    return out


@router.get("/projects/{pid}/reports")
def list_reports(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [report_out(r, db) for r in db.query(Report).filter_by(project_id=pid).order_by(Report.id.desc())]


class NewReport(BaseModel):
    report_type: str = "inception"
    force: bool = False


@router.post("/projects/{pid}/reports")
def new_report(pid: int, body: NewReport, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = get_or_404(db, Project, pid, "project")
    if body.report_type not in report_types():
        raise HTTPException(400, f"Unknown report type '{body.report_type}'")
    chk = run_checks(db, p, body.report_type)
    if not chk["ok"]:
        raise HTTPException(400, f"The checks gate for the {report_title(body.report_type)} has {chk['errors']} error(s). "
                                 "Fix them on the Checks tab first.")
    prev = db.query(Report).filter_by(project_id=pid, report_type=body.report_type).count()
    r = Report(project_id=pid, report_type=body.report_type, revision=f"R{prev}", status="generating", created_by=user.id)
    db.add(r)
    db.flush()
    job = enqueue(db, "generate_report", project_id=pid, user_id=user.id, report_id=r.id)
    audit(db, user.id, "report_generate", "report", r.id, project_id=pid, type=body.report_type)
    db.commit()
    return {"report_id": r.id, "job_id": job.id}


@router.get("/reports/{rid}")
def get_report(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = get_or_404(db, Report, rid, "report")
    out = report_out(r, db, with_drafts=True)
    p = db.get(Project, r.project_id)
    out["project"] = {"id": p.id, "name": p.name, "short_name": p.short_name}
    return out


@router.get("/drafts/{did}")
def get_draft(did: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return draft_out(get_or_404(db, SectionDraft, did, "section"), db)


@router.post("/drafts/{did}/lock")
def lock_draft(did: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """One person edits a section at a time; the lock expires after 30 minutes."""
    d = get_or_404(db, SectionDraft, did, "section")
    if d.locked_by and d.locked_by != user.id and d.locked_at and d.locked_at > datetime.now() - timedelta(minutes=LOCK_MINUTES):
        raise HTTPException(409, f"{db.get(User, d.locked_by).name} is editing this section")
    d.locked_by, d.locked_at = user.id, datetime.now()
    db.commit()
    return {"ok": True}


@router.post("/drafts/{did}/unlock")
def unlock_draft(did: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_or_404(db, SectionDraft, did, "section")
    if d.locked_by == user.id or at_least(user, "pm"):
        d.locked_by = d.locked_at = None
        db.commit()
    return {"ok": True}


class DraftEdit(BaseModel):
    text: str


@router.put("/drafts/{did}")
def edit_draft(did: int, body: DraftEdit, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..agent.validator import validate
    d = get_or_404(db, SectionDraft, did, "section")
    if d.locked_by not in (None, user.id) and d.locked_at and d.locked_at > datetime.now() - timedelta(minutes=LOCK_MINUTES):
        raise HTTPException(409, "Someone else is editing this section")
    d.text = body.text
    d.version += 1
    check = validate(body.text, d.facts or {}, d.title) if d.kind == "ai" and body.text.strip() else {"ok": True, "problems": []}
    d.validation = {**(d.validation or {}), "ok": check["ok"], "problems": check["problems"], "edited_by_person": True}
    if d.status in ("approved",):
        d.status = "draft"
    d.locked_by = d.locked_at = None
    audit(db, user.id, "section_edit", "section", did, title=d.title)
    db.commit()
    return draft_out(d, db)


class Decision(BaseModel):
    decision: str           # approve / send_back / comment
    comment: str = ""
    gate: str = "person"    # person / client


@router.post("/drafts/{did}/review")
def review_section(did: int, body: Decision, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_or_404(db, SectionDraft, did, "section")
    rep = db.get(Report, d.report_id)
    if body.decision not in ("approve", "send_back", "comment"):
        raise HTTPException(400, "Bad decision")
    if body.decision == "send_back" and not body.comment.strip():
        raise HTTPException(400, "Say what is wrong when sending a section back")
    if body.decision == "approve" and (d.validation or {}).get("problems") and d.kind == "ai":
        raise HTTPException(400, "The validator still finds problems in this text. Edit it first.")
    rv = Review(report_id=d.report_id, draft_id=d.id, gate=body.gate, decision=body.decision, comment=body.comment, user_id=user.id)
    db.add(rv)
    db.flush()
    if body.decision == "approve":
        d.status = "approved"
    elif body.decision == "send_back":
        d.status = "sent_back"
        if d.kind == "ai":
            enqueue(db, "generate_report", project_id=rep.project_id, user_id=user.id, report_id=rep.id, sections=[d.section_key])
        enqueue(db, "propose_lesson", project_id=rep.project_id, user_id=user.id, review_id=rv.id)
    audit(db, user.id, f"section_{body.decision}", "section", did, project_id=rep.project_id, gate=body.gate, comment=body.comment[:200])
    db.commit()
    return draft_out(d, db)


@router.post("/drafts/{did}/regenerate")
def regenerate(did: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_or_404(db, SectionDraft, did, "section")
    rep = db.get(Report, d.report_id)
    job = enqueue(db, "generate_report", project_id=rep.project_id, user_id=user.id, report_id=rep.id, sections=[d.section_key])
    db.commit()
    return {"job_id": job.id}


# ---------------- report gates ----------------

class GateIn(BaseModel):
    decision: str = "approve"
    comment: str = ""
    letter_no: str = ""
    letter_date: str | None = None


def _close_review_items(db, rid):
    for it in db.query(InboxItem).filter(InboxItem.report_id == rid, InboxItem.status == "open"):
        it.status, it.done_at = "done", datetime.now()


@router.post("/reports/{rid}/to-dgm")
def send_to_dgm(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = get_or_404(db, Report, rid, "report")
    pending = db.query(SectionDraft).filter(SectionDraft.report_id == rid, SectionDraft.status != "approved").count()
    if pending:
        raise HTTPException(400, f"{pending} section(s) are not approved yet")
    r.status = "dgm_review"
    db.add(Review(report_id=rid, gate="person", decision="approve", comment="All sections approved; sent to DGM", user_id=user.id))
    _close_review_items(db, rid)
    p = db.get(Project, r.project_id)
    for dgm in db.query(User).filter(User.access == "dgm", User.active.is_(True)):
        db.add(InboxItem(user_id=dgm.id, project_id=r.project_id, report_id=rid, kind="review", dedupe_key=f"dgm:{rid}",
                         title=f"DGM approval: {report_title(r.report_type)} {r.revision}", body=p.short_name or p.name[:80],
                         link=f"/projects/{r.project_id}/reports/{rid}", due_date=date.today() + timedelta(days=1)))
    enqueue(db, "build_docx", project_id=r.project_id, user_id=user.id, report_id=rid)
    audit(db, user.id, "report_to_dgm", "report", rid, project_id=r.project_id)
    db.commit()
    return report_out(r, db)


@router.post("/reports/{rid}/dgm")
def dgm_gate(rid: int, body: GateIn, user: User = Depends(require("dgm")), db: Session = Depends(get_db)):
    r = get_or_404(db, Report, rid, "report")
    if r.status != "dgm_review":
        raise HTTPException(400, "This report is not waiting for DGM approval")
    if body.decision == "approve":
        r.status = "approved"
    elif body.decision == "send_back":
        if not body.comment.strip():
            raise HTTPException(400, "Add a comment when sending back")
        r.status = "in_review"
    db.add(Review(report_id=rid, gate="dgm", decision=body.decision, comment=body.comment, user_id=user.id))
    _close_review_items(db, rid)
    audit(db, user.id, f"dgm_{body.decision}", "report", rid, project_id=r.project_id, comment=body.comment[:200])
    db.commit()
    return report_out(r, db)


@router.post("/reports/{rid}/submitted")
def record_submission(rid: int, body: GateIn, user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    """A PERSON submits to the client outside the system; this records the letter number and date."""
    r = get_or_404(db, Report, rid, "report")
    if r.status not in ("approved", "submitted"):
        raise HTTPException(400, "Only a DGM-approved report can be recorded as submitted")
    if not body.letter_no.strip():
        raise HTTPException(400, "Letter number is required")
    r.status, r.letter_no = "submitted", body.letter_no.strip()
    r.letter_date = date.fromisoformat(body.letter_date) if body.letter_date else date.today()
    code = submission_code(r.report_type, r.revision)
    act = db.query(ProjectActivity).filter_by(project_id=r.project_id, code=code).first() if code else None
    if act:
        act.status, act.submitted_date = "submitted", r.letter_date
    audit(db, user.id, "report_submitted", "report", rid, project_id=r.project_id, letter=r.letter_no)
    db.commit()
    return report_out(r, db)


class ClientComment(BaseModel):
    draft_id: int
    comment: str
    task_id: str = ""


@router.post("/reports/{rid}/client-comments")
def client_comments(rid: int, items: list[ClientComment], user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    """Log the client's comments against sections, then start the next revision with those sections rewritten."""
    r = get_or_404(db, Report, rid, "report")
    if r.status != "submitted":
        raise HTTPException(400, "Record the submission first")
    r.status = "client_comments"
    prev = db.query(Report).filter_by(project_id=r.project_id, report_type=r.report_type).count()
    nxt = Report(project_id=r.project_id, report_type=r.report_type, revision=f"R{prev}", status="generating", created_by=user.id)
    db.add(nxt)
    db.flush()
    keys = []
    old = {d.id: d for d in db.query(SectionDraft).filter_by(report_id=rid)}
    for d in old.values():   # copy every section to the new revision
        db.add(SectionDraft(report_id=nxt.id, section_key=d.section_key, number=d.number, title=d.title, kind=d.kind,
                            text=d.text, tables=d.tables, facts=d.facts, validation=d.validation, status="approved",
                            model=d.model, prompt_version=d.prompt_version, owner_role=d.owner_role, sort=d.sort))
    db.flush()
    new_by_key = {d.section_key: d for d in db.query(SectionDraft).filter_by(report_id=nxt.id)}
    for c in items:
        d = old.get(c.draft_id)
        if not d:
            continue
        nd = new_by_key[d.section_key]
        nd.status = "sent_back"
        db.add(Review(report_id=nxt.id, draft_id=nd.id, gate="client", decision="send_back", comment=c.comment, task_id=c.task_id, user_id=user.id))
        db.add(Review(report_id=rid, draft_id=d.id, gate="client", decision="comment", comment=c.comment, task_id=c.task_id, user_id=user.id))
        keys.append(d.section_key)
    if keys:
        enqueue(db, "generate_report", project_id=r.project_id, user_id=user.id, report_id=nxt.id, sections=keys)
    else:
        nxt.status = "in_review"
    audit(db, user.id, "client_comments", "report", rid, project_id=r.project_id, sections=keys, new_revision=nxt.revision)
    db.commit()
    return {"report_id": nxt.id, "revision": nxt.revision, "sections": keys}


@router.post("/reports/{rid}/build")
def build(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = get_or_404(db, Report, rid, "report")
    job = enqueue(db, "build_docx", project_id=r.project_id, user_id=user.id, report_id=rid)
    db.commit()
    return {"job_id": job.id}


@router.get("/reports/{rid}/docx")
def download(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = get_or_404(db, Report, rid, "report")
    if not r.docx_path:
        raise HTTPException(404, "Not assembled yet. Press 'Assemble Word file'.")
    p = db.get(Project, r.project_id)
    name = f"{(p.short_name or p.road_no or 'Project').replace(' ', '_')}_{report_info(r.report_type).get('short', r.report_type).replace(' ', '_')}_{r.revision}.docx"
    watermark = "" if r.status in ("approved", "submitted", "client_comments", "final") else "DRAFT_"
    return FileResponse(r.docx_path, filename=watermark + name)


# ---------------- lessons ----------------

@router.get("/lessons")
def list_lessons(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": l.id, "report_type": l.report_type, "section_key": l.section_key, "text": l.text, "status": l.status,
             "created_at": l.created_at.isoformat() if l.created_at else None,
             "approved_by": db.get(User, l.approved_by).name if l.approved_by else None}
            for l in db.query(Lesson).order_by(Lesson.status != "proposed", Lesson.id.desc())]


class LessonIn(BaseModel):
    status: str | None = None
    text: str | None = None
    report_type: str | None = None
    section_key: str | None = None


@router.patch("/lessons/{lid}")
def patch_lesson(lid: int, body: LessonIn, user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    l = get_or_404(db, Lesson, lid, "lesson")
    if body.text:
        l.text = body.text
    if body.status in ("approved", "rejected", "proposed"):
        l.status = body.status
        l.approved_by = user.id if body.status == "approved" else None
    audit(db, user.id, f"lesson_{body.status or 'edit'}", "lesson", lid, text=l.text[:200])
    db.commit()
    return {"ok": True}


@router.post("/lessons")
def add_lesson(body: LessonIn, user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    if not (body.text and body.section_key):
        raise HTTPException(400, "Text and section are required")
    l = Lesson(report_type=body.report_type or "inception", section_key=body.section_key, text=body.text, status="approved", approved_by=user.id)
    db.add(l)
    db.commit()
    return {"id": l.id}


@router.get("/section-stats")
def section_stats(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """How often each section was sent back, and why - sections that keep failing need their config fixed."""
    out = {}
    for rv, d in db.query(Review, SectionDraft).join(SectionDraft, Review.draft_id == SectionDraft.id).filter(Review.decision == "send_back"):
        s = out.setdefault(d.section_key, {"key": d.section_key, "title": d.title, "sent_back": 0, "comments": []})
        s["sent_back"] += 1
        s["comments"].append(rv.comment[:200])
    return sorted(out.values(), key=lambda x: -x["sent_back"])


# ---------------- jobs ----------------

@router.get("/jobs/{jid}")
def get_job(jid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    j = get_or_404(db, Job, jid, "job")
    return {"id": j.id, "kind": j.kind, "status": j.status, "log": j.log, "error": j.error.split("\n")[0] if j.error else "",
            "result": j.result, "created_at": j.created_at.isoformat() if j.created_at else None}


@router.get("/jobs")
def list_jobs(project_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = db.query(Job)
    if project_id:
        q = q.filter(Job.project_id == project_id)
    return [{"id": j.id, "kind": j.kind, "status": j.status, "project_id": j.project_id,
             "created_at": j.created_at.isoformat() if j.created_at else None, "error": j.error.split("\n")[0] if j.error else ""}
            for j in q.order_by(Job.id.desc()).limit(50)]


@router.get("/report-types")
def list_report_types(user: User = Depends(current_user)):
    """The reports the agent can draft (specs/reports.yaml), for the Reports and Checks tabs."""
    return public_list()
