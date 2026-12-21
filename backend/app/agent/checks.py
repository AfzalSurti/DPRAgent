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
    """The gate for one report type. Which forms are required comes from specs/reports.yaml."""
    from .reports_registry import report_info
    info = report_info(report_type) or report_info("inception")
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

    def check_rows(form, rows):
        spec = FORMS[form]
        for i, r in enumerate(rows, 1):
            _, _, _, errs = normalise_row(form, {**r.values, **({"ch_from": r.ch_from, "ch_to": r.ch_to} if spec.get("chainage") == "range" else {}),
                                                 **({"ch": r.ch_from} if spec.get("chainage") == "point" else {})})
            for e in errs:
                add(form, "error", f"{spec['title']} row {i}: {e}")
            if spec.get("chainage") == "range" and r.ch_from is not None and r.ch_to is not None and r.ch_from > r.ch_to:
                add(form, "error", f"{spec['title']} row {i}: chainage reversed ({fmt_km(r.ch_from)} > {fmt_km(r.ch_to)})")
            if lo is not None and hi is not None and spec.get("chainage"):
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

    if info.get("recce"):
        for form in RECCE_FORMS:
            spec = FORMS[form]
            rows = rows_by_form.get(form, [])
            if not rows:
                if spec.get("coverage"):
                    add(form, "error", f"{spec['title']}: no rows. This table must cover the full length.")
                elif form not in confirmed_empty:
                    add(form, "error", f"{spec['title']}: empty. Add rows or confirm 'none at site'.")
                continue
            check_rows(form, rows)

    for form in info.get("requires", []):
        rows = rows_by_form.get(form, [])
        if not rows:
            if form not in confirmed_empty or FORMS[form].get("coverage"):
                add(form, "error", f"{FORMS[form]['title']}: no rows. This report needs it.")
            continue
        check_rows(form, rows)
    for form in info.get("recommends", []):
        rows = rows_by_form.get(form, [])
        if not rows:
            if form not in confirmed_empty:
                add(form, "warn", f"{FORMS[form]['title']}: empty. The sections that use it will say the data is awaited.")
            continue
        check_rows(form, rows)

    # cross-checks between columns
    for i, r in enumerate(rows_by_form.get("GROWTH", []), 1):
        v = r.values
        if v.get("year_from") and v.get("year_to") and v["year_from"] >= v["year_to"]:
            add("GROWTH", "error", f"Traffic growth rates row {i}: 'to' year must be after 'from' year")
    opts = rows_by_form.get("ALIGNOPT", [])
    if opts:
        rec = sum(1 for r in opts if r.values.get("recommended") == "Y")
        if rec > 1:
            add("ALIGNOPT", "error", "Alignment options: more than one option is marked recommended")
        elif rec == 0 and report_type in ("alignment", "feasibility"):
            add("ALIGNOPT", "warn", "Alignment options: no option is marked recommended")
    order = [("n3a", "3a"), ("n3A", "3A"), ("n3D", "3D"), ("award_date", "award"), ("lpc_date", "possession certificate")]
    for i, r in enumerate(rows_by_form.get("LAVILLAGE", []), 1):
        v = r.values
        seen = [(k, lbl, v.get(k)) for k, lbl in order if v.get(k)]
        for (k1, l1, d1), (k2, l2, d2) in zip(seen, seen[1:]):
            if str(d2) < str(d1):
                add("LAVILLAGE", "warn", f"Land acquisition tracker row {i} ({v.get('village')}): {l2} date is before {l1} date")
    la = rows_by_form.get("LAVILLAGE", [])
    if report_type == "award" and la and not any(r.values.get("award_date") for r in la):
        add("LAVILLAGE", "error", "Land acquisition tracker: no village has an award (3G) date yet")
    if report_type == "possession" and la and not any(r.values.get("lpc_date") for r in la):
        add("LAVILLAGE", "error", "Land acquisition tracker: no village has a possession certificate date yet")
    if report_type in ("la1", "la2") and la and not any(r.values.get("n3a") or r.values.get("n3A") for r in la):
        add("LAVILLAGE", "warn", "Land acquisition tracker: no 3a or 3A date entered yet")
    cost = rows_by_form.get("COST", [])
    need = {"feasibility": "FS", "dpr": "DPR"}.get(report_type)
    if need and cost and not any(r.values.get("estimate") == need for r in cost):
        add("COST", "error", f"Cost estimate: no rows for the {'feasibility' if need == 'FS' else 'DPR'} estimate")

    if report_type == "inception":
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

    # one message per form/text
    seen, out = set(), []
    for i in issues:
        k = (i["form"], i["message"])
        if k not in seen:
            seen.add(k)
            out.append(i)
    errors = sum(1 for i in out if i["level"] == "error")
    return {"ok": errors == 0, "errors": errors, "warnings": len(out) - errors, "issues": out, "report_type": report_type}
