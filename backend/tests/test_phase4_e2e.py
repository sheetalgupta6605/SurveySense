"""
Phase 4 E2E Tests — Analytics, PDF Reports, Security Headers
============================================================
Covers:
  1. Admin login
  2. Register + verify + approve a test surveyor
  3. Create survey (all 8 question types), publish
  4. Create assignment
  5. Surveyor starts session, submits 5 responses
  6. Admin verifies 2 responses
  7. Analytics overview endpoint (real counts, no zeros)
  8. Analytics overview with survey_id filter (question_analytics populated)
  9. PDF inline preview — 200, content-type=application/pdf, body starts %PDF
 10. PDF download — Content-Disposition: attachment
 11. Share endpoint — returns share_token + share_url
 12. Public shared PDF access (no auth) — 200, PDF bytes
 13. Invalid share token → 401
 14. Email endpoint — 200, logged in email outbox
 15. Security headers on /health
 16. Surveyor (no responses:view) → 403 on /admin/analytics/overview
 17. Cleanup in finally block
"""
import uuid
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.models.activity_log import ActivityLog
from app.models.assignment import SurveyAssignment
from app.models.email_outbox import EmailOutbox
from app.models.response import FieldSession, Response as SurveyResponse
from app.models.survey import Survey
from app.models.user import User

settings = get_settings()
client = TestClient(app)


