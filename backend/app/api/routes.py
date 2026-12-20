
import logging
import os

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from fastapi.concurrency import run_in_threadpool

from backend.app.schemas import (
    LoginRequest,
    RegisterRequest,
    UserResponse,
    PDFPageText,
    PDFUploadResponse,
    SmartNotesRequest,
    SmartNotesResponse,
    ProgressDashboardResponse,
    QuizGenerationRequest,
    QuizGenerationResponse,
    QuizResultCreate,
    QuizResultResponse,
    RAGChatRequest,
    RAGChatResponse,
    RAGSource,
    StudyPlanRequest,
    StudyPlanResponse,
    TutorRequest,
    TutorResponse,
    FlashcardGenerationRequest,
    FlashcardGenerationResponse,
)

from backend.app.services.embedding_service import (
    EmbeddingGenerationError,
    EmbeddingModelLoadError,
    get_embedding_service,
)

from backend.app.services.gemini_service import (
    GeminiNotConfiguredError,
    GeminiServiceError,
    generate_study_plan,
    generate_quiz,
    generate_smart_notes,
    is_gemini_configured,
    tutor_response,
    rag_tutor_response,
    generate_flashcards,
)

from backend.app.services.chunking_service import chunk_pdf_pages

from backend.app.services.pdf_service import (
    MAX_PDF_SIZE_BYTES,
    PDFProcessingError,
    extract_pdf_page_text,
)

from backend.app.services.progress_service import (
    DuplicateQuizAttemptError,
    ProgressStorageError,
    get_progress_dashboard,
    save_completed_quiz,
)

from backend.app.services.auth_service import (
    AuthError,
    EmailAlreadyRegisteredError,
    authenticate_user,
    create_session_token,
    create_user,
    get_user_by_id,
    verify_session_token,
)

from backend.app.services.rag_service import (
    FAISSUnavailableError,
    retrieve_relevant_chunks,
)


router = APIRouter()
logger = logging.getLogger(__name__)

SESSION_COOKIE_NAME = "studypilot_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 7


def _cookie_secure() -> bool:
    return os.getenv("COOKIE_SECURE", "false").lower() == "true"


# ==========================================
# Authentication Dependency
# ==========================================

def require_authenticated_user(request: Request) -> dict:

    token = request.cookies.get(SESSION_COOKIE_NAME)

    if not token:
        raise HTTPException(
            status_code=401,
            detail="Please log in to access this feature.",
        )

    try:
        user_id = verify_session_token(token)

        if user_id is None:
            raise HTTPException(
                status_code=401,
                detail="Session expired or invalid. Please log in again.",
            )

        user = get_user_by_id(user_id)

        if user is None:
            raise HTTPException(
                status_code=401,
                detail="User not found. Please log in again.",
            )

        return user

    except AuthError as exc:
        raise HTTPException(
            status_code=503,
            detail="Authentication service is temporarily unavailable.",
        ) from exc


# ==========================================
# Register
# ==========================================

@router.post(
    "/auth/register",
    response_model=UserResponse,
    status_code=201,
)
def register(request: RegisterRequest) -> UserResponse:

    try:
        user = create_user(
            name=request.name,
            email=request.email,
            password=request.password,
        )

        return UserResponse(**user)

    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc

    except AuthError as exc:
        raise HTTPException(
            status_code=503,
            detail="Registration is temporarily unavailable.",
        ) from exc


# ==========================================
# Login
# ==========================================

@router.post("/auth/login", response_model=UserResponse)
def login(
    request: LoginRequest,
    response: Response,
) -> UserResponse:

    try:
        user = authenticate_user(
            email=request.email,
            password=request.password,
        )

        if user is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password.",
            )

        token = create_session_token(user["id"])

        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=token,
            max_age=SESSION_MAX_AGE,
            httponly=True,
            secure=_cookie_secure(),
            samesite="lax",
            path="/",
        )

        return UserResponse(**user)

    except AuthError as exc:
        raise HTTPException(
            status_code=503,
            detail="Login is temporarily unavailable.",
        ) from exc


# ==========================================
# Current User
# ==========================================

@router.get("/auth/me", response_model=UserResponse)
def get_current_user(
    current_user: dict = Depends(require_authenticated_user),
) -> UserResponse:

    return UserResponse(**current_user)


