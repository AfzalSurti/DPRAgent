"""The report desk: for one project and one report, the documents that feed it (direct inputs),
the tables typed by people (manual inputs), what is still remaining, and the report's revisions."""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..agent import sources
from ..agent.checks import run_checks
from ..agent.forms import FORMS, RECCE_FORMS
from ..agent.reports_registry import registry, report_forms, report_info
from ..audit import audit
from ..config import STORAGE_DIR
from ..db import get_db
from ..deps import get_or_404
from ..models import DataRow, FormConfirmation, Photo, Project, Report, SourceDocument, User
from ..security import current_user, require
from ..services import enqueue
from .projects import save_upload

router = APIRouter(prefix="/api")


def doc_out(d: SourceDocument):
    res = d.result or {}
    return {"id": d.id, "doc_key": d.doc_key, "filename": d.filename, "pages": d.pages, "status": d.status, "error": d.error,
            "filled": res.get("filled") or {}, "project": res.get("project") or {}, "kept": res.get("kept") or [],
            "not_found": res.get("not_found") or [], "notes": res.get("notes") or [], "problems": res.get("problems") or [],
            "uploaded_at": d.uploaded_at.isoformat() if d.uploaded_at else None}


def _known_report(report_type: str):
    if report_type not in registry():
        raise HTTPException(400, f"Unknown report '{report_type}'")


