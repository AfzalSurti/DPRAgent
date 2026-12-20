"""A demo project with SAMPLE reconnaissance data, for learning and testing the whole flow.

    python -m app.demo            (creates "DEMO - Sample road")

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
    return R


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
    create_demo()
