"""A demo project with SAMPLE reconnaissance data, for learning and testing the whole flow.

    python -m app.demo                (creates "DEMO - Sample road")
    python -m app.demo --stage-data   (adds the stage 2-8 DEMO inputs to an existing demo project)

Every value here is made up. It is labelled DEMO everywhere so nobody mistakes it for a survey.
"""
import random
from datetime import date, timedelta

from .agent.forms import normalise_row
from .db import session_scope
from .models import DataRow, LibraryActivity, Project, ScopeItem, User
from .services import create_activities_from_scope


def rows_for(length=20.0):
    random.seed(7)
    R = {}
    R["SITEVISIT"] = [{"date_from": "2026-12-08", "date_to": "2026-12-10", "members": "Team Leader, Highway Engineer, Bridge Engineer, Survey Engineer (DEMO)",
                       "officials": "Executive Engineer, NH Division (DEMO)", "notes": "Soil along the road is black cotton soil in the first half and murrum in the second half (DEMO)."}]
    R["T01"], R["T03"], R["T02"], R["T04"], R["T05"] = [], [], [], [], []
    ch = 0.0
    while ch < length - 1e-9:
        to = min(length, ch + 2.0)
        w = 7.0 if ch < 12 else 5.5
        R["T01"].append({"ch_from": ch, "ch_to": to, "cw_type": "BT", "cw_width": w, "lanes": "2L" if w >= 7 else "IL", "sh_type": "ES", "sh_width": 1.5})
        R["T04"].append({"ch_from": ch, "ch_to": to, "row_width": 30 if ch < 12 else 24})
        ch = to
    ch = 0.0
    while ch < length - 1e-9:
        to = min(length, ch + 0.5)
        for d in ("INC", "DEC"):
            c = random.choices(["G", "F", "P"], [5, 3, 2])[0]
            R["T03"].append({"ch_from": ch, "ch_to": to, "direction": d, "condition": c})
        ch = to
    for side in ("LHS", "RHS"):
        segs = [(0, 3, "R"), (3, 9, "AG"), (9, 10.5, "C"), (10.5, 16, "AG"), (16, 18, "F"), (18, length, "AG")]
        R["T02"] += [{"ch_from": a, "ch_to": b, "side": side, "land_use": u} for a, b, u in segs]
    R["T05"] = [{"ch_from": 0, "ch_to": 15, "cross_slope": 6}, {"ch_from": 15, "ch_to": length, "cross_slope": 32}]
    R["T06"] = [{"ch_from": 0.2, "ch_to": 2.8, "name": "Sample Town (DEMO)", "side": "BOTH"},
                {"ch_from": 9.1, "ch_to": 10.4, "name": "Village A (DEMO)", "side": "BOTH"}]
    R["T07"] = [{"ch": 0.0, "category": "NH", "jn_type": "T", "side": "LHS", "cross_width": 10, "towards": "Start junction (DEMO)"},
                {"ch": 5.35, "category": "VR", "jn_type": "+", "side": "BOTH", "cross_width": 4, "towards": "Village B (DEMO)"},
                {"ch": 9.8, "category": "MDR", "jn_type": "Y", "side": "RHS", "cross_width": 7, "towards": "Village A (DEMO)"},
                {"ch": 20.0, "category": "SH", "jn_type": "T", "side": "RHS", "cross_width": 7.5, "towards": "End junction (DEMO)"}]
    R["T08"] = [{"ch_from": 0.0, "ch_to": 12.0, "direction": "LHS", "utility": "L"}, {"ch_from": 3.0, "ch_to": 20.0, "direction": "RHS", "utility": "O"},
                {"ch_from": 9.0, "ch_to": 10.5, "direction": "BOTH", "utility": "W"}]
    R["T09"] = [{"ch": 1.2, "side": "LHS", "category": "REL", "details": "Temple (DEMO)"}, {"ch": 2.1, "side": "RHS", "category": "PUB", "details": "Primary school (DEMO)"},
                {"ch": 9.7, "side": "LHS", "category": "WAY", "details": "Fuel station (DEMO)"}]
    R["T10"] = [{"ch": 1.85, "cd_type": "PC", "spans": "1 x 1.2", "width": 12}, {"ch": 4.4, "cd_type": "SB", "spans": "1 x 3.0", "width": 12},
                {"ch": 7.62, "cd_type": "BC", "spans": "2 x 3.0", "width": 12}, {"ch": 11.3, "cd_type": "MNB", "spans": "3 x 10.0", "width": 12},
                {"ch": 13.9, "cd_type": "PC", "spans": "2 x 1.2", "width": 10}, {"ch": 17.25, "cd_type": "MJB", "spans": "6 x 20.0", "width": 12}]
    R["T12"] = [{"ch": 15.8, "kind": "H", "speed": 30, "radius": 60}, {"ch": 16.9, "kind": "H", "speed": 25}, {"ch": 18.4, "kind": "V", "speed": 40}]
    R["TEAM"] = [{"name": "Team Leader (DEMO)", "position": "Team Leader cum Senior Highway Engineer", "qualification": "M.E. (Transportation)", "man_months": 6, "key_staff": "Y", "at_site": "Y"},
                 {"name": "Highway Engineer (DEMO)", "position": "Highway cum Pavement Engineer", "qualification": "B.E. (Civil)", "man_months": 5, "key_staff": "Y", "at_site": "Y"},
                 {"name": "Bridge Engineer (DEMO)", "position": "Senior Bridge Engineer", "qualification": "M.E. (Structures)", "man_months": 4, "key_staff": "Y", "at_site": "N"},
                 {"name": "Traffic Expert (DEMO)", "position": "Traffic cum Safety Expert", "qualification": "M.Plan", "man_months": 3, "key_staff": "Y", "at_site": "N"}]
    R["DEPARTMENTS"] = [{"sub_stage": "Inception, Feasibility and DPR", "department": "Regional Officer, MoRTH (DEMO)"},
                        {"sub_stage": "LA and clearances", "department": "Competent Authority for Land Acquisition (DEMO)"}]
    R["AREA"] = [{"topic": "geography", "text": "DEMO: the project area is a coastal plain with rolling hills in the east.", "source": "DEMO sample text", "confirmed": True}]
    R.update(stage_rows(length))
    return R


def stage_rows(length=20.0):
    """DEMO inputs for the stage 2-8 reports (traffic, design, cost, land, utilities, clearances)."""
    R = {}
    R["TRAFFIC"] = [{"ch": 4.5, "station": "Section 1, km 0 to 12 (DEMO)", "date_from": "2026-12-01", "days": 7, "adt_veh": 9850, "adt_pcu": 13420, "sf": 1.05, "cv_pct": 28},
                    {"ch": 15.2, "station": "Section 2, km 12 to 20 (DEMO)", "date_from": "2026-12-01", "days": 7, "adt_veh": 7420, "adt_pcu": 10150, "sf": 1.08, "cv_pct": 31}]
    R["GROWTH"] = [{"year_from": 2026, "year_to": 2030, "rate": 6.0, "basis": "Elasticity method, IRC:108 (DEMO)"},
                   {"year_from": 2030, "year_to": 2035, "rate": 5.5, "basis": "Elasticity method, IRC:108 (DEMO)"},
                   {"year_from": 2035, "year_to": 2040, "rate": 5.0, "basis": "Elasticity method, IRC:108 (DEMO)"},
                   {"year_from": 2040, "year_to": 2046, "rate": 4.5, "basis": "Elasticity method, IRC:108 (DEMO)"}]
    R["AXLE"] = [{"vclass": "LCV", "direction": "BOTH", "vdf": 0.9, "share": 30, "samples": 120}, {"vclass": "2A", "direction": "BOTH", "vdf": 3.4, "share": 35, "samples": 160},
                 {"vclass": "3A", "direction": "BOTH", "vdf": 4.8, "share": 20, "samples": 110}, {"vclass": "MAV", "direction": "BOTH", "vdf": 5.6, "share": 10, "samples": 60},
                 {"vclass": "BUS", "direction": "BOTH", "vdf": 1.2, "share": 5, "samples": 40}]
    R["PAVDESIGN"] = [{"ch_from": 0, "ch_to": 12, "pav_type": "NF", "design_years": 20, "msa": 62, "cbr": 8, "layers": "BC 50 + DBM 90 + WMM 250 + GSB 200", "total_mm": 590, "reference": "IRC:37-2018"},
                      {"ch_from": 12, "ch_to": length, "pav_type": "NF", "design_years": 20, "msa": 48, "cbr": 6, "layers": "BC 40 + DBM 85 + WMM 250 + GSB 230", "total_mm": 605, "reference": "IRC:37-2018"}]
    R["MATERIAL"] = [{"material": "SOIL", "source": "Borrow area near Village A (DEMO)", "lead_km": 6, "test": "Soaked CBR", "result": "9%", "spec": "not less than 8%", "complies": "Y"},
                     {"material": "AGG", "source": "Sample quarry (DEMO)", "lead_km": 32, "test": "Aggregate impact value", "result": "22%", "spec": "not more than 24%", "complies": "Y"},
                     {"material": "SAND", "source": "Sample river bed (DEMO)", "lead_km": 45, "test": "Fineness modulus", "result": "2.6", "spec": "Zone II", "complies": "Y"},
                     {"material": "BIT", "source": "Refinery (DEMO)", "lead_km": 280, "test": "Grade", "result": "VG-40", "spec": "IS 73", "complies": "Y"}]
    R["ALIGNOPT"] = [{"option": "Option 1", "description": "Widening along the existing road, including through Sample Town (DEMO).", "length_km": 20.0, "new_km": 0, "la_ha": 21.4,
                      "forest_ha": 2.1, "structures": 64, "major_bridges": 1, "cost_cr": 312.5, "recommended": "N"},
                     {"option": "Option 2", "description": "Widening of the existing road with a bypass of Sample Town from km 0 to km 3 (DEMO).", "length_km": 19.4, "new_km": 4.2,
                      "la_ha": 33.8, "forest_ha": 2.1, "structures": 18, "major_bridges": 1, "cost_cr": 298.7, "recommended": "Y"},
                     {"option": "Option 3", "description": "New alignment south of the existing road for most of its length (DEMO).", "length_km": 21.6, "new_km": 14.5,
                      "la_ha": 68.2, "forest_ha": 6.4, "structures": 9, "major_bridges": 2, "cost_cr": 356.0, "recommended": "N"}]
    R["PROW"] = [{"ch_from": 0, "ch_to": 3, "existing_row": None, "proposed_row": 45, "widening": "NEW", "remark": "Bypass of Sample Town (DEMO)"},
                 {"ch_from": 3, "ch_to": 12, "existing_row": 30, "proposed_row": 30, "widening": "NIL"},
                 {"ch_from": 12, "ch_to": length, "existing_row": 24, "proposed_row": 30, "widening": "CON"}]
    R["TCS"] = [{"ch_from": 0, "ch_to": 3, "tcs": "TCS-1", "description": "Two lane with paved shoulders on new alignment (bypass)", "carriageway": "1 x 10.0 m incl. paved shoulders"},
                {"ch_from": 3, "ch_to": 15, "tcs": "TCS-2", "description": "Concentric widening to two lane with paved shoulders in plain terrain", "carriageway": "1 x 10.0 m incl. paved shoulders"},
                {"ch_from": 15, "ch_to": length, "tcs": "TCS-3", "description": "Two lane with paved shoulders in hill section with retaining wall on the valley side", "carriageway": "1 x 10.0 m incl. paved shoulders"}]
    R["PROPSTRUCT"] = [{"ch": 1.5, "str_type": "LVUP", "proposal": "NEW", "spans": "1 x 12.0", "width": 12, "remark": "On the bypass (DEMO)"},
                       {"ch": 1.85, "str_type": "PC", "proposal": "REC", "spans": "1 x 1.2", "width": 16},
                       {"ch": 4.4, "str_type": "SB", "proposal": "WID", "spans": "1 x 3.0", "width": 16},
                       {"ch": 7.62, "str_type": "BC", "proposal": "WID", "spans": "2 x 3.0", "width": 16},
                       {"ch": 11.3, "str_type": "MNB", "proposal": "WID", "spans": "3 x 10.0", "width": 16},
                       {"ch": 13.9, "str_type": "PC", "proposal": "REC", "spans": "2 x 1.2", "width": 16},
                       {"ch": 17.25, "str_type": "MJB", "proposal": "NEW", "spans": "6 x 20.0", "width": 16, "remark": "New two lane bridge beside the existing (DEMO)"}]
    R["FACILITY"] = [{"ch": 0.0, "kind": "JN", "side": "LHS", "details": "Start junction improvement (DEMO)"}, {"ch": 5.35, "kind": "BUS", "side": "BOTH", "details": "Bus shelters at Village B (DEMO)"},
                     {"ch": 9.8, "kind": "JN", "side": "RHS", "details": "Junction improvement at Village A road (DEMO)"}, {"ch": 10.0, "kind": "TLB", "side": "LHS", "details": "Truck lay-bye (DEMO)"},
                     {"ch": length, "kind": "JN", "side": "RHS", "details": "End junction improvement (DEMO)"}]
    R["COST"] = [{"estimate": "FS", "head": h, "amount_cr": a} for h, a in (("CIVIL", 298.7), ("LA", 42.6), ("UTIL", 6.8), ("ENV", 3.1), ("CONT", 8.96), ("SUP", 8.96))] + \
                [{"estimate": "DPR", "head": h, "amount_cr": a} for h, a in (("CIVIL", 305.2), ("LA", 44.1), ("UTIL", 7.2), ("ENV", 3.3), ("CONT", 9.16), ("SUP", 9.16), ("MAINT", 12.0))]
    R["ECON"] = [{"scenario": "Base case (DEMO)", "eirr": 16.8, "firr": 9.4, "npv_cr": 182.5, "bc_ratio": 1.62},
                 {"scenario": "Cost plus 15% (DEMO)", "eirr": 14.2, "firr": 7.9, "npv_cr": 121.3, "bc_ratio": 1.41},
                 {"scenario": "Benefits minus 15% (DEMO)", "eirr": 13.6, "firr": 7.1, "npv_cr": 96.8, "bc_ratio": 1.38}]
    cala = "Deputy Collector (LA), Sample district (DEMO)"
    R["LAVILLAGE"] = [
        {"village": "Village A (DEMO)", "taluka": "Taluka 1 (DEMO)", "district": "Valsad", "cala": cala, "stretch": "0+000 to 4+200", "survey_nos": 46, "govt_ha": 0.42, "private_ha": 9.85,
         "forest_ha": 0, "structures": 6, "est_cr": 12.4, "n3a": "2026-06-02", "n3A": "2026-07-10", "jms": "2026-08-05", "n3D": "2026-09-15", "award_date": "2026-11-20",
         "award_cr": 13.1, "claims": 4, "disbursed_cr": 11.6, "n3E": "2026-12-05", "lpc_date": "2026-12-15", "possessed_ha": 10.27},
        {"village": "Village B (DEMO)", "taluka": "Taluka 1 (DEMO)", "district": "Valsad", "cala": cala, "stretch": "4+200 to 9+100", "survey_nos": 38, "govt_ha": 0.3, "private_ha": 6.2,
         "forest_ha": 0, "structures": 2, "est_cr": 8.1, "n3a": "2026-06-02", "n3A": "2026-07-10", "jms": "2026-08-12", "n3D": "2026-09-15", "award_date": "2026-12-01",
         "award_cr": 8.6, "claims": 2, "disbursed_cr": 3.2},
        {"village": "Village C (DEMO)", "taluka": "Taluka 2 (DEMO)", "district": "Valsad", "cala": cala, "stretch": "9+100 to 15+000", "survey_nos": 51, "govt_ha": 0.8, "private_ha": 7.9,
         "forest_ha": 0, "structures": 9, "est_cr": 15.3, "n3a": "2026-06-02", "n3A": "2026-07-10", "jms": "2026-08-20", "n3D": "2026-10-01"},
        {"village": "Village D (DEMO)", "taluka": "Taluka 2 (DEMO)", "district": "Valsad", "cala": cala, "stretch": "15+000 to 20+000", "survey_nos": 22, "govt_ha": 0.5, "private_ha": 2.6,
         "forest_ha": 2.1, "structures": 1, "est_cr": 6.8, "n3a": "2026-06-02", "n3A": "2026-07-10"}]
    R["LAISSUES"] = [{"issue": "Village D: forest land diversion approval is awaited before the 3D declaration (DEMO).", "village": "Village D (DEMO)",
                      "action": "Follow up with the forest department on the PARIVESH proposal (DEMO).", "owner": "Clearance team (DEMO)", "target": "2027-02-28"}]
    R["UTILSHIFT"] = [{"ch_from": 0.0, "ch_to": 12.0, "utility": "LT", "agency": "Electricity distribution company (DEMO)", "side": "LHS", "placement": "S", "qty": 96, "unit": "poles", "estimate_lakh": 58.0, "status": "PROP", "proposal_date": "2026-10-10"},
                      {"ch_from": 14.2, "ch_to": 14.6, "utility": "HT", "agency": "State transmission company (DEMO)", "side": "BOTH", "placement": "S", "qty": 2, "unit": "towers", "estimate_lakh": 185.0, "status": "EST", "proposal_date": "2026-10-10"},
                      {"ch_from": 3.0, "ch_to": 20.0, "utility": "OFC", "agency": "Telecom operator (DEMO)", "side": "RHS", "placement": "U", "qty": 17000, "unit": "m", "estimate_lakh": 142.0, "status": "PROP", "proposal_date": "2026-10-18"},
                      {"ch_from": 9.0, "ch_to": 10.5, "utility": "WS", "agency": "Water supply board (DEMO)", "side": "BOTH", "placement": "U", "qty": 1500, "unit": "m", "estimate_lakh": 64.5, "status": "APP", "proposal_date": "2026-10-05", "approval_date": "2026-11-30"}]
    R["CLEARANCE"] = [{"kind": "ENV", "required": "N", "authority": "MoEFCC", "extent": "Expansion of less than 100 km; the EIA Notification threshold is not attracted (DEMO).", "status": "NR"},
                      {"kind": "FOREST", "required": "Y", "authority": "State Forest Department / MoEFCC", "extent": "Protected forest from km 16+000 to km 18+000 (DEMO)", "area_ha": 2.1, "applied_date": "2026-11-20", "status": "SUB", "next_step": "Joint site inspection with the Range Forest Officer (DEMO)."},
                      {"kind": "WILDLIFE", "required": "N", "extent": "No protected area within 10 km (DEMO).", "status": "NR"},
                      {"kind": "CRZ", "required": "N", "extent": "The road is not in a coastal regulation zone (DEMO).", "status": "NR"},
                      {"kind": "IRRIGATION", "required": "Y", "authority": "Water Resources Department (DEMO)", "extent": "Canal crossing at km 7+620 (DEMO)", "status": "PREP", "next_step": "Submit the GAD of the box culvert (DEMO)."}]
    R["TREES"] = [{"ch_from": 0, "ch_to": 12, "girth": "30 to 60 cm", "species": "Neem, babool (DEMO)", "nos": 210, "value_lakh": 8.4},
                  {"ch_from": 12, "ch_to": length, "girth": "above 60 cm", "species": "Mixed (DEMO)", "nos": 85, "value_lakh": 6.9}]
    R["CONSULT"] = [{"date": "2026-11-15", "with_whom": "AP", "place": "Village A panchayat office (DEMO)", "attendees": "Sarpanch and 32 land owners (DEMO)", "points": "Asked for early payment of compensation (DEMO)."},
                    {"date": "2026-11-20", "with_whom": "FOREST", "place": "Range forest office (DEMO)", "attendees": "Range Forest Officer (DEMO)", "points": "Joint inspection to be fixed after the proposal is uploaded (DEMO)."},
                    {"date": "2026-11-25", "with_whom": "UTIL", "place": "Distribution company sub-division (DEMO)", "attendees": "Deputy Engineer (DEMO)", "points": "Shifting estimate to be issued after JMS (DEMO)."}]
    return R


