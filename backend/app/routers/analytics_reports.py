from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response as FastAPIResponse
from jose import JWTError, jwt
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.time_utils import as_ist
from app.core.deps import require_admin
from app.models.assignment import AssignmentStatus, SurveyAssignment
from app.models.permission import PermissionCode
from app.models.question import QuestionType, SurveyQuestion
from app.models.response import Response, ResponseAnswer
from app.models.survey import Survey, SurveyStatus
from app.models.user import User
from app.services.activity_service import log_activity
from app.services.email_service import send_email
from app.services.pdf_service import build_survey_report_pdf

settings = get_settings()
router = APIRouter(tags=["Analytics & PDF Reports"])


class EmailReportRequest(BaseModel):
    recipient_email: EmailStr
    message: Optional[str] = None


@router.get("/admin/analytics/overview")
def get_analytics_overview(
    survey_id: Optional[int] = Query(None),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Real MySQL analytics aggregations for Recharts dashboards (zero hardcoded stats)."""
    surveys = db.query(Survey).all()
    assignments_q = db.query(SurveyAssignment)
    responses_q = db.query(Response)

    if survey_id:
        assignments_q = assignments_q.filter(SurveyAssignment.survey_id == survey_id)
        responses_q = responses_q.filter(Response.survey_id == survey_id)

    assignments = assignments_q.all()
    responses = responses_q.all()

    gps_tagged = sum(1 for r in responses if r.visit_latitude is not None and r.visit_longitude is not None)
    summary = {
        "total_surveys": len(surveys),
        "published_surveys": sum(1 for s in surveys if s.status == SurveyStatus.PUBLISHED),
        "total_assignments": len(assignments),
        "completed_assignments": sum(1 for a in assignments if a.status == AssignmentStatus.COMPLETED),
        "total_responses": len(responses),
        "gps_tagged_responses": gps_tagged,
        "without_gps_responses": len(responses) - gps_tagged,
    }

    # Responses by date
    by_date = defaultdict(int)
    for r in responses:
        day = as_ist(r.submitted_at).strftime("%Y-%m-%d")
        by_date[day] += 1
    responses_by_date = [{"date": d, "count": by_date[d]} for d in sorted(by_date.keys())]

    # Responses by survey
    survey_map = {s.id: s.title for s in surveys}
    by_survey = defaultdict(int)
    for r in responses:
        by_survey[r.survey_id] += 1
    responses_by_survey = [
        {"survey_id": sid, "title": survey_map.get(sid, f"Survey #{sid}"), "count": cnt}
        for sid, cnt in by_survey.items()
    ]

    # GPS coverage breakdown
    verification_breakdown = [
        {"status": "gps_tagged", "count": summary["gps_tagged_responses"]},
        {"status": "without_gps", "count": summary["without_gps_responses"]},
    ]

    # Surveyor performance
    perf_map = {}
    surveyor_ids = {a.surveyor_id for a in assignments} | {r.surveyor_id for r in responses}
    surveyors = {u.id: u for u in db.query(User).filter(User.id.in_(surveyor_ids)).all()} if surveyor_ids else {}
    for a in assignments:
        if a.surveyor_id not in perf_map:
            u = surveyors.get(a.surveyor_id)
            perf_map[a.surveyor_id] = {
                "surveyor_id": a.surveyor_id,
                "surveyor_name": u.full_name if u else f"User #{a.surveyor_id}",
                "assignments_count": 0,
                "responses_count": 0,
            }
        perf_map[a.surveyor_id]["assignments_count"] += 1

    for r in responses:
        if r.surveyor_id not in perf_map:
            u = surveyors.get(r.surveyor_id)
            perf_map[r.surveyor_id] = {
                "surveyor_id": r.surveyor_id,
                "surveyor_name": u.full_name if u else f"User #{r.surveyor_id}",
                "assignments_count": 0,
                "responses_count": 0,
            }
        perf_map[r.surveyor_id]["responses_count"] += 1

    # Question-level breakdown when survey_id is selected
    question_analytics = []
    if survey_id:
        questions = (
            db.query(SurveyQuestion)
            .filter(SurveyQuestion.survey_id == survey_id)
            .order_by(SurveyQuestion.order_index.asc())
            .all()
        )
        resp_ids = [r.id for r in responses]
        answers = (
            db.query(ResponseAnswer).filter(ResponseAnswer.response_id.in_(resp_ids)).all()
            if resp_ids
            else []
        )
        answers_by_question = defaultdict(list)
        for answer in answers:
            answers_by_question[answer.question_id].append(answer)
        for q in questions:
            qa = answers_by_question.get(q.id, [])
            actual_qa = [a for a in qa if not a.is_skipped]
            skipped_count = sum(1 for a in qa if a.is_skipped)
            entry = {
                "question_id": q.id,
                "question_text": q.question_text,
                "question_type": q.question_type.value,
                "total_answers": len(actual_qa),
                "skipped_count": skipped_count,
                "breakdown": [],
                "average": None,
            }
            if q.question_type in (QuestionType.SINGLE_CHOICE, QuestionType.MULTIPLE_CHOICE, QuestionType.CHECKBOX):
                counts = {opt.id: 0 for opt in q.options}
                for a in actual_qa:
                    if a.selected_option_ids:
                        try:
                            for oid in json.loads(a.selected_option_ids):
                                if oid in counts:
                                    counts[oid] += 1
                        except Exception:
                            pass
                entry["breakdown"] = [{"label": opt.option_text, "count": counts[opt.id]} for opt in q.options]
            elif q.question_type == QuestionType.YES_NO:
                entry["breakdown"] = [
                    {"label": "Yes", "count": sum(1 for a in actual_qa if a.boolean_value is True)},
                    {"label": "No", "count": sum(1 for a in actual_qa if a.boolean_value is False)},
                ]
            elif q.question_type == QuestionType.NUMBER:
                vals = [a.number_value for a in actual_qa if a.number_value is not None]
                entry["average"] = round(sum(vals) / len(vals), 2) if vals else None
            elif q.question_type == QuestionType.RATING:
                vals = [a.rating_value for a in actual_qa if a.rating_value is not None]
                entry["average"] = round(sum(vals) / len(vals), 2) if vals else None
            question_analytics.append(entry)

    return {
        "summary": summary,
        "responses_by_date": responses_by_date,
        "responses_by_survey": responses_by_survey,
        "verification_breakdown": verification_breakdown,
        "surveyor_performance": list(perf_map.values()),
        "question_analytics": question_analytics,
    }


@router.get("/admin/reports/survey/{survey_id}/pdf")
def export_survey_pdf(
    survey_id: int,
    download: bool = Query(False),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        pdf_bytes = build_survey_report_pdf(db, survey_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Survey not found.")

    disposition = "attachment" if download else "inline"
    log_activity(
        db,
        actor_id=user.id,
        action="report_pdf_generated",
        entity_type="survey",
        entity_id=survey_id,
        description=f"Generated PDF report for survey #{survey_id} ({disposition}).",
    )
    return FastAPIResponse(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disposition}; filename="survey_{survey_id}_report.pdf"'},
    )


def _create_share_token(survey_id: int) -> str:
    exp = datetime.now(timezone.utc) + timedelta(days=7)
    return jwt.encode(
        {"purpose": "report_share", "survey_id": survey_id, "exp": exp},
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


@router.post("/admin/reports/survey/{survey_id}/share")
def create_shareable_pdf_link(
    survey_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found.")
    token = _create_share_token(survey_id)
    share_path = f"/api/v1/reports/shared/{token}"
    log_activity(
        db,
        actor_id=user.id,
        action="report_share_created",
        entity_type="survey",
        entity_id=survey_id,
        description=f"Created shareable PDF report link for survey '{survey.title}'.",
    )
    return {"share_token": token, "share_url": share_path, "expires_in_days": 7}


@router.get("/reports/shared/{token}")
def access_shared_pdf_report(token: str, db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired report share link.")
    if payload.get("purpose") != "report_share" or not payload.get("survey_id"):
        raise HTTPException(status_code=401, detail="Invalid share token.")

    survey_id = int(payload["survey_id"])
    try:
        pdf_bytes = build_survey_report_pdf(db, survey_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Survey not found.")

    return FastAPIResponse(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="survey_{survey_id}_shared_report.pdf"'},
    )


@router.post("/admin/reports/survey/{survey_id}/email")
def email_survey_pdf_report(
    survey_id: int,
    payload: EmailReportRequest,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found.")

    pdf_bytes = build_survey_report_pdf(db, survey_id)
    token = _create_share_token(survey_id)
    backend_url = (settings.BACKEND_PUBLIC_URL or os.environ.get("RENDER_EXTERNAL_URL") or "http://127.0.0.1:8000").rstrip("/")
    share_url = f"{backend_url}/api/v1/reports/shared/{token}"
    body = (
        f"{payload.message or 'Please find the Smart Survey PDF report below.'}\n\n"
        f"Survey: {survey.title}\n"
        f"PDF Report Link (valid 7 days): {share_url}\n"
    )
    delivery = send_email(
        db,
        recipient_email=str(payload.recipient_email),
        subject=f"Smart Survey PDF Report: {survey.title}",
        body_text=body,
        email_type="survey_report_pdf",
        dev_metadata={"survey_id": survey_id},
        attachments=[(f"survey_{survey_id}_report.pdf", pdf_bytes, "application/pdf")],
    )
    if delivery.status != "sent":
        raise HTTPException(status_code=503, detail=delivery.error_message or "Email provider did not accept the report. Please try again.")
    log_activity(
        db,
        actor_id=user.id,
        action="report_emailed",
        entity_type="survey",
        entity_id=survey_id,
        description=f"Emailed PDF report for '{survey.title}' to {payload.recipient_email}.",
    )
    return {"message": f"PDF report accepted by the email provider for {payload.recipient_email}.", "share_url": f"/api/v1/reports/shared/{token}"}
