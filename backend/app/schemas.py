from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


SkillLevel = Literal["Beginner", "Intermediate", "Advanced"]


class StudyPlanRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    subject: str = Field(min_length=2, max_length=120)
    skill_level: SkillLevel
    available_minutes: int = Field(ge=15, le=600)

    @field_validator("subject")
    @classmethod
    def subject_must_contain_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Subject cannot be blank.")
        return value


class StudyPlanResponse(BaseModel):
    subject: str
    plan: str


class TutorRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    subject: str = Field(min_length=2, max_length=120)
    question: str = Field(min_length=5, max_length=2000)
    skill_level: SkillLevel

    @field_validator("subject", "question")
    @classmethod
    def text_must_contain_non_whitespace(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field cannot be blank.")
        return value


class TutorResponse(BaseModel):
    answer: str


class QuizGenerationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    subject: str = Field(min_length=2, max_length=120)
    skill_level: SkillLevel
    question_count: Literal[5, 10, 15]

    @field_validator("subject")
    @classmethod
    def subject_must_contain_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Subject cannot be blank.")
        return value


class QuizQuestion(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    question: str = Field(min_length=5, max_length=800)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_answer: int = Field(ge=0, le=3, strict=True)
    explanation: str = Field(min_length=1, max_length=1000)

    @field_validator("options")
    @classmethod
    def options_must_be_distinct(cls, value: list[str]) -> list[str]:
        if any(not option.strip() for option in value):
            raise ValueError("Quiz answer options cannot be blank.")
        if len({option.casefold() for option in value}) != 4:
            raise ValueError("Quiz answer options must be distinct.")
        return value


class QuizGenerationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    questions: list[QuizQuestion] = Field(min_length=1, max_length=15)


class QuizResultCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    attempt_id: UUID
    subject: str = Field(min_length=2, max_length=120)
    skill_level: SkillLevel
    total_questions: Literal[5, 10, 15]
    correct_answers: int = Field(ge=0, le=15, strict=True)

    @field_validator("subject")
    @classmethod
    def subject_must_contain_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Subject cannot be blank.")
        return value

    @model_validator(mode="after")
    def correct_answers_cannot_exceed_total(self) -> "QuizResultCreate":
        if self.correct_answers > self.total_questions:
            raise ValueError("Correct answers cannot exceed the number of questions.")
        return self


class QuizResultResponse(BaseModel):
    attempt_id: UUID
    subject: str
    skill_level: SkillLevel
    total_questions: int = Field(ge=1)
    correct_answers: int = Field(ge=0)
    incorrect_answers: int = Field(ge=0)
    score_percentage: int = Field(ge=0, le=100)
    completed_at: datetime


class ProgressStatistics(BaseModel):
    total_quizzes_completed: int = Field(ge=0)
    total_questions_attempted: int = Field(ge=0)
    total_correct_answers: int = Field(ge=0)
    accuracy_percentage: float = Field(ge=0, le=100)
    average_quiz_score: float = Field(ge=0, le=100)


class SubjectPerformance(BaseModel):
    subject: str
    quizzes_completed: int = Field(ge=1)
    questions_attempted: int = Field(ge=1)
    correct_answers: int = Field(ge=0)
    accuracy_percentage: float = Field(ge=0, le=100)


class ProgressDashboardResponse(BaseModel):
    statistics: ProgressStatistics
    performance_over_time: list[QuizResultResponse]
    subject_performance: list[SubjectPerformance]
    recent_activity: list[QuizResultResponse]
    history: list[QuizResultResponse]


class RAGChatRequest(TutorRequest):
    pass


class RAGSource(BaseModel):
    filename: str
    page_number: int = Field(ge=1)
    passage: str = Field(min_length=1)


class RAGChatResponse(BaseModel):
    answer: str
    sources: list[RAGSource]


class PDFPageText(BaseModel):
    page_number: int = Field(ge=1)
    text: str


class TextChunk(BaseModel):
    chunk_id: str
    filename: str
    page_number: int = Field(ge=1)
    chunk_text: str = Field(min_length=1)


class PDFUploadResponse(BaseModel):
    filename: str
    total_pages: int = Field(ge=1)
    extracted_text: str
    pages: list[PDFPageText]
    total_chunks: int = Field(ge=0)
    chunks: list[TextChunk]
    embedding_status: Literal["success", "no_chunks"]
    embedded_chunks: int = Field(ge=0)
    embedding_dimensions: int | None = Field(default=None, ge=1)



# Add the new classes here
class SmartNotesRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    filename: str = Field(min_length=1, max_length=255)
    extracted_text: str = Field(min_length=20, max_length=30000)
    skill_level: SkillLevel = "Beginner"


class SmartNotesResponse(BaseModel):
    filename: str
    notes: str


class FlashcardGenerationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    topic: str = Field(min_length=2, max_length=120)
    skill_level: SkillLevel = "Beginner"
    card_count: Literal[5, 10, 15] = 5

    @field_validator("topic")
    @classmethod
    def topic_must_contain_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Topic cannot be blank.")
        return value


class Flashcard(BaseModel):
    front: str = Field(min_length=1, max_length=500)
    back: str = Field(min_length=1, max_length=1000)


class FlashcardGenerationResponse(BaseModel):
    cards: list[Flashcard] = Field(min_length=1, max_length=15)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def name_must_contain_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Name cannot be blank.")
        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        value = value.lower()
        if "@" not in value or "." not in value.rsplit("@", 1)[-1]:
            raise ValueError("Enter a valid email address.")
        return value


class LoginRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    id: int
    name: str
    email: str
