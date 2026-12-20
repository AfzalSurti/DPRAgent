"""Facts functions: code computes the numbers, the model only writes words around them.

Each function takes a ProjectData and returns (facts, tables):
  facts  - a dict of plain values; it is stored with the draft and is the ONLY source the
           model may use, and the validator checks every number against it
  tables - [{caption, columns, rows}] built by code, never by the model
The section config (specs/inception_sections.yaml) names the function to use per section.
"""
from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy.orm import Session

from ..models import DataRow, Project, ProjectActivity, Stage
from .forms import FORMS, fmt_km


def r2(x, n=2):
    return None if x is None else round(float(x), n)


def pct(part, whole):
    return round(100.0 * part / whole, 1) if whole else 0.0


class ProjectData:
    """Everything a facts function may read, loaded once per generation run."""

    def __init__(self, db: Session, project: Project):
        self.db = db
        self.p = project
        self.rows = defaultdict(list)
        for r in db.query(DataRow).filter(DataRow.project_id == project.id).order_by(DataRow.ch_from, DataRow.sort, DataRow.id):
            if r.form == "AREA" and not r.confirmed:
                continue   # unconfirmed agent drafts are never used
            self.rows[r.form].append(r)
        self.activities = db.query(ProjectActivity).filter(ProjectActivity.project_id == project.id).order_by(ProjectActivity.sort).all()
        self.stages = {s.no: s for s in db.query(Stage).all()}

    def v(self, form):
        return [r.values for r in self.rows.get(form, [])]

    @property
    def length(self):
        return self.p.length_km or 0.0

    def code_label(self, form, col, code):
        for c in FORMS[form]["columns"]:
            if c["key"] == col:
                return c.get("codes", {}).get(code, code or "")
        return code or ""


def merge_segments(rows, keys):
    """Join consecutive range rows that have the same values for `keys` (e.g. 500 m condition rows)."""
    out = []
    for r in sorted(rows, key=lambda r: ([r.values.get(k) or "" for k in keys if k in ("side", "direction")], r.ch_from or 0)):
        vals = {k: r.values.get(k) for k in keys}
        if out and out[-1]["vals"] == vals and abs(out[-1]["to"] - (r.ch_from or 0)) < 0.0015:
            out[-1]["to"] = r.ch_to
            out[-1]["remarks"] += [r.values.get("remark")] if r.values.get("remark") else []
        else:
            out.append({"from": r.ch_from, "to": r.ch_to, "vals": vals,
                        "remarks": [r.values.get("remark")] if r.values.get("remark") else []})
    return out


def km_by(rows, key):
    acc = defaultdict(float)
    for r in rows:
        if r.ch_from is not None and r.ch_to is not None:
            acc[r.values.get(key)] += abs(r.ch_to - r.ch_from)
    return {k: round(v, 3) for k, v in acc.items()}


def project_basics(d: ProjectData):
    p = d.p
    return {
        "name_of_work": p.name, "road_no": p.road_no, "client": p.client, "client_office": p.client_office,
        "division": p.division, "state": p.state, "districts": p.districts,
        "start_point": p.start_point, "end_point": p.end_point,
        "start_chainage": fmt_km(p.start_ch), "end_chainage": fmt_km(p.end_ch), "length_km": r2(d.length, 3),
        "proposed_configuration": p.configuration, "mode": p.mode,
    }


# ---------------- chapter 1 ----------------

def f_background(d):
    return {**project_basics(d)}, []


def f_area(topics):
    def fn(d):
        rows = [v for v in d.v("AREA") if v.get("topic") in topics]
        return {"state": d.p.state, "districts": d.p.districts,
                "confirmed_notes": [{"topic": v.get("topic"), "text": v.get("text"), "source": v.get("source")} for v in rows]}, []
    return fn


