from typing import Optional

from sqlalchemy.orm import Session

from app.models.activity_log import ActivityLog


def log_activity(
    db: Session,
    *,
    actor_id: Optional[int],
    action: str,
    entity_type: str,
    entity_id: Optional[int],
    description: str,
    metadata_json: Optional[dict] = None,
) -> ActivityLog:
    entry = ActivityLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        description=description,
        metadata_json=metadata_json,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
