from app.core.deps import require_approved_surveyor
from app.main import app
from app.models.assignment import SurveyAssignment, AssignmentStatus
from app.models.user import User
from tests.test_excel_export import ExcelExportTest


class AssignmentUnreadTest(ExcelExportTest):
    def test_count_changes_only_for_opened_assignment_and_owner(self):
        app.dependency_overrides[require_approved_surveyor] = lambda: self.session().get(User, self.surveyor_id)
        with self.session() as db:
            existing = db.query(SurveyAssignment).one()
            first_id = existing.id
            second = SurveyAssignment(survey_id=self.first_id, surveyor_id=self.surveyor_id, assigned_area="Another area", status=AssignmentStatus.NOT_STARTED)
            db.add(second)
            db.commit()
            second_id = second.id
        url = "/api/v1/surveyor/assignments"
        self.assertEqual(self.client.get(f"{url}/unseen-count").json()["count"], 2)
        self.assertEqual(self.client.get(f"{url}/{first_id}").status_code, 200)
        self.assertEqual(self.client.get(f"{url}/unseen-count").json()["count"], 2)
        self.assertEqual(self.client.post(f"{url}/{first_id}/viewed").status_code, 200)
        self.assertEqual(self.client.post(f"{url}/{first_id}/viewed").status_code, 200)
        self.assertEqual(self.client.get(f"{url}/unseen-count").json()["count"], 1)
        self.assertIsNone(self.client.get(f"{url}/{second_id}").json()["viewed_at"])
        app.dependency_overrides[require_approved_surveyor] = lambda: self.session().get(User, self.admin_id)
        self.assertEqual(self.client.post(f"{url}/{second_id}/viewed").status_code, 404)
