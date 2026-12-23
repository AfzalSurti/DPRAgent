"""Role bots. A bot belongs to a role, not a person: it works for whoever holds the role.

Each run, for every active project, the bot of each role:
  1. finds the role's open activities (in scope, not submitted)
  2. checks each activity's inputs (forms filled, files uploaded, fields set, earlier activity done)
  3. asks the role holder for what is missing, as inbox items with due dates (no duplicates)
  4. closes inbox requests that are now satisfied
  5. when all inputs of a report activity are in, starts the agent (generate job) once
The worker runs all bots once a day (BOT_HOUR) and whenever someone presses "Run bot now".
"""
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from ..models import (ActivityFile, DataRow, FormConfirmation, InboxItem, Photo, Project, ProjectActivity,
                      Report, Role)
from ..services import enqueue, holder_of
from .checks import run_checks
from .forms import FORMS, RECCE_FORMS

OPEN = ("not_started", "in_progress", "review", "compliance")


def input_satisfied(db: Session, project: Project, act: ProjectActivity, inp: dict, cache: dict) -> tuple[bool, str]:
    t, key = inp.get("type"), inp.get("key")
    if t == "form":
        if key == "PROJECT":
            missing = [k for k in ("name", "road_no", "client", "start_ch", "end_ch", "configuration", "start_date") if getattr(project, k) in (None, "")]
            return (not missing, "Missing on the Project page: " + ", ".join(missing) if missing else "")
        rows = cache.setdefault(("rows", key), db.query(DataRow).filter_by(project_id=project.id, form=key).all())
        if key == "AREA":
            if not rows:
                return False, "No area context yet (use 'Draft with agent' on the Data desk, then confirm each row)"
            unconf = sum(1 for r in rows if not r.confirmed)
            return (unconf == 0, f"{unconf} area context rows to confirm" if unconf else "")
        if rows:
            return True, ""
        if key in RECCE_FORMS and not FORMS[key].get("coverage"):
            conf = db.query(FormConfirmation).filter_by(project_id=project.id, form=key).first()
            if conf:
                return True, ""
            return False, f"Fill {FORMS[key]['title']} or confirm 'none at site'"
        return False, f"Fill {FORMS.get(key, {}).get('title', key)}"
    if t == "file":
        f = db.query(ActivityFile).filter_by(activity_id=act.id, input_key=key).first()
        return (f is not None, "" if f else "Upload: " + inp.get("label", key))
    if t == "field":
        return (getattr(project, key, None) not in (None, ""), "")
    if t == "photos":
        n = db.query(Photo).filter_by(project_id=project.id).count()
        return (n > 0, "" if n else "Upload site photos tagged by chainage")
    if t == "upstream":
        up = db.query(ProjectActivity).filter_by(project_id=project.id, code=key).first()
        if not up or up.scope == "not_in_scope":
            return True, ""
        return (up.status == "submitted", f"Waiting for {key} ({up.name[:50]})")
    return True, ""


def run_bots(db: Session, role_code=None, project_id=None, log=print) -> dict:
    q = db.query(Project).filter(Project.status == "active")
    if project_id:
        q = q.filter(Project.id == project_id)
    summary = {"asked": 0, "closed": 0, "started": 0, "projects": 0}
    roles = [r.code for r in db.query(Role)] if not role_code else [role_code]
    for project in q.all():
        summary["projects"] += 1
        cache = {}
        acts = db.query(ProjectActivity).filter(ProjectActivity.project_id == project.id,
                                                ProjectActivity.scope.in_(("in_scope", "added", "excess")),
                                                ProjectActivity.status.in_(OPEN),
                                                ProjectActivity.role_code.in_(roles)).order_by(ProjectActivity.sort).all()
        for act in acts:
            if act.clerical:
                continue
            user = holder_of(db, act.role_code, project.id)
            if not user:
                continue
            all_ok = True
            for inp in act.inputs or []:
                ok, why = input_satisfied(db, project, act, inp, cache)
                dkey = f"in:{act.id}:{inp.get('key')}"
                item = db.query(InboxItem).filter_by(dedupe_key=dkey, status="open").first()
                if ok:
                    if item:
                        item.status, item.done_at = "done", datetime.now()
                        summary["closed"] += 1
                    continue
                all_ok = False
                if inp.get("type") == "upstream":
                    continue   # waiting on someone else's activity: not this person's input
                if not item:
                    due = (act.due_date - timedelta(days=3)) if act.due_date else date.today() + timedelta(days=3)
                    if due < date.today():
                        due = date.today() + timedelta(days=1)
                    db.add(InboxItem(user_id=user.id, role_code=act.role_code, project_id=project.id, activity_id=act.id,
                                     kind="input", dedupe_key=dkey, title=f"{inp.get('label')}",
                                     body=f"Needed for {act.code} {act.name}. {why}".strip(),
                                     link=f"/projects/{project.id}/activities?a={act.id}", due_date=due))
                    summary["asked"] += 1
                elif item.user_id != user.id:   # role was handed over: the request follows the role
                    item.user_id = user.id
            if all_ok and act.report_type:
                if act.status == "not_started":
                    act.status = "in_progress"
                q = db.query(Report).filter_by(project_id=project.id, report_type=act.report_type)
                if act.report_type == "mpr":   # monthly: one per calendar month
                    q = q.filter(Report.created_at >= datetime.combine(date.today().replace(day=1), datetime.min.time()))
                exists = q.first()
                from .reports_registry import report_info
                ready = not exists and not report_info(act.report_type).get("retired")   # retired reports are not started
                if ready:
                    ready = run_checks(db, project, act.report_type)["ok"]   # the checks gate also applies to bots
                if ready:
                    rep = Report(project_id=project.id, report_type=act.report_type, status="generating")
                    db.add(rep)
                    db.flush()
                    enqueue(db, "generate_report", project_id=project.id, report_id=rep.id)
                    summary["started"] += 1
                    log(f"{project.short_name or project.id}: inputs complete for {act.code}, started the {act.report_type} draft")
        db.commit()
    return summary
