# StudyPilot AI

StudyPilot AI is a student-focused learning dashboard intended to grow into a personalized AI learning platform using Gemini and retrieval-augmented generation (RAG).

## Current stage

The responsive frontend is served by a modular FastAPI backend. The Study Planner, AI Tutor, and Quiz Generator call Gemini when `GEMINI_API_KEY` is configured. Completed quiz results are saved locally in SQLite and displayed on the Progress page. Quiz history contains quiz metadata and aggregate scores only; it does not contain Gemini API keys or question/answer content. PDF upload, page-by-page text extraction, overlapping text chunks, semantic embeddings, and in-memory FAISS retrieval are supported for PDFs up to 10 MB. Chunks target about 2,000 characters with 400 characters of overlap; the `sentence-transformers/all-MiniLM-L6-v2` model generates 384-dimensional embeddings. Uploaded content and embeddings are kept in backend memory and are not saved permanently.

## Install and run locally

Use Python 3.10 or newer. From the project root, create and activate a virtual environment, then install the backend dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set your own `GEMINI_API_KEY`. Keep this file private; it is excluded by `.gitignore`. Start the app from the project root:

```powershell
python -m backend.app.main
```

Open `http://127.0.0.1:8000` for the dashboard, `http://127.0.0.1:8000/docs` for interactive API documentation, or `http://127.0.0.1:8000/api/health` to check service status. Without a Gemini key, the dashboard and health endpoint still work; AI endpoints return a clear `503` response.

The frontend is served from the same origin as the API. Open it through the local server rather than directly as a `file://` page when testing API features.

## API endpoints

- `GET /api/health` — application and Gemini configuration status
- `POST /api/planner` — generate a week-long plan from subject, level, and available minutes per day
- `POST /api/tutor` — explain a question in the context of a subject and skill level
- `POST /api/quiz/generate` — generate 5, 10, or 15 validated multiple-choice questions for a subject and skill level
- `POST /api/progress/results` — save a completed quiz result idempotently
- `GET /api/progress` — return aggregate quiz statistics, performance data, recent activity, and full quiz history
- `POST /api/upload-pdf` — upload a PDF (up to 10 MB) and return extracted text, source-aware chunks, and embedding status/count/dimension metadata; vectors are retained in backend memory and are not included in the response
- `POST /api/rag/chat` — answer a tutor question using retrieved PDF passages and return each actual source filename, page number, and passage; sources are empty when no uploaded PDF chunks are available

The AI endpoints validate their input and return structured JSON. Gemini service errors are reported as `502`; missing configuration is reported as `503`. Progress storage errors return `503`, and a reused attempt ID with different result data returns `409`. PDF uploads return `400` for invalid files or empty uploads, `413` when the size limit is exceeded, and `422` when the PDF has no extractable text or requires a password. Embedding model loading errors return `503`, and embedding generation errors return `500`. The embedding model is loaded once per backend process; model weights are downloaded and cached on the first upload that contains chunks. Blank page text is omitted from chunk output.

Quiz progress is stored in `data/progress.sqlite3`, which is excluded from version control. Set `STUDYPILOT_DATABASE_PATH` to use a different SQLite file. The database is created automatically when progress is first read or saved.

## Project layout

```text
StudyPilot_AI/
├── ai/                 # Additional AI features (planned)
├── backend/
│   └── app/
│       ├── api/        # HTTP routes
│       ├── services/   # Gemini, PDF extraction, progress, chunking, embeddings, and RAG
│       ├── main.py     # FastAPI app and frontend serving
│       └── schemas.py  # Request and response validation
├── frontend/           # Responsive dashboard
├── rag/                # RAG implementation notes
├── .env.example
└── requirements.txt
```