def f_scope_table(d):
    rows = []
    for no in sorted(d.stages):
        st = d.stages[no]
        acts = [a for a in d.activities if a.stage_no == no and a.scope in ("in_scope", "added") and not a.clerical]
        if not acts:
            continue
        due = []
        if st.draft_day:
            due.append(f"Draft: day {st.draft_day}")
        if st.final_day:
            due.append(f"Final: day {st.final_day}")
        rows.append([str(no), st.name, "; ".join(a.name for a in acts[:12]) + (" ..." if len(acts) > 12 else ""), ", ".join(due) or "Monthly"])
    return {"stages_in_scope": len(rows)}, [{"caption": "Scope of services by stage", "columns": ["Stage", "Description", "Key activities", "Submission"], "rows": rows}]


def f_departments(d):
    rows = [[str(i), v.get("sub_stage", ""), v.get("department", "")] for i, v in enumerate(d.v("DEPARTMENTS"), 1)]
    return {"departments": len(rows)}, [{"caption": "Key departments identified", "columns": ["Sr. No.", "Sub-Stage", "Reviewing and Accepting Authority"], "rows": rows}] if rows else []


def f_timeframe(d):
    p = d.p
    f = {"duration_days": p.duration_days, "start_date": p.start_date.strftime("%d/%m/%Y") if p.start_date else None}
    if p.duration_days and p.start_date:
        f["duration_months"] = round(p.duration_days / 30.0, 1)
        f["end_date"] = (p.start_date + timedelta(days=p.duration_days)).strftime("%d/%m/%Y")
    return f, []


def f_agreement(d):
    p = d.p
    return {"loa_date": p.loa_date.strftime("%d/%m/%Y") if p.loa_date else None,
            "agreement_date": p.agreement_date.strftime("%d/%m/%Y") if p.agreement_date else None,
            "site_office": p.site_office, "design_office": p.design_office}, []


def f_constraints(d):
    row_vals = [v.get("row_width") for v in d.v("T04") if v.get("row_width") is not None]
    terrain = km_by(d.rows.get("T05", []), "terrain")
    builtup = d.v("T06")
    area = [v.get("text") for v in d.v("AREA") if v.get("topic") == "constraints"]
    return {"proposed_configuration": d.p.configuration,
            "existing_row_min_m": min(row_vals) if row_vals else None, "existing_row_max_m": max(row_vals) if row_vals else None,
            "km_mountainous": terrain.get("M", 0), "km_plain_rolling": terrain.get("P", 0),
            "built_up_areas": len(builtup), "major_bridges": sum(1 for v in d.v("T10") if v.get("cd_type") == "MJB"),
            "railway_crossings": sum(1 for v in d.v("T11") if v.get("gs_type") in ("ROB", "RUB")),
            "constraint_notes": area}, []


# ---------------- chapter 2 ----------------

def dmy(iso):
    """'2026-12-08' -> '08/12/2026' (GDRPL reports use DD/MM/YYYY)."""
    if not iso:
        return iso
    s = str(iso)[:10]
    return f"{s[8:10]}/{s[5:7]}/{s[0:4]}" if len(s) == 10 and s[4] == "-" else s


def f_site_visit(d):
    vs = d.v("SITEVISIT")
    return {"visits": [{"from": dmy(v.get("date_from")), "to": dmy(v.get("date_to")), "team": v.get("members"),
                        "officials_met": v.get("officials"), "notes": v.get("notes")} for v in vs],
            "client_office": d.p.client_office}, []


def f_location(d):
    return {**project_basics(d)}, []


def f_about_road(d):
    lanes = km_by(d.rows.get("T01", []), "lanes")
    cond = km_by([r for r in d.rows.get("T03", []) if r.values.get("direction") == "INC"], "condition")
    return {**project_basics(d),
            "km_by_lane_type": {d.code_label("T01", "lanes", k): v for k, v in lanes.items()},
            "km_by_condition_increasing_direction": {d.code_label("T03", "condition", k): v for k, v in cond.items()},
            "junctions": len(d.v("T07")), "cd_structures": len(d.v("T10")), "built_up_areas": len(d.v("T06"))}, []


