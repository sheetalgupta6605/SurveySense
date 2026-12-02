import uuid

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.models.activity_log import ActivityLog
from app.models.email_outbox import EmailOutbox
from app.models.survey import Survey
from app.models.user import User

settings = get_settings()
client = TestClient(app)


def run_phase1_e2e():
    uid = uuid.uuid4().hex[:8]
    surveyor_email = f"surveyor_{uid}@example.com"
    surveyor_pw = "Surveyor@123"
    surveyor_new_pw = "Surveyor@456"
    created_user_ids = []
    created_survey_ids = []

    try:
        # 1. Health check
        r = client.get("/api/v1/health")
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "ok"

        # 2. Unauthorized access blocked
        assert client.get("/api/v1/admin/dashboard").status_code == 401
        assert client.get("/api/v1/surveyor/dashboard").status_code == 401
        assert client.get("/api/v1/admin/surveys").status_code == 401

        # 3. Admin login
        r = client.post(
            "/api/v1/auth/login",
            json={
                "email": settings.DEFAULT_ADMIN_EMAIL,
                "password": settings.DEFAULT_ADMIN_PASSWORD,
            },
        )
        assert r.status_code == 200, r.text
        admin_token = r.json()["access_token"]
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        assert r.json()["user"]["role"] == "admin"

        # 4. Surveyor registration
        r = client.post(
            "/api/v1/auth/register",
            data={
                "full_name": "Test Field Surveyor",
                "email": surveyor_email,
                "phone_number": "+919876543210",
                "password": surveyor_pw,
                "address_city": "Pune",
                "skills_experience": "2 years household field surveys",
            },
        )
        assert r.status_code == 201, r.text
        dev_hint = r.json()["dev_hint"]
        assert dev_hint and dev_hint.get("otp") and dev_hint.get("token")

        # Duplicate registration prevented
        r_dup = client.post(
            "/api/v1/auth/register",
            data={
                "full_name": "Duplicate",
                "email": surveyor_email,
                "phone_number": "+919876543210",
                "password": surveyor_pw,
            },
        )
        assert r_dup.status_code == 409, r_dup.text

        # Unverified surveyor cannot log in
        r_unv = client.post(
            "/api/v1/auth/login",
            json={"email": surveyor_email, "password": surveyor_pw},
        )
        assert r_unv.status_code == 403, r_unv.text

        # 5. Surveyor verifies email with OTP (single-use)
        r_ver = client.post(
            "/api/v1/auth/verify-email",
            json={"email": surveyor_email, "otp": dev_hint["otp"]},
        )
        assert r_ver.status_code == 200, r_ver.text

        # Reusing same token/OTP fails
        r_ver_reuse = client.post(
            "/api/v1/auth/verify-email",
            json={"token": dev_hint["token"]},
        )
        assert r_ver_reuse.status_code == 400, r_ver_reuse.text

        # 6. Verified but pending surveyor logs in -> blocked from surveyor & admin endpoints
        r_slogin = client.post(
            "/api/v1/auth/login",
            json={"email": surveyor_email, "password": surveyor_pw},
        )
        assert r_slogin.status_code == 200, r_slogin.text
        surveyor_data = r_slogin.json()["user"]
        surveyor_id = surveyor_data["id"]
        created_user_ids.append(surveyor_id)
        assert surveyor_data["role"] == "surveyor"
        assert surveyor_data["approval_status"] == "pending_approval"
        surveyor_headers = {"Authorization": f"Bearer {r_slogin.json()['access_token']}"}

        assert client.get("/api/v1/surveyor/dashboard", headers=surveyor_headers).status_code == 403
        assert client.get("/api/v1/surveyor/surveys", headers=surveyor_headers).status_code == 403
        assert client.get("/api/v1/admin/dashboard", headers=surveyor_headers).status_code == 403

        # 7. Admin sees pending request and approves surveyor
        r_reqs = client.get(
            "/api/v1/admin/surveyor-requests?approval_status=pending_approval",
            headers=admin_headers,
        )
        assert r_reqs.status_code == 200, r_reqs.text
        assert any(u["id"] == surveyor_id for u in r_reqs.json()["items"])

        r_app = client.post(
            f"/api/v1/admin/surveyors/{surveyor_id}/approve",
            headers=admin_headers,
        )
        assert r_app.status_code == 200, r_app.text
        assert r_app.json()["approval_status"] == "approved"

        # 8. Approved surveyor can now access surveyor dashboard & surveys
        r_sdash = client.get("/api/v1/surveyor/dashboard", headers=surveyor_headers)
        assert r_sdash.status_code == 200, r_sdash.text
        assert r_sdash.json()["approval_status"] == "approved"

        # 9. Admin creates, edits, publishes survey; creates & deletes draft survey
        r_s1 = client.post(
            "/api/v1/admin/surveys",
            headers=admin_headers,
            json={
                "title": f"Clean Water Survey {uid}",
                "description": "Assess local drinking water access",
                "instructions": "Interview household heads anonymously",
                "category": "Public Health",
                "target_area": "Ward 14",
                "publish_now": False,
            },
        )
        assert r_s1.status_code == 201, r_s1.text
        s1_id = r_s1.json()["id"]
        created_survey_ids.append(s1_id)
        assert r_s1.json()["status"] == "draft"

        r_s1_edit = client.put(
            f"/api/v1/admin/surveys/{s1_id}",
            headers=admin_headers,
            json={"target_area": "Ward 14 & 15"},
        )
        assert r_s1_edit.status_code == 200, r_s1_edit.text
        assert r_s1_edit.json()["target_area"] == "Ward 14 & 15"

        r_s1_pub = client.post(f"/api/v1/admin/surveys/{s1_id}/publish", headers=admin_headers)
        assert r_s1_pub.status_code == 200, r_s1_pub.text
        assert r_s1_pub.json()["status"] == "published"

        # Published survey cannot be deleted directly
        assert client.delete(f"/api/v1/admin/surveys/{s1_id}", headers=admin_headers).status_code == 400

        # Surveyor sees published survey
        r_ssurveys = client.get("/api/v1/surveyor/surveys", headers=surveyor_headers)
        assert r_ssurveys.status_code == 200, r_ssurveys.text
        assert any(s["id"] == s1_id for s in r_ssurveys.json()["items"])

        # Draft survey can be deleted
        r_s2 = client.post(
            "/api/v1/admin/surveys",
            headers=admin_headers,
            json={
                "title": f"Draft To Delete {uid}",
                "category": "Test",
                "target_area": "Zone A",
                "publish_now": False,
            },
        )
        assert r_s2.status_code == 201, r_s2.text
        s2_id = r_s2.json()["id"]
        assert client.delete(f"/api/v1/admin/surveys/{s2_id}", headers=admin_headers).status_code == 200

        # 10. Forgot password & single-use reset password
        r_fp = client.post("/api/v1/auth/forgot-password", json={"email": surveyor_email})
        assert r_fp.status_code == 200, r_fp.text
        reset_token = r_fp.json()["dev_hint"]["token"]

        r_rp = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": surveyor_new_pw},
        )
        assert r_rp.status_code == 200, r_rp.text

        # Old token cannot be reused
        assert (
            client.post(
                "/api/v1/auth/reset-password",
                json={"token": reset_token, "new_password": "AnotherPassword123"},
            ).status_code
            == 400
        )

        # Login with new password works
        r_new_login = client.post(
            "/api/v1/auth/login",
            json={"email": surveyor_email, "password": surveyor_new_pw},
        )
        assert r_new_login.status_code == 200, r_new_login.text
        new_s_headers = {"Authorization": f"Bearer {r_new_login.json()['access_token']}"}

        # Logout revokes session
        assert client.post("/api/v1/auth/logout", headers=new_s_headers).status_code == 200
        assert client.get("/api/v1/auth/me", headers=new_s_headers).status_code == 401

        # 11. Admin dashboard returns real MySQL counts
        r_adash = client.get("/api/v1/admin/dashboard", headers=admin_headers)
        assert r_adash.status_code == 200, r_adash.text
        dash = r_adash.json()
        assert dash["total_users"] >= 2
        assert dash["approved_surveyors"] >= 1
        assert dash["active_surveys"] >= 1
        assert len(dash["recent_activities"]) >= 1

        print("ALL PHASE 1 E2E TESTS PASSED!")
    finally:
        # Clean up test records from MySQL
        db = SessionLocal()
        try:
            if created_survey_ids:
                db.query(Survey).filter(Survey.id.in_(created_survey_ids)).delete(synchronize_session=False)
            if created_user_ids:
                db.query(ActivityLog).filter(ActivityLog.actor_id.in_(created_user_ids)).delete(
                    synchronize_session=False
                )
                db.query(User).filter(User.id.in_(created_user_ids)).delete(synchronize_session=False)
            db.query(EmailOutbox).filter(EmailOutbox.recipient_email == surveyor_email).delete(
                synchronize_session=False
            )
            db.commit()
        finally:
            db.close()


if __name__ == "__main__":
    run_phase1_e2e()
