from datetime import datetime, timezone
import uuid

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.models.activity_log import ActivityLog
from app.models.assignment import SurveyAssignment
from app.models.email_outbox import EmailOutbox
from app.models.response import FieldSession, Response
from app.models.survey import Survey
from app.models.user import User

settings = get_settings()
client = TestClient(app)


def run_phase2_e2e():
    uid = uuid.uuid4().hex[:8]
    surveyor_email = f"surveyor_p2_{uid}@example.com"
    surveyor_pw = "Surveyor@123"
    created_user_ids = []
    created_survey_ids = []

    try:
        # 1. Admin login
        r = client.post(
            "/api/v1/auth/login",
            json={
                "email": settings.DEFAULT_ADMIN_EMAIL,
                "password": settings.DEFAULT_ADMIN_PASSWORD,
            },
        )
        assert r.status_code == 200, r.text
        admin_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

        # Baseline admin dashboard counts
        dash_before = client.get("/api/v1/admin/dashboard", headers=admin_headers).json()

        # 2. Register + verify + approve a test surveyor
        r = client.post(
            "/api/v1/auth/register",
            data={
                "full_name": f"Phase2 Surveyor {uid}",
                "email": surveyor_email,
                "phone_number": "+919876500001",
                "password": surveyor_pw,
                "address_city": "Mumbai",
                "skills_experience": "Field testing",
            },
        )
        assert r.status_code == 201, r.text
        dev_otp = r.json()["dev_hint"]["otp"]

        r = client.post(
            "/api/v1/auth/verify-email",
            json={"email": surveyor_email, "otp": dev_otp},
        )
        assert r.status_code == 200, r.text

        # Find surveyor user id and approve
        r = client.get(
            "/api/v1/admin/surveyor-requests",
            params={"search": surveyor_email},
            headers=admin_headers,
        )
        assert r.status_code == 200, r.text
        surveyor_id = r.json()["items"][0]["id"]
        created_user_ids.append(surveyor_id)

        r = client.post(
            f"/api/v1/admin/surveyors/{surveyor_id}/approve",
            headers=admin_headers,
        )
        assert r.status_code == 200, r.text

        # Surveyor login
        r = client.post(
            "/api/v1/auth/login",
            json={"email": surveyor_email, "password": surveyor_pw},
        )
        assert r.status_code == 200, r.text
        surveyor_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

        # 3. Admin creates draft survey
        r = client.post(
            "/api/v1/admin/surveys",
            json={
                "title": f"Phase2 E2E Survey {uid}",
                "description": "Survey with all 8 question types",
                "instructions": "Ask politely and record accurately.",
                "category": "Field Audit",
                "target_area": "Zone B",
            },
            headers=admin_headers,
        )
        assert r.status_code == 201, r.text
        survey_id = r.json()["id"]
        created_survey_ids.append(survey_id)

        # Add all 8 question types
        question_payloads = [
            {
                "question_text": "Preferred transport?",
                "question_type": "single_choice",
                "order_index": 0,
                "is_required": True,
                "options": [
                    {"option_text": "Bus", "order_index": 0},
                    {"option_text": "Train", "order_index": 1},
                ],
            },
            {
                "question_text": "Facilities available?",
                "question_type": "multiple_choice",
                "order_index": 1,
                "is_required": True,
                "options": [
                    {"option_text": "Water", "order_index": 0},
                    {"option_text": "Power", "order_index": 1},
                ],
            },
            {
                "question_text": "Safety items checked?",
                "question_type": "checkbox",
                "order_index": 2,
                "is_required": False,
                "options": [
                    {"option_text": "Helmet", "order_index": 0},
                    {"option_text": "Vest", "order_index": 1},
                ],
            },
            {
                "question_text": "Ward name?",
                "question_type": "short_text",
                "order_index": 3,
                "is_required": True,
            },
            {
                "question_text": "Detailed observations?",
                "question_type": "long_text",
                "order_index": 4,
                "is_required": False,
            },
            {
                "question_text": "Household size?",
                "question_type": "number",
                "order_index": 5,
                "is_required": True,
            },
            {
                "question_text": "Clean water access?",
                "question_type": "yes_no",
                "order_index": 6,
                "is_required": True,
            },
            {
                "question_text": "Overall satisfaction?",
                "question_type": "rating",
                "order_index": 7,
                "is_required": True,
                "min_rating": 1,
                "max_rating": 5,
            },
        ]

        created_questions = []
        for q_payload in question_payloads:
            r = client.post(
                f"/api/v1/admin/surveys/{survey_id}/questions",
                json=q_payload,
                headers=admin_headers,
            )
            assert r.status_code == 201, r.text
            created_questions.append(r.json())

        assert len(created_questions) == 8

        # 4. Admin publishes survey
        r = client.post(f"/api/v1/admin/surveys/{survey_id}/publish", headers=admin_headers)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "published"

        # 5. Admin creates assignment
        r = client.post(
            "/api/v1/admin/assignments",
            json={
                "survey_id": survey_id,
                "surveyor_id": surveyor_id,
                "assigned_area": "Zone B - Ward 4",
                "visit_target": 10,
                "notes": "Cover morning shift",
            },
            headers=admin_headers,
        )
        assert r.status_code == 201, r.text
        assignment_id = r.json()["id"]

        # 6. Surveyor lists assignments and sees new assignment
        r = client.get("/api/v1/surveyor/assignments", headers=surveyor_headers)
        assert r.status_code == 200, r.text
        ids = [a["id"] for a in r.json()["items"]]
        assert assignment_id in ids

        # 7. Surveyor starts field session
        r = client.post(
            "/api/v1/surveyor/field-sessions",
            json={
                "assignment_id": assignment_id,
                "start_latitude": 19.0760,
                "start_longitude": 72.8777,
            },
            headers=surveyor_headers,
        )
        assert r.status_code == 201, r.text
        session_id = r.json()["id"]
        assert r.json()["is_active"] is True

        # 8. Surveyor records location point
        r = client.post(
            f"/api/v1/surveyor/field-sessions/{session_id}/location",
            json={"latitude": 19.0765, "longitude": 72.8780, "accuracy": 8.5},
            headers=surveyor_headers,
        )
        assert r.status_code == 200, r.text

        # 9. Surveyor submits response with answers for all 8 question types
        sync_id = f"sync_p2_{uid}"
        response_payload = {
            "assignment_id": assignment_id,
            "field_session_id": session_id,
            "visit_latitude": 19.0766,
            "visit_longitude": 72.8782,
            "visit_accuracy": 6.0,
            "location_description": "Near Central Park Gate",
            "capture_timestamp": datetime.now(timezone.utc).isoformat(),
            "sync_id": sync_id,
            "is_offline_submission": False,
            "answers": [
                {"question_id": created_questions[0]["id"], "selected_option_ids": [created_questions[0]["options"][0]["id"]]},
                {"question_id": created_questions[1]["id"], "selected_option_ids": [o["id"] for o in created_questions[1]["options"]]},
                {"question_id": created_questions[2]["id"], "selected_option_ids": [created_questions[2]["options"][0]["id"]]},
                {"question_id": created_questions[3]["id"], "answer_text": "Ward 4"},
                {"question_id": created_questions[4]["id"], "answer_text": "Good infrastructure overall."},
                {"question_id": created_questions[5]["id"], "number_value": 4},
                {"question_id": created_questions[6]["id"], "boolean_value": True},
                {"question_id": created_questions[7]["id"], "rating_value": 5},
            ],
        }
        r = client.post(
            f"/api/v1/surveyor/responses/{survey_id}",
            json=response_payload,
            headers=surveyor_headers,
        )
        assert r.status_code == 201, r.text
        response_id = r.json()["id"]
        assert len(r.json()["answers"]) == 8

        # 10. Duplicate sync_id submission returns existing (not duplicate)
        r_dup = client.post(
            f"/api/v1/surveyor/responses/{survey_id}",
            json=response_payload,
            headers=surveyor_headers,
        )
        assert r_dup.status_code in (200, 201), r_dup.text
        assert r_dup.json()["id"] == response_id

        # 11. Admin lists responses, filters by survey_id and surveyor_id
        r = client.get(
            "/api/v1/admin/responses",
            params={"survey_id": survey_id, "surveyor_id": surveyor_id},
            headers=admin_headers,
        )
        assert r.status_code == 200, r.text
        assert r.json()["total"] == 1
        assert r.json()["items"][0]["id"] == response_id

        # 12. Admin views full response detail
        r = client.get(f"/api/v1/admin/responses/{response_id}", headers=admin_headers)
        assert r.status_code == 200, r.text
        assert len(r.json()["answers"]) == 8

        # 13. Admin updates verification status
        r = client.patch(
            f"/api/v1/admin/responses/{response_id}/verify",
            params={"verification_status": "verified"},
            headers=admin_headers,
        )
        assert r.status_code == 200, r.text
        assert r.json()["verification_status"] == "verified"

        # 14. Surveyor ends field session
        r = client.post(
            f"/api/v1/surveyor/field-sessions/{session_id}/end",
            json={"latitude": 19.0770, "longitude": 72.8785, "accuracy": 10.0},
            headers=surveyor_headers,
        )
        assert r.status_code == 200, r.text
        assert r.json()["is_active"] is False

        # 15. Admin dashboard counts update
        dash_after = client.get("/api/v1/admin/dashboard", headers=admin_headers).json()
        assert dash_after["total_surveys"] >= dash_before["total_surveys"] + 1
        assert dash_after["active_surveys"] >= dash_before["active_surveys"] + 1
        assert dash_after["assignments_count"] >= dash_before["assignments_count"] + 1

        print("ALL PHASE 2 E2E TESTS PASSED!")
    finally:
        db = SessionLocal()
        try:
            for sid in created_survey_ids:
                db.query(Response).filter(Response.survey_id == sid).delete()
                db.query(SurveyAssignment).filter(SurveyAssignment.survey_id == sid).delete()
                db.query(Survey).filter(Survey.id == sid).delete()
            for uid_num in created_user_ids:
                db.query(FieldSession).filter(FieldSession.surveyor_id == uid_num).delete()
                db.query(ActivityLog).filter(ActivityLog.actor_id == uid_num).delete()
                db.query(User).filter(User.id == uid_num).delete()
            db.query(EmailOutbox).filter(EmailOutbox.recipient_email == surveyor_email).delete()
            db.query(User).filter(User.email == surveyor_email).delete()
            db.commit()
        finally:
            db.close()


if __name__ == "__main__":
    run_phase2_e2e()