def f_land_use(d):
    rows = d.rows.get("T02", [])
    facts = {"length_km": r2(d.length, 3)}
    for side in ("LHS", "RHS"):
        sr = [r for r in rows if r.values.get("side") == side]
        kb = km_by(sr, "land_use")
        facts[f"{side}_km_by_land_use"] = {d.code_label("T02", "land_use", k): v for k, v in kb.items()}
        facts[f"{side}_pct_by_land_use"] = {d.code_label("T02", "land_use", k): pct(v, d.length) for k, v in kb.items()}
    segs = merge_segments(rows, ["side", "land_use"])
    trows = [[str(i), s["vals"]["side"], fmt_km(s["from"]), fmt_km(s["to"]),
              d.code_label("T02", "land_use", s["vals"]["land_use"]), f"{abs(s['to'] - s['from']):.3f}"]
             for i, s in enumerate(segs, 1)]
    return facts, [{"caption": "Land use pattern along the project road", "columns": ["Sl. No.", "Side", "From (km)", "To (km)", "Land use", "Length (km)"], "rows": trows}]


def f_carriageway(d):
    rows = d.rows.get("T01", [])
    widths = [r.values.get("cw_width") for r in rows if r.values.get("cw_width") is not None]
    facts = {"length_km": r2(d.length, 3),
             "carriageway_width_min_m": min(widths) if widths else None, "carriageway_width_max_m": max(widths) if widths else None,
             "km_by_width_m": {f"{k}": v for k, v in km_by(rows, "cw_width").items()},
             "km_by_lane_type": {d.code_label("T01", "lanes", k): v for k, v in km_by(rows, "lanes").items()},
             "km_by_surface": {d.code_label("T01", "cw_type", k): v for k, v in km_by(rows, "cw_type").items()},
             "km_by_shoulder": {d.code_label("T01", "sh_type", k): v for k, v in km_by(rows, "sh_type").items() if k}}
    segs = merge_segments(rows, ["cw_type", "cw_width", "lanes", "sh_type", "sh_width"])
    trows = [[str(i), fmt_km(s["from"]), fmt_km(s["to"]), f"{abs(s['to'] - s['from']):.3f}",
              f"{s['vals']['cw_width']:g}" if s['vals']['cw_width'] is not None else "",
              s["vals"]["lanes"] or "", s["vals"]["cw_type"] or "",
              f"{s['vals']['sh_type'] or ''} {s['vals']['sh_width'] if s['vals']['sh_width'] is not None else ''}".strip()]
             for i, s in enumerate(segs, 1)]
    return facts, [{"caption": "Existing carriageway width", "columns": ["Sl. No.", "From (km)", "To (km)", "Length (km)", "Carriageway (m)", "Lanes", "Surface", "Shoulder (type, m)"], "rows": trows}]


def f_pavement(d):
    rows = d.rows.get("T03", [])
    facts = {"length_km": r2(d.length, 3)}
    for dirn, name in (("INC", "increasing"), ("DEC", "decreasing")):
        kb = km_by([r for r in rows if r.values.get("direction") == dirn], "condition")
        facts[f"{name}_direction_km"] = {d.code_label("T03", "condition", k): v for k, v in kb.items()}
        facts[f"{name}_direction_pct"] = {d.code_label("T03", "condition", k): pct(v, d.length) for k, v in kb.items()}
    poor = merge_segments([r for r in rows if r.values.get("condition") == "P"], ["direction", "condition"])
    facts["poor_stretches"] = [f"{fmt_km(s['from'])} to {fmt_km(s['to'])} ({s['vals']['direction']})" for s in poor][:15]
    segs = merge_segments(rows, ["direction", "condition"])
    trows = [[str(i), s["vals"]["direction"], fmt_km(s["from"]), fmt_km(s["to"]), f"{abs(s['to'] - s['from']):.3f}",
              d.code_label("T03", "condition", s["vals"]["condition"])] for i, s in enumerate(segs, 1)]
    return facts, [{"caption": "Pavement condition", "columns": ["Sl. No.", "Direction", "From (km)", "To (km)", "Length (km)", "Condition"], "rows": trows}]


