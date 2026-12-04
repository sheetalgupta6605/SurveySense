from email.message import EmailMessage
import base64
import json
import html
import re
import socket
from urllib import error as urlerror, request as urlrequest
import logging
import smtplib
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.email_outbox import EmailOutbox

logger = logging.getLogger(__name__)
settings = get_settings()


def _smtp_configured() -> bool:
    return bool(settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD)


def _brevo_error_detail(exc, recipient_email, subject, body_text, body_html):
    # Provider errors are untrusted and may echo request data. Keep diagnostics
    # bounded and remove credentials, addresses, links, codes and message content.
    code, message = "unknown", "No safe provider message available."
    try:
        raw = exc.read(8192)
        data = json.loads(raw.decode("utf-8", errors="replace"))
        raw_code = str(data.get("code", ""))
        if re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.-]{0,79}", raw_code):
            code = raw_code
        raw_message = data.get("message")
        if isinstance(raw_message, str):
            message = raw_message[:1000]
            for secret in (settings.BREVO_API_KEY, recipient_email, settings.BREVO_FROM_EMAIL, subject, body_text, body_html):
                if secret and len(secret) >= 4:
                    message = message.replace(secret, "[redacted]")
            message = re.sub(r"https?://[^\s<>]+", "[link]", message, flags=re.I)
            message = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[email]", message)
            message = re.sub(r"(?i)(bearer|api[-_ ]?key)\s*[:=]?\s*[^\s,;]+", r"\1 [redacted]", message)
            message = re.sub(r"(?i)xkeysib-[a-z0-9-]+", "[redacted]", message)
            message = re.sub(r"\b[A-Za-z0-9_-]{32,}\b", "[redacted]", message)
            message = re.sub(r"\b\d{4,}\b", "[redacted]", message)
            message = re.sub(r"[\x00-\x1f\x7f]+", " ", message).strip()[:300] or "No safe provider message available."
        if settings.BREVO_API_KEY and settings.BREVO_API_KEY in code:
            code = "redacted"
    except (AttributeError, TypeError, ValueError, OSError):
        pass
    return f"Brevo HTTP {exc.code} (code: {code}): {message}"


def _send_via_brevo(recipient_email, subject, body_text, body_html, attachments):
    sender = settings.BREVO_FROM_EMAIL.strip()
    if not sender:
        raise ValueError("Brevo sender is not configured. Set BREVO_FROM_EMAIL to a verified sender.")
    payload = {
        "sender": {"email": sender, "name": settings.SMTP_FROM_NAME},
        "to": [{"email": recipient_email}],
        "subject": subject,
        "textContent": body_text,
        "htmlContent": body_html or f"<html><body><pre style=\"white-space: pre-wrap; font-family: sans-serif;\">{html.escape(body_text)}</pre></body></html>",
    }
    if attachments:
        payload["attachment"] = [{"name": item[0], "content": base64.b64encode(item[1]).decode("ascii")} for item in attachments]
    request = urlrequest.Request(
        "https://api.brevo.com/v3/smtp/email", data=json.dumps(payload).encode("utf-8"),
        headers={"api-key": settings.BREVO_API_KEY.strip(), "Content-Type": "application/json", "Accept": "application/json"}, method="POST",
    )
    try:
        with urlrequest.urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
            if not 200 <= response.status < 300 or not result.get("messageId"):
                raise ValueError("Brevo did not confirm acceptance of the email.")
    except urlerror.HTTPError as exc:
        raise ValueError(_brevo_error_detail(exc, recipient_email, subject, body_text, body_html)) from None
    except (urlerror.URLError, TimeoutError, socket.timeout):
        raise ValueError("Could not reach Brevo. Check the server network connection and try again.") from None


def _send_via_resend(recipient_email, subject, body_text, body_html, attachments):
    sender = settings.RESEND_FROM_EMAIL.strip()
    if not sender:
        raise ValueError("Resend sender is not configured. Set RESEND_FROM_EMAIL to a verified sender.")
    payload = {"from": sender, "to": [recipient_email], "subject": subject, "text": body_text}
    if body_html:
        payload["html"] = body_html
    if attachments:
        payload["attachments"] = [{"filename": item[0], "content": base64.b64encode(item[1]).decode("ascii")} for item in attachments]
    request = urlrequest.Request("https://api.resend.com/emails", data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}", "Content-Type": "application/json"}, method="POST")
    try:
        with urlrequest.urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
            if not 200 <= response.status < 300 or not result.get("id"):
                raise ValueError("Email provider did not confirm acceptance.")
    except urlerror.HTTPError as exc:
        if exc.code in (401, 403):
            raise ValueError("Email provider rejected the API key or sender. Check the key and verified sender domain.") from None
        if exc.code == 429:
            raise ValueError("Email provider rate limit reached. Please try again later.") from None
        if 400 <= exc.code < 500:
            raise ValueError("Email provider rejected the recipient or message. Check the address and verified sender.") from None
        raise ValueError("Email provider is temporarily unavailable. Please try again.") from None
    except (urlerror.URLError, TimeoutError, socket.timeout):
        raise ValueError("Could not reach the email provider. Check the server network connection and try again.") from None


