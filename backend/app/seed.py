"""Create tables and load the standard process. Safe to run on every start (it upserts).

    python -m app.seed
"""
import json
import re

import yaml

from . import config
from .db import Base, engine, session_scope
from .models import LibraryActivity, Role, RoleHolder, Setting, Stage, User
from .security import hash_password


def slug_email(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", ".", name.lower()).strip(".") + "@" + config.ACCOUNT_DOMAIN


def seed():
    Base.metadata.create_all(engine)
    with session_scope() as db:
        for s in yaml.safe_load((config.SPECS_DIR / "stages.yaml").read_text(encoding="utf-8")):
            st = db.get(Stage, s["stage"]) or Stage(no=s["stage"])
            st.name = s["name"]
            for k in ("draft_day", "final_day", "review_days", "payment_pct"):
                setattr(st, k, s.get(k))
            st.payment_note = s.get("payment_note", "")
            db.merge(st)
        db.flush()
        roles = yaml.safe_load((config.SPECS_DIR / "roles.yaml").read_text(encoding="utf-8"))
        for i, r in enumerate(roles["roles"]):
            role = db.get(Role, r["code"]) or Role(code=r["code"])
            role.name, role.description, role.keywords, role.sort = r["name"], r.get("description", ""), r.get("keywords", []), i
            db.merge(role)
        db.flush()
        lib = json.loads((config.SPECS_DIR / "activity_library.json").read_text(encoding="utf-8"))
        existing = {a.code: a for a in db.query(LibraryActivity)}
        for a in lib:
            row = existing.get(a["code"]) or LibraryActivity(code=a["code"])
            for k in ("stage_no", "group", "parent_code", "name", "clerical", "role_code", "report_type", "due_offset_days", "inputs", "sort"):
                setattr(row, k, a.get(k))
            if a["code"] not in existing:
                db.add(row)
        db.flush()
        # projects created before a report agent existed: link their report activities to it, and replace a
        # generic "input files" request with the library's inputs (never overwrites what a person set)
        from .models import ProjectActivity
        lib_by = {a["code"]: a for a in lib if a.get("report_type")}
        for pa in db.query(ProjectActivity).filter(ProjectActivity.report_type.is_(None), ProjectActivity.code.in_(list(lib_by))):
            pa.report_type = lib_by[pa.code]["report_type"]
            if all(i.get("key") == "inputs" for i in (pa.inputs or [])):
                pa.inputs = lib_by[pa.code]["inputs"]
        db.flush()

        # first admin
        if db.query(User).count() == 0:
            if not config.ADMIN_PASSWORD:
                print("No users and no ADMIN_PASSWORD set: skipping admin creation")
            else:
                db.add(User(email=config.ADMIN_EMAIL.lower(), name="Administrator", access="admin",
                            password_hash=hash_password(config.ADMIN_PASSWORD)))
                print(f"Created admin {config.ADMIN_EMAIL}")
        db.flush()

        # people + default role holders (private file, only on the server)
        people_file = config.PRIVATE_DIR / "people.json"
        if people_file.exists():
            people = json.loads(people_file.read_text(encoding="utf-8"))
            by_name = {}
            for name in people.get("people", []):
                email = slug_email(name)
                u = db.query(User).filter_by(email=email).first()
                if not u:
                    u = User(email=email, name=name, access=people.get("access", {}).get(name, "member"), active=False)
                    db.add(u)
                    db.flush()
                by_name[name] = u
            for role_code, name in people.get("holders", {}).items():
                if name in by_name and db.get(Role, role_code) and not db.query(RoleHolder).filter_by(role_code=role_code).first():
                    db.add(RoleHolder(role_code=role_code, user_id=by_name[name].id))

        if not db.get(Setting, "model"):
            db.add(Setting(key="model", value={"v": config.DEFAULT_MODEL}))
        if not db.get(Setting, "monthly_limit_usd"):
            db.add(Setting(key="monthly_limit_usd", value={"v": 25}))
    print("seed done")


if __name__ == "__main__":
    seed()
