"""Facts functions for the stage 2-8 reports and the Monthly Progress Report.

Same contract as facts.py: each function takes a ProjectData and returns (facts, tables).
Code computes every number here (traffic projection, lane requirement, land totals, award and
possession percentages, cost totals, progress counts); the model only writes words around them,
and the validator refuses any number that is not in these facts.
"""
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from functools import lru_cache

import yaml

from ..config import SPECS_DIR
from .facts import FACTS, ProjectData, dmy, km_by, project_basics, r2
from .forms import FORMS, fmt_km


def label(form, col, code):
    for c in FORMS[form]["columns"]:
        if c["key"] == col:
            return c.get("codes", {}).get(code, code or "")
    return code or ""


def num(v, nd=2):
    """Plain number text for tables: 12.0 -> '12', 12.345 -> '12.35'."""
    if v is None or v == "":
        return ""
    v = round(float(v), nd)
    return f"{v:g}" if abs(v) < 1e15 else str(v)


def ssum(values, nd=3):
    return round(sum(float(v) for v in values if v is not None), nd)


def table(caption, columns, rows):
    return {"caption": caption, "columns": columns, "rows": rows}


@lru_cache
def capacity_spec():
    return yaml.safe_load((SPECS_DIR / "capacity.yaml").read_text(encoding="utf-8"))


@lru_cache
def checklists():
    p = SPECS_DIR / "rfp_checklists.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def terrain_key(d: ProjectData):
    t = km_by(d.rows.get("T05", []), "terrain")
    tot = sum(t.values())
    return "M" if tot and t.get("M", 0) > tot / 2 else "P"


def config_key(text):
    s = (text or "").lower()
    if "6" in s or "six" in s:
        return "6L"
    if "4" in s or "four" in s:
        return "4L"
    if "paved" in s:
        return "2LPS"
    if "intermediate" in s:
        return "IL"
    if "2" in s or "two" in s:
        return "2L"
    return None


# ---------------- traffic ----------------

def growth_rows(d):
    return sorted([v for v in d.v("GROWTH") if v.get("year_from") and v.get("year_to") and v.get("rate") is not None],
                  key=lambda v: v["year_from"])


def project_aadt(aadt, rows, base_year, year):
    x = float(aadt)
    for y in range(base_year, year):
        r = next((g["rate"] for g in rows if g["year_from"] <= y < g["year_to"]), rows[-1]["rate"] if rows else 0)
        x *= 1 + r / 100.0
    return round(x)


def stations(d):
    out = []
    for r in d.rows.get("TRAFFIC", []):
        v = r.values
        aadt = v.get("aadt_pcu") or (round(v["adt_pcu"] * (v.get("sf") or 1)) if v.get("adt_pcu") is not None else None)
        out.append({"station": v.get("station"), "chainage": fmt_km(r.ch_from), "aadt_pcu": aadt, "adt_veh": v.get("adt_veh"),
                    "adt_pcu": v.get("adt_pcu"), "sf": v.get("sf"), "cv_pct": v.get("cv_pct"), "date": dmy(v.get("date_from")), "days": v.get("days")})
    return out


def f_traffic_counts(d):
    st = stations(d)
    rows = [[str(i), s["station"] or "", s["chainage"], s["date"] or "", num(s["days"]), num(s["adt_veh"], 0), num(s["adt_pcu"], 0),
             num(s["sf"]) or "1", num(s["aadt_pcu"], 0), num(s["cv_pct"], 1)] for i, s in enumerate(st, 1)]
    aadts = [s["aadt_pcu"] for s in st if s["aadt_pcu"] is not None]
    facts = {"count_stations": len(st),
             "stations": [{k: s[k] for k in ("station", "chainage", "date", "days", "adt_veh", "adt_pcu", "sf", "aadt_pcu", "cv_pct")} for s in st],
             "highest_aadt_pcu": max(aadts) if aadts else None, "lowest_aadt_pcu": min(aadts) if aadts else None}
    return facts, ([table("Classified traffic volume count: summary", ["Sl. No.", "Station", "Chainage", "Count started", "Days",
                                                                       "ADT (vehicles)", "ADT (PCU)", "Seasonal factor", "AADT (PCU)", "CV (%)"], rows)] if rows else [])


def traffic_projection(d):
    g = growth_rows(d)
    st = [s for s in stations(d) if s["aadt_pcu"] is not None]
    if not g or not st:
        return None
    base = g[0]["year_from"]
    horizon = max(x["year_to"] for x in g)
    years = list(range(base, horizon + 1, 5))
    if years[-1] != horizon:
        years.append(horizon)
    proj = {s["station"]: {y: project_aadt(s["aadt_pcu"], g, base, y) for y in years} for s in st}
    return {"base": base, "horizon": horizon, "years": years, "proj": proj, "growth": g, "stations": st}


def f_growth(d):
    g = growth_rows(d)
    rows = [[f"{v['year_from']} to {v['year_to']}", num(v["rate"]), v.get("basis") or ""] for v in g]
    return ({"growth_rates": [{"from_year": v["year_from"], "to_year": v["year_to"], "rate_pct": v["rate"], "basis": v.get("basis")} for v in g]},
            [table("Adopted traffic growth rates", ["Period", "Growth rate (% per year)", "Basis"], rows)] if rows else [])


def f_traffic_projection(d):
    P = traffic_projection(d)
    if not P:
        return {"projection_available": False}, []
    rows = [[str(y)] + [num(P["proj"][s["station"]][y], 0) for s in P["stations"]] for y in P["years"]]
    facts = {"base_year": P["base"], "horizon_year": P["horizon"],
             "projected_aadt_pcu": {s["station"]: {str(y): P["proj"][s["station"]][y] for y in P["years"]} for s in P["stations"]}}
    return facts, [table("Projected traffic (AADT in PCU)", ["Year"] + [s["station"] for s in P["stations"]], rows)]


