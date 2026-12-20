"""Area context (geography, economy, population, road network) and lesson proposals.

Area context: the agent drafts from general public knowledge and names a source for each item.
Every row is saved UNCONFIRMED; the checks gate stays shut until a person confirms each one.
"""
from sqlalchemy.orm import Session

from ..models import DataRow, Lesson, Project, Review, SectionDraft
from .llm import call_json

AREA_SYSTEM = """You help a highway consultant in India write the area context of an Inception Report.
Write short factual notes about the state and districts given. Use only widely published facts
(Census of India 2011, state government and district websites, Economic Survey). For each note give
the source you rely on. If you are not sure of a figure, leave the figure out rather than guess.
Reply as JSON: {"notes": [{"topic": "geography|economy|population|road_network|climate|soil", "text": "...", "source": "..."}]}"""


def draft_area(db: Session, project: Project, user_id=None) -> int:
    msg = {"state": project.state, "districts": project.districts, "road": project.road_no,
           "from": project.start_point, "to": project.end_point,
           "want": "6 to 10 notes covering geography, climate, population, economy, road network and soil"}
    out = call_json(db, [{"role": "system", "content": AREA_SYSTEM}, {"role": "user", "content": str(msg)}],
                    purpose="area_context", project_id=project.id)
    n = 0
    valid = {"geography", "economy", "population", "road_network", "climate", "soil", "constraints", "other"}
    for note in out.get("notes") or []:
        topic = note.get("topic") if note.get("topic") in valid else "other"
        db.add(DataRow(project_id=project.id, form="AREA", confirmed=False, updated_by=user_id,
                       values={"topic": topic, "text": note.get("text", ""), "source": (note.get("source") or "Agent draft") + " — drafted by agent, verify"}))
        n += 1
    return n


LESSON_SYSTEM = """A reviewer sent back a section of a highway DPR report with a comment. Turn the comment into ONE short,
general rule that would help write this section better on ANY future project (not just this one).
Do not mention this project's names or numbers. If the comment is only about this project's data, say so.
Reply as JSON: {"lesson": "...", "general": true|false}"""


def propose_lesson(db: Session, review: Review) -> Lesson | None:
    draft = db.get(SectionDraft, review.draft_id) if review.draft_id else None
    if not draft:
        return None
    from ..models import Report
    report = db.get(Report, review.report_id)
    out = call_json(db, [{"role": "system", "content": LESSON_SYSTEM},
                         {"role": "user", "content": str({"section": draft.title, "text": draft.text[:3000], "comment": review.comment})}],
                    purpose="lesson", project_id=report.project_id if report else None)
    if not out.get("lesson") or out.get("general") is False:
        return None
    lesson = Lesson(report_type=report.report_type, section_key=draft.section_key, text=out["lesson"][:1000],
                    status="proposed", source_review_id=review.id)
    db.add(lesson)
    return lesson