@router.get("/projects/{pid}/desk")
def desk(pid: int, report_type: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _known_report(report_type)
    p = get_or_404(db, Project, pid, "project")
    docs = db.query(SourceDocument).filter_by(project_id=pid, report_type=report_type).order_by(SourceDocument.id).all()
    types = []
    direct = {}
    for t in sources.doc_types(p, report_type):
        forms, fields = sources.targets(p, report_type, t)
        mine = [d for d in docs if d.doc_key == t["key"]]
        for f in forms:
            direct.setdefault(f, []).append(t["name"])
        types.append({"key": t["key"], "name": t["name"], "hint": t.get("hint", ""), "accept": t.get("accept", ""),
                      "reader": t.get("reader", "text"), "custom": t.get("custom", False), "rfp": bool(t.get("rfp")),
                      "forms": [{"key": f, "title": FORMS[f]["title"]} for f in forms], "any_table": t.get("custom") and not t.get("forms"),
                      "project": [sources.PROJECT_FIELDS[f][0] for f in fields], "docs": [doc_out(d) for d in mine]})
    hidden = [{"key": t["key"], "name": t["name"]} for t in sources.doc_types(p, report_type, include_hidden=True) if t.get("hidden")]
    # which rows came from a document
    from_doc = {}
    for d in docs:
        for f, ids in ((d.result or {}).get("row_ids") or {}).items():
            from_doc.setdefault(f, set()).update(ids)
    counts, by_doc = {}, {}
    for r in db.query(DataRow.id, DataRow.form).filter(DataRow.project_id == pid):
        counts[r.form] = counts.get(r.form, 0) + 1
        if r.id in from_doc.get(r.form, ()):
            by_doc[r.form] = by_doc.get(r.form, 0) + 1
    none = {c.form for c in db.query(FormConfirmation).filter_by(project_id=pid)}
    info = report_info(report_type)
    order = report_forms(report_type) + [f for f in direct if f not in report_forms(report_type)]
    forms = []
    for f in order:
        n = counts.get(f, 0)
        forms.append({"key": f, "title": FORMS[f]["title"], "group": FORMS[f].get("group", ""), "rows": n,
                      "from_documents": by_doc.get(f, 0), "typed": n - by_doc.get(f, 0), "direct": direct.get(f, []),
                      "required": f in (info.get("requires") or []) or bool(info.get("recce") and f in RECCE_FORMS),
                      "none_at_site": f in none, "status": "filled" if n else ("none" if f in none else "remaining")})
    reports = db.query(Report).filter(Report.project_id == pid).order_by(Report.id.desc()).all()
    parts = [k for k, v in registry().items() if v.get("part_of") == report_type]
    return {"project": {"id": p.id, "name": p.name, "short_name": p.short_name, "start_ch": p.start_ch, "end_ch": p.end_ch},
            "report": {"key": report_type, "title": info.get("title"), "short": info.get("short"), "stage": info.get("stage"),
                       "parts": [{"key": k, "title": registry()[k]["title"], "short": registry()[k].get("short")} for k in parts]},
            "types": types, "hidden_types": hidden, "forms": forms,
            "photos": db.query(Photo).filter_by(project_id=pid).count(),
            "checks": run_checks(db, p, report_type),
            "reports": [{"id": r.id, "report_type": r.report_type, "revision": r.revision, "status": r.status,
                         "created_at": r.created_at.isoformat() if r.created_at else None}
                        for r in reports if r.report_type in [report_type] + parts],
            "all_forms": [{"key": k, "title": v["title"], "group": v.get("group", "")} for k, v in FORMS.items()]}


@router.post("/projects/{pid}/sources")
def upload_source(pid: int, report_type: str = Form(...), doc_key: str = Form(...), file: UploadFile = File(...),
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    _known_report(report_type)
    p = get_or_404(db, Project, pid, "project")
    dtype = sources.find_type(p, report_type, doc_key)
    if not dtype:
        raise HTTPException(400, "Unknown document type. Add it first.")
    dest = save_upload(file, STORAGE_DIR / "projects" / str(pid) / "sources" / report_type)
    doc = SourceDocument(project_id=pid, report_type=report_type, doc_key=doc_key, filename=file.filename or dest.name,
                         path=str(dest), uploaded_by=user.id)
    db.add(doc)
    db.flush()
    job = enqueue(db, "source_extract", project_id=pid, user_id=user.id, doc_id=doc.id)
    audit(db, user.id, "source_upload", "source", doc.id, project_id=pid, type=doc_key, file=doc.filename)
    db.commit()
    return {"doc_id": doc.id, "job_id": job.id}


@router.post("/sources/{did}/read")
def reread_source(did: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = get_or_404(db, SourceDocument, did, "document")
    doc.status, doc.error = "queued", ""
    job = enqueue(db, "source_extract", project_id=doc.project_id, user_id=user.id, doc_id=doc.id)
    audit(db, user.id, "source_reread", "source", doc.id, project_id=doc.project_id)
    db.commit()
    return {"job_id": job.id}


@router.get("/sources/{did}/file")
def source_file(did: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = get_or_404(db, SourceDocument, did, "document")
    return FileResponse(doc.path, filename=doc.filename)


@router.delete("/sources/{did}")
def delete_source(did: int, remove_rows: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Remove an uploaded document. With remove_rows, the table rows it filled go too (typed rows never do)."""
    doc = get_or_404(db, SourceDocument, did, "document")
    removed = 0
    if remove_rows:
        ids = [i for v in ((doc.result or {}).get("row_ids") or {}).values() for i in v]
        if ids:
            removed = db.query(DataRow).filter(DataRow.project_id == doc.project_id, DataRow.id.in_(ids)).delete(synchronize_session=False)
    audit(db, user.id, "source_delete", "source", doc.id, project_id=doc.project_id, rows_removed=removed)
    db.delete(doc)
    db.commit()
    return {"ok": True, "rows_removed": removed}


class TypeIn(BaseModel):
    report_type: str
    name: str
    hint: str = ""
    forms: list[str] = []
    reader: str = "text"


class TypePatch(BaseModel):
    name: str | None = None
    hint: str | None = None
    forms: list[str] | None = None
    hidden: bool | None = None


@router.post("/projects/{pid}/source-types")
def add_source_type(pid: int, body: TypeIn, user: User = Depends(require("member")), db: Session = Depends(get_db)):
    _known_report(body.report_type)
    if not body.name.strip():
        raise HTTPException(400, "Give the document a name")
    p = get_or_404(db, Project, pid, "project")
    t = sources.add_type(p, body.report_type, body.name, body.hint, body.forms, body.reader)
    audit(db, user.id, "source_type_add", "project", pid, project_id=pid, report=body.report_type, name=body.name)
    db.commit()
    return t


@router.patch("/projects/{pid}/source-types/{report_type}/{key}")
def change_source_type(pid: int, report_type: str, key: str, body: TypePatch, user: User = Depends(require("member")),
                       db: Session = Depends(get_db)):
    _known_report(report_type)
    p = get_or_404(db, Project, pid, "project")
    if not sources.find_type(p, report_type, key):
        raise HTTPException(404, "No such document type")
    sources.change_type(p, report_type, key, body.model_dump(exclude_none=True))
    audit(db, user.id, "source_type_change", "project", pid, project_id=pid, report=report_type, key=key)
    db.commit()
    return {"ok": True}


@router.delete("/projects/{pid}/source-types/{report_type}/{key}")
def remove_source_type(pid: int, report_type: str, key: str, user: User = Depends(require("member")), db: Session = Depends(get_db)):
    _known_report(report_type)
    p = get_or_404(db, Project, pid, "project")
    sources.remove_type(p, report_type, key)
    audit(db, user.id, "source_type_remove", "project", pid, project_id=pid, report=report_type, key=key)
    db.commit()
    return {"ok": True}
