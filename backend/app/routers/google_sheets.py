"""Private, per-admin Google Drive exports of the existing response workbook."""
import base64
import hashlib
import json
import secrets
from datetime import date, datetime, timezone
from urllib.parse import urlencode, urlparse

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_jti, require_admin
from app.models.google_connection import GoogleConnection
from app.models.token import UserSession
from app.models.user import User, UserRole
from app.services.excel_export import build_response_workbook
from app.services.response_filters import IST

router = APIRouter(prefix="/admin/google", tags=["Google Sheets"])
SCOPE = "https://www.googleapis.com/auth/drive.file"
COOKIE = "survey_google_oauth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def configuration():
    settings = get_settings()
    if not all((settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET, settings.GOOGLE_REDIRECT_URI, settings.GOOGLE_TOKEN_ENCRYPTION_KEY)):
        return None
    uri = urlparse(settings.GOOGLE_REDIRECT_URI)
    frontend = urlparse(settings.FRONTEND_URL)
    if not uri.hostname or not frontend.hostname or uri.scheme not in ("http", "https") or frontend.scheme not in ("http", "https"):
        return None
    if (uri.scheme != "https" and uri.hostname not in ("localhost", "127.0.0.1")) or (frontend.scheme != "https" and frontend.hostname not in ("localhost", "127.0.0.1")):
        return None
    try:
        cipher = Fernet(settings.GOOGLE_TOKEN_ENCRYPTION_KEY.encode())
    except (ValueError, TypeError):
        return None
    return settings, cipher


def configured():
    result = configuration()
    if not result:
        raise HTTPException(503, "Google Sheets is not configured. Ask the administrator to configure Google OAuth on the server.")
    return result