def send_email(
    db: Session,
    *,
    recipient_email: str,
    subject: str,
    body_text: str,
    body_html: Optional[str] = None,
    email_type: str,
    dev_metadata: Optional[dict] = None,
    attachments: Optional[list[tuple[str, bytes, str]]] = None,
) -> EmailOutbox:
    sensitive_verification = email_type in {"email_verification", "admin_invitation", "admin_password_changed", "password_reset"}
    status_val = "failed" if sensitive_verification or email_type == "survey_report_pdf" else "logged_dev"
    error_msg = None

    if settings.BREVO_API_KEY:
        status_val = "failed"
        try:
            _send_via_brevo(recipient_email, subject, body_text, body_html, attachments)
            status_val = "sent"
        except ValueError as exc:
            error_msg = str(exc)
            logger.warning("Brevo email delivery failed | type=%s | reason=%s", email_type, error_msg)
        except Exception:
            error_msg = "Brevo returned an unexpected response. Please try again."
            logger.error("Brevo email delivery failed | type=%s", email_type)
    elif settings.RESEND_API_KEY:
        status_val = "failed"
        try:
            _send_via_resend(recipient_email, subject, body_text, body_html, attachments)
            status_val = "sent"
        except ValueError as exc:
            error_msg = str(exc)
            logger.warning("Resend email delivery failed | type=%s | reason=%s", email_type, error_msg)
        except Exception:
            error_msg = "Email provider returned an unexpected response. Please try again."
            logger.error("Resend email delivery failed | type=%s", email_type)
    elif _smtp_configured():
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"
            msg["To"] = recipient_email
            msg.set_content(body_text)
            if body_html:
                msg.add_alternative(body_html, subtype="html")
            for filename, content, mime_type in attachments or []:
                maintype, subtype = mime_type.split("/", 1)
                msg.add_attachment(content, maintype=maintype, subtype=subtype, filename=filename)
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                if settings.SMTP_USE_TLS:
                    server.ehlo()
                    server.starttls()
                    server.ehlo()
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                refused = server.send_message(msg)
                if refused:
                    raise smtplib.SMTPRecipientsRefused(refused)
            status_val = "sent"
            logger.info("Email accepted via SMTP | type=%s", email_type)
        except Exception as exc:
            logger.error("SMTP delivery failed | type=%s | error=%s", email_type, type(exc).__name__)
            status_val = "failed"
            if email_type == "survey_report_pdf":
                if isinstance(exc, smtplib.SMTPAuthenticationError):
                    error_msg = "Email server authentication failed. Check the SMTP settings."
                elif isinstance(exc, smtplib.SMTPRecipientsRefused):
                    error_msg = "The email server rejected the recipient address."
                else:
                    error_msg = "Could not send through the email server. Check its connection and configuration."
            else:
                error_msg = str(exc)
    else:
        if sensitive_verification or email_type == "survey_report_pdf":
            error_msg = "Email delivery is not configured. Configure an email provider and try again."
        logger.info("Email delivery not configured | type=%s", email_type)

    outbox = EmailOutbox(
        recipient_email=recipient_email,
        subject=subject,
        body_text="Verification message omitted for security." if sensitive_verification else body_text,
        body_html=None if sensitive_verification else body_html,
        email_type=email_type,
        status=status_val,
        error_message=error_msg,
        dev_metadata=dev_metadata if settings.ENVIRONMENT == "development" and not sensitive_verification else None,
    )
    db.add(outbox)
    db.commit()
    db.refresh(outbox)
    return outbox