def add_stage_data(short_name="DEMO road"):
    """Add the stage 2-8 DEMO inputs to an existing demo project (only forms that are still empty)."""
    from sqlalchemy import func
    with session_scope() as db:
        p = db.query(Project).filter(Project.short_name == short_name).first()
        if not p:
            print("No demo project; run python -m app.demo first")
            return
        for form, rows in stage_rows((p.end_ch or 20.0) - (p.start_ch or 0.0)).items():
            if db.query(func.count(DataRow.id)).filter(DataRow.project_id == p.id, DataRow.form == form).scalar():
                continue
            for i, v in enumerate(rows):
                clean, chf, cht, errs = normalise_row(form, v)
                if errs:
                    raise ValueError(f"{form} row {i}: {errs}")
                db.add(DataRow(project_id=p.id, form=form, values=clean, ch_from=chf, ch_to=cht, sort=i, confirmed=True))
            print(f"added {len(rows)} {form} rows")


def create_demo():
    with session_scope() as db:
        if db.query(Project).filter(Project.short_name == "DEMO road").first():
            print("Demo project already exists")
            return
        admin = db.query(User).filter(User.access == "admin").first()
        p = Project(name="DEMO - Preparation of DPR for upgradation of a sample road to 2-lane with paved shoulders (SAMPLE DATA)",
                    short_name="DEMO road", road_no="NH-DEMO", client="Regional Office, MoRTH (DEMO)", client_office="Executive Engineer, NH Division (DEMO)",
                    state="Gujarat", districts="Valsad", start_point="Start junction (DEMO)", end_point="End junction (DEMO)",
                    start_ch=0.0, end_ch=20.0, configuration="2-lane with paved shoulders", mode="EPC",
                    loa_date=date.today() - timedelta(days=30), agreement_date=date.today() - timedelta(days=20),
                    start_date=date.today() - timedelta(days=12), duration_days=540, site_office="Site office (DEMO)",
                    design_office="Vadodara head office", pm_user_id=admin.id if admin else None, created_by=admin.id if admin else None)
        db.add(p)
        db.flush()
        for form, rows in rows_for(20.0).items():
            for i, v in enumerate(rows):
                conf = v.pop("confirmed", True)
                clean, chf, cht, errs = normalise_row(form, v)
                if errs:
                    raise ValueError(f"{form} row {i}: {errs}")
                db.add(DataRow(project_id=p.id, form=form, values=clean, ch_from=chf, ch_to=cht, sort=i, confirmed=conf))
        from .models import FormConfirmation
        db.add(FormConfirmation(project_id=p.id, form="T11"))
        for a in db.query(LibraryActivity).order_by(LibraryActivity.sort):
            db.add(ScopeItem(project_id=p.id, library_id=a.id, code=a.code, name=a.name, stage_no=a.stage_no,
                             status="in_scope", role_code=a.role_code))
        db.add(ScopeItem(project_id=p.id, code="6.A1", name="Valuation of structures in the proposed ROW (DEMO: added from RFP)", stage_no=6,
                         status="added", role_code="LA", rfp_reference="DEMO clause"))
        db.flush()
        create_activities_from_scope(db, p)
        from .agent.facts import programme_from_stages
        for i, v in enumerate(programme_from_stages(db, p)):
            clean, _, _, _ = normalise_row("PROGRAMME", v)
            db.add(DataRow(project_id=p.id, form="PROGRAMME", values=clean, sort=i))
        print(f"Created demo project {p.id}")
        return p.id


if __name__ == "__main__":
    import sys
    if "--stage-data" in sys.argv:
        add_stage_data()
    else:
        create_demo()