def f_capacity(d):
    P = traffic_projection(d)
    spec = capacity_spec()
    terr = terrain_key(d)
    cfgs = spec["configurations"]
    dsv_rows = [[c["name"], num(c["dsv"][terr], 0), c["reference"]] for c in cfgs]
    tables = [table(f"Design service volumes adopted (LOS {spec['los']}, {'plain / rolling' if terr == 'P' else 'mountainous / steep'} terrain)",
                    ["Configuration", "Design service volume (PCU/day)", "Reference"], dsv_rows)]
    facts = {"terrain_for_capacity": "plain / rolling" if terr == "P" else "mountainous / steep", "level_of_service": spec["los"],
             "design_service_volumes_pcu": {c["name"]: c["dsv"][terr] for c in cfgs}, "proposed_configuration": d.p.configuration}
    if not P:
        return facts, tables
    prop = config_key(d.p.configuration)
    prop_dsv = next((c["dsv"][terr] for c in cfgs if c["key"] == prop), None)
    need = []
    for s in P["stations"]:
        h = P["proj"][s["station"]][P["horizon"]]
        req = next((c["name"] for c in cfgs if c["dsv"][terr] >= h), "more than six lanes")
        yr = None
        if prop_dsv:
            yr = next((y for y in range(P["base"], P["horizon"] + 1) if project_aadt(s["aadt_pcu"], P["growth"], P["base"], y) > prop_dsv), None)
        need.append({"station": s["station"], "horizon_aadt_pcu": h, "configuration_needed_at_horizon": req,
                     "year_proposed_configuration_reaches_capacity": yr})
    facts.update({"horizon_year": P["horizon"], "proposed_configuration_dsv_pcu": prop_dsv, "lane_requirement": need})
    tables.append(table(f"Lane requirement at the horizon year {P['horizon']}", ["Station", f"AADT {P['horizon']} (PCU)", "Configuration needed",
                                                                                  "Proposed configuration reaches capacity in"],
                        [[n["station"], num(n["horizon_aadt_pcu"], 0), n["configuration_needed_at_horizon"],
                          str(n["year_proposed_configuration_reaches_capacity"] or f"beyond {P['horizon']}")] for n in need]))
    return facts, tables


def f_axle(d):
    rows = d.v("AXLE")
    if not rows:
        return {}, []
    shares = [v for v in rows if v.get("share")]
    weighted = round(sum(v["vdf"] * v["share"] for v in shares) / sum(v["share"] for v in shares), 2) if shares else None
    trows = [[label("AXLE", "vclass", v["vclass"]), label("AXLE", "direction", v.get("direction")), num(v["vdf"]), num(v.get("share"), 1), num(v.get("samples"), 0)]
             for v in rows]
    return ({"vdf_by_class": [{"class": label("AXLE", "vclass", v["vclass"]), "direction": v.get("direction"), "vdf": v["vdf"], "share_pct": v.get("share")} for v in rows],
             "weighted_vdf": weighted},
            [table("Vehicle damage factors from the axle load survey", ["Vehicle class", "Direction", "VDF", "Share of CV (%)", "Vehicles weighed"], trows)])


def f_pavement_design(d):
    rs = d.rows.get("PAVDESIGN", [])
    if not rs:
        return {}, []
    trows = [[fmt_km(r.ch_from), fmt_km(r.ch_to), label("PAVDESIGN", "pav_type", r.values.get("pav_type")), num(r.values.get("msa"), 1),
              num(r.values.get("cbr"), 1), r.values.get("layers") or "", num(r.values.get("total_mm"), 0), r.values.get("reference") or ""] for r in rs]
    msa = [r.values["msa"] for r in rs if r.values.get("msa") is not None]
    cbr = [r.values["cbr"] for r in rs if r.values.get("cbr") is not None]
    facts = {"design_sections": len(rs),
             "sections": [{"from": fmt_km(r.ch_from), "to": fmt_km(r.ch_to), "treatment": label("PAVDESIGN", "pav_type", r.values.get("pav_type")),
                           "design_period_years": r.values.get("design_years"), "msa": r.values.get("msa"), "cbr_pct": r.values.get("cbr"),
                           "layers": r.values.get("layers"), "total_mm": r.values.get("total_mm"), "code": r.values.get("reference")} for r in rs],
             "msa_min": min(msa) if msa else None, "msa_max": max(msa) if msa else None,
             "cbr_min": min(cbr) if cbr else None, "cbr_max": max(cbr) if cbr else None,
             "km_by_treatment": {label("PAVDESIGN", "pav_type", k): v for k, v in km_by(rs, "pav_type").items()}}
    return facts, [table("Adopted pavement composition", ["From", "To", "Treatment", "Design msa", "CBR (%)", "Layers (mm)", "Total (mm)", "Code"], trows)]


def f_material(d):
    rows = d.v("MATERIAL")
    if not rows:
        return {}, []
    trows = [[label("MATERIAL", "material", v["material"]), v.get("source") or "", num(v.get("lead_km"), 1), v.get("test") or "",
              v.get("result") or "", v.get("spec") or "", label("MATERIAL", "complies", v.get("complies"))] for v in rows]
    return ({"sources": [{"material": label("MATERIAL", "material", v["material"]), "source": v.get("source"), "lead_km": v.get("lead_km"),
                          "test": v.get("test"), "result": v.get("result"), "specification": v.get("spec"), "complies": v.get("complies")} for v in rows],
             "not_complying": sum(1 for v in rows if v.get("complies") == "N")},
            [table("Material sources and test results", ["Material", "Source", "Lead (km)", "Test", "Result", "Specification", "Complies"], trows)])


# ---------------- alignment, ROW, cross-sections, structures ----------------