def f_row(d):
    rows = d.rows.get("T04", [])
    w = [r.values.get("row_width") for r in rows if r.values.get("row_width") is not None]
    std = [v for v in d.v("STANDARDS") if "row" in (v.get("parameter") or "").lower() or "land width" in (v.get("parameter") or "").lower()]
    facts = {"existing_row_min_m": min(w) if w else None, "existing_row_max_m": max(w) if w else None,
             "km_by_row_width_m": {f"{k:g}": v for k, v in km_by(rows, "row_width").items()},
             "required_row_from_standards": [f"{s.get('parameter')}: {s.get('value')} ({s.get('reference')})" for s in std]}
    segs = merge_segments(rows, ["row_width"])
    trows = [[str(i), fmt_km(s["from"]), fmt_km(s["to"]), f"{abs(s['to'] - s['from']):.3f}", f"{s['vals']['row_width']:g}"] for i, s in enumerate(segs, 1)]
    return facts, [{"caption": "Existing ROW", "columns": ["Sl. No.", "From (km)", "To (km)", "Length (km)", "ROW width (m)"], "rows": trows}]


def f_terrain(d):
    rows = d.rows.get("T05", [])
    kb = km_by(rows, "terrain")
    slopes = [r.values.get("cross_slope") for r in rows if r.values.get("cross_slope") is not None]
    facts = {"km_by_terrain": {d.code_label("T05", "terrain", k): v for k, v in kb.items()},
             "pct_by_terrain": {d.code_label("T05", "terrain", k): pct(v, d.length) for k, v in kb.items()},
             "cross_slope_min_pct": min(slopes) if slopes else None, "cross_slope_max_pct": max(slopes) if slopes else None}
    trows = [[str(i), fmt_km(r.ch_from), fmt_km(r.ch_to), f"{abs(r.ch_to - r.ch_from):.3f}", f"{r.values.get('cross_slope'):g}",
              d.code_label("T05", "terrain", r.values.get("terrain"))] for i, r in enumerate(rows, 1)]
    return facts, [{"caption": "Terrain classification of project road", "columns": ["Sl. No.", "From (km)", "To (km)", "Length (km)", "Avg. cross slope (%)", "Terrain"], "rows": trows}]


def f_builtup(d):
    rows = d.rows.get("T06", [])
    total = sum(abs(r.ch_to - r.ch_from) for r in rows if r.ch_from is not None and r.ch_to is not None)
    facts = {"built_up_areas": len(rows), "total_built_up_km": round(total, 3), "pct_of_length": pct(total, d.length),
             "names": [r.values.get("name") for r in rows]}
    trows = [[str(i), fmt_km(r.ch_from), fmt_km(r.ch_to), r.values.get("name", ""), f"{abs(r.ch_to - r.ch_from) * 1000:.0f}"] for i, r in enumerate(rows, 1)]
    return facts, ([{"caption": "Built-up areas and villages along the project road", "columns": ["Sl. No.", "From (km)", "To (km)", "Place / village", "Length (m)"], "rows": trows}] if rows else [])


def _curves(kind):
    def fn(d):
        rows = [r for r in d.rows.get("T12", []) if r.values.get("kind") == kind]
        speeds = [r.values.get("speed") for r in rows if r.values.get("speed") is not None]
        facts = {"curves": len(rows), "achieved_speed_min_kmph": min(speeds) if speeds else None,
                 "achieved_speed_max_kmph": max(speeds) if speeds else None,
                 "chainages": [fmt_km(r.ch_from) for r in rows][:30], "terrain_km": km_by(d.rows.get("T05", []), "terrain")}
        trows = [[str(i), fmt_km(r.ch_from), f"{r.values.get('speed'):g}" if r.values.get("speed") is not None else "",
                  f"{r.values.get('radius'):g}" if r.values.get("radius") is not None else "", r.values.get("remark") or ""] for i, r in enumerate(rows, 1)]
        label = "horizontal" if kind == "H" else "vertical"
        return facts, ([{"caption": f"Sharp {label} curves", "columns": ["Sl. No.", "Chainage (km)", "Achieved speed (km/h)", "Radius (m)", "Remark"], "rows": trows}] if rows else [])
    return fn


