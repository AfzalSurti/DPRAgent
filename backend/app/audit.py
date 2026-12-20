from sqlalchemy.orm import Session

from .models import AuditLog


def audit(db: Session, user_id, action: str, entity: str = "", entity_id="", project_id=None, **detail):
    """Record who did what. Called for every change and every approval."""
    db.add(AuditLog(user_id=user_id, action=action, entity=entity, entity_id=str(entity_id or ""),
                    project_id=project_id, detail=detail))
