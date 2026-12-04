import logging
from typing import Optional

from sqlalchemy.orm import Session

from app.models.notification import Notification, NotificationType
from app.models.user import User
from app.services.email_service import send_email
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)


def create_notification(
    db: Session,
    *,
    user_id: int,
    title: str,
    message: str,
    notification_type: NotificationType = NotificationType.SYSTEM_ALERT,
    entity_type: Optional[str] = None,
    entity_id: Optional[int] = None,
    also_email: bool = False,
    also_sms: bool = False,
) -> Notification:
    email_sent = False
    sms_status = None

    user = db.query(User).filter(User.id == user_id).first()

    if also_email and user and user.email:
        delivery = send_email(
            db,
            recipient_email=user.email,
            subject=f"[Smart Survey] {title}",
            body_text=message,
            email_type=notification_type.value,
            dev_metadata={"entity_type": entity_type, "entity_id": entity_id},
        )
        email_sent = delivery.status == "sent"

    if also_sms and user and user.phone_number:
        # Optional SMS channel hook (logged in dev / ready for Twilio/SNS gateway)
        logger.info("[SMS OUTBOX] To: %s | %s: %s", user.phone_number, title, message)
        sms_status = "logged_dev"

    notif = Notification(
        user_id=user_id,
        title=title,
        message=message,
        notification_type=notification_type,
        entity_type=entity_type,
        entity_id=entity_id,
        email_sent=email_sent,
        sms_status=sms_status,
        is_read=False,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)

    ws_manager.schedule_user_notification(
        user_id,
        {
            "event": "notification",
            "id": notif.id,
            "title": notif.title,
            "message": notif.message,
            "notification_type": notif.notification_type.value,
            "entity_type": notif.entity_type,
            "entity_id": notif.entity_id,
            "created_at": notif.created_at.isoformat(),
        },
    )
    return notif
