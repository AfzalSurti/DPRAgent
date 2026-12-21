"""Build backend/specs/activity_library.json from the DPR Control seed data.

Usage:
    python tools/build_library.py <path to sankalp-dpr/server/prisma/seed-data.json>

It keeps the 163 standard activities (code, stage, group, name, clerical), routes each
one to a discipline role with the keyword rules in backend/specs/roles.yaml, and adds
what the role bot must collect before the activity can move (its "inputs"), the due
offset in days from commencement, and which activities the agent drafts as reports.
"""
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
roles_spec = yaml.safe_load((ROOT / "backend/specs/roles.yaml").read_text(encoding="utf-8"))
stages = {s["stage"]: s for s in yaml.safe_load((ROOT / "backend/specs/stages.yaml").read_text(encoding="utf-8"))}


GROUP_ROLE = {"LA": "LA", "Utility": "UTILITY", "Clearance": "CLEARANCE"}


def route(stage_no: int, name: str, group=None) -> str:
    if stage_no in roles_spec["stage_rules"]:
        return roles_spec["stage_rules"][stage_no]
    low = name.lower()
    for role in roles_spec["roles"]:
        for kw in role["keywords"]:
            if re.search(r"(?<![a-z])" + re.escape(kw.lower()), low):
                return role["code"]
    if group in GROUP_ROLE:
        return GROUP_ROLE[group]
    return {1: "INCEPTION", 2: "ALIGNMENT", 4: "HIGHWAY", 5: "PC"}.get(stage_no, "PC")


def F(form, label=None):
    return {"type": "form", "key": form, "label": label or f"Data form {form}"}


def FILE(key, label):
    return {"type": "file", "key": key, "label": label}


def FIELD(key, label):
    return {"type": "field", "key": key, "label": label}


def UP(code, label):
    return {"type": "upstream", "key": code, "label": label}


RECCE = [F(f"T{i:02d}") for i in range(1, 13)]

# What each activity needs. Anything not listed gets a generic "input files" request.
INPUTS = {
    "0.1": [FILE("loa", "Letter of Acceptance (LOA)")],
    "0.2": [FILE("bg", "Bank guarantee / FDR copy")],
    "0.3": [FILE("agreement", "Signed agreement"), FIELD("agreement_date", "Agreement date")],
    "0.4": [FILE("work_order", "Work order / letter to proceed"), FIELD("start_date", "Date of commencement")],
    "0.5": [FILE("insurance", "Insurance policies (PL, PI, WC)")],
    "0.16": [FILE("mpr_inputs", "Month's staff deployment and site notes")],
    "1.1": [FIELD("start_date", "Date of commencement"), F("SITEVISIT", "Site visit dates and who went"),
            FILE("kickoff_minutes", "Kick-off meeting minutes")],
    "1.2": [FILE("existing_alignment", "Existing alignment / GPS track (KML)")],
    "1.3": [F("TEAM", "Team list with positions"), F("EQUIPMENT", "Survey and lab equipment list")],
    "1.4": RECCE + [{"type": "photos", "key": "photos", "label": "Site photos tagged by chainage"}],
    "1.5": [F("PROJECT", "Project details"), F("TEAM", "Team list"), F("PROGRAMME", "Work programme (bar chart)"),
            *RECCE, F("AREA", "Area context (confirmed)"), F("DEPARTMENTS", "Key departments"),
            F("DEVPLANS", "Development plans of local bodies")],
    "1.6": [UP("1.5", "Draft Inception Report submitted")],
    "1.7": [FILE("client_comments", "Client comments letter on draft Inception Report")],
    "1.8": [UP("1.7", "Client comments received and replied")],
    "2.1.1": [FILE("tvc_data", "Classified traffic volume count sheets (7-day / 3-day)")],
    "2.1.2": [FILE("axle_data", "Axle load survey sheets")],
    "2.1.3": [FILE("od_data", "Origin-destination survey sheets")],
    "2.1.4": [FILE("tmc_data", "Turning movement count sheets")],
    "2.1.5": [FILE("speed_delay", "Speed and delay survey sheets")],
    "2.2": [UP("2.1.1", "TVC done"), UP("2.1.2", "Axle load done"), UP("2.1.3", "O-D done"),
            FILE("toll_data", "Toll plaza / IHMCL data, if any")],
    "2.12": [FILE("nsv_data", "NSV output (IRI, rutting, distress) and inventory")],
    "2.13": [FILE("lab_results", "Trial pit and sub-grade test results (CBR, FDD, Atterberg)")],
    "2.14": [FILE("fwd_data", "FWD deflection data")],
    "2.15": [UP("2.2", "Traffic report (design traffic)"), UP("2.13", "Sub-grade CBR"), UP("2.14", "FWD")],
    "2.16": [FILE("accident_data", "FIR / accident records from police")],
    "2.17": [FILE("structure_condition", "Bridge and culvert condition survey sheets")],
    "3.1": [UP("2.11", "Approved alignment"), FILE("cadastral", "Cadastral maps and land records")],
    "3.2": [FILE("land_records", "7/12 extracts / land records by village")],
    "3.3": [UP("3.4", "Strip plan"), FILE("jantri", "Jantri / guideline land rates")],
    "3.4": [UP("2.11", "Approved alignment"), FILE("cadastral", "Cadastral maps")],
    "3.9": [FILE("utility_survey", "Surface utility survey")],
    "3.10": [FILE("gpr", "GPR survey output")],
    "3.16": [FILE("forest_chainages", "Protected forest chainages from forest office")],
    "3.17": [FILE("forest_chainages", "Reserved forest chainages from forest office")],
    "4.1": [UP("2.11", "Approved alignment")],
    "4.5": [FILE("bore_logs", "Bore logs and lab results")],
    "4.14": [UP("2.2", "Traffic report"), UP("4.7", "Highway estimate")],
    "7.1": [FILE("3g_award", "3G award declaration by CALA")],
    "8.1": [FILE("3h_deposit", "3H deposit details")],
    "8.3": [FILE("3e_certificates", "3E possession certificates")],
}

