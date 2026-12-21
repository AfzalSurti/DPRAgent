"""Report generation: the same loop for every section of every report.

    for each section in the section config:
        facts, tables = facts function (code)          -> numbers come from the database
        if fixed:  GDRPL's standard text from the master template, placeholders filled
        if code:   sentences built by code from the facts
        if ai:     the model writes paragraphs from the facts only (+ approved lessons)
                   the validator checks every number; one retry with the problems listed
        store the draft WITH the facts it was given, so any sentence can be traced back

Blocks stored on a draft (SectionDraft.tables) are rendered in order by the report builder:
    {"type": "p"|"li"|"caption", "text": ...}
    {"type": "h", "level": 3, "text": ...}
    {"type": "table", "caption": ..., "columns": [...], "rows": [[...]]}
    {"type": "photos", "topic": "pavement"}
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import yaml
from sqlalchemy.orm import Session

from ..config import PRIVATE_DIR, SPECS_DIR
from ..db import SessionLocal
from ..models import Lesson, Project, Report, Review, SectionDraft
from . import facts_stages  # noqa: F401  (registers the stage 2-8 facts functions in FACTS)
from .facts import FACTS, ProjectData
from .llm import LlmError, call_json, current_model
from .reports_registry import report_info
from .validator import BANNED, validate

PROMPT_VERSION = "p1"


@lru_cache
def load_spec(report_type: str):
    if report_type == "qap":
        return qap_spec()
    return yaml.safe_load((SPECS_DIR / f"{report_type}_sections.yaml").read_text(encoding="utf-8"))


def load_fixed(report_type: str):
    name = report_info(report_type).get("fixed")
    if not name:
        return []
    path = PRIVATE_DIR / f"{name}_fixed.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------- fixed text ----------------

def placeholders(p: Project):
    return {"{client}": p.client or "the Client", "{client_office}": p.client_office or p.client or "the Client",
            "{configuration}": p.configuration or "the proposed configuration", "{state}": p.state or "the State",
            "{project_name}": p.name or ""}


def fill(text: str, ph: dict):
    for k, v in ph.items():
        text = text.replace(k, v)
    return text


def find_fixed(fixed, words, include_children=False):
    """Find the template section: path[0] contains words[0]; the last component starts with words[-1]."""
    first, last = words[0].lower(), words[-1].lower()
    starts, contains = [], []
    for i, s in enumerate(fixed):
        path = s["path"]
        if first not in path[0].lower():
            continue
        if len(words) == 1:
            if len(path) == 1:
                starts.append(i)
        elif len(path) >= 2:
            if path[-1].lower().startswith(last):
                starts.append(i)
            elif last in path[-1].lower():
                contains.append(i)
    cands = starts or contains
    if not cands:
        return []
    i = min(cands, key=lambda j: len(fixed[j]["path"]))
    out = [(0, fixed[i])]
    if include_children:
        base = fixed[i]["path"]
        for s in fixed[i + 1:]:
            if s["path"][:len(base)] != base:
                break
            out.append((len(s["path"]) - len(base), s))
    return out


def fixed_blocks(fixed, sec, ph, warnings, base_level):
    blocks = []
    for depth, s in find_fixed(fixed, sec["fixed"], sec.get("include_children")):
        if depth:
            if sec.get("replace_child") and s["path"][-1].lower().startswith(sec["replace_child"].lower()):
                blocks.append({"type": "h", "level": base_level + depth, "text": s["path"][-1], "replace": True})
                continue
            blocks.append({"type": "h", "level": min(base_level + depth, 4), "text": s["path"][-1]})
        for b in s["blocks"]:
            if b.get("needs_edit"):
                warnings.append(f"Skipped template text that mentions another project ({', '.join(b['needs_edit'][:3])}) under '{s['path'][-1]}'")
                continue
            if b["type"] == "table":
                rows = [[fill(c, ph) for c in r] for r in b["rows"]]
                if rows:
                    blocks.append({"type": "table", "caption": "", "columns": rows[0], "rows": rows[1:]})
            else:
                blocks.append({"type": b["type"], "text": fill(b["text"], ph)})
    return blocks


# ---------------- code-written text ----------------

def code_text(key, d: ProjectData, facts, tables, fixed, ph):
    p = d.p
    paras, blocks = [], [dict(t, type="table") for t in tables]
    if key == "scope":
        paras = ["General scope of services shall cover but not be limited to the following major tasks, as confirmed from the RFP:"]
    elif key == "departments":
        paras = [f"All reports covered under the RFP shall be delivered to the departments listed below, in consultation with {ph['{client}']}."
                 if tables else f"The reviewing and accepting authorities for each report will be confirmed with {ph['{client}']}."]
    elif key == "timeframe":
        if facts.get("duration_days") and facts.get("end_date"):
            paras = [f"The schedule for completion of the assignment is {facts['duration_days']} days, i.e. {facts['duration_months']} months "
                     f"(from {facts['start_date']} to {facts['end_date']})."]
        elif facts.get("start_date"):
            paras = [f"The date of commencement of the services is {facts['start_date']}. The time frame of each stage is as per the RFP."]
        else:
            paras = ["The time frame of each stage is as per the RFP."]
    elif key == "agreement":
        s = []
        if facts.get("loa_date"):
            s.append(f"The Letter of Acceptance (LOA) was issued on {facts['loa_date']}")
        if facts.get("agreement_date"):
            s.append(f"the agreement for the services was signed on {facts['agreement_date']}, which is deemed the effective date of the contract and of commencement of services")
        paras = ["; ".join(s) + "." if s else "Details of the agreement are as per the contract."]
        if facts.get("site_office") or facts.get("design_office"):
            paras.append(f"All field work and the analysis of primary and secondary data will be carried out from the site office"
                         f"{' at ' + facts['site_office'] if facts.get('site_office') else ''}; the design will be carried out at the "
                         f"{facts.get('design_office') or 'head office of the Consultant'}. Close liaison will be kept with {ph['{client_office}']}.")
    elif key == "qap_note":
        paras = [f"The Quality Assurance Plan (QAP) is submitted to {ph['{client}']} along with this report for comments and approval. "
                 "On receipt of comments, the final QAP will be submitted and circulated to all concerned persons working on the project."]
    elif key == "structure":
        paras = ["The Inception Report has been structured into ten chapters as follows:"]
        blocks = [{"type": "li", "text": t} for t in [
            "Chapter 1. Introduction", "Chapter 2. Project Appreciation", "Chapter 3. Approach & Methodology",
            "Chapter 4. Task Assignment and Manning Schedule", "Chapter 5. Proforma for Data Collection",
            "Chapter 6. Design Standards and Proposed Cross-Sections", "Chapter 7. Development Plans",
            "Chapter 8. Quality Assurance Plan (QAP)", "Chapter 9. Draft Design Standards", "Chapter 10. Conclusion and Recommendations"]]
    elif key == "t_manning":
        paras = ["The manning schedule of the key personnel is given below."]
    elif key == "t_site":
        paras = ["The key personnel deployed at site are given below." if tables else "The deployment of key personnel at site will be as per the manning schedule."]
    elif key == "t_programme":
        paras = ["The time schedule of the project along with the work programme of activities is given below. Submission timelines are counted from the date of commencement of the consultancy services."]
    elif key == "c_checklist":
        paras = ["The report fulfils the project objectives and scope as per the RFP, as shown in the checklist below."]
        gen = [["Name of work", p.name or ""], ["Road number", p.road_no or ""], ["Client", p.client or ""],
               ["Length (km)", f"{p.length_km:.3f}" if p.length_km is not None else ""], ["Configuration", p.configuration or ""]]
        blocks = [{"type": "table", "caption": "General details", "columns": ["Item", "Details"], "rows": gen}]
        found = find_fixed(fixed, ["CONCLUSION", "Fulfilment"])
        tbls = [b for _, s in found for b in s["blocks"] if b["type"] == "table" and len(b["rows"]) > 10]
        if tbls:
            rows = tbls[-1]["rows"]
            header = rows[0][:2] + ["YES/NO/NA", "Details / Reference", "Remarks"]
            body = [[r[0], r[1] if len(r) > 1 else "", "", "", ""] for r in rows[1:]]
            blocks.append({"type": "table", "caption": "Checklist as per Appendix of RFP (to be completed by the reviewer)", "columns": header, "rows": body})
    return paras, blocks


class _Missing(Exception):
    pass


class _Facts(dict):
    """format_map helper: a missing or empty fact drops the whole paragraph instead of printing 'None'."""
    def __missing__(self, key):
        raise _Missing(key)

    def __getitem__(self, key):
        v = dict.__getitem__(self, key) if key in self else self.__missing__(key)
        if v in (None, "", [], {}):
            raise _Missing(key)
        if isinstance(v, float):
            return f"{v:,.3f}".rstrip("0").rstrip(".") if abs(v) < 1e6 else f"{v:,.2f}"
        if isinstance(v, list):
            return ", ".join(str(x) for x in v)
        return v


def render_text(templates, facts, ph):
    """Spec-written sentences: '{total_ha}' etc. come from the facts; {client}-style placeholders from the project."""
    out = []
    ctx = _Facts({**facts, **{k.strip("{}"): v for k, v in ph.items()}})
    for t in templates or []:
        try:
            out.append(t.format_map(ctx))
        except _Missing:
            continue
    return out


# ---------------- model-written text ----------------

SYSTEM = """You write sections of engineering reports for Geo Designs & Research Pvt. Ltd. (GDRPL), a highway
consultancy in India, in the formal style of Detailed Project Report (DPR) submissions to MoRTH / NHAI.