def f_alignment_options(d):
    rows = d.v("ALIGNOPT")
    if not rows:
        return {}, []
    keys = [("length_km", "Length (km)", 3), ("new_km", "Greenfield length (km)", 3), ("la_ha", "Land to acquire (ha)", 2),
            ("forest_ha", "Forest land (ha)", 2), ("structures", "Structures affected (nos)", 0), ("major_bridges", "Major bridges (nos)", 0),
            ("cost_cr", "Civil cost (Rs crore)", 2)]
    trows = [[lbl] + [num(v.get(k), nd) for v in rows] for k, lbl, nd in keys if any(v.get(k) is not None for v in rows)]
    trows.append(["Recommended"] + [label("ALIGNOPT", "recommended", v.get("recommended")) or "No" for v in rows])
    rec = next((v for v in rows if v.get("recommended") == "Y"), None)
    costed = [v for v in rows if v.get("cost_cr") is not None]
    facts = {"options_studied": len(rows),
             "options": [{"option": v["option"], "description": v.get("description"), **{k: v.get(k) for k, _, _ in keys}, "remark": v.get("remark")} for v in rows],
             "recommended_option": rec["option"] if rec else None,
             "shortest_option": min(rows, key=lambda v: v.get("length_km") or 1e9)["option"],
             "lowest_cost_option": min(costed, key=lambda v: v["cost_cr"])["option"] if costed else None}
    if rec and costed and rec.get("cost_cr") is not None:
        low = min(v["cost_cr"] for v in costed)
        facts["recommended_cost_above_lowest_cr"] = round(rec["cost_cr"] - low, 2)
    return facts, [table("Comparison of alignment options", ["Parameter"] + [v["option"] for v in rows], trows)]


def f_prow(d):
    rs = d.rows.get("PROW", [])
    if not rs:
        return {}, []
    trows, extra, new = [], 0.0, 0.0
    for r in rs:
        v = r.values
        ln = abs((r.ch_to or 0) - (r.ch_from or 0))
        add = None
        if v.get("widening") == "NEW":
            add = v["proposed_row"] * ln / 10.0
            new += add
        elif v.get("existing_row") is not None:
            add = max(0.0, v["proposed_row"] - v["existing_row"]) * ln / 10.0
            extra += add
        trows.append([fmt_km(r.ch_from), fmt_km(r.ch_to), num(ln, 3), num(v.get("existing_row"), 1), num(v["proposed_row"], 1),
                      label("PROW", "widening", v.get("widening")), num(add, 2)])
    prow = [r.values["proposed_row"] for r in rs]
    facts = {"km_by_widening": {label("PROW", "widening", k): v for k, v in km_by(rs, "widening").items()},
             "proposed_row_min_m": min(prow), "proposed_row_max_m": max(prow),
             "approx_additional_land_on_existing_road_ha": round(extra, 2), "approx_land_for_new_alignment_ha": round(new, 2),
             "approx_land_total_ha": round(extra + new, 2)}
    return facts, [table("Existing and proposed right of way", ["From", "To", "Length (km)", "Existing ROW (m)", "Proposed ROW (m)",
                                                                "Widening", "Approx. land (ha)"], trows)]


def f_tcs(d):
    rs = d.rows.get("TCS", [])
    if not rs:
        return {}, []
    trows = [[fmt_km(r.ch_from), fmt_km(r.ch_to), num(abs(r.ch_to - r.ch_from), 3), r.values.get("tcs") or "", r.values.get("description") or "",
              r.values.get("carriageway") or ""] for r in rs]
    return ({"typical_cross_sections": sorted({r.values.get("tcs") for r in rs}), "km_by_tcs": km_by(rs, "tcs"),
             "descriptions": {r.values.get("tcs"): r.values.get("description") for r in rs}},
            [table("Typical cross-sections adopted", ["From", "To", "Length (km)", "TCS", "Description", "Carriageway"], trows)])


def f_prop_structures(d):
    rs = d.rows.get("PROPSTRUCT", [])
    if not rs:
        return {}, []
    cnt = Counter((r.values.get("str_type"), r.values.get("proposal")) for r in rs)
    types = sorted({t for t, _ in cnt}, key=list(FORMS["PROPSTRUCT"]["columns"][0]["codes"]).index)
    props = list(FORMS["PROPSTRUCT"]["columns"][1]["codes"])
    used = [p for p in props if any(cnt.get((t, p)) for t in types)]
    srows = [[label("PROPSTRUCT", "str_type", t)] + [str(cnt.get((t, p), 0)) for p in used] + [str(sum(cnt.get((t, p), 0) for p in used))] for t in types]
    srows.append(["Total"] + [str(sum(cnt.get((t, p), 0) for t in types)) for p in used] + [str(len(rs))])
    detail = [[str(i), fmt_km(r.ch_from), label("PROPSTRUCT", "str_type", r.values.get("str_type")), label("PROPSTRUCT", "proposal", r.values.get("proposal")),
               r.values.get("spans") or "", num(r.values.get("width"), 2), r.values.get("remark") or ""] for i, r in enumerate(rs, 1)]
    facts = {"structures_total": len(rs),
             "by_type_and_proposal": {f"{label('PROPSTRUCT', 'str_type', t)}: {label('PROPSTRUCT', 'proposal', p)}": n for (t, p), n in cnt.items()},
             "by_type": {label("PROPSTRUCT", "str_type", k): v for k, v in Counter(r.values.get("str_type") for r in rs).items()}}
    return facts, [table("Summary of proposed structures", ["Type"] + [label("PROPSTRUCT", "proposal", p) for p in used] + ["Total"], srows),
                   table("List of proposed structures", ["Sl. No.", "Design chainage", "Type", "Proposal", "Span arrangement", "Width (m)", "Remark"], detail)]


