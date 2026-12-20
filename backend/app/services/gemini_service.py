
import json
import logging
import os
import re
import time

from google import genai
from google.genai.errors import APIError
from pydantic import ValidationError

from backend.app.schemas import (
    QuizGenerationResponse,
    FlashcardGenerationResponse,
)


logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
MAX_RETRY_ATTEMPTS = 3
RETRYABLE_ERROR_CODES = {429, 500, 502, 503, 504}


class GeminiNotConfiguredError(Exception):
    """Raised when the Gemini API key is missing."""


class GeminiServiceError(Exception):
    """Raised when Gemini cannot return a usable response."""


def is_gemini_configured() -> bool:
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


def _sanitize_api_error(exc: APIError, api_key: str) -> GeminiServiceError:
    code = exc.code if isinstance(exc.code, int) else 0

    message = exc.message if isinstance(exc.message, str) else ""
    message = " ".join(message.split())

    if api_key:
        message = message.replace(api_key, "[redacted]")

    message = message[:500]

    detail = (
        f"Gemini API error ({code}): {message}"
        if message
        else f"Gemini API request failed with code {code}."
    )

    logger.error("%s", detail)

    return GeminiServiceError(detail)


def _extract_json(text: str) -> dict:
    """Extract a JSON object from Gemini's response."""

    if not text or not text.strip():
        raise GeminiServiceError(
            "Gemini returned an empty response. Please try again."
        )

    cleaned_text = text.strip()

    cleaned_text = re.sub(
        r"^```(?:json)?\s*",
        "",
        cleaned_text,
        flags=re.IGNORECASE,
    )
    cleaned_text = re.sub(r"\s*```$", "", cleaned_text)

    json_start = cleaned_text.find("{")

    if json_start < 0:
        raise GeminiServiceError(
            "Gemini returned invalid JSON. Please try again."
        )

    try:
        payload, _ = json.JSONDecoder().raw_decode(
            cleaned_text[json_start:]
        )
    except json.JSONDecodeError as exc:
        raise GeminiServiceError(
            "Gemini returned invalid JSON. Please try again."
        ) from exc

    if not isinstance(payload, dict):
        raise GeminiServiceError(
            "Gemini returned an invalid response format."
        )

    return payload


def _generate_text(prompt: str) -> str:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        raise GeminiNotConfiguredError(
            "Gemini is not configured. Add GEMINI_API_KEY to your .env file."
        )

    model = os.getenv(
        "GEMINI_MODEL",
        DEFAULT_GEMINI_MODEL,
    ).strip()

    if not model:
        raise GeminiServiceError(
            "GEMINI_MODEL cannot be blank."
        )

    try:
        client = genai.Client(api_key=api_key)
    except APIError as exc:
        raise _sanitize_api_error(exc, api_key) from exc
    except Exception as exc:
        logger.exception("Could not initialize Gemini client.")
        raise GeminiServiceError(
            "Could not initialize the Gemini service."
        ) from exc

    for attempt in range(MAX_RETRY_ATTEMPTS):
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
            )

            text = response.text

            if not text or not text.strip():
                raise GeminiServiceError(
                    "Gemini returned an empty response. Please try again."
                )

            return text.strip()

        except APIError as exc:
            code = exc.code if isinstance(exc.code, int) else 0

            if (
                code in RETRYABLE_ERROR_CODES
                and attempt < MAX_RETRY_ATTEMPTS - 1
            ):
                wait_time = 2 ** (attempt + 1)

                logger.warning(
                    "Gemini error %s. Retrying in %s seconds "
                    "(attempt %s/%s).",
                    code,
                    wait_time,
                    attempt + 1,
                    MAX_RETRY_ATTEMPTS,
                )

                time.sleep(wait_time)
                continue

            raise _sanitize_api_error(exc, api_key) from exc

        except GeminiServiceError:
            raise

        except Exception as exc:
            logger.exception("Unexpected Gemini generation error.")

            raise GeminiServiceError(
                "Gemini could not generate a response. Please try again."
            ) from exc

    raise GeminiServiceError(
        "Gemini is temporarily unavailable. Please try again later."
    )


def generate_study_plan(
    subject: str,
    skill_level: str,
    available_minutes: int,
) -> str:

    prompt = f"""
Create a practical study plan for the subject: {subject}

Student skill level: {skill_level}
Available study time each day: {available_minutes} minutes

Return a clear, beginner-friendly plan for one week.

Include:
- Short daily study sessions.
- Breaks when appropriate.
- Active recall and practice.
- One revision session.

Fit all sessions within the available daily time.

Use plain text headings and concise bullet points.
Do not claim to know the student's uploaded materials.
""".strip()

    return _generate_text(prompt)


def tutor_response(
    subject: str,
    question: str,
    skill_level: str,
) -> str:

    prompt = f"""
Act as a patient and encouraging study tutor.

Explain the student's question about {subject}
at a {skill_level.lower()} level.

Student question:
{question}

Instructions:
- Use simple language.
- Explain concepts step by step.
- Give a relevant example.
- Use clear headings and bullet points.
- If the question is unclear, explain what clarification is needed.
""".strip()

    return _generate_text(prompt)