Rules you must follow:
1. Use ONLY the facts given in the FACTS object. Do not add any number, date, name, place, or claim that is not in it.
2. Every number you write must appear in FACTS (you may round, e.g. 12.346 km -> 12.35 km, and write 12+500 for 12.5 km).
3. Do not compute new totals, averages or percentages: they are already in FACTS if needed.
4. If FACTS lacks something the guidance asks for, simply leave it out of the text and list it in "missing".
   NEVER mention FACTS, missing data, the guidance or these instructions in the text itself: the text goes
   straight into a report for the client.
5. Never copy names, places or numbers from the STYLE REFERENCE: it is from another project.
6. Write in third person, plain formal English. No markdown, no bullet characters, no headings.
Reply as JSON: {"paragraphs": ["...", "..."], "missing": ["..."]}"""


def facts_empty(facts: dict) -> bool:
    def empty(v):
        if v in (None, "", 0, 0.0):
            return True
        if isinstance(v, (list, dict)):
            return all(empty(x) for x in (v.values() if isinstance(v, dict) else v))
        return False
    meaningful = {k: v for k, v in facts.items() if k not in ("length_km", "state", "districts", "client_office", "terrain_km")}
    return all(empty(v) for v in meaningful.values())


def style_reference(fixed, title):
    for s in fixed:
        if s["path"] and s["path"][-1].lower().startswith(title.lower()[:12]):
            paras = [b["text"] for b in s["blocks"] if b["type"] == "p"][:2]
            return "\n".join(t[:500] for t in paras)
    return ""


def write_with_model(project_id, report_type, sec, facts, lessons, reviewer_notes, style, model):
    """Runs in a worker thread with its own DB session."""
    db = SessionLocal()
    try:
        user = {"section": sec["title"], "guidance": sec.get("prompt", ""), "FACTS": facts,
                "rules_from_past_reviews": lessons, "STYLE_REFERENCE": style}
        if reviewer_notes:
            user["reviewer_comments_to_address"] = reviewer_notes
        msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps(user, ensure_ascii=False, default=str)}]
        result = None
        for attempt in range(2):
            out = call_json(db, msgs, purpose=f"{report_type}:{sec['key']}", project_id=project_id, model=model)
            paras = [re.sub(r"^\s*[-*•]\s*", "", str(x)).strip() for x in (out.get("paragraphs") or []) if str(x).strip()]
            text = "\n\n".join(paras)
            check = validate(text, facts, extra_allowed_text=sec["title"])
            result = {"text": text, "validation": {**check, "missing": out.get("missing") or [], "attempts": attempt + 1}}
            if check["ok"]:
                break
            msgs += [{"role": "assistant", "content": json.dumps(out, ensure_ascii=False)},
                     {"role": "user", "content": "Your text failed the check: " + "; ".join(check["problems"]) +
                      ". Rewrite it using only numbers and names present in FACTS. Same JSON format."}]
        return result
    finally:
        db.close()


# ---------------- the loop ----------------

def generate(db: Session, report: Report, only_keys=None, log=print):
    project = db.get(Project, report.project_id)
    spec = load_spec(report.report_type)
    fixed = load_fixed(report.report_type)
    ph = placeholders(project)
    d = ProjectData(db, project)
    model = current_model(db)
    existing = {s.section_key: s for s in db.query(SectionDraft).filter(SectionDraft.report_id == report.id)}
    lessons_all = db.query(Lesson).filter(Lesson.report_type == report.report_type, Lesson.status == "approved").all()
    if not fixed:
        log("WARNING: the master template text (private_assets) is missing; fixed sections will be empty.")

    ai_jobs = []
    for order, sec in enumerate(spec["sections"]):
        key = sec["key"]
        if only_keys and key not in only_keys:
            continue
        draft = existing.get(key)
        if draft and draft.status == "approved" and not only_keys:
            continue   # never overwrite an approved section on a full regenerate
        if not draft:
            draft = SectionDraft(report_id=report.id, section_key=key, title=sec["title"], kind=sec["kind"], sort=order)
            db.add(draft)
        else:
            draft.version += 1
        draft.title, draft.kind, draft.sort = sec["title"], sec["kind"], order
        draft.number = str(sec.get("level", 2))
        draft.owner_role = sec.get("role")
        draft.prompt_version = spec.get("version", "") + "/" + PROMPT_VERSION
        warnings = []
        facts, tables = FACTS[sec.get("facts", "none")](d) if sec.get("facts") else ({}, [])
        draft.facts = facts
        blocks = []
        if sec["kind"] == "heading":
            draft.text, draft.status = "", "approved"
        elif sec["kind"] == "fixed":
            blocks = fixed_blocks(fixed, sec, ph, warnings, sec.get("level", 2))
            if key == "s_manual":
                manual_p = (f"The main standard applicable for the design of the project highway ({facts.get('proposed_configuration') or 'proposed configuration'}) "
                            f"shall conform to the {facts['applicable_manual']} published by the Indian Roads Congress, with the latest amendments.")
                if facts.get("hill_roads_manual"):
                    manual_p += f" For the stretches in mountainous terrain, {facts['hill_roads_manual']} shall also be followed."
                out = []
                for b in blocks:
                    out.append(b)
                    if b.get("replace"):
                        out.append({"type": "p", "text": manual_p})
                blocks = out
                cfg = (project.configuration or "").lower()
                if any(x in cfg for x in ("4", "four", "6", "six")):
                    warnings.append("The template's standard tables are for two-laning. Check every value against the four/six-lane manual, or fill the Design standards form.")
            if sec.get("replace_tables") and tables:
                blocks = [b for b in blocks if b["type"] != "table" and not (b["type"] == "caption")]
                blocks += [dict(t, type="table") for t in tables]
            if sec.get("replace_tables_if_facts") and tables:
                blocks = [b for b in blocks if b["type"] not in ("table", "caption")] + [dict(t, type="table") for t in tables]
            if not blocks:
                warnings.append("No template text found for this section.")
            draft.text = ""
            draft.status = "approved" if not warnings else "draft"
        elif sec["kind"] == "code":
            if "text" in sec or "items" in sec or "fallback" in sec:
                paras = render_text(sec.get("text"), facts, ph)
                blocks = [{"type": "li", "text": t} for t in render_text(sec.get("items"), facts, ph)] + [dict(t, type="table") for t in tables]
                if not tables and sec.get("needs_table"):
                    paras = render_text(sec.get("fallback"), facts, ph) or paras
                    blocks = [b for b in blocks if b["type"] != "table"]
                    warnings.append(sec.get("empty_warning") or "No rows in the data form for this section; standard text used. Confirm it is correct.")
            else:
                paras, blocks = code_text(key, d, facts, tables, fixed, ph)
            draft.text = "\n\n".join(paras)
            draft.status = "approved" if not warnings else "draft"
        elif sec["kind"] == "ai":
            blocks = [dict(t, type="table") for t in tables]
            if facts_empty(facts) and sec.get("empty_text"):
                draft.text = sec["empty_text"]
                draft.status = "draft"
                warnings.append("No data in the forms for this section; standard 'none observed' text used. Confirm this is correct.")
            elif facts_empty(facts) and sec.get("facts") != "none":
                draft.text, draft.status = "", "draft"
                warnings.append("The data forms for this section are still empty, so the agent wrote nothing. "
                                "Fill them on the Data desk, then use Rewrite.")
            else:
                lessons = [l.text for l in lessons_all if l.section_key == key]
                notes = []
                if only_keys:
                    notes = [r.comment for r in db.query(Review).filter(Review.draft_id == draft.id, Review.decision == "send_back").order_by(Review.id.desc()).limit(3) if draft.id]
                ai_jobs.append((draft, sec, facts, lessons, notes, style_reference(fixed, sec["title"])))
        if sec.get("photos"):
            blocks.append({"type": "photos", "topic": sec["photos"]})
        draft.tables = blocks
        draft.validation = {"ok": not warnings, "problems": [], "warnings": warnings}
        draft.model = ""
    db.commit()

    log(f"{len(ai_jobs)} sections to write with the model ({model})")
    done = 0

    def run(job):
        draft, sec, facts, lessons, notes, style = job
        try:
            return job, write_with_model(project.id, report.report_type, sec, facts, lessons, notes, style, model), None
        except LlmError as e:
            return job, None, str(e)

    with ThreadPoolExecutor(max_workers=4) as pool:
        for job, result, err in pool.map(run, ai_jobs):
            draft, sec = job[0], job[1]
            done += 1
            if err:
                draft.text, draft.status = "", "failed"
                draft.validation = {"ok": False, "problems": [err], "warnings": []}
                log(f"[{done}/{len(ai_jobs)}] {sec['title']}: FAILED - {err}")
            else:
                draft.text = result["text"]
                draft.validation = {**result["validation"], "warnings": draft.validation.get("warnings", [])}
                draft.status = "draft" if result["validation"]["ok"] else "failed"
                draft.model = model
                log(f"[{done}/{len(ai_jobs)}] {sec['title']}: {'ok' if result['validation']['ok'] else 'CHECK FAILED - ' + '; '.join(result['validation']['problems'])}")
            db.commit()
    return {"ai_sections": len(ai_jobs)}


# ---------------- QAP: the template's chapters, filled with this project's team and equipment ----------------

def qap_spec():
    fixed = load_fixed("qap")
    sections = []
    seen = set()
    for s in fixed:
        if len(s["path"]) == 1 and s["path"][0] not in seen:
            seen.add(s["path"][0])
            sections.append({"key": f"q{len(sections)}", "level": 1, "title": s["path"][0], "kind": "fixed",
                             "fixed": [s["path"][0]], "include_children": True})
    sections.insert(1 if sections else 0, {"key": "q_team", "level": 1, "title": "Project Team and Responsibilities", "kind": "code", "facts": "team"})
    return {"version": "qap-1", "report": "qap", "title": "Quality Assurance Plan", "sections": sections}
