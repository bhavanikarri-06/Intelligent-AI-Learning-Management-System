
import logging
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator

from backend.app.schemas import (
    ProgressDashboardResponse,
    ProgressStatistics,
    QuizResultCreate,
    QuizResultResponse,
    SubjectPerformance,
)


logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "progress.sqlite3"


class ProgressStorageError(Exception):
    """Raised when quiz progress cannot be read or written."""


class DuplicateQuizAttemptError(Exception):
    """Raised when an attempt identifier is reused."""


def _normalize_user_id(user_id: str | int) -> str:
    normalized = str(user_id).strip()

    if not normalized:
        raise ValueError("A valid user ID is required.")

    return normalized


@contextmanager
def _connection() -> Generator[sqlite3.Connection, None, None]:
    connection: sqlite3.Connection | None = None

    try:
        database_path = Path(
            os.getenv(
                "STUDYPILOT_DATABASE_PATH",
                str(DEFAULT_DATABASE_PATH),
            )
        )

        database_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        connection = sqlite3.connect(
            database_path,
            timeout=5,
        )
        connection.row_factory = sqlite3.Row

        with connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS quiz_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    attempt_id TEXT NOT NULL UNIQUE,
                    subject TEXT NOT NULL,
                    skill_level TEXT NOT NULL,
                    total_questions INTEGER NOT NULL
                        CHECK (total_questions IN (5, 10, 15)),
                    correct_answers INTEGER NOT NULL
                        CHECK (
                            correct_answers BETWEEN 0 AND total_questions
                        ),
                    incorrect_answers INTEGER NOT NULL
                        CHECK (
                            incorrect_answers =
                            total_questions - correct_answers
                        ),
                    score_percentage INTEGER NOT NULL
                        CHECK (score_percentage BETWEEN 0 AND 100),
                    completed_at TEXT NOT NULL,
                    user_id TEXT
                )
                """
            )

            # Safe migration for databases created before user-wise progress.
            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(quiz_results)"
                ).fetchall()
            }

            if "user_id" not in columns:
                connection.execute(
                    "ALTER TABLE quiz_results ADD COLUMN user_id TEXT"
                )

            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS
                idx_quiz_results_user_completed
                ON quiz_results (
                    user_id,
                    completed_at DESC,
                    id DESC
                )
                """
            )

            yield connection

    except (OSError, sqlite3.Error) as exc:
        logger.exception(
            "Quiz progress database operation failed"
        )

        raise ProgressStorageError(
            "Quiz progress storage is temporarily unavailable."
        ) from exc

    finally:
        if connection is not None:
            connection.close()


def _response_from_row(
    row: sqlite3.Row,
) -> QuizResultResponse:

    # Do not expose the internal user_id in the API response.
    data = {
        key: row[key]
        for key in row.keys()
        if key != "user_id"
    }

    return QuizResultResponse.model_validate(data)


