import uuid

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.models.activity_log import ActivityLog
from app.models.assignment import SurveyAssignment
from app.models.email_outbox import EmailOutbox
from app.models.notification import Notification
from app.models.permission import SurveyCollaborator, UserPermission
from app.models.response import FieldSession
from app.models.survey import Survey
from app.models.team import Team
from app.models.user import User

settings = get_settings()
client = TestClient(app)


def run_phase3_e2e():
    uid = uuid.uuid4().hex[:8]
    surveyor_email = f"surveyor_p3_{uid}@example.com"
    surveyor_pw = "Surveyor@123"
    created_user_ids = []
    created_survey_ids = []
    created_team_ids = []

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
        admin_token = r.json()["access_token"]
        admin_headers = {"Authorization": f"Bearer {admin_token}"}

        # 2. Register, verify, approve test surveyor
        r = client.post(
            "/api/v1/auth/register",
            data={
                "full_name": f"Phase3 Surveyor {uid}",
                "email": surveyor_email,
                "phone_number": "+919876511111",
                "password": surveyor_pw,
                "address_city": "Bengaluru",
            },
        )
        assert r.status_code == 201, r.text
        otp = r.json()["dev_hint"]["otp"]

        assert client.post("/api/v1/auth/verify-email", json={"email": surveyor_email, "otp": otp}).status_code == 200

        r = client.get("/api/v1/admin/surveyor-requests", params={"search": surveyor_email}, headers=admin_headers)
        surveyor_id = r.json()["items"][0]["id"]
        created_user_ids.append(surveyor_id)

        assert client.post(f"/api/v1/admin/surveyors/{surveyor_id}/approve", headers=admin_headers).status_code == 200

        r = client.post("/api/v1/auth/login", json={"email": surveyor_email, "password": surveyor_pw})
        assert r.status_code == 200, r.text
        surveyor_token = r.json()["access_token"]
        surveyor_headers = {"Authorization": f"Bearer {surveyor_token}"}

        # 3. Teams CRUD + Member management
        r = client.post(
            "/api/v1/admin/teams",
            json={"name": f"Team Alpha {uid}", "region": "South Zone", "description": "Field squad"},
            headers=admin_headers,
        )
        assert r.status_code == 201, r.text
        team_id = r.json()["id"]
        created_team_ids.append(team_id)

        r = client.post(
            f"/api/v1/admin/teams/{team_id}/members",
            json={"user_id": surveyor_id, "team_role": "lead"},
            headers=admin_headers,
        )
        assert r.status_code == 200, r.text
        assert len(r.json()["members"]) == 1
        assert r.json()["members"][0]["team_role"] == "lead"

        r = client.get("/api/v1/surveyor/my-teams", headers=surveyor_headers)
        assert r.status_code == 200, r.text
        assert any(t["id"] == team_id for t in r.json())

        # 4. Granular Permissions enforcement
        assert client.get("/api/v1/admin/live-map", headers=surveyor_headers).status_code == 403

        r = client.post(
            f"/api/v1/admin/users/{surveyor_id}/permissions",
            json={"permission_code": "live_map:view"},
            headers=admin_headers,
        )
        assert r.status_code == 201, r.text
        assert client.get("/api/v1/admin/live-map", headers=surveyor_headers).status_code == 200

        assert client.delete(
            f"/api/v1/admin/users/{surveyor_id}/permissions/live_map:view",
            headers=admin_headers,
        ).status_code == 200
        assert client.get("/api/v1/admin/live-map", headers=surveyor_headers).status_code == 403

        # 5. Create & publish survey + Collaborator
        r = client.post(
            "/api/v1/admin/surveys",
            json={"title": f"Phase3 Live Survey {uid}", "category": "Health", "target_area": "Bengaluru"},
            headers=admin_headers,
        )
        assert r.status_code == 201, r.text
        survey_id = r.json()["id"]
        created_survey_ids.append(survey_id)

        assert client.post(f"/api/v1/admin/surveys/{survey_id}/publish", headers=admin_headers).status_code == 200

        r = client.post(
            f"/api/v1/admin/surveys/{survey_id}/collaborators",
            json={"user_id": surveyor_id, "can_edit": True, "can_view_responses": True, "can_verify_responses": False},
            headers=admin_headers,
        )
        assert r.status_code == 201, r.text
        assert r.json()["can_edit"] is True

        # 6. Assignment + Automatic Notification + Reminder
        r = client.post(
            "/api/v1/admin/assignments",
            json={"survey_id": survey_id, "surveyor_id": surveyor_id, "assigned_area": "Indiranagar"},
            headers=admin_headers,
        )
        assert r.status_code == 201, r.text
        assignment_id = r.json()["id"]

        r = client.post(
            "/api/v1/admin/reminders/send",
            json={"assignment_ids": [assignment_id], "also_email": True, "also_sms": True},
            headers=admin_headers,
        )
        assert r.status_code == 200, r.text
        assert r.json()["sent_count"] == 1

        # Surveyor checks notifications & marks read
        r = client.get("/api/v1/notifications", headers=surveyor_headers)
        assert r.status_code == 200, r.text
        assert r.json()["unread_count"] >= 2
        first_notif_id = r.json()["items"][0]["id"]

        assert client.patch(f"/api/v1/notifications/{first_notif_id}/read", headers=surveyor_headers).status_code == 200
        assert client.post("/api/v1/notifications/read-all", headers=surveyor_headers).status_code == 200
        r_after = client.get("/api/v1/notifications", headers=surveyor_headers)
        assert r_after.json()["unread_count"] == 0

        # 7. Real-time WebSocket GPS streaming + Admin Live Map
        r = client.post(
            "/api/v1/surveyor/field-sessions",
            json={"assignment_id": assignment_id, "start_latitude": 12.9716, "start_longitude": 77.5946},
            headers=surveyor_headers,
        )
        assert r.status_code == 201, r.text
        session_id = r.json()["id"]

        with client.websocket_connect(f"/api/v1/ws/live-map?token={admin_token}") as admin_ws:
            with client.websocket_connect(f"/api/v1/ws/surveyor-gps?token={surveyor_token}") as surv_ws:
                surv_ws.send_json({
                    "session_id": session_id,
                    "latitude": 12.9784,
                    "longitude": 77.6408,
                    "accuracy": 7.2,
                })
                ack = surv_ws.receive_json()
                assert ack["status"] == "ok"

                broadcast = admin_ws.receive_json()
                assert broadcast["event"] == "location_update"
                assert broadcast["session_id"] == session_id
                assert abs(broadcast["latitude"] - 12.9784) < 0.0001

        # Verify persisted in /admin/live-map & /trail
        r = client.get("/api/v1/admin/live-map", headers=admin_headers)
        assert r.status_code == 200, r.text
        matching = [p for p in r.json() if p["session_id"] == session_id]
        assert len(matching) == 1
        assert abs(matching[0]["latitude"] - 12.9784) < 0.0001

        r = client.get(f"/api/v1/admin/live-map/sessions/{session_id}/trail", headers=admin_headers)
        assert r.status_code == 200, r.text
        assert len(r.json()) >= 1

        # End session
        assert client.post(f"/api/v1/surveyor/field-sessions/{session_id}/end", headers=surveyor_headers).status_code == 200

        # 8. Audit logs
        r = client.get("/api/v1/admin/audit-logs", params={"entity_type": "team"}, headers=admin_headers)
        assert r.status_code == 200, r.text
        assert r.json()["total"] >= 1

        print("ALL PHASE 3 E2E TESTS PASSED!")
    finally:
        db = SessionLocal()
        try:
            for tid in created_team_ids:
                db.query(Team).filter(Team.id == tid).delete()
            for sid in created_survey_ids:
                db.query(SurveyCollaborator).filter(SurveyCollaborator.survey_id == sid).delete()
                db.query(SurveyAssignment).filter(SurveyAssignment.survey_id == sid).delete()
                db.query(Survey).filter(Survey.id == sid).delete()
            for uid_num in created_user_ids:
                db.query(Notification).filter(Notification.user_id == uid_num).delete()
                db.query(UserPermission).filter(UserPermission.user_id == uid_num).delete()
                db.query(FieldSession).filter(FieldSession.surveyor_id == uid_num).delete()
                db.query(ActivityLog).filter(ActivityLog.actor_id == uid_num).delete()
                db.query(User).filter(User.id == uid_num).delete()
            db.query(EmailOutbox).filter(EmailOutbox.recipient_email == surveyor_email).delete()
            db.query(User).filter(User.email == surveyor_email).delete()
            db.commit()
        finally:
            db.close()


if __name__ == "__main__":
    run_phase3_e2e()