def run_phase4_e2e():
    uid = uuid.uuid4().hex[:8]
    surveyor_email = f"surveyor_p4_{uid}@example.com"
    surveyor_pw = "Surveyor@123"

    created_user_ids = []
    created_survey_ids = []

    try:
        # ── 1. Admin login ────────────────────────────────────────────────────
        print("[1] Admin login")
        r = client.post(
            "/api/v1/auth/login",
            json={
                "email": settings.DEFAULT_ADMIN_EMAIL,
                "password": settings.DEFAULT_ADMIN_PASSWORD,
            },
        )
        assert r.status_code == 200, f"Admin login failed: {r.text}"
        admin_token = r.json()["access_token"]
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        print("    ✓ admin token obtained")

        # ── 2. Register + verify + approve surveyor ───────────────────────────
        print("[2] Register surveyor")
        r = client.post(
            "/api/v1/auth/register",
            data={
                "full_name": f"P4 Surveyor {uid}",
                "email": surveyor_email,
                "phone_number": "+919876540000",
                "password": surveyor_pw,
                "address_city": "Pune",
            },
        )
        assert r.status_code == 201, f"Register failed: {r.text}"
        otp = r.json()["dev_hint"]["otp"]

        r = client.post(
            "/api/v1/auth/verify-email",
            json={"email": surveyor_email, "otp": otp},
        )
        assert r.status_code == 200, f"Email verify failed: {r.text}"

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
        assert r.status_code == 200, f"Approve failed: {r.text}"

        r = client.post(
            "/api/v1/auth/login",
            json={"email": surveyor_email, "password": surveyor_pw},
        )
        assert r.status_code == 200, r.text
        surveyor_token = r.json()["access_token"]
        surveyor_headers = {"Authorization": f"Bearer {surveyor_token}"}
        print("    ✓ surveyor registered, verified, approved")

        # ── 3. Create survey with all 8 question types ────────────────────────
        print("[3] Create survey + questions")
        r = client.post(
            "/api/v1/admin/surveys",
            json={
                "title": f"P4 Analytics Survey {uid}",
                "description": "Phase 4 analytics & PDF test survey",
                "category": "Analytics",
                "target_area": "Analytics Zone",
            },
            headers=admin_headers,
        )
        assert r.status_code == 201, f"Survey create failed: {r.text}"
        survey_id = r.json()["id"]
        created_survey_ids.append(survey_id)

        question_payloads = [
            {
                "question_text": "Preferred mode of transport?",
                "question_type": "single_choice",
                "order_index": 0,
                "is_required": True,
                "options": [
                    {"option_text": "Bus", "order_index": 0},
                    {"option_text": "Train", "order_index": 1},
                ],
            },
            {
                "question_text": "Available facilities?",
                "question_type": "multiple_choice",
                "order_index": 1,
                "is_required": True,
                "options": [
                    {"option_text": "Water", "order_index": 0},
                    {"option_text": "Power", "order_index": 1},
                ],
            },
            {
                "question_text": "Safety checks done?",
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
                "question_text": "Additional observations?",
                "question_type": "long_text",
                "order_index": 4,
                "is_required": False,
            },
            {
                "question_text": "Household count?",
                "question_type": "number",
                "order_index": 5,
                "is_required": True,
            },
            {
                "question_text": "Clean water accessible?",
                "question_type": "yes_no",
                "order_index": 6,
                "is_required": True,
            },
            {
                "question_text": "Overall satisfaction (1–5)?",
                "question_type": "rating",
                "order_index": 7,
                "is_required": True,
                "min_rating": 1,
                "max_rating": 5,
            },
        ]

        created_questions = []
        for q in question_payloads:
            r = client.post(
                f"/api/v1/admin/surveys/{survey_id}/questions",
                json=q,
                headers=admin_headers,
            )
            assert r.status_code == 201, f"Question create failed: {r.text}"
            created_questions.append(r.json())
        assert len(created_questions) == 8
        print("    ✓ 8 questions created")

        # Publish survey
        r = client.post(f"/api/v1/admin/surveys/{survey_id}/publish", headers=admin_headers)
        assert r.status_code == 200, f"Publish failed: {r.text}"
        assert r.json()["status"] == "published"
        print("    ✓ survey published")

        # ── 4. Create assignment ──────────────────────────────────────────────
        print("[4] Create assignment")
        r = client.post(
            "/api/v1/admin/assignments",
            json={
                "survey_id": survey_id,
                "surveyor_id": surveyor_id,
                "assigned_area": "Analytics Zone - Ward 1",
                "visit_target": 10,
                "notes": "Phase 4 analytics test",
            },
            headers=admin_headers,
        )
        assert r.status_code == 201, f"Assignment create failed: {r.text}"
        assignment_id = r.json()["id"]
        print(f"    ✓ assignment {assignment_id} created")

        # ── 5. Surveyor starts session + submits 5 responses ──────────────────
        print("[5] Submit 5 responses")
        r = client.post(
            "/api/v1/surveyor/field-sessions",
            json={
                "assignment_id": assignment_id,
                "start_latitude": 18.5204,
                "start_longitude": 73.8567,
            },
            headers=surveyor_headers,
        )
        assert r.status_code == 201, f"Session start failed: {r.text}"
        session_id = r.json()["id"]

        response_ids = []
        for i in range(5):
            payload = {
                "assignment_id": assignment_id,
                "field_session_id": session_id,
                "visit_latitude": 18.5204 + i * 0.001,
                "visit_longitude": 73.8567 + i * 0.001,
                "visit_accuracy": 5.0,
                "location_description": f"Location {i + 1}",
                "capture_timestamp": datetime.now(timezone.utc).isoformat(),
                "sync_id": f"sync_p4_{uid}_{i}",
                "is_offline_submission": False,
                "answers": [
                    {
                        "question_id": created_questions[0]["id"],
                        "selected_option_ids": [created_questions[0]["options"][0]["id"]],
                    },
                    {
                        "question_id": created_questions[1]["id"],
                        "selected_option_ids": [o["id"] for o in created_questions[1]["options"]],
                    },
                    {
                        "question_id": created_questions[2]["id"],
                        "selected_option_ids": [created_questions[2]["options"][0]["id"]],
                    },
                    {"question_id": created_questions[3]["id"], "answer_text": f"Ward {i + 1}"},
                    {"question_id": created_questions[4]["id"], "answer_text": f"Sample observation {i + 1}"},
                    {"question_id": created_questions[5]["id"], "number_value": 3 + i},
                    {"question_id": created_questions[6]["id"], "boolean_value": True},
                    {"question_id": created_questions[7]["id"], "rating_value": min(5, 3 + i)},
                ],
            }
            r = client.post(
                f"/api/v1/surveyor/responses/{survey_id}",
                json=payload,
                headers=surveyor_headers,
            )
            assert r.status_code == 201, f"Response {i + 1} submit failed: {r.text}"
            response_ids.append(r.json()["id"])

        assert len(response_ids) == 5
        print("    ✓ 5 responses submitted")

        # End session
        r = client.post(
            f"/api/v1/surveyor/field-sessions/{session_id}/end",
            json={"latitude": 18.5250, "longitude": 73.8600, "accuracy": 10.0},
            headers=surveyor_headers,
        )
        assert r.status_code == 200, f"Session end failed: {r.text}"
        print("    ✓ field session ended")

        # ── 6. Admin verifies 2 responses ─────────────────────────────────────
        print("[6] Verify 2 responses")
        for rid in response_ids[:2]:
            r = client.patch(
                f"/api/v1/admin/responses/{rid}/verify",
                params={"verification_status": "verified"},
                headers=admin_headers,
            )
            assert r.status_code == 200, f"Verify failed for {rid}: {r.text}"
        print("    ✓ 2 responses verified")

        # ── 7. Analytics overview — real counts, no zeros ─────────────────────
        print("[7] Analytics overview (all surveys)")
        r = client.get("/api/v1/admin/analytics/overview", headers=admin_headers)
        assert r.status_code == 200, f"Analytics overview failed: {r.text}"
        data = r.json()

        # Must have required keys
        for key in ("summary", "responses_by_date", "responses_by_survey", "verification_breakdown"):
            assert key in data, f"Missing key '{key}' in analytics response"

        summary = data["summary"]
        assert summary["total_responses"] >= 5, f"Expected >=5 responses, got {summary['total_responses']}"
        assert summary["verified_responses"] >= 2, f"Expected >=2 verified, got {summary['verified_responses']}"

        # verification_breakdown should have 'verified' > 0
        breakdown_names = {item["status"] for item in data["verification_breakdown"]}
        assert "verified" in breakdown_names, f"No 'verified' in verification_breakdown: {data['verification_breakdown']}"

        # responses_by_survey should include our test survey
        survey_names = [item.get("title", "") for item in data["responses_by_survey"]]
        assert any(f"P4 Analytics Survey {uid}" in s for s in survey_names), (
            f"Test survey not in responses_by_survey. Got: {survey_names}"
        )
        print("    ✓ analytics overview: real counts verified")

        # ── 8. Analytics with survey_id filter — question_analytics ───────────
        print("[8] Analytics overview with survey_id filter")
        r = client.get(
            "/api/v1/admin/analytics/overview",
            params={"survey_id": survey_id},
            headers=admin_headers,
        )
        assert r.status_code == 200, f"Analytics with survey_id failed: {r.text}"
        data_filtered = r.json()
        assert "question_analytics" in data_filtered, "Missing 'question_analytics' in filtered response"
        q_analytics = data_filtered["question_analytics"]
        assert len(q_analytics) > 0, "question_analytics is empty for specific survey"
        print(f"    ✓ question_analytics has {len(q_analytics)} entries")

        # ── 9. PDF inline preview ─────────────────────────────────────────────
        print("[9] PDF inline preview")
        r = client.get(
            f"/api/v1/admin/reports/survey/{survey_id}/pdf",
            headers=admin_headers,
        )
        assert r.status_code == 200, f"PDF preview failed: {r.text}"
        assert "application/pdf" in r.headers.get("content-type", ""), (
            f"Wrong content-type: {r.headers.get('content-type')}"
        )
        assert r.content[:4] == b"%PDF", f"Response body is not a PDF (starts with {r.content[:8]})"
        content_disp = r.headers.get("content-disposition", "")
        assert "inline" in content_disp, f"Expected 'inline' in Content-Disposition, got: {content_disp}"
        print(f"    ✓ PDF inline preview: {len(r.content)} bytes, starts with %PDF")

        # ── 10. PDF download ──────────────────────────────────────────────────
        print("[10] PDF download (attachment)")
        r = client.get(
            f"/api/v1/admin/reports/survey/{survey_id}/pdf",
            params={"download": "true"},
            headers=admin_headers,
        )
        assert r.status_code == 200, f"PDF download failed: {r.text}"
        assert r.content[:4] == b"%PDF", "Download is not a valid PDF"
        content_disp = r.headers.get("content-disposition", "")
        assert "attachment" in content_disp, f"Expected 'attachment' in Content-Disposition, got: {content_disp}"
        print("    ✓ PDF download: attachment disposition confirmed")

        # ── 11. Share endpoint — returns share_token + share_url ──────────────
        print("[11] Create share link")
        r = client.post(
            f"/api/v1/admin/reports/survey/{survey_id}/share",
            headers=admin_headers,
        )
        assert r.status_code == 200, f"Share failed: {r.text}"
        share_data = r.json()
        assert "share_token" in share_data, "Missing 'share_token' in share response"
        assert "share_url" in share_data, "Missing 'share_url' in share response"
        assert "expires_in_days" in share_data, "Missing 'expires_in_days' in share response"
        share_token = share_data["share_token"]
        print(f"    ✓ share token: {share_token[:20]}… (expires in {share_data['expires_in_days']} days)")

        # ── 12. Public shared PDF access (no auth) ────────────────────────────
        print("[12] Public shared PDF access")
        r = client.get(f"/api/v1/reports/shared/{share_token}")  # NO auth headers
        assert r.status_code == 200, f"Public shared PDF failed: {r.text}"
        assert r.content[:4] == b"%PDF", "Shared PDF body is not a valid PDF"
        assert "application/pdf" in r.headers.get("content-type", ""), (
            f"Wrong content-type for shared PDF: {r.headers.get('content-type')}"
        )
        print(f"    ✓ public shared PDF: {len(r.content)} bytes, no auth required")

        # ── 13. Invalid share token → 401 ─────────────────────────────────────
        print("[13] Invalid share token → 401")
        r = client.get("/api/v1/reports/shared/this_is_a_completely_invalid_token")
        assert r.status_code == 401, f"Expected 401 for bad token, got {r.status_code}: {r.text}"
        print("    ✓ invalid token → 401")

        # ── 14. Email endpoint — 200 + logged in outbox ───────────────────────
        print("[14] Email PDF report")
        r = client.post(
            f"/api/v1/admin/reports/survey/{survey_id}/email",
            json={
                "recipient_email": "test_recipient@example.com",
                "message": "Phase 4 test email from E2E suite.",
            },
            headers=admin_headers,
        )
        assert r.status_code == 200, f"Email endpoint failed: {r.text}"
        assert "message" in r.json(), "Missing 'message' key in email response"
        # Verify it was logged in the email outbox DB
        db = SessionLocal()
        try:
            outbox_entry = (
                db.query(EmailOutbox)
                .filter(
                    EmailOutbox.recipient_email == "test_recipient@example.com",
                    EmailOutbox.email_type == "survey_report_pdf",
                )
                .first()
            )
            assert outbox_entry is not None, "Email not found in EmailOutbox after /email endpoint call"
        finally:
            db.close()
        print("    ✓ email logged in outbox")

        # ── 15. Security headers on /health ───────────────────────────────────
        print("[15] Security headers on /health")
        r = client.get("/api/v1/health")
        assert r.status_code == 200, f"/health failed: {r.text}"
        headers = r.headers
        assert headers.get("x-content-type-options") == "nosniff", (
            f"Missing/wrong X-Content-Type-Options: {headers.get('x-content-type-options')}"
        )
        assert headers.get("x-frame-options") == "SAMEORIGIN", (
            f"Missing/wrong X-Frame-Options: {headers.get('x-frame-options')}"
        )
        assert headers.get("referrer-policy") == "strict-origin-when-cross-origin", (
            f"Missing/wrong Referrer-Policy: {headers.get('referrer-policy')}"
        )
        assert "geolocation=(self)" in headers.get("permissions-policy", ""), (
            f"Missing Permissions-Policy: {headers.get('permissions-policy')}"
        )
        print("    ✓ X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy all present")

        # ── 16. Surveyor cannot access admin analytics (403) ──────────────────
        print("[16] Surveyor → 403 on /admin/analytics/overview")
        r = client.get("/api/v1/admin/analytics/overview", headers=surveyor_headers)
        assert r.status_code == 403, (
            f"Expected 403 for surveyor accessing admin analytics, got {r.status_code}: {r.text}"
        )
        print("    ✓ surveyor correctly denied (403)")

        print("\n" + "=" * 60)
        print("✅  ALL PHASE 4 E2E TESTS PASSED")
        print("=" * 60)

    finally:
        # ── 17. Cleanup ───────────────────────────────────────────────────────
        print("\n[17] Cleanup")
        db = SessionLocal()
        try:
            for survey_id in created_survey_ids:
                # Cascade: delete responses, flush before deleting assignments/surveys
                responses = db.query(SurveyResponse).filter(SurveyResponse.survey_id == survey_id).all()
                for resp in responses:
                    db.delete(resp)
                db.flush()

            # Delete field sessions for the test surveyor before assignments
            for uid_ in created_user_ids:
                sessions = db.query(FieldSession).filter(FieldSession.surveyor_id == uid_).all()
                for sess in sessions:
                    db.delete(sess)
                db.flush()

            for survey_id in created_survey_ids:
                db.query(SurveyAssignment).filter(SurveyAssignment.survey_id == survey_id).delete()
                db.flush()
                survey_obj = db.query(Survey).filter(Survey.id == survey_id).first()
                if survey_obj:
                    db.delete(survey_obj)

            for uid_ in created_user_ids:
                db.query(EmailOutbox).filter(
                    EmailOutbox.recipient_email == "test_recipient@example.com"
                ).delete()
                db.query(ActivityLog).filter(ActivityLog.actor_id == uid_).delete()
                user_obj = db.query(User).filter(User.id == uid_).first()
                if user_obj:
                    db.delete(user_obj)

            db.commit()
            print("    ✓ cleanup complete")
        except Exception as e:
            db.rollback()
            print(f"    ⚠ cleanup error (non-fatal): {e}")
        finally:
            db.close()


if __name__ == "__main__":
    run_phase4_e2e()
