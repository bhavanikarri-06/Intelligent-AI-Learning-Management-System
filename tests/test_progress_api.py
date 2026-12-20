
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.api.routes import require_authenticated_user


class ProgressApiTests(unittest.TestCase):

    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()

        self.database_path = (
            Path(self.temporary_directory.name) / "progress.sqlite3"
        )

        self.database_path_patch = patch.dict(
            os.environ,
            {
                "STUDYPILOT_DATABASE_PATH": str(self.database_path),
            },
        )

        self.database_path_patch.start()

        # Default authenticated user for these tests.
        self.auth_user = {
            "id": 1,
            "name": "Test User",
            "email": "test@example.com",
        }

        # Override authentication for progress API tests.
        app.dependency_overrides[require_authenticated_user] = (
            lambda: self.auth_user
        )

        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.client.close()

        app.dependency_overrides.pop(
            require_authenticated_user,
            None,
        )

        self.database_path_patch.stop()
        self.temporary_directory.cleanup()

    @staticmethod
    def result_payload(
        attempt_id: str | None = None,
    ) -> dict[str, object]:

        return {
            "attempt_id": attempt_id or str(uuid4()),
            "subject": "Python",
            "skill_level": "Intermediate",
            "total_questions": 5,
            "correct_answers": 4,
        }

    def switch_user(self, user_id: int) -> None:
        """Switch the authenticated user during a test."""

        self.auth_user = {
            "id": user_id,
            "name": f"Test User {user_id}",
            "email": f"user{user_id}@example.com",
        }

    def test_empty_progress_returns_zeroes_and_empty_lists(self) -> None:

        response = self.client.get("/api/progress")

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json()["statistics"],
            {
                "total_quizzes_completed": 0,
                "total_questions_attempted": 0,
                "total_correct_answers": 0,
                "accuracy_percentage": 0.0,
                "average_quiz_score": 0.0,
            },
        )

        self.assertEqual(response.json()["history"], [])

    def test_save_result_derives_incorrect_answers_and_score(self) -> None:

        response = self.client.post(
            "/api/progress/results",
            json=self.result_payload(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["incorrect_answers"], 1)
        self.assertEqual(response.json()["score_percentage"], 80)
        self.assertEqual(response.json()["subject"], "Python")

        self.assertNotIn("user_id", response.json())
        self.assertNotIn("api_key", response.json())

    def test_duplicate_submission_does_not_create_duplicate_history(self) -> None:

        attempt_id = str(uuid4())
        payload = self.result_payload(attempt_id)

        first = self.client.post(
            "/api/progress/results",
            json=payload,
        )

        duplicate = self.client.post(
            "/api/progress/results",
            json=payload,
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(duplicate.status_code, 200)

        self.assertEqual(first.json(), duplicate.json())

        progress = self.client.get("/api/progress")

        self.assertEqual(
            progress.json()["statistics"]["total_quizzes_completed"],
            1,
        )

    def test_result_validation_rejects_correct_count_above_total(self) -> None:

        payload = self.result_payload()
        payload["correct_answers"] = 6

        response = self.client.post(
            "/api/progress/results",
            json=payload,
        )

        self.assertEqual(response.status_code, 422)

    def test_progress_persists_after_client_restart(self) -> None:

        payload = self.result_payload()

        with TestClient(app) as first_client:
            saved = first_client.post(
                "/api/progress/results",
                json=payload,
            )

        with TestClient(app) as restarted_client:
            progress = restarted_client.get("/api/progress")

        self.assertEqual(saved.status_code, 200)
        self.assertEqual(progress.status_code, 200)

        self.assertEqual(
            progress.json()["statistics"]["total_quizzes_completed"],
            1,
        )

        self.assertEqual(
            progress.json()["history"][0]["subject"],
            "Python",
        )

    def test_database_failure_returns_a_clear_service_error(self) -> None:

        with patch.dict(
            os.environ,
            {
                "STUDYPILOT_DATABASE_PATH": self.temporary_directory.name,
            },
        ):
            response = self.client.get("/api/progress")

        self.assertEqual(response.status_code, 503)

        self.assertIn(
            "storage is temporarily unavailable",
            response.json()["detail"],
        )

    def test_user_cannot_see_another_users_progress(self) -> None:

        # User A saves a quiz.
        user_a_result = self.client.post(
            "/api/progress/results",
            json=self.result_payload(),
        )

        self.assertEqual(user_a_result.status_code, 200)

        # Switch to User B.
        self.switch_user(2)

        user_b_progress = self.client.get("/api/progress")

        self.assertEqual(user_b_progress.status_code, 200)

        self.assertEqual(
            user_b_progress.json()["statistics"]["total_quizzes_completed"],
            0,
        )

        self.assertEqual(
            user_b_progress.json()["history"],
            [],
        )

        # User B saves their own quiz.
        user_b_result = self.client.post(
            "/api/progress/results",
            json=self.result_payload(),
        )

        self.assertEqual(user_b_result.status_code, 200)

        # Switch back to User A.
        self.switch_user(1)

        user_a_progress = self.client.get("/api/progress")

        self.assertEqual(user_a_progress.status_code, 200)

        self.assertEqual(
            user_a_progress.json()["statistics"]["total_quizzes_completed"],
            1,
        )

    def test_same_attempt_id_cannot_be_reused_by_another_user(self) -> None:

        attempt_id = str(uuid4())
        payload = self.result_payload(attempt_id)

        # User A saves the attempt.
        user_a_response = self.client.post(
            "/api/progress/results",
            json=payload,
        )

        self.assertEqual(user_a_response.status_code, 200)

        # User B tries to reuse the same attempt ID.
        self.switch_user(2)

        user_b_response = self.client.post(
            "/api/progress/results",
            json=payload,
        )

        self.assertEqual(user_b_response.status_code, 409)

        # User B must not see User A's result.
        progress = self.client.get("/api/progress")

        self.assertEqual(progress.status_code, 200)

        self.assertEqual(
            progress.json()["statistics"]["total_quizzes_completed"],
            0,
        )

        self.assertEqual(
            progress.json()["history"],
            [],
        )


if __name__ == "__main__":
    unittest.main()