# ==========================================
# Logout
# ==========================================

@router.post("/auth/logout")
def logout(response: Response) -> dict[str, str]:

    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(),
    )

    return {
        "message": "Logged out successfully."
    }


# ==========================================
# Health Check
# ==========================================

@router.get("/health")
def health_check() -> dict[str, bool | str]:

    return {
        "status": "ok",
        "gemini_configured": is_gemini_configured(),
    }


# ==========================================
# PDF Upload
# ==========================================

@router.post(
    "/upload-pdf",
    response_model=PDFUploadResponse,
)
async def upload_pdf(
    file: UploadFile = File(...),
    current_user: dict = Depends(require_authenticated_user),
) -> PDFUploadResponse:

    filename = file.filename or ""

    try:
        if not filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=400,
                detail="Please upload a .pdf file.",
            )

        try:
            content = await file.read(
                MAX_PDF_SIZE_BYTES + 1
            )

        except OSError as exc:
            raise HTTPException(
                status_code=400,
                detail="The uploaded file could not be read.",
            ) from exc

    finally:
        await file.close()

    if len(content) > MAX_PDF_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail="The PDF exceeds the 10 MB upload limit.",
        )

    try:
        page_texts = extract_pdf_page_text(content)

    except PDFProcessingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    pages = [
        PDFPageText(
            page_number=page_number,
            text=text,
        )
        for page_number, text in enumerate(
            page_texts,
            start=1,
        )
    ]

    chunks = chunk_pdf_pages(
        filename,
        pages,
    )

    embedding_service = get_embedding_service(
        str(current_user["id"])
    )

    try:
        embedded_chunks = await run_in_threadpool(
            embedding_service.embed_chunks,
            chunks,
        )

    except EmbeddingModelLoadError as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                "The text embedding model could not be loaded. "
                "Please try again later."
            ),
        ) from exc

    except EmbeddingGenerationError as exc:
        raise HTTPException(
            status_code=500,
            detail="The PDF text embeddings could not be generated.",
        ) from exc

    embedding_dimensions = (
        len(embedded_chunks[0].embedding)
        if embedded_chunks
        else None
    )

    logger.info(
        "PDF uploaded: user_id=%s filename=%r chunks=%d",
        current_user["id"],
        filename,
        len(chunks),
    )

    return PDFUploadResponse(
        filename=filename,
        total_pages=len(pages),
        extracted_text="\n\n".join(
            page.text for page in pages
        ),
        pages=pages,
        total_chunks=len(chunks),
        chunks=chunks,
        embedding_status=(
            "success" if embedded_chunks else "no_chunks"
        ),
        embedded_chunks=len(embedded_chunks),
        embedding_dimensions=embedding_dimensions,
    )


# ==========================================
# Study Planner
# ==========================================

@router.post(
    "/planner",
    response_model=StudyPlanResponse,
)
def create_study_plan(
    request: StudyPlanRequest,
    current_user: dict = Depends(require_authenticated_user),
) -> StudyPlanResponse:

    try:
        plan = generate_study_plan(
            subject=request.subject,
            skill_level=request.skill_level,
            available_minutes=request.available_minutes,
        )

    except GeminiNotConfiguredError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except GeminiServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    return StudyPlanResponse(
        subject=request.subject,
        plan=plan,
    )


# ==========================================
# Quiz Generator
# ==========================================

@router.post(
    "/quiz/generate",
    response_model=QuizGenerationResponse,
)
def create_quiz(
    request: QuizGenerationRequest,
    current_user: dict = Depends(require_authenticated_user),
) -> QuizGenerationResponse:

    try:
        embedding_service = get_embedding_service(
            str(current_user["id"])
        )

        stored_chunks = (
            embedding_service.get_stored_embeddings()
        )

        if not stored_chunks:
            raise HTTPException(
                status_code=400,
                detail="Please upload a PDF before generating a quiz.",
            )

        passages = [
            (
                chunk.filename,
                chunk.page_number,
                chunk.chunk_text,
            )
            for chunk in stored_chunks
        ]

        return generate_quiz(
            subject=request.subject,
            skill_level=request.skill_level,
            question_count=request.question_count,
            passages=passages,
        )

    except GeminiNotConfiguredError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except GeminiServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc


# ==========================================
# Save Quiz Result - USER WISE
# ==========================================

@router.post(
    "/progress/results",
    response_model=QuizResultResponse,
)
def save_quiz_result(
    request: QuizResultCreate,
    current_user: dict = Depends(require_authenticated_user),
) -> QuizResultResponse:

    try:
        return save_completed_quiz(
            request,
            str(current_user["id"]),
        )

    except DuplicateQuizAttemptError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc

    except ProgressStorageError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc


# ==========================================
# Progress Dashboard - USER WISE
# ==========================================

@router.get(
    "/progress",
    response_model=ProgressDashboardResponse,
)
def read_progress(
    current_user: dict = Depends(require_authenticated_user),
) -> ProgressDashboardResponse:

    try:
        return get_progress_dashboard(
            str(current_user["id"])
        )

    except ProgressStorageError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc


# ==========================================
# AI Tutor
# ==========================================

@router.post(
    "/tutor",
    response_model=TutorResponse,
)
def ask_tutor(
    request: TutorRequest,
    current_user: dict = Depends(require_authenticated_user),
) -> TutorResponse:

    try:
        answer = tutor_response(
            subject=request.subject,
            question=request.question,
            skill_level=request.skill_level,
        )

    except GeminiNotConfiguredError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except GeminiServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    return TutorResponse(answer=answer)


# ==========================================
# PDF RAG Tutor
# ==========================================

@router.post(
    "/rag/chat",
    response_model=RAGChatResponse,
)
def chat_with_pdf_tutor(
    request: RAGChatRequest,
    current_user: dict = Depends(require_authenticated_user),
) -> RAGChatResponse:

    logger.info(
        "PDF RAG request received: user_id=%s subject=%r",
        current_user["id"],
        request.subject,
    )

    try:
        chunks = retrieve_relevant_chunks(
            request.question,
            str(current_user["id"]),
        )

        answer = rag_tutor_response(
            subject=request.subject,
            question=request.question,
            skill_level=request.skill_level,
            passages=[
                (
                    chunk.filename,
                    chunk.page_number,
                    chunk.chunk_text,
                )
                for chunk in chunks
            ],
        )

    except GeminiNotConfiguredError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except EmbeddingModelLoadError as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                "The text embedding model could not be loaded. "
                "Please try again later."
            ),
        ) from exc

    except EmbeddingGenerationError as exc:
        raise HTTPException(
            status_code=500,
            detail="The search query embedding could not be generated.",
        ) from exc

    except FAISSUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except GeminiServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    return RAGChatResponse(
        answer=answer,
        sources=[
            RAGSource(
                filename=chunk.filename,
                page_number=chunk.page_number,
                passage=chunk.chunk_text,
            )
            for chunk in chunks
        ],
    )


# ==========================================
# Smart Notes
# ==========================================

@router.post(
    "/smart-notes",
    response_model=SmartNotesResponse,
)
def create_smart_notes(
    request: SmartNotesRequest,
    current_user: dict = Depends(require_authenticated_user),
) -> SmartNotesResponse:

    logger.info(
        "Smart notes request received: user_id=%s filename=%r",
        current_user["id"],
        request.filename,
    )

    try:
        notes = generate_smart_notes(
            filename=request.filename,
            extracted_text=request.extracted_text,
            skill_level=request.skill_level,
        )

    except GeminiNotConfiguredError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except GeminiServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    return SmartNotesResponse(
        filename=request.filename,
        notes=notes,
    )


# ==========================================
# Flashcard Generator
# ==========================================

@router.post(
    "/flashcards/generate",
    response_model=FlashcardGenerationResponse,
)
def create_flashcards(
    request: FlashcardGenerationRequest,
    current_user: dict = Depends(require_authenticated_user),
) -> FlashcardGenerationResponse:

    logger.info(
        "Flashcard generation request received: user_id=%s topic=%r",
        current_user["id"],
        request.topic,
    )

    try:
        return generate_flashcards(
            topic=request.topic,
            skill_level=request.skill_level,
            card_count=request.card_count,
        )

    except GeminiNotConfiguredError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except GeminiServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc
