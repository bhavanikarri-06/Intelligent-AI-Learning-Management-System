import unittest

from pydantic import ValidationError

from backend.app.schemas import (
    QuizGenerationRequest,
    QuizGenerationResponse,
    QuizQuestion,
)


class QuizSchemaTests(unittest.TestCase):
    def test_quiz_request_accepts_supported_configuration(self) -> None:
        request = QuizGenerationRequest(
            subject=" Python ",
            skill_level="Intermediate",
            question_count=10,
        )

        self.assertEqual(request.subject, "Python")
        self.assertEqual(request.question_count, 10)

    def test_quiz_question_requires_four_distinct_options_and_valid_answer(self) -> None:
        base_question = {
            "question": "Which is a Python list?",
            "options": ["[1, 2]", "{1, 2}", "(1, 2)", "1, 2"],
            "correct_answer": 0,
            "explanation": "Square brackets define a list.",
        }
        self.assertEqual(QuizQuestion.model_validate(base_question).correct_answer, 0)

        for invalid_question in (
            {**base_question, "options": ["A", "B", "C"]},
            {**base_question, "options": ["A", "A", "C", "D"]},
            {**base_question, "correct_answer": 4},
            {**base_question, "correct_answer": True},
        ):
            with self.subTest(invalid_question=invalid_question):
                with self.assertRaises(ValidationError):
                    QuizQuestion.model_validate(invalid_question)

    def test_quiz_response_rejects_empty_question_list(self) -> None:
        with self.assertRaises(ValidationError):
            QuizGenerationResponse.model_validate({"questions": []})


if __name__ == "__main__":
    unittest.main()
