"""Logins, users, discipline roles and handover."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import config
from ..audit import audit
from ..db import get_db
from ..deps import get_or_404
from ..models import (ACCESS_LEVELS, InboxItem, ProjectRoleOverride, Role, RoleHolder, SectionDraft, User)
from ..security import (COOKIE, check_password, current_user, hash_password, login_allowed, make_token,
                        record_failed_login, require)
from ..services import roles_of

router = APIRouter(prefix="/api")


def user_out(u: User, db=None):
    out = {"id": u.id, "email": u.email, "name": u.name, "access": u.access, "active": u.active,
           "has_password": bool(u.password_hash)}
    if db is not None:
        out["roles"] = roles_of(db, u.id)
    return out


class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    key = f"{request.client.host if request.client else ''}:{body.email.lower()}"
    if not login_allowed(key):
        raise HTTPException(429, "Too many attempts. Wait 10 minutes and try again.")
    u = db.query(User).filter(User.email == body.email.strip().lower()).first()
    if not u or not u.active or not check_password(body.password, u.password_hash):
        record_failed_login(key)
        raise HTTPException(401, "Wrong email or password")
    response.set_cookie(COOKIE, make_token(u), httponly=True, secure=config.COOKIE_SECURE, samesite="lax",
                        max_age=config.SESSION_DAYS * 86400, path="/")
    audit(db, u.id, "login", "user", u.id)
    db.commit()
    return user_out(u, db)


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return user_out(user, db)


class PasswordIn(BaseModel):
    current: str
    new: str


@router.post("/auth/password")
def change_password(body: PasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not check_password(body.current, user.password_hash):
        raise HTTPException(400, "Current password is wrong")
    if len(body.new) < 8:
        raise HTTPException(400, "Use at least 8 characters")
    user.password_hash = hash_password(body.new)
    audit(db, user.id, "password_change", "user", user.id)
    db.commit()
    return {"ok": True}


# ---------- users (admin) ----------

@router.get("/users")
def list_users(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [user_out(u, db) for u in db.query(User).order_by(User.active.desc(), User.name)]


class UserIn(BaseModel):
    email: str
    name: str
    access: str = "member"
    active: bool = True
    password: str | None = None


@router.post("/users")
def create_user(body: UserIn, admin: User = Depends(require("admin")), db: Session = Depends(get_db)):
    if body.access not in ACCESS_LEVELS:
        raise HTTPException(400, "Unknown access level")
    if db.query(User).filter(User.email == body.email.lower()).first():
        raise HTTPException(400, "That email already has an account")
    u = User(email=body.email.strip().lower(), name=body.name.strip(), access=body.access, active=body.active,
             password_hash=hash_password(body.password) if body.password else None)
    db.add(u)
    db.flush()
    audit(db, admin.id, "user_create", "user", u.id, email=u.email, access=u.access)
    db.commit()
    return user_out(u, db)


class UserPatch(BaseModel):
    name: str | None = None
    email: str | None = None
    access: str | None = None
    active: bool | None = None
    password: str | None = None


@router.patch("/users/{uid}")
def update_user(uid: int, body: UserPatch, admin: User = Depends(require("admin")), db: Session = Depends(get_db)):
    u = get_or_404(db, User, uid, "user")
    changes = body.model_dump(exclude_none=True)
    if "access" in changes and changes["access"] not in ACCESS_LEVELS:
        raise HTTPException(400, "Unknown access level")
    if "password" in changes:
        if len(changes["password"]) < 8:
            raise HTTPException(400, "Use at least 8 characters")
        u.password_hash = hash_password(changes.pop("password"))
        changes["password"] = "(reset)"
    for k, v in changes.items():
        if k != "password":
            setattr(u, k, v.strip().lower() if k == "email" else v)
    audit(db, admin.id, "user_update", "user", u.id, **changes)
    db.commit()
    return user_out(u, db)


# ---------- roles ----------

@router.get("/roles")
def list_roles(user: User = Depends(current_user), db: Session = Depends(get_db)):
    out = []
    for r in db.query(Role).order_by(Role.sort):
        holder = db.query(RoleHolder).filter(RoleHolder.role_code == r.code, RoleHolder.until_date.is_(None)).first()
        history = db.query(RoleHolder).filter(RoleHolder.role_code == r.code, RoleHolder.until_date.isnot(None)).order_by(RoleHolder.until_date.desc()).all()
        open_items = db.query(InboxItem).filter(InboxItem.role_code == r.code, InboxItem.status == "open").count()
        out.append({"code": r.code, "name": r.name, "description": r.description, "keywords": r.keywords,
                    "holder": user_out(holder.user) if holder else None, "since": holder.since_date.isoformat() if holder else None,
                    "history": [{"user": h.user.name, "from": h.since_date.isoformat(), "to": h.until_date.isoformat()} for h in history],
                    "open_items": open_items})
    return out


class HandoverIn(BaseModel):
    user_id: int
    note: str = ""


@router.post("/roles/{code}/handover")
def handover(code: str, body: HandoverIn, admin: User = Depends(require("dgm")), db: Session = Depends(get_db)):
    """Move a role to a new person. Their inbox, open drafts and history go with the role; the date is logged."""
    role = get_or_404(db, Role, code, "role")
    new = get_or_404(db, User, body.user_id, "user")
    cur = db.query(RoleHolder).filter(RoleHolder.role_code == code, RoleHolder.until_date.is_(None)).first()
    old_id = cur.user_id if cur else None
    if cur:
        if cur.user_id == new.id:
            return {"ok": True}
        cur.until_date = date.today()
    db.add(RoleHolder(role_code=code, user_id=new.id, since_date=date.today()))
    moved = 0
    if old_id:
        for it in db.query(InboxItem).filter(InboxItem.role_code == code, InboxItem.user_id == old_id, InboxItem.status == "open"):
            it.user_id = new.id
            moved += 1
        for d in db.query(SectionDraft).filter(SectionDraft.owner_role == code, SectionDraft.locked_by == old_id):
            d.locked_by = None
    audit(db, admin.id, "role_handover", "role", code, old_user=old_id, new_user=new.id, moved_items=moved, note=body.note)
    db.commit()
    return {"ok": True, "moved_items": moved, "role": role.name}


@router.get("/projects/{pid}/role-overrides")
def list_overrides(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"role_code": o.role_code, "user_id": o.user_id, "user": db.get(User, o.user_id).name}
            for o in db.query(ProjectRoleOverride).filter_by(project_id=pid)]


class OverrideIn(BaseModel):
    role_code: str
    user_id: int | None


@router.put("/projects/{pid}/role-overrides")
def set_override(pid: int, body: OverrideIn, user: User = Depends(require("pm")), db: Session = Depends(get_db)):
    ov = db.query(ProjectRoleOverride).filter_by(project_id=pid, role_code=body.role_code).first()
    if body.user_id is None:
        if ov:
            db.delete(ov)
    elif ov:
        ov.user_id = body.user_id
    else:
        db.add(ProjectRoleOverride(project_id=pid, role_code=body.role_code, user_id=body.user_id))
    audit(db, user.id, "role_override", "project", pid, project_id=pid, role=body.role_code, user_id=body.user_id)
    db.commit()
    return {"ok": True}