REPORTS = {"1.3": "qap", "1.5": "inception", "1.8": "inception"}

# The stage 2-8 reports and the MPR: the activity that submits the first draft starts the agent, and its
# inputs are the data forms the report requires (specs/reports.yaml), so the role bot asks for them.
sys.path.insert(0, str(ROOT / "backend"))
from app.agent.forms import FORMS  # noqa: E402

_REG = yaml.safe_load((ROOT / "backend/specs/reports.yaml").read_text(encoding="utf-8"))["reports"]
for _key, _r in _REG.items():
    if _key in ("inception", "qap"):
        continue
    _code = _r["codes"][0]
    REPORTS[_code] = _key
    INPUTS[_code] = INPUTS.get(_code, []) + [F(f, f"{FORMS[f]['title']} (for the {_r['title']})") for f in _r.get("requires", [])
                                             if f not in {i["key"] for i in INPUTS.get(_code, [])}]


def due_offset(stage_no: int, name: str) -> int | None:
    st = stages.get(stage_no, {})
    low = name.lower()
    if "final" in low or "approval" in low:
        return st.get("final_day")
    if "comments of client" in low and st.get("draft_day") and st.get("final_day"):
        return (st["draft_day"] + st["final_day"]) // 2
    return st.get("draft_day") or st.get("final_day")


def main(seed_path):
    seed = json.loads(Path(seed_path).read_text(encoding="utf-8"))
    by_id = {t["id"]: t for t in seed["tasks"]}
    out = []
    for i, t in enumerate(seed["tasks"]):
        stage_no = int(t["stage"][1:])
        parent = by_id[t["parent"]]["code"] if t.get("parent") else None
        out.append({
            "code": t["code"], "stage_no": stage_no, "group": t.get("group"), "parent_code": parent,
            "name": t["name"].strip(), "clerical": bool(t.get("clerical")),
            "role_code": route(stage_no, t["name"], t.get("group")),
            "report_type": REPORTS.get(t["code"]),
            "due_offset_days": None if t.get("clerical") else due_offset(stage_no, t["name"]),
            "inputs": INPUTS.get(t["code"], [] if t.get("clerical") else
                                 [FILE("inputs", "Input files / data for this activity")]),
            "sort": i,
        })
    dest = ROOT / "backend/specs/activity_library.json"
    dest.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    counts = {}
    for a in out:
        counts[a["role_code"]] = counts.get(a["role_code"], 0) + 1
    print(f"wrote {len(out)} activities to {dest}")
    print(counts)


if __name__ == "__main__":
    main(sys.argv[1])