def save_completed_quiz(
    request: QuizResultCreate,
    user_id: str | int,
) -> QuizResultResponse:

    normalized_user_id = _normalize_user_id(user_id)

    attempt_id = str(request.attempt_id)

    incorrect_answers = (
        request.total_questions - request.correct_answers
    )

    score_percentage = round(
        request.correct_answers * 100 / request.total_questions
    )

    completed_at = datetime.now(timezone.utc)

    with _connection() as connection:

        connection.execute("BEGIN IMMEDIATE")

        # attempt_id is globally unique in the existing database.
        # Check ownership before returning an existing result.
        existing = connection.execute(
            """
            SELECT *
            FROM quiz_results
            WHERE attempt_id = ?
            """,
            (attempt_id,),
        ).fetchone()

        if existing is not None:

            if existing["user_id"] != normalized_user_id:
                raise DuplicateQuizAttemptError(
                    "This quiz attempt identifier is already in use."
                )

            is_same_attempt = (
                existing["subject"] == request.subject
                and existing["skill_level"] == request.skill_level
                and existing["total_questions"] == request.total_questions
                and existing["correct_answers"] == request.correct_answers
            )

            if not is_same_attempt:
                raise DuplicateQuizAttemptError(
                    "This quiz attempt has already been saved with different results."
                )

            return _response_from_row(existing)

        connection.execute(
            """
            INSERT INTO quiz_results (
                attempt_id,
                subject,
                skill_level,
                total_questions,
                correct_answers,
                incorrect_answers,
                score_percentage,
                completed_at,
                user_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                attempt_id,
                request.subject,
                request.skill_level,
                request.total_questions,
                request.correct_answers,
                incorrect_answers,
                score_percentage,
                completed_at.isoformat(),
                normalized_user_id,
            ),
        )

    return QuizResultResponse(
        attempt_id=request.attempt_id,
        subject=request.subject,
        skill_level=request.skill_level,
        total_questions=request.total_questions,
        correct_answers=request.correct_answers,
        incorrect_answers=incorrect_answers,
        score_percentage=score_percentage,
        completed_at=completed_at,
    )


def get_progress_dashboard(
    user_id: str | int,
) -> ProgressDashboardResponse:

    normalized_user_id = _normalize_user_id(user_id)

    with _connection() as connection:

        stats = connection.execute(
            """
            SELECT
                COUNT(*) AS total_quizzes_completed,
                COALESCE(SUM(total_questions), 0)
                    AS total_questions_attempted,
                COALESCE(SUM(correct_answers), 0)
                    AS total_correct_answers,
                COALESCE(AVG(score_percentage), 0)
                    AS average_quiz_score
            FROM quiz_results
            WHERE user_id = ?
            """,
            (normalized_user_id,),
        ).fetchone()

        history_rows = connection.execute(
            """
            SELECT *
            FROM quiz_results
            WHERE user_id = ?
            ORDER BY completed_at DESC, id DESC
            """,
            (normalized_user_id,),
        ).fetchall()

        trend_rows = connection.execute(
            """
            SELECT *
            FROM quiz_results
            WHERE user_id = ?
            ORDER BY completed_at DESC, id DESC
            LIMIT 12
            """,
            (normalized_user_id,),
        ).fetchall()

        subject_rows = connection.execute(
            """
            SELECT
                subject,
                COUNT(*) AS quizzes_completed,
                SUM(total_questions) AS questions_attempted,
                SUM(correct_answers) AS correct_answers
            FROM quiz_results
            WHERE user_id = ?
            GROUP BY subject COLLATE NOCASE
            ORDER BY quizzes_completed DESC, subject COLLATE NOCASE
            """,
            (normalized_user_id,),
        ).fetchall()

    total_questions = int(stats["total_questions_attempted"])
    total_correct = int(stats["total_correct_answers"])

    history = [
        _response_from_row(row)
        for row in history_rows
    ]

    trend = [
        _response_from_row(row)
        for row in reversed(trend_rows)
    ]

    return ProgressDashboardResponse(
        statistics=ProgressStatistics(
            total_quizzes_completed=int(
                stats["total_quizzes_completed"]
            ),
            total_questions_attempted=total_questions,
            total_correct_answers=total_correct,
            accuracy_percentage=(
                round(
                    total_correct * 100 / total_questions,
                    1,
                )
                if total_questions
                else 0
            ),
            average_quiz_score=round(
                float(stats["average_quiz_score"]),
                1,
            ),
        ),
        performance_over_time=trend,
        subject_performance=[
            SubjectPerformance(
                subject=row["subject"],
                quizzes_completed=int(row["quizzes_completed"]),
                questions_attempted=int(row["questions_attempted"]),
                correct_answers=int(row["correct_answers"]),
                accuracy_percentage=round(
                    int(row["correct_answers"]) * 100
                    / int(row["questions_attempted"]),
                    1,
                ),
            )
            for row in subject_rows
        ],
        recent_activity=history[:5],
        history=history,
    )