def f_facilities(d):
    rs = d.rows.get("FACILITY", [])
    if not rs:
        return {}, []
    trows = [[str(i), fmt_km(r.ch_from), label("FACILITY", "kind", r.values.get("kind")), label("FACILITY", "side", r.values.get("side")),
              r.values.get("details") or ""] for i, r in enumerate(rs, 1)]
    return ({"facilities_total": len(rs), "by_kind": {label("FACILITY", "kind", k): v for k, v in Counter(r.values.get("kind") for r in rs).items()}},
            [table("Proposed project facilities", ["Sl. No.", "Chainage", "Facility", "Side", "Details"], trows)])


# ---------------- cost and economics ----------------

def f_cost(estimate):
    def fn(d):
        rows = [v for v in d.v("COST") if v.get("estimate") == estimate]
        if not rows:
            return {}, []
        tot = round(sum(v["amount_cr"] for v in rows), 2)
        civil = round(sum(v["amount_cr"] for v in rows if v.get("head") == "CIVIL"), 2)
        trows = [[str(i), label("COST", "head", v["head"]), v.get("description") or "", num(v["amount_cr"], 2)] for i, v in enumerate(rows, 1)]
        trows.append(["", "Total project cost", "", num(tot, 2)])
        facts = {"estimate_stage": "feasibility stage estimate" if estimate == "FS" else "detailed project report estimate",
                 "heads": [{"head": label("COST", "head", v["head"]), "description": v.get("description"), "amount_cr": v["amount_cr"]} for v in rows],
                 "total_project_cost_cr": tot, "civil_cost_cr": civil, "length_km": r2(d.length, 3)}
        if d.length:
            facts["total_cost_per_km_cr"] = round(tot / d.length, 2)
            facts["civil_cost_per_km_cr"] = round(civil / d.length, 2)
        return facts, [table(f"Abstract of cost ({label('COST', 'estimate', estimate)} estimate, Rs crore)", ["Sl. No.", "Head", "Description", "Amount (Rs crore)"], trows)]
    return fn


def f_econ(d):
    rows = d.v("ECON")
    if not rows:
        return {}, []
    trows = [[v["scenario"], num(v.get("eirr"), 2), num(v.get("firr"), 2), num(v.get("npv_cr"), 2), num(v.get("bc_ratio"), 2), v.get("remark") or ""] for v in rows]
    return ({"scenarios": [{k: v.get(k) for k in ("scenario", "eirr", "firr", "npv_cr", "bc_ratio", "remark")} for v in rows],
             "eirr_hurdle_pct": 12, "scenarios_meeting_hurdle": [v["scenario"] for v in rows if (v.get("eirr") or 0) >= 12]},
            [table("Results of the economic and financial analysis", ["Scenario", "EIRR (%)", "FIRR (%)", "ENPV (Rs crore)", "B/C ratio", "Remark"], trows)])


# ---------------- land acquisition ----------------

def la_rows(d):
    return d.v("LAVILLAGE")


def area(v):
    return sum(v.get(k) or 0 for k in ("govt_ha", "private_ha", "forest_ha"))


def la_totals(rows):
    return {"villages": len(rows), "districts": sorted({v.get("district") for v in rows if v.get("district")}),
            "talukas": sorted({v.get("taluka") for v in rows if v.get("taluka")}),
            "survey_nos": sum(v.get("survey_nos") or 0 for v in rows), "structures_affected": sum(v.get("structures") or 0 for v in rows),
            "govt_ha": ssum(v.get("govt_ha") for v in rows), "private_ha": ssum(v.get("private_ha") for v in rows),
            "forest_ha": ssum(v.get("forest_ha") for v in rows), "total_ha": round(sum(area(v) for v in rows), 3)}


def f_la_schedule(d):
    rows = la_rows(d)
    if not rows:
        return {}, []
    t = la_totals(rows)
    trows = [[str(i), v["village"], v.get("taluka") or "", v.get("district") or "", v.get("stretch") or "", num(v.get("survey_nos"), 0),
              num(v.get("govt_ha"), 4), num(v.get("private_ha"), 4), num(v.get("forest_ha"), 4), num(area(v), 4)] for i, v in enumerate(rows, 1)]
    trows.append(["", "Total", "", "", "", num(t["survey_nos"], 0), num(t["govt_ha"], 4), num(t["private_ha"], 4), num(t["forest_ha"], 4), num(t["total_ha"], 4)])
    return t, [table("Village-wise land to be acquired", ["Sl. No.", "Village", "Taluka", "District", "Stretch", "Survey nos",
                                                          "Govt (ha)", "Private (ha)", "Forest (ha)", "Total (ha)"], trows)]


def f_la_cala(d):
    rows = [v for v in la_rows(d) if v.get("cala")]
    if not rows:
        return {}, []
    g = defaultdict(list)
    for v in rows:
        g[(v["cala"], v.get("district") or "", v.get("taluka") or "")].append(v["village"])
    trows = [[str(i), c, dist, tal, ", ".join(vs)] for i, ((c, dist, tal), vs) in enumerate(g.items(), 1)]
    return {"calas": sorted({v["cala"] for v in rows})}, [table("Competent authorities for land acquisition (CALA)", ["Sl. No.", "CALA", "District", "Taluka", "Villages"], trows)]


def stage_count(rows, key):
    n = sum(1 for v in rows if v.get(key))
    return n