@router.get("/status")
def google_status(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    ready = configuration() is not None
    return {"configured": ready, "connected": bool(ready and db.get(GoogleConnection, admin.id))}


@router.post("/connect")
def connect_google(response: Response, force_consent: bool = False, admin: User = Depends(require_admin), jti: str = Depends(get_current_jti)):
    settings, cipher = configured()
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    cookie = cipher.encrypt(json.dumps({"state": state, "verifier": verifier, "user_id": admin.id, "jti": jti}).encode()).decode()
    response.set_cookie(COOKIE, cookie, max_age=600, httponly=True, secure=urlparse(settings.GOOGLE_REDIRECT_URI).scheme == "https", samesite="lax", path="/api/v1/admin/google")
    parameters = {"client_id": settings.GOOGLE_CLIENT_ID, "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                  "response_type": "code", "scope": SCOPE, "access_type": "offline",
                  "include_granted_scopes": "true", "state": state,
                  "code_challenge": challenge, "code_challenge_method": "S256",
                  "login_hint": admin.email}
    if force_consent:
        parameters["prompt"] = "consent"
    query = urlencode(parameters)
    return {"authorization_url": "https://accounts.google.com/o/oauth2/v2/auth?" + query}


@router.get("/callback")
def google_callback(code: str = "", state: str = "", error: str = "", cookie: str | None = Cookie(None, alias=COOKIE), db: Session = Depends(get_db)):
    settings, cipher = configured()
    result = "failed"
    try:
        payload = json.loads(cipher.decrypt((cookie or "").encode(), ttl=600))
        if error or not code or not state or not secrets.compare_digest(state, payload["state"]):
            raise ValueError("Invalid authorization response")
        session = db.query(UserSession).filter_by(jti=payload["jti"], user_id=payload["user_id"], revoked_at=None).first()
        now = datetime.now(timezone.utc)
        expires = session.expires_at if session else now
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        user = db.get(User, payload["user_id"])
        if not session or expires <= now or not user or not user.is_active or user.role != UserRole.ADMIN:
            raise ValueError("Session expired")
        with httpx.Client(timeout=20) as client:
            token_response = client.post(TOKEN_URL, data={"code": code, "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET, "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code", "code_verifier": payload["verifier"]})
            token_response.raise_for_status()
            tokens = token_response.json()
        if SCOPE not in tokens.get("scope", "").split():
            raise ValueError("Google did not grant Drive access")
        if not tokens.get("refresh_token"):
            # Google may omit a refresh token for a previously approved grant.
            # A fresh consent is needed; never attach another account's old token.
            result = "needs_consent"
            raise ValueError("Google did not issue offline access")
        connection = db.get(GoogleConnection, user.id)
        if not connection:
            connection = GoogleConnection(user_id=user.id, refresh_token_ciphertext="")
            db.add(connection)
        connection.refresh_token_ciphertext = cipher.encrypt(tokens["refresh_token"].encode()).decode()
        db.commit()
        result = "connected"
    except (InvalidToken, ValueError, KeyError, TypeError, httpx.HTTPError):
        db.rollback()
    redirect = RedirectResponse(settings.FRONTEND_URL.rstrip("/") + "/admin/responses?google=" + result, status_code=303)
    redirect.delete_cookie(COOKIE, path="/api/v1/admin/google")
    return redirect


@router.post("/export")
def export_google(survey_id: int | None = Query(None, gt=0), surveyor_id: int | None = Query(None, gt=0),
                  search: str | None = Query(None, max_length=255), district: str | None = Query(None, max_length=255),
                  date_from: date | None = None, date_to: date | None = None,
                  admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    settings, cipher = configured()
    connection = db.get(GoogleConnection, admin.id)
    if not connection:
        raise HTTPException(409, "Connect your Google account before opening a spreadsheet.")
    try:
        refresh_token = cipher.decrypt(connection.refresh_token_ciphertext.encode()).decode()
    except (InvalidToken, ValueError):
        raise HTTPException(409, "Google connection cannot be read. Please reconnect your Google account.")
    try:
        with httpx.Client(timeout=120) as client:
            token_response = client.post(TOKEN_URL, data={"client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET, "refresh_token": refresh_token, "grant_type": "refresh_token"})
            if token_response.status_code in (400, 401):
                raise HTTPException(409, "Google authorization has expired. Please reconnect your Google account.")
            token_response.raise_for_status()
            access_token = token_response.json()["access_token"]
            workbook = build_response_workbook(db, survey_id=survey_id, surveyor_id=surveyor_id, search=search,
                                               district=district, date_from=date_from, date_to=date_to)
            try:
                boundary = "survey_" + secrets.token_hex(16)
                metadata = json.dumps({"name": f"SurveySense Responses {datetime.now(IST):%Y-%m-%d}", "mimeType": "application/vnd.google-apps.spreadsheet"}).encode()
                prefix = b"--" + boundary.encode() + b"\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n" + metadata + b"\r\n--" + boundary.encode() + b"\r\nContent-Type: " + XLSX.encode() + b"\r\n\r\n"
                suffix = b"\r\n--" + boundary.encode() + b"--\r\n"
                workbook.seek(0, 2)
                size = workbook.tell()
                workbook.seek(0)
                def body():
                    yield prefix
                    while chunk := workbook.read(65536):
                        yield chunk
                    yield suffix
                upload = client.post("https://www.googleapis.com/upload/drive/v3/files", params={"uploadType": "multipart", "fields": "id,webViewLink"},
                    headers={"Authorization": "Bearer " + access_token, "Content-Type": "multipart/related; boundary=" + boundary,
                             "Content-Length": str(len(prefix) + size + len(suffix))}, content=body())
                upload.raise_for_status()
                data = upload.json()
                link = data.get("webViewLink", "")
                parsed = urlparse(link)
                if parsed.scheme != "https" or parsed.netloc != "docs.google.com" or not parsed.path.startswith("/spreadsheets/d/"):
                    raise ValueError("Google did not return a spreadsheet link")
                return {"url": link}
            finally:
                workbook.close()
    except HTTPException:
        raise
    except (httpx.HTTPError, KeyError, ValueError):
        raise HTTPException(502, "Could not create the spreadsheet in Google Drive. Please try again.")