def generate_quiz(
    subject: str,
    skill_level: str,
    question_count: int,
    passages: list[tuple[str, int, str]] | None = None,
) -> QuizGenerationResponse:

    context_parts = []

    if passages:
        for filename, page_number, chunk_text in passages:
            if not chunk_text.strip():
                continue

            context_parts.append(
                f"Source: {filename}, Page: {page_number}\n{chunk_text}"
            )

    if passages is not None and not context_parts:
        raise GeminiServiceError(
            "The uploaded PDF does not contain readable text."
        )

    if context_parts:
        pdf_context = "\n\n".join(context_parts)

        source_instruction = f"""
IMPORTANT RULES:
1. Use ONLY the uploaded PDF content provided below.
2. Do not use outside knowledge.
3. Every question must be answerable from the PDF.
4. Do not invent information.

UPLOADED PDF CONTENT:
{pdf_context}
"""
    else:
        source_instruction = """
Create questions using accurate general knowledge about the requested subject.
"""

    prompt = f"""
You are a professional quiz generator.

Create exactly {question_count} multiple-choice questions about:
{subject}

Student skill level: {skill_level.lower()}

{source_instruction}

QUESTION RULES:
1. Each question must have exactly four distinct options.
2. Only one option must be correct.
3. Provide a short explanation.
4. Do not repeat questions.
5. Keep questions appropriate for the student's skill level.

Return only a JSON object in this format:

{{
    "questions": [
        {{
            "question": "Question text",
            "options": [
                "Option A",
                "Option B",
                "Option C",
                "Option D"
            ],
            "correct_answer": 0,
            "explanation": "Short explanation."
        }}
    ]
}}

The correct_answer must be a zero-based option index from 0 to 3.
Include exactly {question_count} questions.
Do not include text outside the JSON object.
""".strip()

    generated_text = _generate_text(prompt)

    try:
        payload = _extract_json(generated_text)
    except GeminiServiceError as exc:
        raise GeminiServiceError(
            "Gemini returned an invalid quiz. Please try again."
        ) from exc

    try:
        quiz = QuizGenerationResponse.model_validate(payload)
    except ValidationError as exc:
        raise GeminiServiceError(
            "Gemini returned an invalid quiz. Please try again."
        ) from exc

    if len(quiz.questions) != question_count:
        raise GeminiServiceError(
            "Gemini returned an unexpected number of quiz questions. "
            "Please try again."
        )

    return quiz


def generate_smart_notes(
    filename: str,
    extracted_text: str,
    skill_level: str = "beginner",
) -> str:

    if not extracted_text.strip():
        raise GeminiServiceError(
            "The uploaded PDF does not contain readable text."
        )

    prompt = f"""
Create clear and well-organized study notes using only the content
provided from the uploaded PDF.

PDF filename: {filename}
Student skill level: {skill_level}

PDF content:
{extracted_text}

Organize the notes using these sections:

1. Topic Overview
2. Important Concepts
3. Key Definitions
4. Important Points
5. Examples (only if available in the PDF)
6. Quick Revision Summary

Instructions:
- Use simple, beginner-friendly language.
- Use clear headings and bullet points.
- Highlight important terms.
- Keep notes concise but useful for revision.
- Do not add information not supported by the PDF.
- If a section is not covered in the PDF, leave it out.
- Return readable plain text.
""".strip()

    return _generate_text(prompt)


def rag_tutor_response(
    subject: str,
    question: str,
    skill_level: str,
    passages: list[tuple[str, int, str]],
) -> str:

    relevant_passages = [
        (filename, page_number, passage)
        for filename, page_number, passage in passages
        if passage.strip()
    ]

    if not relevant_passages:
        return (
            "I couldn't find relevant information in your uploaded PDF. "
            "Please try another question or upload the PDF again."
        )

    source_context = "\n\n".join(
        f"Passage from {filename}, page {page_number}:\n{passage}"
        for filename, page_number, passage in relevant_passages
    )

    prompt = f"""
You are a patient and professional PDF-based study tutor.

Subject: {subject}
Student level: {skill_level}
Student question: {question}

Use ONLY the relevant information from the uploaded PDF.

PDF CONTENT:
{source_context}

Explain the answer in a clear, step-by-step learning format.

1. TOPIC INTRODUCTION
Introduce the concept using simple words.

2. STEP-BY-STEP EXPLANATION
Explain the concept in small numbered steps.
Use short paragraphs and clear headings.

3. IMPORTANT POINTS
List the key information from the PDF.

4. EXAMPLE
Give an example only if it is available in the PDF.
Do not invent examples.

5. QUICK SUMMARY
Summarize the important points.

STRICT RULES:
- Use only relevant PDF passages.
- Do not add outside knowledge.
- Do not combine unrelated topics.
- Preserve the original meaning of the PDF.
- Do not invent examples or page numbers.
- If the answer is unavailable, respond exactly:
This information is not available in the uploaded PDF.
- Use simple beginner-friendly English.
- Keep paragraphs short.
- Use plain text headings and numbered lists.
- Do not use Markdown symbols, code fences, or backticks.
""".strip()

    return _generate_text(prompt)


def generate_flashcards(
    topic: str,
    skill_level: str,
    card_count: int,
) -> FlashcardGenerationResponse:

    prompt = f"""
Create exactly {card_count} useful study flashcards about {topic}.

Student skill level: {skill_level}

Each flashcard must contain:
- front: One clear question or concept.
- back: A simple and accurate answer.

Instructions:
- Use beginner-friendly language when appropriate.
- Keep questions short and clear.
- Give accurate answers.
- Avoid duplicate questions.
- Focus on important concepts.

Return only a JSON object in this format:

{{
    "cards": [
        {{
            "front": "What is Python?",
            "back": "Python is a high-level programming language."
        }}
    ]
}}

Generate exactly {card_count} flashcards.
Do not include text outside the JSON object.
""".strip()

    generated_text = _generate_text(prompt)
    payload = _extract_json(generated_text)

    try:
        flashcards = FlashcardGenerationResponse.model_validate(payload)
    except ValidationError as exc:
        raise GeminiServiceError(
            "Gemini returned invalid flashcards. Please try again."
        ) from exc

    if len(flashcards.cards) != card_count:
        raise GeminiServiceError(
            "Gemini returned an unexpected number of flashcards."
        )

    return flashcards