def f_la_notifications(d):
    rows = la_rows(d)
    if not rows:
        return {}, []
    trows = [[str(i), v["village"], dmy(v.get("n3a")) or "", dmy(v.get("n3A")) or "", dmy(v.get("jms")) or "", dmy(v.get("n3D")) or ""]
             for i, v in enumerate(rows, 1)]
    n = len(rows)
    facts = {"villages": n}
    for key, name in (("n3a", "3a"), ("n3A", "3A"), ("jms", "JMS"), ("n3D", "3D")):
        c = stage_count(rows, key)
        facts[f"villages_with_{name}"] = c
        facts[f"villages_without_{name}"] = n - c
        dates = sorted(v[key] for v in rows if v.get(key))
        if dates and dates[0] == dates[-1]:
            facts[f"{name}_published_on"] = dmy(dates[0])
        elif dates:
            facts[f"first_{name}_date"], facts[f"last_{name}_date"] = dmy(dates[0]), dmy(dates[-1])
    t3d = sum(area(v) for v in rows if v.get("n3D"))
    facts["area_covered_by_3D_ha"] = round(t3d, 3)
    tot = sum(area(v) for v in rows)
    facts["area_covered_by_3D_pct"] = round(100 * t3d / tot, 1) if tot else 0
    return facts, [table("Status of notifications by village", ["Sl. No.", "Village", "3a", "3A", "JMS", "3D"], trows)]


def f_la_cost(d):
    rows = [v for v in la_rows(d) if v.get("est_cr") is not None]
    if not rows:
        return {}, []
    tot = round(sum(v["est_cr"] for v in rows), 2)
    trows = [[str(i), v["village"], num(area(v), 4), num(v["est_cr"], 2)] for i, v in enumerate(rows, 1)] + [["", "Total", num(sum(area(v) for v in rows), 4), num(tot, 2)]]
    return ({"estimated_la_cost_cr": tot, "villages_estimated": len(rows)},
            [table("Estimated cost of land acquisition (Rs crore)", ["Sl. No.", "Village", "Area (ha)", "Estimated cost (Rs crore)"], trows)])


def f_la_award(d):
    rows = la_rows(d)
    if not rows:
        return {}, []
    tot_area = sum(area(v) for v in rows)
    aw = [v for v in rows if v.get("award_date")]
    aw_area = sum(area(v) for v in aw)
    award = round(sum(v.get("award_cr") or 0 for v in aw), 2)
    disb = round(sum(v.get("disbursed_cr") or 0 for v in aw), 2)
    trows = [[str(i), v["village"], num(area(v), 4), dmy(v.get("n3A")) or "", dmy(v.get("n3D")) or "", dmy(v.get("award_date")) or "",
              num(v.get("award_cr"), 2), num(v.get("claims"), 0), num(v.get("disbursed_cr"), 2)] for i, v in enumerate(rows, 1)]
    trows.append(["", "Total", num(tot_area, 4), "", "", f"{len(aw)} of {len(rows)}", num(award, 2), num(sum(v.get("claims") or 0 for v in rows), 0), num(disb, 2)])
    facts = {"villages": len(rows), "villages_awarded": len(aw), "villages_pending_award": len(rows) - len(aw),
             "total_area_ha": round(tot_area, 3), "area_awarded_ha": round(aw_area, 3),
             "area_awarded_pct": round(100 * aw_area / tot_area, 1) if tot_area else 0,
             "award_amount_cr": award, "disbursed_cr": disb, "disbursed_pct_of_award": round(100 * disb / award, 1) if award else 0,
             "claims_received": sum(v.get("claims") or 0 for v in rows),
             "pending_villages": [v["village"] for v in rows if not v.get("award_date")],
             "report_type": "final (100%)" if tot_area and aw_area >= tot_area - 1e-6 else ("90% status" if tot_area and aw_area >= 0.9 * tot_area else "interim status")}
    return facts, [table("Village-wise status of award (3G)", ["Sl. No.", "Village", "Area (ha)", "3A", "3D", "Award (3G)", "Award (Rs crore)",
                                                               "Claims (nos)", "Disbursed (Rs crore)"], trows)]


def f_la_possession(d):
    rows = la_rows(d)
    if not rows:
        return {}, []
    tot_area = sum(area(v) for v in rows)
    pos = [v for v in rows if v.get("lpc_date")]
    pos_area = round(sum(v.get("possessed_ha") or area(v) for v in pos), 3)
    trows = [[str(i), v["village"], num(area(v), 4), dmy(v.get("award_date")) or "", dmy(v.get("n3E")) or "", dmy(v.get("lpc_date")) or "",
              num(v.get("possessed_ha"), 4), num(v.get("disbursed_cr"), 2)] for i, v in enumerate(rows, 1)]
    trows.append(["", "Total", num(tot_area, 4), "", "", f"{len(pos)} of {len(rows)}", num(pos_area, 4), num(sum(v.get("disbursed_cr") or 0 for v in rows), 2)])
    facts = {"villages": len(rows), "villages_with_possession_certificate": len(pos), "villages_pending_possession": len(rows) - len(pos),
             "total_area_ha": round(tot_area, 3), "area_in_possession_ha": pos_area,
             "area_in_possession_pct": round(100 * pos_area / tot_area, 1) if tot_area else 0,
             "disbursed_cr": round(sum(v.get("disbursed_cr") or 0 for v in rows), 2),
             "pending_villages": [v["village"] for v in rows if not v.get("lpc_date")],
             "report_type": "final (100%)" if tot_area and pos_area >= tot_area - 1e-6 else ("90% status" if tot_area and pos_area >= 0.9 * tot_area else "interim status")}
    return facts, [table("Village-wise status of land possession", ["Sl. No.", "Village", "Area (ha)", "Award (3G)", "3E notice",
                                                                    "Possession certificate", "In possession (ha)", "Disbursed (Rs crore)"], trows)]


def f_la_issues(d):
    rows = d.v("LAISSUES")
    if not rows:
        return {"issues": []}, []
    trows = [[str(i), v["issue"], v.get("village") or "", v.get("action") or "", v.get("owner") or "", dmy(v.get("target")) or ""] for i, v in enumerate(rows, 1)]
    return ({"issues": [{"issue": v["issue"], "village": v.get("village"), "action": v.get("action"), "with": v.get("owner"), "target": dmy(v.get("target"))} for v in rows]},
            [table("Key issues and next steps", ["Sl. No.", "Issue", "Village", "Action", "With", "Target"], trows)])


