# Intelligent AI Learning Management System

The **Intelligent AI Learning Management System** is a student-focused learning platform designed to provide personalized learning support through AI-powered tools and Retrieval-Augmented Generation (RAG) using Google Gemini.

## Current Features

- **Study Planner:** Generate personalized weekly study plans.
- **AI Tutor:** Get AI-powered explanations based on subject and skill level.
- **Quiz Generator:** Generate multiple-choice quizzes using Gemini.
- **Progress Tracking:** Save completed quiz results and view performance statistics.
- **PDF Upload:** Upload PDF documents and extract text page by page.
- **Text Chunking:** Split extracted content into overlapping text chunks.
- **Semantic Embeddings:** Generate 384-dimensional embeddings using `sentence-transformers/all-MiniLM-L6-v2`.
- **FAISS Retrieval:** Retrieve relevant PDF content using in-memory FAISS vector search.
- **PDF Study Tutor (RAG):** Ask questions based on uploaded PDF content and receive answers with source filenames and page numbers.

The responsive frontend is served by a modular FastAPI backend. PDF uploads are supported up to 10 MB. Uploaded content and embeddings are kept in backend memory and are not saved permanently.

Completed quiz results are stored locally in SQLite. Quiz history contains metadata and aggregate scores only; it does not store Gemini API keys or question/answer content.

## Technologies Used

- Python
- FastAPI
- HTML
- CSS
- JavaScript
- Google Gemini API
- FAISS
- Sentence Transformers
- SQLite
- Pytest

## Install and Run Locally

Use Python 3.10 or newer. From the project root, create and activate a virtual environment, then install the dependencies.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and add your own `GEMINI_API_KEY`.

Keep this file private; it is excluded by `.gitignore`.

Start the application from the project root:

```powershell
python -m backend.app.main
```

Open the following URLs:

- Dashboard: http://127.0.0.1:8000
- API Documentation: http://127.0.0.1:8000/docs
- Health Check: http://127.0.0.1:8000/api/health

Without a Gemini API key, the dashboard and health endpoint still work, but AI endpoints return a `503` response.

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Check application and Gemini configuration status |
| POST | `/api/planner` | Generate a personalized weekly study plan |
| POST | `/api/tutor` | Get AI-powered subject explanations |
| POST | `/api/quiz/generate` | Generate 5, 10, or 15 multiple-choice questions |
| POST | `/api/progress/results` | Save completed quiz results |
| GET | `/api/progress` | Retrieve quiz statistics and history |
| POST | `/api/upload-pdf` | Upload PDF and generate text chunks and embeddings |
| POST | `/api/rag/chat` | Ask questions using retrieved PDF content |

The AI endpoints validate their input and return structured JSON responses.

- Gemini service errors return `502`.
- Missing Gemini configuration returns `503`.
- Progress storage errors return `503`.
- Reused attempt IDs with different result data return `409`.
- Invalid PDF uploads return `400`.
- Files exceeding 10 MB return `413`.
- PDFs with no extractable text or requiring a password return `422`.
- Embedding model loading errors return `503`.
- Embedding generation errors return `500`.

## Database and Storage

Quiz progress is stored in:

```text
data/progress.sqlite3
```

The database is excluded from version control and is created automatically when progress is first read or saved.

Set `STUDYPILOT_DATABASE_PATH` to use a different SQLite database file.

## Project Structure

```text
Intelligent_AI_Learning_Management_System/
│
├── ai/                  # Additional AI features
├── backend/
│   └── app/
│       ├── api/         # API routes
│       ├── services/    # AI, PDF, embeddings, RAG and progress services
│       ├── main.py      # FastAPI application
│       └── schemas.py   # Request and response validation
│
├── frontend/            # Responsive web dashboard
├── rag/                 # RAG implementation notes
├── tests/               # Automated tests
├── .env.example
├── .gitignore
├── README.md
└── requirements.txt
```

## Testing

The project includes automated tests for API routes, Gemini services, PDF chunking, embedding isolation, RAG functionality
