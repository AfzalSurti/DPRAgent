"""Database tables.

Read docs/DATA_MODEL.md for the reasoning. In short:
- people and roles: User, Role, RoleHolder, ProjectRoleOverride
- the standard process: Stage, LibraryActivity
- a project and its scope: Project, RfpDocument, ScopeItem, ProjectActivity, ActivityFile, ExcessItem
- the project database: DataRow (every survey form / team / programme row), Photo
- the agent: Job, Report, SectionDraft, Review, Lesson, LlmCall
- everything else: InboxItem, Setting, AuditLog
"""
from datetime import date, datetime

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer,
                        String, Text, UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

# ---------- people ----------

ACCESS_LEVELS = ["admin", "dgm", "pm", "member", "field"]


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str | None] = mapped_column(String(200), nullable=True)
    access: Mapped[str] = mapped_column(String(20), default="member")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Role(Base):
    """A discipline role (LA, Traffic, ...). The role bot belongs to the role, not the person."""
    __tablename__ = "roles"
    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    keywords: Mapped[list] = mapped_column(JSON, default=list)   # activity-name keywords that route to this role
    sort: Mapped[int] = mapped_column(Integer, default=0)


class RoleHolder(Base):
    """Who holds a role company-wide. History is kept: the current holder has until_date NULL."""
    __tablename__ = "role_holders"
    id: Mapped[int] = mapped_column(primary_key=True)
    role_code: Mapped[str] = mapped_column(ForeignKey("roles.code"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    since_date: Mapped[date] = mapped_column(Date, default=date.today)
    until_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    user: Mapped[User] = relationship()


class ProjectRoleOverride(Base):
    """A project can give a role to someone other than the company-wide holder."""
    __tablename__ = "project_role_overrides"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    role_code: Mapped[str] = mapped_column(ForeignKey("roles.code"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    __table_args__ = (UniqueConstraint("project_id", "role_code"),)


# ---------- the standard process ----------

class Stage(Base):
    __tablename__ = "stages"
    no: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    draft_day: Mapped[int | None] = mapped_column(Integer, nullable=True)   # days from commencement (MoRTH RFP Enclosure III)
    final_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    review_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payment_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    payment_note: Mapped[str] = mapped_column(Text, default="")


class LibraryActivity(Base):
    """The standard activity list (163 at the start). Activities added from RFPs can be promoted here."""
    __tablename__ = "library_activities"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    stage_no: Mapped[int] = mapped_column(ForeignKey("stages.no"))
    group: Mapped[str | None] = mapped_column(String(40), nullable=True)
    parent_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    name: Mapped[str] = mapped_column(Text)
    clerical: Mapped[bool] = mapped_column(Boolean, default=False)
    role_code: Mapped[str | None] = mapped_column(ForeignKey("roles.code"), nullable=True)
    report_type: Mapped[str | None] = mapped_column(String(40), nullable=True)  # e.g. "inception" if the agent drafts it
    due_offset_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    inputs: Mapped[list] = mapped_column(JSON, default=list)   # what the role bot asks for
    sort: Mapped[int] = mapped_column(Integer, default=0)
    promoted_from_project: Mapped[int | None] = mapped_column(Integer, nullable=True)


# ---------- projects ----------

class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)                         # name of work
    short_name: Mapped[str] = mapped_column(String(120), default="")
    job_no: Mapped[str] = mapped_column(String(60), default="")
    road_no: Mapped[str] = mapped_column(String(60), default="")
    client: Mapped[str] = mapped_column(Text, default="")
    client_office: Mapped[str] = mapped_column(Text, default="")
    division: Mapped[str] = mapped_column(Text, default="")
    state: Mapped[str] = mapped_column(String(80), default="")
    districts: Mapped[str] = mapped_column(Text, default="")
    start_point: Mapped[str] = mapped_column(Text, default="")
    end_point: Mapped[str] = mapped_column(Text, default="")
    start_ch: Mapped[float | None] = mapped_column(Float, nullable=True)   # km
    end_ch: Mapped[float | None] = mapped_column(Float, nullable=True)     # km
    configuration: Mapped[str] = mapped_column(String(120), default="")  # e.g. "2-lane with paved shoulders"
    mode: Mapped[str] = mapped_column(String(40), default="")            # EPC / HAM / BOT
    terrain_hint: Mapped[str] = mapped_column(String(40), default="")
    loa_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    agreement_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)  # date of commencement
    duration_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    site_office: Mapped[str] = mapped_column(Text, default="")
    design_office: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="setup")      # setup, scope_review, active, completed
    pm_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    extra: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    @property
    def length_km(self):
        if self.start_ch is None or self.end_ch is None:
            return None
        return round(abs(self.end_ch - self.start_ch), 3)


class RfpDocument(Base):
    __tablename__ = "rfp_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    filename: Mapped[str] = mapped_column(String(300))
    path: Mapped[str] = mapped_column(Text)
    pages: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text, default="")
    analysis: Mapped[dict] = mapped_column(JSON, default=dict)   # stages, due days, payments found in the RFP
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SourceDocument(Base):
    """A document uploaded as a direct input to a report (RFP, work order, IRC manual, KMZ, team list, ...).

    The agent copies what is written in it into the data tables (specs/source_documents.yaml says which).
    `result` records what was filled, including the ids of the rows it created, so reading the document
    again replaces its own rows and never touches rows a person typed.
    """
    __tablename__ = "source_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    report_type: Mapped[str] = mapped_column(String(40), index=True)
    doc_key: Mapped[str] = mapped_column(String(80))
    filename: Mapped[str] = mapped_column(String(300))
    path: Mapped[str] = mapped_column(Text)
    pages: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="queued")   # queued / running / done / failed
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