# ---------------- utilities, clearances, trees, consultations ----------------

UTIL_GROUPS = {"electrical": ("HT", "LT", "TRF"), "water": ("WS", "SEW"), "telecom_gas": ("OFC", "GAS"), "other": ("ADV", "OTH")}


def f_utilities(group=None):
    def fn(d):
        rs = [r for r in d.rows.get("UTILSHIFT", []) if group is None or r.values.get("utility") in UTIL_GROUPS[group]]
        if not rs:
            return {"utilities_identified": 0}, []
        trows = [[str(i), fmt_km(r.ch_from), fmt_km(r.ch_to), label("UTILSHIFT", "utility", r.values.get("utility")), r.values.get("agency") or "",
                  label("UTILSHIFT", "side", r.values.get("side")), label("UTILSHIFT", "placement", r.values.get("placement")),
                  f"{num(r.values.get('qty'), 2)} {r.values.get('unit') or ''}".strip(), num(r.values.get("estimate_lakh"), 2),
                  label("UTILSHIFT", "status", r.values.get("status"))] for i, r in enumerate(rs, 1)]
        est = round(sum(r.values.get("estimate_lakh") or 0 for r in rs), 2)
        facts = {"utilities_identified": len(rs),
                 "by_type": {label("UTILSHIFT", "utility", k): v for k, v in Counter(r.values.get("utility") for r in rs).items()},
                 "by_status": {label("UTILSHIFT", "status", k): v for k, v in Counter(r.values.get("status") for r in rs).items()},
                 "agencies": sorted({r.values.get("agency") for r in rs if r.values.get("agency")}),
                 "underground": sum(1 for r in rs if r.values.get("placement") == "U"),
                 "shifting_estimate_lakh": est, "shifting_estimate_cr": round(est / 100.0, 2)}
        if group is None:
            ag = defaultdict(lambda: [0, 0.0])
            for r in rs:
                ag[r.values.get("agency")][0] += 1
                ag[r.values.get("agency")][1] += r.values.get("estimate_lakh") or 0
            srows = [[a or "", str(n), num(e, 2)] for a, (n, e) in ag.items()] + [["Total", str(len(rs)), num(est, 2)]]
            return facts, [table("Utility shifting: summary by owning agency", ["Owning agency", "Items", "Estimate (Rs lakh)"], srows),
                           table("Utilities to be shifted", ["Sl. No.", "From", "To", "Utility", "Agency", "Side", "Placement", "Quantity", "Estimate (Rs lakh)", "Status"], trows)]
        return facts, [table("Utilities identified", ["Sl. No.", "From", "To", "Utility", "Agency", "Side", "Placement", "Quantity", "Estimate (Rs lakh)", "Status"], trows)]
    return fn


def clearance_rows(d):
    return d.v("CLEARANCE")


def f_clearances(d):
    rows = clearance_rows(d)
    if not rows:
        return {"clearances_listed": 0}, []
    trows = [[str(i), label("CLEARANCE", "kind", v["kind"]), label("CLEARANCE", "required", v["required"]), v.get("authority") or "",
              v.get("extent") or "", dmy(v.get("applied_date")) or "", label("CLEARANCE", "status", v.get("status")), dmy(v.get("approved_date")) or "",
              v.get("next_step") or ""] for i, v in enumerate(rows, 1)]
    req = [v for v in rows if v.get("required") == "Y"]
    return ({"clearances_listed": len(rows), "required": [label("CLEARANCE", "kind", v["kind"]) for v in req],
             "not_required": [label("CLEARANCE", "kind", v["kind"]) for v in rows if v.get("required") == "N"],
             "approved": [label("CLEARANCE", "kind", v["kind"]) for v in req if v.get("status") == "APP"],
             "pending": [label("CLEARANCE", "kind", v["kind"]) for v in req if v.get("status") != "APP"]},
            [table("Clearances required and their status", ["Sl. No.", "Clearance", "Required", "Authority", "Extent / reason", "Proposal submitted",
                                                           "Status", "Approved on", "Next step"], trows)])


def f_clearance(kind):
    def fn(d):
        rows = [v for v in clearance_rows(d) if v.get("kind") == kind]
        if not rows:
            return {}, []
        return {"clearance": label("CLEARANCE", "kind", kind), "recorded": True,
                "entries": [{"required": v.get("required") == "Y", "authority": v.get("authority"), "extent_or_reason": v.get("extent"),
                             "area_ha": v.get("area_ha"), "proposal_submitted": dmy(v.get("applied_date")),
                             "status": label("CLEARANCE", "status", v.get("status")), "approved_on": dmy(v.get("approved_date")),
                             "next_step": v.get("next_step")} for v in rows]}, []
    return fn


def f_trees(d):
    rs = d.rows.get("TREES", [])
    if not rs:
        return {"trees_recorded": False}, []
    trows = [[fmt_km(r.ch_from), fmt_km(r.ch_to), r.values.get("girth") or "", r.values.get("species") or "", num(r.values.get("nos"), 0),
              num(r.values.get("value_lakh"), 2)] for r in rs]
    n = sum(r.values.get("nos") or 0 for r in rs)
    val = round(sum(r.values.get("value_lakh") or 0 for r in rs), 2)
    trows.append(["", "", "Total", "", num(n, 0), num(val, 2)])
    return ({"trees_recorded": True, "trees_to_fell": n, "tree_value_lakh": val,
             "by_girth": {k: sum(r.values.get("nos") or 0 for r in rs if r.values.get("girth") == k) for k in {r.values.get("girth") for r in rs}}},
            [table("Trees to be felled", ["From", "To", "Girth class", "Species", "Number", "Value (Rs lakh)"], trows)])


