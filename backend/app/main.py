from contextlib import asynccontextmanager
import logging
import re

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.deps import get_current_user
from app.models.user import User, UserRole
from app.models.response import Response as SurveyResponse
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.profile import router as profile_router
from app.routers.surveys import admin_surveys_router, surveyor_router
from app.routers.users import router as admin_users_router
from app.routers.survey_builder import router as survey_builder_router
from app.routers.assignments import admin_router as assignments_admin_router
from app.routers.assignments import surveyor_router as assignments_surveyor_router
from app.routers.field_ops import surveyor_router as field_ops_surveyor_router
from app.routers.field_ops import admin_router as field_ops_admin_router
from app.routers.ws_live import router as ws_live_router
from app.routers.teams import router as teams_router
from app.routers.notifications import router as notifications_router
from app.routers.analytics_reports import router as analytics_reports_router
from app.routers.google_sheets import router as google_sheets_router
from app.seed import seed_default_admin

logging.basicConfig(level=logging.INFO)


class RedactWebSocketTokens(logging.Filter):
    def filter(self, record):
        message = record.getMessage()
        message = re.sub(r"(?i)([?&](?:token|access_token)=)[^&\s\"']+", r"\1[REDACTED]", message)
        message = re.sub(r"(?i)([\"']token[\"']\s*:\s*[\"'])[^\"']+", r"\1[REDACTED]", message)
        record.msg, record.args = message, ()
        return True


for logger_name in ("uvicorn.error", "uvicorn.access", "websockets.server", "websockets.protocol"):
    logging.getLogger(logger_name).addFilter(RedactWebSocketTokens())

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        seed_default_admin(db)
    except Exception as exc:
        logging.getLogger(__name__).warning("Startup seed skipped or failed: %s", exc)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(self)"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
        response.headers["Pragma"] = "no-cache"
    return response

@app.get("/uploads/{file_path:path}")
def protected_upload(file_path: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    root = settings.upload_path.resolve()
    target = (root / file_path).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found.")
    stored_path = "/uploads/" + file_path
    owner = db.query(User).filter(or_(User.profile_photo_path == stored_path, User.supporting_doc_path == stored_path)).first()
    response = db.query(SurveyResponse).filter(SurveyResponse.photo_path == stored_path).first()
    permitted = (owner and (user.role == UserRole.ADMIN or owner.id == user.id)) or (response and (user.role == UserRole.ADMIN or response.surveyor_id == user.id))
    if not permitted:
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(target, headers={"Cache-Control": "no-store, private", "X-Content-Type-Options": "nosniff"})

api_prefix = "/api/v1"
app.include_router(auth_router, prefix=api_prefix)
app.include_router(admin_router, prefix=api_prefix)
app.include_router(admin_users_router, prefix=api_prefix)
app.include_router(admin_surveys_router, prefix=api_prefix)
app.include_router(profile_router, prefix=api_prefix)
app.include_router(surveyor_router, prefix=api_prefix)
app.include_router(survey_builder_router, prefix=api_prefix)
app.include_router(assignments_admin_router, prefix=api_prefix)
app.include_router(assignments_surveyor_router, prefix=api_prefix)
app.include_router(field_ops_surveyor_router, prefix=api_prefix)
app.include_router(field_ops_admin_router, prefix=api_prefix)
app.include_router(ws_live_router, prefix=api_prefix)
app.include_router(teams_router, prefix=api_prefix)
app.include_router(notifications_router, prefix=api_prefix)
app.include_router(analytics_reports_router, prefix=api_prefix)
app.include_router(google_sheets_router, prefix=api_prefix)


@app.get("/api/v1/health")
def health_check():
    return {"status": "ok", "phase": 4, "environment": settings.ENVIRONMENT}
