"""The checks gate. Generate stays off until there are no errors.

Rules (from the plan):
- the project page has the fields the report needs
- each coverage table covers the full length (land use per side, condition per direction)
- no reversed or out-of-range chainages, no overlaps inside a coverage table
- an empty recce table must be confirmed "none at site"
- area context rows must be confirmed by a person
"""
from sqlalchemy.orm import Session

from ..models import DataRow, FormConfirmation, Project
from .forms import FORMS, RECCE_FORMS, fmt_km, normalise_row

TOL = 0.0015   # km; 1.5 m tolerance for joins

PROJECT_REQUIRED = [("name", "Name of work"), ("road_no", "Road number"), ("client", "Client"),
                    ("state", "State"), ("districts", "Districts"), ("start_ch", "Start chainage"),
                    ("end_ch", "End chainage"), ("configuration", "Proposed configuration"),
                    ("start_date", "Date of commencement")]


def _segments_cover(rows, lo, hi):
    """Return (gaps, overlaps) of [ch_from, ch_to] segments over [lo, hi]."""
    segs = sorted((min(r.ch_from, r.ch_to), max(r.ch_from, r.ch_to)) for r in rows
                  if r.ch_from is not None and r.ch_to is not None)
    gaps, overlaps = [], []
    cur = lo
    for a, b in segs:
        if a > cur + TOL:
            gaps.append((cur, a))
        elif a < cur - TOL:
            overlaps.append((a, min(b, cur)))
        cur = max(cur, b)
    if cur < hi - TOL:
        gaps.append((cur, hi))
    return gaps, overlaps


def run_checks(db: Session, project: Project, report_type: str = "inception"):
    issues = []

    def add(form, level, msg):
        issues.append({"form": form, "level": level, "message": msg})

    for key, label in PROJECT_REQUIRED:
        if getattr(project, key) in (None, ""):
            add("PROJECT", "error", f"Project page: {label} is missing")
    lo, hi = project.start_ch, project.end_ch
    if lo is not None and hi is not None and lo >= hi:
        add("PROJECT", "error", "Project page: end chainage must be greater than start chainage")
        lo = hi = None

    rows_by_form = {}
    for r in db.query(DataRow).filter(DataRow.project_id == project.id).all():
        rows_by_form.setdefault(r.form, []).append(r)
    confirmed_empty = {c.form for c in db.query(FormConfirmation).filter(FormConfirmation.project_id == project.id)}

    for form in RECCE_FORMS:
        spec = FORMS[form]
        rows = rows_by_form.get(form, [])
        if not rows:
            if spec.get("coverage"):
                add(form, "error", f"{spec['title']}: no rows. This table must cover the full length.")
            elif form not in confirmed_empty:
                add(form, "error", f"{spec['title']}: empty. Add rows or confirm 'none at site'.")
            continue
        for i, r in enumerate(rows, 1):
            _, _, _, errs = normalise_row(form, r.values)
            for e in errs:
                add(form, "error", f"{spec['title']} row {i}: {e}")
            if spec["chainage"] == "range" and r.ch_from is not None and r.ch_to is not None and r.ch_from > r.ch_to:
                add(form, "error", f"{spec['title']} row {i}: chainage reversed ({fmt_km(r.ch_from)} > {fmt_km(r.ch_to)})")
            if lo is not None and hi is not None:
                for ch in (r.ch_from, r.ch_to):
                    if ch is not None and (ch < lo - TOL or ch > hi + TOL):
                        add(form, "error", f"{spec['title']} row {i}: chainage {fmt_km(ch)} is outside the project ({fmt_km(lo)} to {fmt_km(hi)})")
                        break
        cov = spec.get("coverage")
        if cov and lo is not None and hi is not None:
            groups = {"all": rows}
            if cov == "per_side":
                groups = {s: [r for r in rows if r.values.get("side") == s] for s in ("LHS", "RHS")}
            elif cov == "per_direction":
                groups = {d: [r for r in rows if r.values.get("direction") == d] for d in ("INC", "DEC")}
            for g, grows in groups.items():
                gname = "" if g == "all" else f" ({g})"
                if not grows:
                    add(form, "error", f"{spec['title']}{gname}: no rows")
                    continue
                gaps, overlaps = _segments_cover(grows, lo, hi)
                for a, b in gaps[:5]:
                    add(form, "error", f"{spec['title']}{gname}: gap from {fmt_km(a)} to {fmt_km(b)}")
                if len(gaps) > 5:
                    add(form, "error", f"{spec['title']}{gname}: {len(gaps) - 5} more gaps")
                for a, b in overlaps[:3]:
                    add(form, "warn", f"{spec['title']}{gname}: overlap from {fmt_km(a)} to {fmt_km(b)}")

    if not rows_by_form.get("SITEVISIT"):
        add("SITEVISIT", "error", "Site visit: dates and team are missing")
    if not rows_by_form.get("TEAM"):
        add("TEAM", "error", "Team: no team members entered")
    if not rows_by_form.get("PROGRAMME"):
        add("PROGRAMME", "warn", "Work programme: empty. Use 'Fill from RFP schedule'.")
    area = rows_by_form.get("AREA", [])
    if not area:
        add("AREA", "warn", "Area context: empty. Chapter 1 will have no geography/economy text. Use 'Draft with agent' or fill it in.")
    unconfirmed = [r for r in area if not r.confirmed]
    if unconfirmed:
        add("AREA", "error", f"Area context: {len(unconfirmed)} row(s) drafted by the agent are not yet confirmed by a person")
    if not rows_by_form.get("DEPARTMENTS"):
        add("DEPARTMENTS", "warn", "Key departments: empty")

    errors = sum(1 for i in issues if i["level"] == "error")
    return {"ok": errors == 0, "errors": errors, "warnings": len(issues) - errors, "issues": issues}