def f_consult(kinds=None):
    def fn(d):
        rows = [v for v in d.v("CONSULT") if kinds is None or v.get("with_whom") in kinds]
        if not rows:
            return {"consultations": 0}, []
        rows.sort(key=lambda v: v.get("date") or "")
        trows = [[str(i), dmy(v.get("date")) or "", label("CONSULT", "with_whom", v.get("with_whom")), v.get("place") or "", v.get("attendees") or "",
                  v.get("points") or ""] for i, v in enumerate(rows, 1)]
        return ({"consultations": len(rows), "meetings": [{"date": dmy(v.get("date")), "with": label("CONSULT", "with_whom", v.get("with_whom")),
                                                            "place": v.get("place"), "attendees": v.get("attendees"), "outcome": v.get("points")} for v in rows]},
                [table("Consultations held", ["Sl. No.", "Date", "With", "Place", "Attendees", "Points raised / outcome"], trows)])
    return fn


# ---------------- combined facts for summaries ----------------

def merged(*fns):
    def fn(d):
        out = {}
        for f in fns:
            facts, _ = f(d)
            out.update({k: v for k, v in facts.items() if v not in (None, [], {})})
        return out, []
    return fn


def f_checklist(stage):
    def fn(d):
        items = checklists().get(str(stage), [])
        if not items:
            return {}, []
        rows = [[part, no, item, "", "", ""] for part, no, item in items]
        return {"checklist_items": len(items)}, [table(f"Checklist as per the RFP for Stage {stage} (to be completed by the reviewer)",
                                                       ["Part", "S. No.", "Section of the report", "YES/NO/NA", "Details / reference", "Remarks"], rows)]
    return fn


def f_report_general(d):
    """General details table that opens the RFP checklist."""
    p = d.p
    gen = [["Name of work", p.name or ""], ["Road number", p.road_no or ""], ["Client", p.client or ""],
           ["Length (km)", f"{p.length_km:.3f}" if p.length_km is not None else ""], ["Configuration", p.configuration or ""], ["Mode", p.mode or ""]]
    return project_basics(d), [table("General details", ["Item", "Details"], gen)]


# ---------------- Monthly Progress Report ----------------

def mpr_period(today=None):
    """The MPR is due by the 5th/10th of the following month: before the 16th it covers last month."""
    t = today or date.today()
    if t.day < 16:
        last = t.replace(day=1) - timedelta(days=1)
        return last.replace(day=1), last
    nxt = (t.replace(day=28) + timedelta(days=4)).replace(day=1)
    return t.replace(day=1), nxt - timedelta(days=1)


def f_mpr(d, today=None):
    start, end = mpr_period(today)
    acts = [a for a in d.activities if a.scope in ("in_scope", "added", "excess") and a.status != "na"]
    done = [a for a in acts if a.status == "submitted"]
    overdue = [a for a in acts if a.due_date and a.due_date <= end and a.status != "submitted"]
    in_month = [a for a in done if a.submitted_date and start <= a.submitted_date <= end]
    upcoming = [a for a in acts if a.due_date and end < a.due_date <= end + timedelta(days=31) and a.status != "submitted"]
    st = d.p.start_date
    facts = {**project_basics(d), "period": f"{start.strftime('%B %Y')}", "period_from": start.strftime("%d/%m/%Y"), "period_to": end.strftime("%d/%m/%Y"),
             "activities_in_scope": len(acts), "activities_completed": len(done), "progress_pct": round(100 * len(done) / len(acts), 1) if acts else 0,
             "completed_this_month": len(in_month), "overdue": len(overdue), "due_next_month": len(upcoming)}
    if st:
        facts["date_of_commencement"] = st.strftime("%d/%m/%Y")
        facts["days_elapsed_at_period_end"] = (end - st).days
        if d.p.duration_days:
            facts["time_elapsed_pct"] = round(100 * (end - st).days / d.p.duration_days, 1)
    return facts, {"done": in_month, "overdue": overdue, "upcoming": upcoming, "acts": acts}


def f_mpr_summary(d):
    facts, _ = f_mpr(d)
    return facts, []


def f_mpr_stages(d):
    facts, x = f_mpr(d)
    rows = []
    for no in sorted(d.stages):
        acts = [a for a in x["acts"] if a.stage_no == no]
        if not acts:
            continue
        sub = sum(1 for a in acts if a.status == "submitted")
        prog = sum(1 for a in acts if a.status in ("in_progress", "review", "compliance"))
        od = sum(1 for a in x["overdue"] if a.stage_no == no)
        rows.append([str(no), d.stages[no].name, str(len(acts)), str(sub), str(prog), str(od), f"{round(100 * sub / len(acts))}%"])
    return {"stages_with_activities": len(rows)}, [table("Stage-wise progress", ["Stage", "Description", "Activities", "Completed", "In progress", "Overdue", "Completed (%)"], rows)]


def _act_rows(acts, with_due=True):
    return [[a.code, a.name, a.role_code or "", dmy(a.due_date.isoformat()) if a.due_date else "", a.pending_with or a.remark or ""] for a in acts]


def f_mpr_done(d):
    facts, x = f_mpr(d)
    rows = [[a.code, a.name, a.role_code or "", dmy(a.submitted_date.isoformat()) if a.submitted_date else ""] for a in x["done"]]
    return ({"completed_this_month": [f"{a.code} {a.name}" for a in x["done"]]},
            [table(f"Activities completed in {facts['period']}", ["Code", "Activity", "Role", "Completed on"], rows)] if rows else [])