def f_junctions(d):
    rows = d.rows.get("T07", [])
    facts = {"junctions": len(rows),
             "by_cross_road_category": {d.code_label("T07", "category", k): v for k, v in Counter(r.values.get("category") for r in rows).items()},
             "by_type": dict(Counter(r.values.get("jn_type") for r in rows))}
    trows = [[str(i), fmt_km(r.ch_from), d.code_label("T07", "jn_type", r.values.get("jn_type")), r.values.get("side") or "",
              r.values.get("category") or "", f"{r.values.get('cross_width'):g}" if r.values.get("cross_width") is not None else "",
              r.values.get("towards") or ""] for i, r in enumerate(rows, 1)]
    return facts, ([{"caption": "Junction details", "columns": ["Sl. No.", "Chainage (km)", "Type", "Side", "Cross road", "Width (m)", "Towards"], "rows": trows}] if rows else [])


def f_soil(d):
    return {"soil_notes": [v.get("text") for v in d.v("AREA") if v.get("topic") in ("soil",)] +
            [v.get("notes") for v in d.v("SITEVISIT") if v.get("notes") and "soil" in v.get("notes", "").lower()]}, []


def f_utilities(d):
    rows = d.rows.get("T08", [])
    kb = km_by(rows, "utility")
    facts = {"utility_rows": len(rows), "km_by_utility": {d.code_label("T08", "utility", k): v for k, v in kb.items()}}
    trows = [[str(i), fmt_km(r.ch_from), fmt_km(r.ch_to), r.values.get("direction") or "",
              d.code_label("T08", "utility", r.values.get("utility")), r.values.get("remark") or ""] for i, r in enumerate(rows, 1)]
    return facts, ([{"caption": "Existing utilities along the project road", "columns": ["Sl. No.", "From (km)", "To (km)", "Side", "Utility", "Remark"], "rows": trows}] if rows else [])


def f_roadside(d):
    rows = d.rows.get("T09", [])
    facts = {"structures": len(rows),
             "by_category": {d.code_label("T09", "category", k): v for k, v in Counter(r.values.get("category") for r in rows).items()},
             "details": [r.values.get("details") for r in rows][:40]}
    trows = [[str(i), fmt_km(r.ch_from), r.values.get("side") or "", d.code_label("T09", "category", r.values.get("category")),
              r.values.get("details") or ""] for i, r in enumerate(rows, 1)]
    return facts, ([{"caption": "Roadside and socio-religious structures", "columns": ["Sl. No.", "Chainage (km)", "Side", "Category", "Details"], "rows": trows}] if rows else [])


def _cd_table(d, rows, caption):
    trows = [[str(i), fmt_km(r.ch_from), d.code_label("T10", "cd_type", r.values.get("cd_type")), r.values.get("spans") or "",
              f"{r.values.get('width'):g}" if r.values.get("width") is not None else ""] for i, r in enumerate(rows, 1)]
    return {"caption": caption, "columns": ["Sl. No.", "Chainage (km)", "Type", "Span arrangement", "Total width (m)"], "rows": trows}


def f_cd(d):
    rows = [r for r in d.rows.get("T10", []) if r.values.get("cd_type") not in ("MNB", "MJB")]
    allr = d.rows.get("T10", [])
    facts = {"cd_structures_total": len(allr), "culverts_and_others": len(rows),
             "by_type": {d.code_label("T10", "cd_type", k): v for k, v in Counter(r.values.get("cd_type") for r in allr).items()}}
    return facts, ([_cd_table(d, rows, "Existing culverts and cross-drainage structures")] if rows else [])


