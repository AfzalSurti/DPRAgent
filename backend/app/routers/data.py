"""Data desk: form rows, 'none at site', checks, area context, photos, Excel import/export."""
import io
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..agent.checks import run_checks
from ..agent.facts import programme_from_stages
from ..agent.forms import FORMS, fmt_km, normalise_row, public_spec
from ..audit import audit
from ..config import STORAGE_DIR
from ..db import get_db
from ..deps import get_or_404
from ..models import DataRow, FormConfirmation, InboxItem, Photo, Project, User
from ..security import current_user
from ..services import enqueue
from .projects import save_upload

router = APIRouter(prefix="/api")


@router.get("/forms")
def forms_spec(user: User = Depends(current_user)):
    return public_spec()


def row_out(r: DataRow):
    v = dict(r.values or {})
    spec = FORMS.get(r.form, {})
    if spec.get("chainage") == "range":
        v["ch_from"], v["ch_to"] = fmt_km(r.ch_from), fmt_km(r.ch_to)
    elif spec.get("chainage") == "point":
        v["ch"] = fmt_km(r.ch_from)
    return {"id": r.id, "values": v, "confirmed": r.confirmed, "updated_at": r.updated_at.isoformat() if r.updated_at else None}


@router.get("/projects/{pid}/data")
def data_summary(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    counts = {}
    for r in db.query(DataRow.form).filter(DataRow.project_id == pid):
        counts[r.form] = counts.get(r.form, 0) + 1
    confirmed = [c.form for c in db.query(FormConfirmation).filter_by(project_id=pid)]
    photos = db.query(Photo).filter_by(project_id=pid).count()
    return {"counts": counts, "none_at_site": confirmed, "photos": photos}


@router.get("/projects/{pid}/data/{form}")
def get_rows(pid: int, form: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if form not in FORMS:
        raise HTTPException(404, "Unknown form")
    rows = db.query(DataRow).filter_by(project_id=pid, form=form).order_by(DataRow.sort, DataRow.id).all()
    none = db.query(FormConfirmation).filter_by(project_id=pid, form=form).first()
    return {"rows": [row_out(r) for r in rows], "none_at_site": none is not None}


class RowsIn(BaseModel):
    rows: list[dict]     # [{id?, values, confirmed?}] - the whole table; rows not listed are deleted


@router.put("/projects/{pid}/data/{form}")
def save_rows(pid: int, form: str, body: RowsIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Save a whole table at once. Returns per-row errors; rows with errors are still saved so work is not lost."""
    if form not in FORMS:
        raise HTTPException(404, "Unknown form")
    get_or_404(db, Project, pid, "project")
    existing = {r.id: r for r in db.query(DataRow).filter_by(project_id=pid, form=form)}
    keep, errors = set(), {}
    for i, item in enumerate(body.rows):
        vals = item.get("values") or {}
        if not any(str(v).strip() for v in vals.values() if v is not None):
            continue   # blank line in the grid
        clean, chf, cht, errs = normalise_row(form, vals)
        r = existing.get(item.get("id")) if item.get("id") else None
        if r is None:
            r = DataRow(project_id=pid, form=form)
            db.add(r)
        r.values, r.ch_from, r.ch_to, r.sort, r.updated_by = clean, chf, cht, i, user.id
        if FORMS[form].get("needs_confirmation"):
            r.confirmed = bool(item.get("confirmed"))
        db.flush()
        keep.add(r.id)
        if errs:
            errors[i] = errs
    for rid, r in existing.items():
        if rid not in keep:
            db.delete(r)
    if keep:
        db.query(FormConfirmation).filter_by(project_id=pid, form=form).delete()
    audit(db, user.id, "data_save", "form", form, project_id=pid, rows=len(keep), errors=len(errors))
    db.commit()
    return {"saved": len(keep), "errors": errors}


@router.post("/projects/{pid}/data/{form}/none")
def none_at_site(pid: int, form: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if db.query(DataRow).filter_by(project_id=pid, form=form).count():
        raise HTTPException(400, "This table has rows; delete them first")
    if not db.query(FormConfirmation).filter_by(project_id=pid, form=form).first():
        db.add(FormConfirmation(project_id=pid, form=form, user_id=user.id))
    audit(db, user.id, "none_at_site", "form", form, project_id=pid)
    db.commit()
    return {"ok": True}


@router.delete("/projects/{pid}/data/{form}/none")
def undo_none(pid: int, form: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.query(FormConfirmation).filter_by(project_id=pid, form=form).delete()
    db.commit()
    return {"ok": True}


@router.post("/projects/{pid}/data/PROGRAMME/fill")
def fill_programme(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = get_or_404(db, Project, pid, "project")
    db.query(DataRow).filter_by(project_id=pid, form="PROGRAMME").delete()
    for i, v in enumerate(programme_from_stages(db, p)):
        clean, _, _, _ = normalise_row("PROGRAMME", v)
        db.add(DataRow(project_id=pid, form="PROGRAMME", values=clean, sort=i, updated_by=user.id))
    db.commit()
    return {"ok": True}


@router.post("/projects/{pid}/area/draft")
def draft_area(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = get_or_404(db, Project, pid, "project")
    if not p.state:
        raise HTTPException(400, "Fill the State (and districts) on the Project page first")
    job = enqueue(db, "area_context", project_id=pid, user_id=user.id)
    db.commit()
    return {"job_id": job.id}


@router.get("/projects/{pid}/strip")
def strip(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Lanes for the chainage strip: what each recce form covers along the road.
    T02 is drawn per side, T03 per direction coloured by condition, point forms as ticks."""
    rows = db.query(DataRow).filter(DataRow.project_id == pid, DataRow.form.like("T%")).order_by(DataRow.ch_from).all()
    by = {}
    for r in rows:
        by.setdefault(r.form, []).append(r)
    cond = {"G": "good", "F": "fair", "P": "poor"}

    def seg(r, cls=""):
        return {"from": r.ch_from, "to": r.ch_to, "cls": cls}

    lanes = []
    for form, spec in FORMS.items():
        if not (form[0] == "T" and form[1:].isdigit()):
            continue
        title = spec["title"].split(" ", 1)[1]
        rs = [r for r in by.get(form, []) if r.ch_from is not None]
        if spec.get("chainage") == "point":
            lanes.append({"label": title, "form": form, "points": [r.ch_from for r in rs]})
        elif spec.get("coverage") == "per_side":
            for side in ("LHS", "RHS"):
                lanes.append({"label": f"{title} {side}", "form": form,
                              "segments": [seg(r) for r in rs if (r.values or {}).get("side") == side and r.ch_to is not None]})
        elif spec.get("coverage") == "per_direction":
            for d in ("INC", "DEC"):
                lanes.append({"label": f"{title} {d}", "form": form,
                              "segments": [seg(r, cond.get((r.values or {}).get("condition"), "")) for r in rs
                                           if (r.values or {}).get("direction") == d and r.ch_to is not None]})
        else:
            lanes.append({"label": title, "form": form, "full": spec.get("coverage") == "full",
                          "segments": [seg(r, "poor" if form == "T05" and (r.values or {}).get("terrain") == "M" else "")
                                       for r in rs if r.ch_to is not None]})
    return {"lanes": lanes}


@router.get("/projects/{pid}/checks")
def checks(pid: int, report_type: str = "inception", user: User = Depends(current_user), db: Session = Depends(get_db)):
    return run_checks(db, get_or_404(db, Project, pid, "project"), report_type)


# ---------------- photos ----------------

@router.get("/projects/{pid}/photos")
def list_photos(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": p.id, "filename": p.filename, "chainage": fmt_km(p.chainage) if p.chainage is not None else "",
             "side": p.side, "topic": p.topic, "caption": p.caption}
            for p in db.query(Photo).filter_by(project_id=pid).order_by(Photo.chainage, Photo.id)]


@router.post("/projects/{pid}/photos")
def upload_photo(pid: int, file: UploadFile = File(...), chainage: str = Form(""), side: str = Form(""), topic: str = Form("general"),
                 caption: str = Form(""), user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..agent.forms import parse_km
    if not (file.filename or "").lower().endswith((".jpg", ".jpeg", ".png")):
        raise HTTPException(400, "Photos must be JPG or PNG")
    dest = save_upload(file, STORAGE_DIR / "projects" / str(pid) / "photos")
    try:
        ch = parse_km(chainage) if chainage else None
    except ValueError:
        raise HTTPException(400, "Chainage must look like 12.500 or 12+500")
    ph = Photo(project_id=pid, path=str(dest), filename=file.filename, chainage=ch, side=side, topic=topic or "general",
               caption=caption, uploaded_by=user.id)
    db.add(ph)
    for it in db.query(InboxItem).filter(InboxItem.project_id == pid, InboxItem.dedupe_key.like("in:%:photos"), InboxItem.status == "open"):
        it.status, it.done_at = "done", datetime.now()
    db.commit()
    return {"id": ph.id}


@router.get("/photos/{phid}")
def get_photo(phid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ph = get_or_404(db, Photo, phid, "photo")
    return FileResponse(ph.path)


@router.patch("/photos/{phid}")
def patch_photo(phid: int, body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..agent.forms import parse_km
    ph = get_or_404(db, Photo, phid, "photo")
    if "chainage" in body:
        ph.chainage = parse_km(body["chainage"]) if body["chainage"] else None
    for k in ("side", "topic", "caption"):
        if k in body:
            setattr(ph, k, body[k] or "")
    db.commit()
    return {"ok": True}


@router.delete("/photos/{phid}")
def delete_photo(phid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ph = get_or_404(db, Photo, phid, "photo")
    db.delete(ph)
    db.commit()
    return {"ok": True}


# ---------------- Excel import / export ----------------
# One workbook, one sheet per form, same columns as the screens. The field team can fill it
# offline; importing replaces the rows of every sheet that has data.

HEAD = PatternFill("solid", fgColor="1F3864")


def form_columns(form):
    spec = FORMS[form]
    cols = []
    if spec.get("chainage") == "range":
        cols += [("ch_from", "From (km)"), ("ch_to", "To (km)")]
    elif spec.get("chainage") == "point":
        cols += [("ch", "Chainage (km)")]
    cols += [(c["key"], c["label"]) for c in spec["columns"] if not c.get("computed")]
    if spec.get("needs_confirmation"):
        cols += [("confirmed", "Confirmed (Y/N)")]
    return cols


@router.get("/projects/{pid}/workbook")
def export_workbook(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = get_or_404(db, Project, pid, "project")
    wb = Workbook()
    ws = wb.active
    ws.title = "README"
    ws["A1"] = f"DPR Studio - project data workbook - {p.name}"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A3"] = "One sheet per form. Keep the header row. Chainage as 12.500 or 12+500. Coded columns have drop-downs."
    ws["A4"] = "Import this file back on the Data desk: every sheet with rows replaces that table's rows."
    ws["A5"] = f"Project: {fmt_km(p.start_ch)} to {fmt_km(p.end_ch)}"
    for form, spec in FORMS.items():
        sh = wb.create_sheet(form)
        cols = form_columns(form)
        sh.append([lbl for _, lbl in cols])
        for i, (k, _) in enumerate(cols, 1):
            c = sh.cell(row=1, column=i)
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True)
            sh.column_dimensions[c.column_letter].width = 18
            col = next((x for x in spec["columns"] if x["key"] == k), None)
            if col and col["type"] == "code":
                dv = DataValidation(type="list", formula1='"' + ",".join(col["codes"]) + '"', allow_blank=True)
                sh.add_data_validation(dv)
                dv.add(f"{c.column_letter}2:{c.column_letter}2000")
        for r in db.query(DataRow).filter_by(project_id=pid, form=form).order_by(DataRow.sort, DataRow.id):
            v = row_out(r)["values"]
            sh.append([("Y" if r.confirmed else "N") if k == "confirmed" else v.get(k) for k, _ in cols])
        legend = [f"{c['key']}: " + ", ".join(f"{k}={lbl}" for k, lbl in c["codes"].items()) for c in spec["columns"] if c["type"] == "code"]
        if legend:
            sh.cell(row=1, column=len(cols) + 2, value="Codes").font = Font(bold=True)
            for i, t in enumerate(legend, 2):
                sh.cell(row=i, column=len(cols) + 2, value=t)
        sh.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    name = f"Project_Data_{(p.short_name or p.road_no or str(p.id)).replace(' ', '_')}.xlsx"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/projects/{pid}/workbook")
def import_workbook(pid: int, file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    get_or_404(db, Project, pid, "project")
    try:
        wb = load_workbook(io.BytesIO(file.file.read()), data_only=True)
    except Exception:
        raise HTTPException(400, "That is not a readable .xlsx file")
    report = {}
    for form in FORMS:
        if form not in wb.sheetnames:
            continue
        sh = wb[form]
        cols = form_columns(form)
        header = [str(c.value or "").strip() for c in sh[1]]
        idx = {k: header.index(lbl) for k, lbl in cols if lbl in header}
        rows = []
        for r in sh.iter_rows(min_row=2, values_only=True):
            vals = {k: r[i] for k, i in idx.items() if i < len(r)}
            if not any(v not in (None, "") for v in vals.values()):
                continue
            for k, v in list(vals.items()):
                if hasattr(v, "isoformat"):
                    vals[k] = v.isoformat()[:10]
            rows.append(vals)
        if not rows:
            continue
        db.query(DataRow).filter_by(project_id=pid, form=form).delete()
        errs = 0
        for i, vals in enumerate(rows):
            conf = str(vals.pop("confirmed", "") or "").upper().startswith("Y")
            clean, chf, cht, e = normalise_row(form, vals)
            errs += bool(e)
            db.add(DataRow(project_id=pid, form=form, values=clean, ch_from=chf, ch_to=cht, sort=i, updated_by=user.id,
                           confirmed=conf if FORMS[form].get("needs_confirmation") else True))
        db.query(FormConfirmation).filter_by(project_id=pid, form=form).delete()
        report[form] = {"rows": len(rows), "rows_with_errors": errs}
    audit(db, user.id, "workbook_import", "project", pid, project_id=pid, sheets=list(report))
    db.commit()
    return {"imported": report}
