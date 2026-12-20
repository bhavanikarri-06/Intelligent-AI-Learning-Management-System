
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from backend.app.schemas import QuizResultCreate
from backend.app.services.progress_service import (
    DuplicateQuizAttemptError,
    get_progress_dashboard,
    save_completed_quiz,
)


class ProgressServiceTests(unittest.TestCase):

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

        # Default user for service tests.
        self.user_id = "1"

    def tearDown(self) -> None:
        self.database_path_patch.stop()
        self.temporary_directory.cleanup()

    @staticmethod
    def create_result(
        subject: str = "Python",
        total_questions: int = 5,
        correct_answers: int = 3,
        attempt_id: str | None = None,
    ) -> QuizResultCreate:

        return QuizResultCreate(
            attempt_id=attempt_id or str(uuid4()),
            subject=subject,
            skill_level="Beginner",
            total_questions=total_questions,
            correct_answers=correct_answers,
        )

    def test_saves_derived_quiz_result_fields(self) -> None:

        result = save_completed_quiz(
            self.create_result(),
            self.user_id,
        )

        self.assertEqual(result.incorrect_answers, 2)
        self.assertEqual(result.score_percentage, 60)
        self.assertEqual(result.subject, "Python")
        self.assertIsNotNone(result.completed_at.tzinfo)

    def test_duplicate_attempt_is_idempotent_and_rejects_changed_result(
        self,
    ) -> None:

        attempt_id = str(uuid4())

        request = self.create_result(
            attempt_id=attempt_id,
        )

        first = save_completed_quiz(
            request,
            self.user_id,
        )

        duplicate = save_completed_quiz(
            request,
            self.user_id,
        )

        self.assertEqual(first, duplicate)

        with self.assertRaises(DuplicateQuizAttemptError):

            save_completed_quiz(
                self.create_result(
                    subject="SQL",
                    attempt_id=attempt_id,
                ),
                self.user_id,
            )

        progress = get_progress_dashboard(self.user_id)

        self.assertEqual(
            progress.statistics.total_quizzes_completed,
            1,
        )

    def test_statistics_and_subject_performance_use_saved_attempts(
        self,
    ) -> None:

        save_completed_quiz(
            self.create_result("Python", 5, 3),
            self.user_id,
        )

        save_completed_quiz(
            self.create_result("python", 10, 2),
            self.user_id,
        )

        save_completed_quiz(
            self.create_result("SQL", 5, 5),
            self.user_id,
        )

        progress = get_progress_dashboard(self.user_id)

        self.assertEqual(
            progress.statistics.total_quizzes_completed,
            3,
        )

        self.assertEqual(
            progress.statistics.total_questions_attempted,
            20,
        )

        self.assertEqual(
            progress.statistics.total_correct_answers,
            10,
        )

        self.assertEqual(
            progress.statistics.accuracy_percentage,
            50.0,
        )

        self.assertEqual(
            progress.statistics.average_quiz_score,
            60.0,
        )

        self.assertEqual(len(progress.history), 3)
        self.assertEqual(len(progress.performance_over_time), 3)

        python_performance = next(
            subject
            for subject in progress.subject_performance
            if subject.subject.casefold() == "python"
        )

        self.assertEqual(
            python_performance.quizzes_completed,
            2,
        )

        self.assertEqual(
            python_performance.questions_attempted,
            15,
        )

        self.assertEqual(
            python_performance.correct_answers,
            5,
        )

        self.assertEqual(
            python_performance.accuracy_percentage,
            33.3,
        )

    def test_empty_progress_has_zero_statistics_and_no_activity(
        self,
    ) -> None:

        progress = get_progress_dashboard(self.user_id)

        self.assertEqual(
            progress.statistics.total_quizzes_completed,
            0,
        )

        self.assertEqual(
            progress.statistics.total_questions_attempted,
            0,
        )

        self.assertEqual(
            progress.statistics.total_correct_answers,
            0,
        )

        self.assertEqual(
            progress.statistics.accuracy_percentage,
            0,
        )

        self.assertEqual(
            progress.statistics.average_quiz_score,
            0,
        )

        self.assertEqual(progress.history, [])
        self.assertEqual(progress.recent_activity, [])

    def test_users_cannot_access_each_others_progress(self) -> None:

        user_a = "1"
        user_b = "2"

        # User A saves a quiz.
        save_completed_quiz(
            self.create_result(subject="Python"),
            user_a,
        )

        # User B should have empty progress.
        user_b_progress = get_progress_dashboard(user_b)

        self.assertEqual(
            user_b_progress.statistics.total_quizzes_completed,
            0,
        )

        self.assertEqual(user_b_progress.history, [])

        # User B saves their own quiz.
        save_completed_quiz(
            self.create_result(subject="SQL"),
            user_b,
        )

        # User A should still see only their own quiz.
        user_a_progress = get_progress_dashboard(user_a)

        self.assertEqual(
            user_a_progress.statistics.total_quizzes_completed,
            1,
        )

        self.assertEqual(
            user_a_progress.history[0].subject,
            "Python",
        )


if __name__ == "__main__":
    unittest.main()
