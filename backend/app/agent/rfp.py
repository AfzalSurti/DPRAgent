"""Read an RFP and propose the project's scope.

The model reads the TOR and compares it with the standard activity list:
  - in the RFP and in the standard list  -> in_scope
  - in the RFP but not in the list       -> added (a new activity for this project; e.g. structure valuation)
  - in the list but not in the RFP       -> not_in_scope (kept visible so nobody does it by mistake)
It also reads the stage schedule (due days, payment shares). The PM confirms everything on the
RFP & Scope page before any activity is created.
"""
import re

from pypdf import PdfReader
from sqlalchemy.orm import Session

from ..models import LibraryActivity, Project, RfpDocument, ScopeItem, Stage
from .llm import call_json

MAX_CHARS = 280_000


def extract_text(path: str) -> tuple[str, int]:
    reader = PdfReader(path)
    parts = []
    for i, page in enumerate(reader.pages):
        try:
            parts.append(f"\n[page {i + 1}]\n" + (page.extract_text() or ""))
        except Exception:
            parts.append(f"\n[page {i + 1}: unreadable]\n")
    return "".join(parts), len(reader.pages)


def relevant_text(text: str) -> str:
    """The TOR and schedules matter; the bid forms and legal clauses mostly do not."""
    if len(text) <= MAX_CHARS:
        return text
    m = re.search(r"TERMS\s+OF\s+REFERENCE", text[20_000:], re.I)
    start = (m.start() + 20_000) if m else 0
    chunk = text[start:start + MAX_CHARS - 30_000]
    # keep the payment / schedule enclosures even if they fall outside the window
    extra = []
    for kw in ("ENCLOSURE-III", "ENCLOSURE - III", "Payment Schedule", "PAYMENT SCHEDULE", "Stage Payment"):
        for mm in re.finditer(re.escape(kw), text):
            if not (start <= mm.start() < start + len(chunk)):
                extra.append(text[mm.start():mm.start() + 6000])
            break
    return chunk + "\n\n".join(extra)[:30_000]


SYSTEM = """You are a senior highway DPR (Detailed Project Report) consultant in India reading a client's RFP for
DPR consultancy services. Decide which standard activities are in the RFP's scope, find any work the RFP asks
for that is not in the standard list, and read the stage schedule. Quote the clause or page for each finding.
Reply as JSON only."""


def analyse(db: Session, project: Project, rfp: RfpDocument) -> dict:
    lib = db.query(LibraryActivity).order_by(LibraryActivity.sort).all()
    std = [f"{a.code} | stage {a.stage_no} | {a.name}" for a in lib if not a.clerical]
    instructions = {
        "task": "Compare the RFP with the standard activity list.",
        "reply_format": {
            "not_in_scope": [{"code": "standard activity code that the RFP does NOT require", "reason": "why, with clause/page"}],
            "added": [{"name": "work the RFP requires that is not in the standard list", "stage": "stage number 0-8",
                       "reference": "clause/page", "role_hint": "LA / UTILITY / STRUCTURES / ..."}],
            "stages": [{"stage": "1-8", "draft_day": "days from commencement or null", "final_day": "or null",
                        "review_days": "client review days or null", "payment_pct": "percent of fee or null", "reference": "clause/page"}],
            "duration_days": "total project preparation period in days if stated, else null",
            "notes": ["anything the Project Manager should know: unusual requirements, conflicting dates, bonuses"]},
        "rules": ["Only list a standard activity in not_in_scope when the RFP clearly does not ask for it (e.g. no bid documents, no LA).",
                  "Mark land acquisition / clearances in scope if the RFP mentions them at all.",
                  "Examples of 'added' work: structure valuation, tree enumeration, ROB GAD approval, toll plaza study, extra surveys."],
        "standard_activities": std,
    }
    msgs = [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"{instructions}\n\nRFP TEXT:\n{relevant_text(rfp.text)}"}]
    return call_json(db, msgs, purpose="rfp_scope", project_id=project.id, max_tokens=16000)


def apply_analysis(db: Session, project: Project, analysis: dict):
    """Turn the model's reading into scope items for the PM to confirm."""
    db.query(ScopeItem).filter(ScopeItem.project_id == project.id).delete()
    lib = db.query(LibraryActivity).order_by(LibraryActivity.sort).all()
    out_codes = {str(x.get("code")).strip(): x.get("reason", "") for x in analysis.get("not_in_scope") or []}
    for a in lib:
        status = "not_in_scope" if a.code in out_codes else "in_scope"
        db.add(ScopeItem(project_id=project.id, library_id=a.id, code=a.code, name=a.name, stage_no=a.stage_no,
                         status=status, reason=out_codes.get(a.code, ""), role_code=a.role_code))
    counters = {}
    for x in analysis.get("added") or []:
        try:
            st = int(str(x.get("stage", 0)).strip()[:1])
        except ValueError:
            st = 0
        counters[st] = counters.get(st, 0) + 1
        role = (x.get("role_hint") or "").upper().replace(" ", "_")
        db.add(ScopeItem(project_id=project.id, code=f"{st}.A{counters[st]}", name=x.get("name", "")[:500], stage_no=st,
                         status="added", rfp_reference=x.get("reference", ""), reason="In the RFP, not in the standard list",
                         role_code=role if role else None))
    if analysis.get("duration_days") and not project.duration_days:
        try:
            project.duration_days = int(analysis["duration_days"])
        except (TypeError, ValueError):
            pass
    stages = {s.no: s for s in db.query(Stage)}
    overrides = {}
    for s in analysis.get("stages") or []:
        try:
            no = int(s.get("stage"))
        except (TypeError, ValueError):
            continue
        if no in stages:
            overrides[str(no)] = {k: s.get(k) for k in ("draft_day", "final_day", "review_days", "payment_pct", "reference")}
    project.extra = {**(project.extra or {}), "rfp_stages": overrides, "rfp_notes": analysis.get("notes") or []}
    project.status = "scope_review"