SCOPE_STATUSES = ["in_scope", "added", "not_in_scope"]


class ScopeItem(Base):
    """One line of the RFP scope screen, proposed by the agent and confirmed by the PM."""
    __tablename__ = "scope_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    library_id: Mapped[int | None] = mapped_column(ForeignKey("library_activities.id"), nullable=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(Text)
    stage_no: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20))
    rfp_reference: Mapped[str] = mapped_column(Text, default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    role_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)


ACTIVITY_STATUSES = ["not_started", "in_progress", "review", "compliance", "submitted", "na"]


class ProjectActivity(Base):
    __tablename__ = "project_activities"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    library_id: Mapped[int | None] = mapped_column(ForeignKey("library_activities.id"), nullable=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(Text)
    stage_no: Mapped[int] = mapped_column(Integer)
    group: Mapped[str | None] = mapped_column(String(40), nullable=True)
    role_code: Mapped[str | None] = mapped_column(ForeignKey("roles.code"), nullable=True)
    scope: Mapped[str] = mapped_column(String(20), default="in_scope")   # in_scope / added / not_in_scope / excess
    status: Mapped[str] = mapped_column(String(20), default="not_started")
    clerical: Mapped[bool] = mapped_column(Boolean, default=False)
    report_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    inputs: Mapped[list] = mapped_column(JSON, default=list)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    started_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    submitted_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    pending_with: Mapped[str] = mapped_column(Text, default="")
    remark: Mapped[str] = mapped_column(Text, default="")
    sort: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class ActivityFile(Base):
    __tablename__ = "activity_files"
    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("project_activities.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10), default="input")   # input / output
    input_key: Mapped[str] = mapped_column(String(80), default="")
    filename: Mapped[str] = mapped_column(String(300))
    path: Mapped[str] = mapped_column(Text)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ExcessItem(Base):
    """Work the client asked for that is not in the RFP. Excess is always measured against the RFP."""
    __tablename__ = "excess_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(Text)
    request_letter: Mapped[str] = mapped_column(Text, default="")
    request_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    decision: Mapped[str] = mapped_column(String(20), default="pending")   # pending / declined / accepted
    work_done: Mapped[str] = mapped_column(Text, default="")
    claim_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    claim_status: Mapped[str] = mapped_column(String(30), default="")
    activity_id: Mapped[int | None] = mapped_column(ForeignKey("project_activities.id"), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# ---------- the project database ----------

class DataRow(Base):
    """One row of a project data form (T01..T12 survey tables, team, programme, ...).

    The columns of each form are defined in app/agent/forms.py; values live in `values`.
    Chainage columns are copied out so the checks can query them.
    """
    __tablename__ = "data_rows"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    form: Mapped[str] = mapped_column(String(20), index=True)
    values: Mapped[dict] = mapped_column(JSON, default=dict)
    ch_from: Mapped[float | None] = mapped_column(Float, nullable=True)
    ch_to: Mapped[float | None] = mapped_column(Float, nullable=True)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=True)   # area-context rows drafted by the agent start unconfirmed
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class FormConfirmation(Base):
    """'None at site' confirmation for an empty table, so the checks gate can pass."""
    __tablename__ = "form_confirmations"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    form: Mapped[str] = mapped_column(String(20))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    __table_args__ = (UniqueConstraint("project_id", "form"),)


class Photo(Base):
    __tablename__ = "photos"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    path: Mapped[str] = mapped_column(Text)
    filename: Mapped[str] = mapped_column(String(300))
    chainage: Mapped[float | None] = mapped_column(Float, nullable=True)
    side: Mapped[str] = mapped_column(String(10), default="")
    topic: Mapped[str] = mapped_column(String(40), default="general")   # general, carriageway, pavement, terrain, structures ...
    caption: Mapped[str] = mapped_column(Text, default="")
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# ---------- the agent ----------

class Job(Base):
    """The job queue. The API inserts; the worker claims with SELECT ... FOR UPDATE SKIP LOCKED."""
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)  # queued/running/done/failed
    progress: Mapped[int] = mapped_column(Integer, default=0)
    log: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


REPORT_STATUSES = ["generating", "in_review", "dgm_review", "approved", "submitted", "client_comments", "final"]


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    report_type: Mapped[str] = mapped_column(String(40))        # inception, qap
    revision: Mapped[str] = mapped_column(String(10), default="R0")
    status: Mapped[str] = mapped_column(String(20), default="generating")
    docx_path: Mapped[str] = mapped_column(Text, default="")
    letter_no: Mapped[str] = mapped_column(String(80), default="")
    letter_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SectionDraft(Base):
    __tablename__ = "section_drafts"
    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), index=True)
    section_key: Mapped[str] = mapped_column(String(40))
    number: Mapped[str] = mapped_column(String(20), default="")
    title: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(10))               # fixed / table / ai / mixed
    text: Mapped[str] = mapped_column(Text, default="")
    tables: Mapped[list] = mapped_column(JSON, default=list)     # [{caption, columns, rows}]
    facts: Mapped[dict] = mapped_column(JSON, default=dict)      # exactly what the model was given
    validation: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft / approved / sent_back / failed
    version: Mapped[int] = mapped_column(Integer, default=1)
    model: Mapped[str] = mapped_column(String(80), default="")
    prompt_version: Mapped[str] = mapped_column(String(20), default="")
    owner_role: Mapped[str | None] = mapped_column(String(40), nullable=True)
    locked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), index=True)
    draft_id: Mapped[int | None] = mapped_column(ForeignKey("section_drafts.id"), nullable=True)
    gate: Mapped[str] = mapped_column(String(20))                # person / dgm / client
    decision: Mapped[str] = mapped_column(String(20))            # approve / send_back / comment
    comment: Mapped[str] = mapped_column(Text, default="")
    task_id: Mapped[str] = mapped_column(String(40), default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Lesson(Base):
    """Experience: a reviewer's correction, turned into a rule a person approved."""
    __tablename__ = "lessons"
    id: Mapped[int] = mapped_column(primary_key=True)
    report_type: Mapped[str] = mapped_column(String(40))
    section_key: Mapped[str] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="proposed")   # proposed / approved / rejected
    source_review_id: Mapped[int | None] = mapped_column(ForeignKey("reviews.id"), nullable=True)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class LlmCall(Base):
    __tablename__ = "llm_calls"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    purpose: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(80))
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# ---------- everything else ----------

class InboxItem(Base):
    __tablename__ = "inbox_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role_code: Mapped[str | None] = mapped_column(String(40), nullable=True)   # which bot raised it
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    activity_id: Mapped[int | None] = mapped_column(ForeignKey("project_activities.id"), nullable=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("reports.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20))       # input / review / info
    dedupe_key: Mapped[str] = mapped_column(String(200), default="", index=True)
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(Text, default="")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="open")   # open / done
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    done_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str] = mapped_column(String(40), default="")
    entity_id: Mapped[str] = mapped_column(String(40), default="")
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