def _bridges(code, label):
    def fn(d):
        rows = [r for r in d.rows.get("T10", []) if r.values.get("cd_type") == code]
        facts = {f"{label}_bridges": len(rows), "chainages": [fmt_km(r.ch_from) for r in rows],
                 "span_arrangements": [r.values.get("spans") for r in rows if r.values.get("spans")]}
        return facts, ([_cd_table(d, rows, f"Existing {label} bridges")] if rows else [])
    return fn


def f_grade_sep(d):
    rows = d.rows.get("T11", [])
    facts = {"grade_separated_structures": len(rows),
             "by_type": {d.code_label("T11", "gs_type", k): v for k, v in Counter(r.values.get("gs_type") for r in rows).items()}}
    trows = [[str(i), fmt_km(r.ch_from), d.code_label("T11", "gs_type", r.values.get("gs_type")), r.values.get("spans") or "",
              f"{r.values.get('width'):g}" if r.values.get("width") is not None else ""] for i, r in enumerate(rows, 1)]
    return facts, ([{"caption": "Existing grade-separated structures", "columns": ["Sl. No.", "Chainage (km)", "Type", "Span arrangement", "Total width (m)"], "rows": trows}] if rows else [])


# ---------------- chapter 4 ----------------

def f_team(d):
    rows = d.v("TEAM")
    trows = [[str(i), v.get("name", ""), v.get("position", ""), v.get("qualification") or ""] for i, v in enumerate(rows, 1)]
    return {"team_size": len(rows)}, [{"caption": "Team composition", "columns": ["Sl. No.", "Professional", "Proposed position", "Qualification"], "rows": trows}]


def f_manning(d):
    rows = [v for v in d.v("TEAM") if v.get("key_staff") != "N"]
    trows = [[str(i), v.get("position", ""), v.get("name", ""), f"{v.get('man_months'):g}" if v.get("man_months") is not None else ""] for i, v in enumerate(rows, 1)]
    total = sum(v.get("man_months") or 0 for v in rows)
    trows.append(["", "Total", "", f"{total:g}"])
    return {"key_personnel": len(rows), "total_man_months": total}, [{"caption": "Manning schedule for key personnel", "columns": ["Sl. No.", "Key personnel", "Name", "Man-months"], "rows": trows}]


def f_site_staff(d):
    rows = [v for v in d.v("TEAM") if v.get("at_site") == "Y"]
    trows = [[str(i), v.get("name", ""), v.get("position", "")] for i, v in enumerate(rows, 1)]
    return {"at_site": len(rows)}, ([{"caption": "Key personnel deployed at site", "columns": ["Sl. No.", "Professional", "Position"], "rows": trows}] if rows else [])


def f_mobilisation(d):
    return {"site_office": d.p.site_office, "design_office": d.p.design_office,
            "site_visit": [{"from": dmy(v.get("date_from")), "to": dmy(v.get("date_to"))} for v in d.v("SITEVISIT")],
            "surveys_started": ["Road inventory and condition survey", "Bridge inventory and condition survey",
                                "Pavement and material investigation", "Topographic survey", "Traffic survey"],
            "team_deployed": [f"{v.get('name')} ({v.get('position')})" for v in d.v("TEAM") if v.get("at_site") == "Y"]}, []


def f_programme(d):
    rows = d.v("PROGRAMME")
    start = d.p.start_date
    trows = []
    for i, v in enumerate(rows, 1):
        tgt = (start + timedelta(days=int(v["day"]))).strftime("%d/%m/%Y") if start and v.get("day") is not None else ""
        trows.append([v.get("stage", ""), v.get("activity", ""), str(v.get("copies") or ""), str(v.get("day") if v.get("day") is not None else ""), tgt])
    return {"programme_items": len(rows)}, [{"caption": "Work programme", "columns": ["Stage", "Activity", "No. of copies", "Days from commencement", "Target date"], "rows": trows}]


# ---------------- chapters 6, 7, 9, 10 ----------------

