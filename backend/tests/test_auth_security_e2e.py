from datetime import datetime, timedelta, timezone
import random
import uuid

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.activity_log import ActivityLog
from app.models.email_outbox import EmailOutbox
from app.models.token import AuthToken, TokenType, UserSession
from app.models.user import ApprovalStatus, User, UserRole

settings = get_settings()
client = TestClient(app)


def run_auth_security_e2e():
    uid = uuid.uuid4().hex[:8]
    admin_email = f"temp_admin_{uid}@example.com"
    admin_phone = f"+9197{random.randint(10000000, 99999999)}"
    admin_pw = "AdminTest@123"

    surveyor_email = f"auth_sec_{uid}@example.com"
    phone_10 = f"98{random.randint(10000000, 99999999)}"
    phone_formatted = f"+91 {phone_10[:5]} {phone_10[5:]}"
    pw1 = "Surveyor@123"
    pw2 = "Surveyor@789"
    created_user_ids = []

    db = SessionLocal()
    try:
        temp_admin = User(
            full_name="Temp Auth Test Admin",
            email=admin_email,
            phone_number=admin_phone,
            password_hash=hash_password(admin_pw),
            role=UserRole.ADMIN,
            approval_status=ApprovalStatus.APPROVED,
            is_active=True,
            is_email_verified=True,
        )
        db.add(temp_admin)
        db.commit()
        db.refresh(temp_admin)
        created_user_ids.append(temp_admin.id)
    finally:
        db.close()

    try:
        # 1. Unauthenticated requests MUST return 401 across all protected endpoints
        protected_get_endpoints = [
            "/api/v1/auth/me",
            "/api/v1/auth/dev-outbox",
            "/api/v1/profile",
            "/api/v1/notifications",
            "/api/v1/admin/dashboard",
            "/api/v1/admin/users",
            "/api/v1/admin/surveys",
            "/api/v1/admin/assignments",
            "/api/v1/admin/responses",
            "/api/v1/admin/live-map",
            "/api/v1/admin/teams",
            "/api/v1/admin/analytics/overview",
            "/api/v1/surveyor/dashboard",
            "/api/v1/surveyor/surveys",
            "/api/v1/surveyor/assignments",
            "/api/v1/surveyor/my-teams",
            "/api/v1/surveyor/responses",
        ]
        for ep in protected_get_endpoints:
            r = client.get(ep)
            assert r.status_code == 401, f"Expected 401 on {ep}, got {r.status_code}: {r.text}"

        # Malformed / invalid JWT MUST return 401
        bad_headers = {"Authorization": "Bearer invalid.jwt.token"}
        assert client.get("/api/v1/auth/me", headers=bad_headers).status_code == 401
        malformed_sub = create_access_token(subject="not-an-int", role="admin", session_id="fake")
        assert client.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {malformed_sub}"}).status_code == 401

        # 2. Admin login (both email and mobile number)
        r_admin = client.post(
            "/api/v1/auth/login",
            json={
                "identifier": admin_email,
                "password": admin_pw,
            },
        )
        assert r_admin.status_code == 200, r_admin.text
        admin_token = r_admin.json()["access_token"]
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        assert r_admin.json()["user"]["role"] == "admin"

        r_admin_mob = client.post(
            "/api/v1/auth/login",
            json={"identifier": admin_phone, "password": admin_pw},
        )
        assert r_admin_mob.status_code == 200, r_admin_mob.text
        assert r_admin_mob.json()["user"]["email"] == admin_email

        # Admin CANNOT access Surveyor-only endpoints (must get 403)
        for ep in [
            "/api/v1/surveyor/dashboard",
            "/api/v1/surveyor/surveys",
            "/api/v1/surveyor/assignments",
            "/api/v1/surveyor/my-teams",
            "/api/v1/surveyor/responses",
        ]:
            r = client.get(ep, headers=admin_headers)
            assert r.status_code == 403, f"Expected 403 for admin on {ep}, got {r.status_code}"

        # 3. Surveyor registration + email verification + admin approval
        r_reg = client.post(
            "/api/v1/auth/register",
            data={
                "full_name": "Auth Security Surveyor",
                "email": surveyor_email,
                "phone_number": phone_formatted,
                "password": pw1,
                "address_city": "Chandigarh",
            },
        )
        assert r_reg.status_code == 201, r_reg.text
        otp = r_reg.json()["dev_hint"]["otp"]

        # Unverified surveyor cannot log in (403)
        r_unverified = client.post(
            "/api/v1/auth/login",
            json={"identifier": surveyor_email, "password": pw1},
        )
        assert r_unverified.status_code == 403, r_unverified.text

        r_ver = client.post(
            "/api/v1/auth/verify-email",
            json={"email": surveyor_email, "otp": otp},
        )
        assert r_ver.status_code == 200, r_ver.text

        # Pending surveyor logs in -> 403 on approved-surveyor & admin endpoints
        r_pending = client.post(
            "/api/v1/auth/login",
            json={"identifier": surveyor_email, "password": pw1},
        )
        assert r_pending.status_code == 200, r_pending.text
        surveyor_id = r_pending.json()["user"]["id"]
        created_user_ids.append(surveyor_id)
        pending_headers = {"Authorization": f"Bearer {r_pending.json()['access_token']}"}
        assert client.get("/api/v1/surveyor/dashboard", headers=pending_headers).status_code == 403
        assert client.get("/api/v1/surveyor/my-teams", headers=pending_headers).status_code == 403
        assert client.get("/api/v1/admin/dashboard", headers=pending_headers).status_code == 403

        # Admin approves surveyor
        r_app = client.post(
            f"/api/v1/admin/surveyors/{surveyor_id}/approve",
            headers=admin_headers,
        )
        assert r_app.status_code == 200, r_app.text

        # 4. Login with mobile number (both 10-digit and formatted)
        for ident in [phone_10, phone_formatted, surveyor_email]:
            r_mob = client.post(
                "/api/v1/auth/login",
                json={"identifier": ident, "password": pw1},
            )
            assert r_mob.status_code == 200, f"Login failed for {ident}: {r_mob.text}"
            assert r_mob.json()["user"]["email"] == surveyor_email
            surv_token = r_mob.json()["access_token"]

        surv_headers = {"Authorization": f"Bearer {surv_token}"}
        assert client.get("/api/v1/surveyor/dashboard", headers=surv_headers).status_code == 200
        assert client.get("/api/v1/surveyor/my-teams", headers=surv_headers).status_code == 200

        # Surveyor CANNOT access Admin-only endpoints (must get 403)
        for ep in [
            "/api/v1/admin/dashboard",
            "/api/v1/admin/users",
            "/api/v1/admin/surveys",
            "/api/v1/admin/assignments",
            "/api/v1/admin/responses",
            "/api/v1/admin/teams",
            "/api/v1/admin/analytics/overview",
            "/api/v1/auth/dev-outbox",
        ]:
            r = client.get(ep, headers=surv_headers)
            assert r.status_code == 403, f"Expected 403 for surveyor on {ep}, got {r.status_code}"

        # 5. Forgot password + reset password revokes active sessions
        r_fp = client.post("/api/v1/auth/forgot-password", json={"email": surveyor_email})
        assert r_fp.status_code == 200, r_fp.text
        reset_token = r_fp.json()["dev_hint"]["token"]

        r_rp = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": pw2},
        )
        assert r_rp.status_code == 200, r_rp.text

        # Reusing reset token fails (400)
        assert (
            client.post(
                "/api/v1/auth/reset-password",
                json={"token": reset_token, "new_password": pw2},
            ).status_code
            == 400
        )

        # Old session invalidated -> 401
        assert client.get("/api/v1/auth/me", headers=surv_headers).status_code == 401

        # Old password fails -> 401; new password via mobile succeeds -> 200
        assert client.post("/api/v1/auth/login", json={"identifier": phone_10, "password": pw1}).status_code == 401
        r_new = client.post("/api/v1/auth/login", json={"identifier": phone_10, "password": pw2})
        assert r_new.status_code == 200, r_new.text
        new_headers = {"Authorization": f"Bearer {r_new.json()['access_token']}"}

        # 6. Logout invalidates session immediately
        r_out = client.post("/api/v1/auth/logout", headers=new_headers)
        assert r_out.status_code == 200, r_out.text
        assert client.get("/api/v1/auth/me", headers=new_headers).status_code == 401
        assert client.get("/api/v1/surveyor/dashboard", headers=new_headers).status_code == 401

        print("ALL AUTH & SECURITY E2E CHECKS PASSED!")
    finally:
        db = SessionLocal()
        try:
            for uid_val in created_user_ids:
                db.query(ActivityLog).filter(ActivityLog.actor_id == uid_val).delete()
                db.query(AuthToken).filter(AuthToken.user_id == uid_val).delete()
                db.query(UserSession).filter(UserSession.user_id == uid_val).delete()
                db.query(User).filter(User.id == uid_val).delete()
            db.query(EmailOutbox).filter(EmailOutbox.recipient_email == surveyor_email).delete()
            db.commit()
        finally:
            db.close()


if __name__ == "__main__":
    run_auth_security_e2e()
