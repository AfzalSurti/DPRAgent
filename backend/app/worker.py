"""The agent worker: a separate process that runs jobs from the jobs table.

    python -m app.worker

- claims one queued job at a time (SELECT ... FOR UPDATE SKIP LOCKED on PostgreSQL), so
  several workers could run side by side safely
- writes progress and a log to the job row; the screens poll it
- runs every role bot once a day at BOT_HOUR (server time)
Nothing here ever sends anything to a client: it only prepares drafts.
"""
import time
import traceback
from datetime import date, datetime

from sqlalchemy import select

from . import config
from .db import SessionLocal
from .models import InboxItem, Job, Project, Report, Review, SectionDraft, Setting
from .services import holder_of


def claim(db):
    stmt = select(Job).where(Job.status == "queued").order_by(Job.id).limit(1)
    if not config.DATABASE_URL.startswith("sqlite"):
        stmt = stmt.with_for_update(skip_locked=True)
    job = db.execute(stmt).scalars().first()
    if job:
        job.status, job.started_at = "running", datetime.now()
        db.commit()
    return job


def notify_reviewers(db, report: Report):
    """One inbox item per role holder with sections to review, plus the project's PM."""
    drafts = db.query(SectionDraft).filter(SectionDraft.report_id == report.id, SectionDraft.status.in_(("draft", "failed"))).all()
    by_user = {}
    for d in drafts:
        u = holder_of(db, d.owner_role or "INCEPTION", report.project_id)
        if u:
            by_user.setdefault(u.id, []).append(d)
    project = db.get(Project, report.project_id)
    if project.pm_user_id:
        by_user.setdefault(project.pm_user_id, [])
    for uid, ds in by_user.items():
        key = f"rev:{report.id}:{uid}"
        if db.query(InboxItem).filter_by(dedupe_key=key, status="open").first():
            continue
        n = len(ds)
        db.add(InboxItem(user_id=uid, project_id=report.project_id, report_id=report.id, kind="review", dedupe_key=key,
                         title=f"{report.report_type.title()} report {report.revision}: {n} section(s) to check" if n else
                               f"{report.report_type.title()} report {report.revision} is ready for review",
                         body=f"{project.short_name or project.name[:60]}: drafts are in the Review desk.",
                         link=f"/projects/{report.project_id}/reports/{report.id}", due_date=date.today()))


def handle(db, job: Job, log):
    from .agent import area, bots, builder, inception, rfp
    p = job.payload or {}
    if job.kind == "generate_report":
        report = db.get(Report, p["report_id"])
        report.status = "generating"
        db.commit()
        res = inception.generate(db, report, only_keys=p.get("sections"), log=log)
        report.status = "in_review"
        notify_reviewers(db, report)
        db.commit()
        return res
    if job.kind == "build_docx":
        report = db.get(Report, p["report_id"])
        report.docx_path = builder.build(db, report)
        db.commit()
        log(f"Built {report.docx_path}")
        return {"path": report.docx_path}
    if job.kind == "rfp_scope":
        from .models import RfpDocument
        doc = db.get(RfpDocument, p["rfp_id"])
        project = db.get(Project, job.project_id)
        if not doc.text:
            log("Reading the PDF text...")
            doc.text, doc.pages = rfp.extract_text(doc.path)
            db.commit()
        log(f"{doc.pages} pages, {len(doc.text):,} characters. Asking the model to compare with the standard activity list...")
        analysis = rfp.analyse(db, project, doc)
        doc.analysis = analysis
        rfp.apply_analysis(db, project, analysis)
        db.commit()
        log(f"Not in scope: {len(analysis.get('not_in_scope') or [])}, added from RFP: {len(analysis.get('added') or [])}")
        if project.pm_user_id:
            db.add(InboxItem(user_id=project.pm_user_id, project_id=project.id, kind="review", dedupe_key=f"scope:{project.id}:{doc.id}",
                             title="Confirm the RFP scope", body="The agent has read the RFP. Check the in-scope, added and not-in-scope lists.",
                             link=f"/projects/{project.id}/scope", due_date=date.today()))
        db.commit()
        return {"not_in_scope": len(analysis.get("not_in_scope") or []), "added": len(analysis.get("added") or [])}
    if job.kind == "source_extract":
        from .agent import sources
        from .models import SourceDocument
        return sources.run(db, db.get(SourceDocument, p["doc_id"]), log=log)
    if job.kind == "area_context":
        project = db.get(Project, job.project_id)
        n = area.draft_area(db, project, job.created_by)
        db.commit()
        log(f"Drafted {n} area notes. Each must be confirmed by a person before use.")
        return {"notes": n}
    if job.kind == "propose_lesson":
        review = db.get(Review, p["review_id"])
        lesson = area.propose_lesson(db, review)
        db.commit()
        log("Proposed: " + (lesson.text if lesson else "nothing general to learn"))
        return {"lesson_id": lesson.id if lesson else None}
    if job.kind == "role_bots":
        res = bots.run_bots(db, role_code=p.get("role_code"), project_id=job.project_id, log=log)
        log(str(res))
        return res
    raise ValueError(f"Unknown job kind {job.kind}")


def run_job(job_id: int):
    db = SessionLocal()
    job = db.get(Job, job_id)
    lines = []

    def log(msg):
        lines.append(f"{datetime.now():%H:%M:%S} {msg}")
        job.log = "\n".join(lines[-400:])
        try:
            db.commit()
        except Exception:
            db.rollback()

    try:
        res = handle(db, job, log)
        job.status, job.result, job.progress = "done", res or {}, 100
    except Exception as e:
        db.rollback()
        job = db.get(Job, job_id)
        job.status, job.error = "failed", f"{e}\n{traceback.format_exc()[-3000:]}"
        if job.kind == "generate_report":
            rep = db.get(Report, (job.payload or {}).get("report_id"))
            if rep:
                rep.status = "in_review"
        log(f"FAILED: {e}")
    job.finished_at = datetime.now()
    db.commit()
    db.close()


def daily_bots(db):
    today = date.today().isoformat()
    s = db.get(Setting, "bots_last_run")
    if datetime.now().hour >= config.BOT_HOUR and (not s or s.value.get("v") != today):
        if s:
            s.value = {"v": today}
        else:
            db.add(Setting(key="bots_last_run", value={"v": today}))
        db.add(Job(kind="role_bots", payload={"scheduled": True}))
        db.commit()


def main():
    print("DPR Studio worker started", flush=True)
    while True:
        db = SessionLocal()
        try:
            daily_bots(db)
            job = claim(db)
            job_id = job.id if job else None
        except Exception as e:
            print("worker loop error:", e, flush=True)
            job_id = None
        finally:
            db.close()
        if job_id:
            print(f"running job {job_id}", flush=True)
            run_job(job_id)
        else:
            time.sleep(2)


if __name__ == "__main__":
    main()