def send_verification_email(
    db: Session,
    *,
    recipient_email: str,
    full_name: str,
    raw_token: str,
    otp: str,
) -> EmailOutbox:
    verify_url = f"{settings.FRONTEND_URL}/verify-email?token={raw_token}"
    subject = "Verify your email - Smart Survey System"
    body_text = (
        f"Hello {full_name},\n\n"
        f"Thank you for registering with Smart Survey & Live Field Survey Management System.\n\n"
        f"Verify your email using this link:\n{verify_url}\n\n"
        f"Or enter this 6-digit verification OTP: {otp}\n\n"
        f"This link and OTP expire in 24 hours and can only be used once.\n"
    )
    body_html = f"""
    <div style="font-family: Arial, sans-serif; color: #064e3b; max-width: 560px; margin: auto;">
      <h2>Welcome to Smart Survey, {full_name}</h2>
      <p>Please verify your email address to complete your registration.</p>
      <p style="margin: 24px 0;">
        <a href="{verify_url}" style="background: #065f46; color: #fff; padding: 12px 20px; text-decoration: none; border-radius: 6px;">
          Verify Email Address
        </a>
      </p>
      <p>Or use this 6-digit verification code: <strong style="font-size: 18px; letter-spacing: 2px;">{otp}</strong></p>
      <p style="font-size: 12px; color: #4b5563;">This verification link and OTP expire in 24 hours and are single-use.</p>
    </div>
    """
    return send_email(
        db,
        recipient_email=recipient_email,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        email_type="email_verification",
    )


def send_approval_status_email(
    db: Session,
    *,
    recipient_email: str,
    full_name: str,
    approved: bool,
    reason: Optional[str] = None,
) -> EmailOutbox:
    if approved:
        subject = "Your Surveyor Account is Approved - Smart Survey System"
        body_text = (
            f"Hello {full_name},\n\n"
            f"Great news! Your surveyor registration has been approved by an administrator.\n"
            f"You can now log in at {settings.FRONTEND_URL}/login and access your surveyor dashboard.\n"
        )
        email_type = "account_approved"
    else:
        subject = "Surveyor Application Update - Smart Survey System"
        body_text = (
            f"Hello {full_name},\n\n"
            f"Your surveyor registration could not be approved at this time.\n"
            f"Reason: {reason or 'Not specified'}\n"
        )
        email_type = "account_rejected"

    return send_email(
        db,
        recipient_email=recipient_email,
        subject=subject,
        body_text=body_text,
        email_type=email_type,
        dev_metadata={"approved": approved, "reason": reason},
    )


def send_password_reset_email(
    db: Session,
    *,
    recipient_email: str,
    full_name: str,
    raw_token: str,
) -> EmailOutbox:
    reset_url = f"{settings.FRONTEND_URL}/reset-password?token={raw_token}"
    subject = "Password Reset Request - Smart Survey System"
    body_text = (
        f"Hello {full_name},\n\n"
        f"We received a request to reset your password.\n"
        f"Reset your password using this link:\n{reset_url}\n\n"
        f"This link expires in 1 hour and can only be used once.\n"
    )
    return send_email(
        db,
        recipient_email=recipient_email,
        subject=subject,
        body_text=body_text,
        email_type="password_reset",
        dev_metadata={"reset_url": reset_url, "token": raw_token},
    )


def send_admin_password_changed_email(db: Session, *, recipient_email: str, full_name: str, new_password: str) -> EmailOutbox:
    return send_email(
        db,
        recipient_email=recipient_email,
        subject="Your SurveySense password was changed",
        body_text=(f"Hello {full_name},\n\nAn administrator changed your SurveySense password.\n"
                   f"Your new password: {new_password}\n\n"
                   "Please sign in and change it to a private password. If you did not expect this change, contact your administrator."),
        email_type="admin_password_changed",
    )


def send_admin_invitation_email(
    db: Session,
    *,
    recipient_email: str,
    full_name: str,
    role: str,
    raw_token: str,
    otp: str,
    temporary_password: Optional[str] = None,
) -> EmailOutbox:
    verify_url = f"{settings.FRONTEND_URL}/verify-email?token={raw_token}"
    subject = "You've been invited to Smart Survey System"
    pw_line = f"Temporary Password: {temporary_password}\n" if temporary_password else ""
    body_text = (
        f"Hello {full_name},\n\n"
        f"An administrator has created a {role} account for you on Smart Survey System.\n"
        f"{pw_line}"
        f"Please verify your email here: {verify_url}\n"
        f"Or use OTP: {otp}\n"
    )
    return send_email(
        db,
        recipient_email=recipient_email,
        subject=subject,
        body_text=body_text,
        email_type="admin_invitation",
    )