def f_standards_manual(d):
    cfg = (d.p.configuration or "").lower()
    if "6" in cfg or "six" in cfg:
        manual = "IRC:SP:87 (Manual of Specifications and Standards for Six-Laning of Highways)"
    elif "4" in cfg or "four" in cfg:
        manual = "IRC:SP:84 (Manual of Specifications and Standards for Four-Laning of Highways)"
    else:
        manual = "IRC:SP:73 (Manual of Specifications and Standards for Two-Laning of Highways with Paved Shoulder)"
    terrain = km_by(d.rows.get("T05", []), "terrain")
    return {"proposed_configuration": d.p.configuration, "applicable_manual": manual,
            "hill_roads_manual": "IRC:52 (Recommendations about the Alignment Survey and Geometric Design of Hill Roads)" if terrain.get("M") else None,
            "km_mountainous": terrain.get("M", 0)}, []


def f_standards_table(d):
    rows = d.v("STANDARDS")
    if not rows:
        return {}, []
    trows = [[str(i), v.get("parameter", ""), v.get("terrain") or "", v.get("value", ""), v.get("reference", "")] for i, v in enumerate(rows, 1)]
    return {"standards_rows": len(rows)}, [{"caption": "Draft design standards (project specific)", "columns": ["S. No.", "Parameter", "Terrain", "Value", "Reference"], "rows": trows}]


def f_devplans(d):
    rows = d.v("DEVPLANS")
    facts = {"plans": [{"authority": v.get("authority"), "plan": v.get("plan"), "location": v.get("location"), "status": v.get("status"), "impact": v.get("impact")} for v in rows]}
    trows = [[str(i), v.get("authority", ""), v.get("plan", ""), v.get("location") or "", v.get("status") or ""] for i, v in enumerate(rows, 1)]
    return facts, ([{"caption": "Development plans of local bodies", "columns": ["Sl. No.", "Authority", "Plan / work", "Location", "Status"], "rows": trows}] if rows else [])


def f_summary(d):
    f, _ = f_about_road(d)
    f.update(f_site_visit(d)[0])
    return f, []


def f_none(d):
    return {}, []


FACTS = {
    "background": f_background, "geography": f_area({"geography", "climate", "population"}),
    "economy": f_area({"economy", "population"}), "road_network": f_area({"road_network"}),
    "scope_table": f_scope_table, "departments": f_departments, "timeframe": f_timeframe, "agreement": f_agreement,
    "constraints": f_constraints, "site_visit": f_site_visit, "location": f_location, "about_road": f_about_road,
    "land_use": f_land_use, "carriageway": f_carriageway, "pavement": f_pavement, "row": f_row, "terrain": f_terrain,
    "builtup": f_builtup, "h_curves": _curves("H"), "v_curves": _curves("V"), "junctions": f_junctions, "soil": f_soil,
    "utilities": f_utilities, "roadside": f_roadside, "cd": f_cd, "minor_bridges": _bridges("MNB", "minor"),
    "major_bridges": _bridges("MJB", "major"), "grade_sep": f_grade_sep, "team": f_team, "manning": f_manning,
    "site_staff": f_site_staff, "mobilisation": f_mobilisation, "programme": f_programme,
    "standards_manual": f_standards_manual, "standards_table": f_standards_table, "devplans": f_devplans,
    "summary": f_summary, "none": f_none, "basics": lambda d: (project_basics(d), []),
}


def programme_from_stages(db: Session, project: Project):
    """Default work programme rows from the stage due days (MoRTH RFP Enclosure III)."""
    copies = {1: 3, 2: 4, 3: 4, 4: 4, 5: 4, 6: 4}
    out = [{"stage": "0", "activity": "Monthly Progress Report", "copies": 3, "day": None}]
    for st in db.query(Stage).order_by(Stage.no).all():
        if st.no == 0:
            continue
        if st.draft_day:
            out.append({"stage": str(st.no), "activity": f"Draft {st.name}", "copies": copies.get(st.no, 4), "day": st.draft_day})
        if st.final_day:
            out.append({"stage": str(st.no), "activity": f"Final {st.name}", "copies": copies.get(st.no, 4), "day": st.final_day})
    return out