def f_mpr_overdue(d):
    facts, x = f_mpr(d)
    rows = _act_rows(x["overdue"])
    return ({"overdue_activities": [{"activity": f"{a.code} {a.name}", "due": dmy(a.due_date.isoformat()), "pending_with": a.pending_with or None} for a in x["overdue"]]},
            [table("Activities overdue at the end of the period", ["Code", "Activity", "Role", "Due", "Pending with / remark"], rows)] if rows else [])


def f_mpr_upcoming(d):
    facts, x = f_mpr(d)
    rows = _act_rows(x["upcoming"])
    return ({"due_next_month": [f"{a.code} {a.name}" for a in x["upcoming"]]},
            [table("Activities planned for the next month", ["Code", "Activity", "Role", "Due", "Pending with / remark"], rows)] if rows else [])


def f_mpr_reports(d):
    from ..models import Report
    reps = d.db.query(Report).filter(Report.project_id == d.p.id, Report.status.in_(["submitted", "client_comments", "final"])).order_by(Report.letter_date).all()
    from .reports_registry import report_title
    rows = [[report_title(r.report_type), r.revision, r.letter_no or "", dmy(r.letter_date.isoformat()) if r.letter_date else ""] for r in reps]
    return ({"reports_submitted": len(rows)}, [table("Reports submitted to date", ["Report", "Revision", "Letter no.", "Date"], rows)] if rows else [])


def f_mpr_team(d):
    rows = d.v("TEAM")
    trows = [[str(i), v.get("position", ""), v.get("name", ""), label("TEAM", "at_site", v.get("at_site"))] for i, v in enumerate(rows, 1)]
    return {"team_size": len(rows)}, ([table("Key personnel deployed", ["Sl. No.", "Position", "Name", "At site"], trows)] if trows else [])


# ---------------- Technical Schedules ----------------

def f_schedule_a(d):
    f1, t1 = f_prow(d)
    f2, t2 = f_la_schedule(d)
    p = d.p
    site = [["Name of work", p.name or ""], ["Road number", p.road_no or ""], ["Start point", f"{p.start_point or ''} ({fmt_km(p.start_ch)})"],
            ["End point", f"{p.end_point or ''} ({fmt_km(p.end_ch)})"], ["Length (km)", f"{p.length_km:.3f}" if p.length_km is not None else ""],
            ["State / districts", f"{p.state or ''} / {p.districts or ''}"]]
    return {**project_basics(d), **f1, **{k: v for k, v in f2.items() if k in ("villages", "total_ha")}}, [table("Site of the project", ["Item", "Details"], site)] + t1 + t2[:1]


FACTS.update({
    "traffic_counts": f_traffic_counts, "growth": f_growth, "traffic_projection": f_traffic_projection, "capacity": f_capacity,
    "axle": f_axle, "pavement_design": f_pavement_design, "material": f_material,
    "alignment_options": f_alignment_options, "prow": f_prow, "tcs": f_tcs, "prop_structures": f_prop_structures, "facilities": f_facilities,
    "cost_fs": f_cost("FS"), "cost_dpr": f_cost("DPR"), "econ": f_econ,
    "la_schedule": f_la_schedule, "la_cala": f_la_cala, "la_notifications": f_la_notifications, "la_cost": f_la_cost,
    "la_award": f_la_award, "la_possession": f_la_possession, "la_issues": f_la_issues,
    "utilities": f_utilities(), "util_electrical": f_utilities("electrical"), "util_water": f_utilities("water"),
    "util_telecom_gas": f_utilities("telecom_gas"), "util_other": f_utilities("other"),
    "clearances": f_clearances, "trees": f_trees,
    "consult_ap": f_consult({"AP", "PUBLIC"}), "consult_ngo": f_consult({"NGO"}), "consult_govt": f_consult({"GOVT", "UTIL", "FOREST", "RAIL"}),
    "consult_all": f_consult(),
    "report_general": f_report_general,
    "mpr_summary": f_mpr_summary, "mpr_stages": f_mpr_stages, "mpr_done": f_mpr_done, "mpr_overdue": f_mpr_overdue,
    "mpr_upcoming": f_mpr_upcoming, "mpr_reports": f_mpr_reports, "mpr_team": f_mpr_team,
    "schedule_a": f_schedule_a,
})
for _k in ("ENV", "FOREST", "WILDLIFE", "CRZ", "RAILWAY", "IRRIGATION", "ARCH", "NH", "OTH", "TREE"):
    FACTS[f"clearance_{_k.lower()}"] = f_clearance(_k)
for _s in range(1, 9):
    FACTS[f"checklist_{_s}"] = f_checklist(_s)

# facts for summary sections (executive summary, conclusions)
FACTS["fs_summary"] = merged(lambda d: (project_basics(d), []), f_traffic_counts, f_capacity, f_alignment_options, f_pavement_design, f_cost("FS"), f_econ)
FACTS["dpr_summary"] = merged(lambda d: (project_basics(d), []), f_traffic_counts, f_capacity, f_pavement_design, f_prop_structures, f_facilities,
                              f_la_schedule, f_utilities(), f_clearances, f_cost("DPR"), f_econ)
FACTS["align_summary"] = merged(lambda d: (project_basics(d), []), f_traffic_counts, f_capacity, f_alignment_options, f_prow)
FACTS["la1_summary"] = merged(lambda d: (project_basics(d), []), f_prow, f_la_schedule, f_la_notifications, f_la_cost, f_utilities(), f_clearances, f_trees)
FACTS["la2_summary"] = merged(lambda d: (project_basics(d), []), f_la_schedule, f_la_notifications, f_utilities(), f_clearances)
FACTS["award_summary"] = merged(lambda d: (project_basics(d), []), f_la_award, f_la_issues)
FACTS["possession_summary"] = merged(lambda d: (project_basics(d), []), f_la_possession, f_la_award, f_la_issues)
