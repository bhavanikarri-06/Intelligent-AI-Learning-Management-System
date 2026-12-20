import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from google.genai.errors import APIError

from backend.app.services.gemini_service import (
    GeminiServiceError,
    _generate_text,
    generate_quiz,
)


class GeminiServiceTests(unittest.TestCase):
    def test_generate_text_uses_configured_model_and_key(self) -> None:
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(
            text="A generated answer."
        )
        with (
            patch.dict(
                os.environ,
                {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "gemini-3.5-flash-lite"},
                clear=False,
            ),
            patch("backend.app.services.gemini_service.genai.Client", return_value=client),
        ):
            result = _generate_text("Explain cells.")

        self.assertEqual(result, "A generated answer.")
        client.models.generate_content.assert_called_once_with(
            model="gemini-3.5-flash-lite",
            contents="Explain cells.",
        )

    def test_generate_text_surfaces_sanitized_gemini_api_failure(self) -> None:
        api_error = APIError(
            403,
            {"error": {"message": "Request denied for test-secret-key"}},
        )
        with (
            patch.dict(
                os.environ,
                {
                    "GEMINI_API_KEY": "test-secret-key",
                    "GEMINI_MODEL": "gemini-3.5-flash-lite",
                },
                clear=False,
            ),
            patch(
                "backend.app.services.gemini_service.genai.Client",
                side_effect=api_error,
            ),
        ):
            with self.assertRaisesRegex(
                GeminiServiceError,
                r"Gemini API error \(403\): Request denied for \[redacted\]",
            ) as raised:
                _generate_text("Explain cells.")

        self.assertNotIn("test-secret-key", str(raised.exception))

    def test_generate_text_rejects_empty_response(self) -> None:
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(text=" ")
        with (
            patch.dict(
                os.environ,
                {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "gemini-3.5-flash-lite"},
                clear=False,
            ),
            patch("backend.app.services.gemini_service.genai.Client", return_value=client),
        ):
            with self.assertRaises(GeminiServiceError):
                _generate_text("Explain cells.")

    def test_generate_quiz_parses_and_validates_gemini_json(self) -> None:
        generated_quiz = {
            "questions": [
                {
                    "question": f"Which option answers question {index + 1}?",
                    "options": ["Option A", "Option B", "Option C", "Option D"],
                    "correct_answer": index % 4,
                    "explanation": f"Explanation {index + 1}.",
                }
                for index in range(5)
            ]
        }
        with patch(
            "backend.app.services.gemini_service._generate_text",
            return_value=json.dumps(generated_quiz),
        ) as generate_text:
            result = generate_quiz("Python", "Beginner", 5)

        self.assertEqual(
            [question.question for question in result.questions],
            [question["question"] for question in generated_quiz["questions"]],
        )
        prompt = generate_text.call_args.args[0]
        self.assertIn("exactly 5", prompt)
        self.assertIn("Python", prompt)
        self.assertIn("zero-based option index", prompt)

    def test_generate_quiz_rejects_invalid_json_and_wrong_question_count(self) -> None:
        with patch(
            "backend.app.services.gemini_service._generate_text",
            return_value="not JSON",
        ):
            with self.assertRaisesRegex(GeminiServiceError, "invalid quiz"):
                generate_quiz("Python", "Beginner", 5)

        one_question = {
            "questions": [
                {
                    "question": "Which option is correct?",
                    "options": ["A", "B", "C", "D"],
                    "correct_answer": 0,
                    "explanation": "A is correct.",
                }
            ]
        }
        with patch(
            "backend.app.services.gemini_service._generate_text",
            return_value=json.dumps(one_question),
        ):
            with self.assertRaisesRegex(GeminiServiceError, "unexpected number"):
                generate_quiz("Python", "Beginner", 5)


if __name__ == "__main__":
    unittest.main()
